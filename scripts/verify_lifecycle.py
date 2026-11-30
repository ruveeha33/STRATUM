import base64
import json
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = "http://127.0.0.1:8765"
API = BASE + "/api/v1"

suffix = secrets.token_hex(5)

owner = "owner-" + suffix
reviewer = "reviewer-" + suffix

password = secrets.token_hex(24)
repository = "lifecycle-" + suffix

tokens = []


def request(path, method="GET", data=None,
            token=None, expected=None):

    headers = {"Accept": "application/json"}

    if token:
        headers["Authorization"] = "Bearer " + token

    body = None

    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()

    req = Request(
        API + path,
        data=body,
        headers=headers,
        method=method
    )

    try:
        with urlopen(req, timeout=30) as response:
            status = response.status
            raw = response.read()

    except HTTPError as error:
        status = error.code
        raw = error.read()

    if expected is not None:
        assert status == expected, (
            method, path, status,
            raw.decode(errors="replace")
        )
    else:
        assert 200 <= status < 300, (
            method, path, status,
            raw.decode(errors="replace")
        )

    return json.loads(raw) if raw else None


def account(username):
    request(
        "/auth/register", "POST",
        {"username": username, "password": password}
    )

    result = request(
        "/auth/login", "POST",
        {"username": username, "password": password}
    )

    token = result["access_token"]
    tokens.append(token)

    return token


def git(root, *args, token=None,
        username=None, should_fail=False):

    env = os.environ.copy()

    env["GIT_TERMINAL_PROMPT"] = "0"

    command = ["git", "-C", str(root)]

    if token:
        auth = base64.b64encode(
            f"{username}:{token}".encode()
        ).decode()

        env["GIT_CONFIG_COUNT"] = "2"

        env["GIT_CONFIG_KEY_0"] = "http.extraHeader"
        env["GIT_CONFIG_VALUE_0"] = (
            "Authorization: Basic " + auth
        )

        env["GIT_CONFIG_KEY_1"] = "credential.helper"
        env["GIT_CONFIG_VALUE_1"] = ""

    result = subprocess.run(
        command + list(args),
        env=env,
        capture_output=True,
        text=True,
        timeout=90
    )

    if should_fail:
        assert result.returncode != 0, (
            "Unexpected successful Git operation"
        )
    else:
        assert result.returncode == 0, (
            result.stderr or result.stdout
        )

    return result.stdout.strip()


def wait_for_pipeline(base, token, branch, sha):
    deadline = time.monotonic() + 240

    while time.monotonic() < deadline:

        runs = request(
            base + "/pipelines", token=token
        )

        for run in runs:
            if (
                run["branch"] == branch
                and run["commit_sha"] == sha
            ):
                if run["status"] == "passed":
                    print(
                        f"[PASS] {branch} pipeline "
                        f"#{run['id']} passed",
                        flush=True
                    )

                    return run

                assert run["status"] not in (
                    "failed", "cancelled"
                ), run

        time.sleep(2)

    raise TimeoutError(
        "Pipeline did not complete: " + branch
    )


def wait_for_deployment(base, token, run_id):
    deadline = time.monotonic() + 180

    while time.monotonic() < deadline:

        deployments = request(
            base + "/deployments", token=token
        )

        for deployment in deployments:
            if deployment["run_id"] == run_id:

                assert deployment["status"] != "failed", (
                    deployment
                )

                if (
                    deployment["status"] == "deployed"
                    and deployment["active"]
                ):
                    return deployment

        time.sleep(2)

    raise TimeoutError("Deployment did not become active")


def check_application(url, expected):
    with urlopen(url, timeout=15) as response:
        assert response.status == 200
        html = response.read().decode()

    assert expected in html

    with urlopen(
        url.rstrip("/") + "/health.json",
        timeout=15
    ) as response:
        health = json.loads(response.read())

    assert health == {"status": "ok"}

    print("[PASS] Actual deployed application verified")


def main():

    print("=== STRATUM / COMPLETE LIFECYCLE ===")

    owner_token = account(owner)
    reviewer_token = account(reviewer)

    print("[PASS] Two independent accounts created")

    repo = request(
        "/repositories", "POST",
        {
            "name": repository,
            "description": "End-to-end lifecycle verification"
        },
        token=owner_token
    )

    base = f"/repositories/{owner}/{repository}"

    print("[PASS] Private repository created")

    request(
        base + "/members", "POST",
        {"username": reviewer, "role": "writer"},
        token=owner_token
    )

    print("[PASS] Independent collaborator authorized")

    with tempfile.TemporaryDirectory() as temporary:

        root = Path(temporary)

        git(root, "init", "-b", "main")

        git(root, "config", "user.name",
            "STRATUM Lifecycle Test")

        git(root, "config", "user.email",
            "lifecycle@example.invalid")

        (root / ".stratum").mkdir()
        (root / "site").mkdir()

        workflow = """name: STRATUM Lifecycle
on:
  push:
    branches:
      - main
      - feature/update
image: python:3.12-slim
steps:
  - name: Build
    run: python -c "import pathlib; assert pathlib.Path('site/index.html').is_file()"
  - name: Test
    run: python -c "import json; assert json.load(open('site/health.json')) == {'status':'ok'}"
  - name: Package
    run: tar -czf /tmp/application.tar.gz site
artifact: application.tar.gz
deploy: staging
"""

        # Deploy only from main. The feature branch has
        # its own workflow without a deployment target.

        workflow_path = root / ".stratum/pipeline.yml"

        workflow_path.write_text(workflow)

        (root / "site/index.html").write_text(
            "<!doctype html><html><body>"
            "<h1>STRATUM Lifecycle V1</h1>"
            "</body></html>"
        )

        (root / "site/health.json").write_text(
            '{"status":"ok"}'
        )

        git(root, "add", ".")
        git(root, "commit", "-m", "Initial application")

        remote = (
            BASE + f"/git/{owner}/{repository}.git"
        )

        git(root, "remote", "add", "origin", remote)

        git(
            root, "push", "-u", "origin", "main",
            token=owner_token, username=owner
        )

        initial_sha = git(root, "rev-parse", "HEAD")

        first = wait_for_pipeline(
            base, owner_token, "main", initial_sha
        )

        wait_for_deployment(
            base, owner_token, first["id"]
        )

        live_url = (
            f"http://127.0.0.1:8766/"
            f"apps/{repo['id']}/staging/"
        )

        check_application(
            live_url, "STRATUM Lifecycle V1"
        )

        request(
            base + "/protected-branches",
            "POST",
            {"branch": "main"},
            token=owner_token
        )

        print("[PASS] Main branch protection enabled")

        git(root, "checkout", "-b", "feature/update")

        (root / "site/index.html").write_text(
            "<!doctype html><html><body>"
            "<h1>STRATUM Lifecycle V2</h1>"
            "</body></html>"
        )

        workflow_path.write_text(
            workflow.replace("deploy: staging\n", "")
        )

        git(root, "add", ".")
        git(root, "commit", "-m", "Prepare reviewed update")

        git(
            root, "push", "-u", "origin",
            "feature/update",
            token=owner_token, username=owner
        )

        feature_sha = git(root, "rev-parse", "HEAD")

        wait_for_pipeline(
            base, owner_token,
            "feature/update", feature_sha
        )

        # The same source commit will be merged into main.
        # Restore deployment configuration and verify
        # the resulting exact commit before review.
        #
        # A deployment-enabled feature workflow may
        # deploy to staging too, so test that behavior
        # explicitly rather than assume branch-scoped CD.

        workflow_path.write_text(workflow)

        git(root, "add", ".")
        git(root, "commit", "-m", "Enable staging delivery")

        git(
            root, "push", "origin", "feature/update",
            token=owner_token, username=owner
        )

        feature_sha = git(root, "rev-parse", "HEAD")

        feature_run = wait_for_pipeline(
            base, owner_token,
            "feature/update", feature_sha
        )

        wait_for_deployment(
            base, owner_token, feature_run["id"]
        )

        git(
            root, "push", "origin", "HEAD:main",
            token=owner_token, username=owner,
            should_fail=True
        )

        print("[PASS] Direct push to main rejected")

        pull = request(
            base + "/pulls", "POST",
            {
                "title": "Deploy reviewed application V2",
                "description": "Complete lifecycle verification",
                "source_branch": "feature/update",
                "target_branch": "main"
            },
            token=owner_token
        )

        pull_path = base + f"/pulls/{pull['number']}"

        print("[PASS] Pull request created")

        details = request(
            pull_path, token=owner_token
        )

        assert not details["verification"]["mergeable"]

        request(
            pull_path + "/merge",
            "POST",
            token=owner_token,
            expected=409
        )

        print("[PASS] Unreviewed merge blocked")

        diff = request(
            pull_path + "/diff",
            token=reviewer_token
        )

        assert not diff["truncated"]
        assert diff["source_sha"] == feature_sha
        assert "STRATUM Lifecycle V2" in diff["diff"]

        review = {
            "decision": "approved",
            "source_sha": diff["source_sha"],
            "target_sha": diff["target_sha"],
            "body": "Lifecycle test approval of displayed diff"
        }

        request(
            pull_path + "/reviews",
            "POST", review,
            token=owner_token,
            expected=403
        )

        print("[PASS] Self-approval rejected")

        request(
            pull_path + "/reviews",
            "POST", review,
            token=reviewer_token
        )

        print("[PASS] Independent commit-bound review recorded")

        details = request(
            pull_path, token=owner_token
        )

        verification = details["verification"]

        assert verification["approval_count"] >= 1
        assert verification["quality_passed"]
        assert verification["fast_forward"]
        assert verification["mergeable"], verification

        print("[PASS] All merge gates satisfied")

        request(
            pull_path + "/merge",
            "POST",
            token=reviewer_token,
            expected=403
        )

        print("[PASS] Non-owner merge rejected")

        merged = request(
            pull_path + "/merge",
            "POST",
            token=owner_token
        )

        assert merged["status"] == "merged"
        assert merged["merged_sha"] == feature_sha
        assert merged["pipeline_id"] is not None
        assert not merged["enqueue_error"]

        print("[PASS] Protected merge completed")

        target_run = wait_for_pipeline(
            base, owner_token, "main", feature_sha
        )

        assert target_run["id"] == merged["pipeline_id"]

        print("[PASS] Target pipeline automatically triggered")

        releases = request(
            base + "/releases", token=owner_token
        )

        release = next(
            r for r in releases
            if r["run_id"] == target_run["id"]
        )

        integrity = request(
            base + f"/releases/{release['id']}/verify",
            token=owner_token
        )

        assert integrity["integrity"] == "verified"

        print("[PASS] Merged release integrity verified")

        deployment = wait_for_deployment(
            base, owner_token, target_run["id"]
        )

        check_application(
            live_url, "STRATUM Lifecycle V2"
        )

        final = request(
            pull_path, token=owner_token
        )

        assert final["status"] == "merged"
        assert final["merged_sha"] == feature_sha

        print("\n=== FINAL LIFECYCLE EVIDENCE ===")
        print("Repository:", f"{owner}/{repository}")
        print("Pull request:", pull["number"])
        print("Reviewed commit:", feature_sha)
        print("Source pipeline:", feature_run["id"])
        print("Target pipeline:", target_run["id"])
        print("Release:", release["id"])
        print("Deployment:", deployment["id"])
        print("Application:", live_url)

        print("\n=== COMPLETE LIFECYCLE VERIFIED ===")


try:
    main()
finally:
    for token in tokens:
        try:
            request(
                "/auth/logout",
                "POST",
                token=token
            )
        except Exception:
            pass
