import base64
import json
import os
import secrets
import subprocess
import sys
import tempfile
import urllib.request

from pathlib import Path


BASE = "http://127.0.0.1:8765"
ROOT = Path(__file__).resolve().parents[1]

username = "execution-" + secrets.token_hex(4)
password = secrets.token_urlsafe(24)

WORKFLOW = """
name: STRATUM Continuous Deployment
on:
  push:
    branches:
      - main
image: python:3.12-slim
artifact: application.tar.gz
deploy: staging
steps:
  - name: Build
    run: python -m compileall -q tests
  - name: Test
    run: python -m unittest discover -s tests -v
  - name: Package
    run: tar -czf /tmp/application.tar.gz site
"""


def api(path, data=None, token=None):
    headers = {"Content-Type": "application/json"}

    if token:
        headers["Authorization"] = "Bearer " + token

    request = urllib.request.Request(
        BASE + path,
        headers=headers,
        data=(
            json.dumps(data).encode()
            if data is not None
            else None
        ),
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def git(cwd, *args, auth=None):
    environment = os.environ.copy()

    if auth:
        environment.update({
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0":
                "Authorization: Basic " + auth,
            "GIT_CONFIG_KEY_1": "credential.helper",
            "GIT_CONFIG_VALUE_1": "",
            "GIT_TERMINAL_PROMPT": "0",
        })

    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )

    return result.stdout.strip()


def execute_pipeline(token, path, sha):
    runs = api(path, token=token)

    matching = [
        run for run in runs
        if run["commit_sha"] == sha
    ]

    assert len(matching) == 1, runs

    run_id = matching[0]["id"]

    assert matching[0]["status"] == "queued"

    print(
        f"[PASS] HTTP Git push triggered pipeline #{run_id}",
        flush=True,
    )

    # Drain queued executions until our exact run finishes.
    for _ in range(100):
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/stratum_worker.py"),
                "--once",
            ],
            cwd=ROOT,
            check=True,
            timeout=1000,
        )

        run = api(
            path + "/" + str(run_id),
            token=token,
        )

        if run["status"] in {"passed", "failed"}:
            return run

    raise RuntimeError("Pipeline did not complete")




api("/api/v1/auth/register", {
    "username": username,
    "password": password,
})

token = api("/api/v1/auth/login", {
    "username": username,
    "password": password,
})["access_token"]

auth = base64.b64encode(
    f"{username}:{token}".encode()
).decode()

name = "deployment-test"

repository = api("/api/v1/repositories", {
    "name": name,
    "description": "Continuous deployment verification",
}, token)

base_path = f"/api/v1/repositories/{username}/{name}"
pipeline_path = base_path + "/pipelines"
deployment_path = base_path + "/deployments"

remote = f"{BASE}/git/{username}/{name}.git"

site_url = (
    "http://127.0.0.1:8766/apps/"
    f"{repository['id']}/staging/"
)


def read_site():
    with urllib.request.urlopen(
        site_url,
        timeout=10,
    ) as response:
        return response.read().decode()


try:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)

        git(root, "init", "-b", "main")
        git(root, "config", "user.name", "STRATUM Test")
        git(
            root, "config", "user.email",
            "test@stratum.local",
        )

        for folder in [".stratum", "site", "tests"]:
            (root / folder).mkdir()

        (root / ".stratum/pipeline.yml").write_text(WORKFLOW)

        (root / "tests/test_site.py").write_text(
            "import unittest\n"
            "from pathlib import Path\n\n"
            "class SiteTests(unittest.TestCase):\n"
            "    def test_index(self):\n"
            "        self.assertIn('<html>', "
            "Path('site/index.html').read_text())\n"
        )

        git(root, "remote", "add", "origin", remote)

        def publish(version, health, valid=True):
            html = (
                f"<html><head><title>STRATUM</title></head>"
                f"<body><h1>STRATUM {version}</h1></body></html>"
            )

            if not valid:
                html = "Invalid application"

            (root / "site/index.html").write_text(html)

            (root / "site/health.json").write_text(
                json.dumps({"status": health})
            )

            git(root, "add", ".")
            git(root, "commit", "-m", version)

            git(
                root,
                "push", "-u", "origin", "main",
                auth=auth,
            )

            sha = git(root, "rev-parse", "HEAD")

            run = execute_pipeline(
                token, pipeline_path, sha
            )

            history = api(
                deployment_path,
                token=token,
            )

            return run, history

        print("\n=== SCENARIO 1 | FIRST DEPLOYMENT ===")

        run, history = publish("Version 1", "ok")

        assert run["status"] == "passed"
        assert history[0]["status"] == "deployed", history
        assert history[0]["active"] is True
        assert "Version 1" in read_site()

        print("[PASS] Automatic deployment")
        print("[PASS] Real HTTP application available")

        print("\n=== SCENARIO 2 | HEALTHY UPDATE ===")

        run, history = publish("Version 2", "ok")

        assert run["status"] == "passed"
        assert history[0]["status"] == "deployed"
        assert history[0]["active"] is True
        assert "Version 2" in read_site()

        active_id = history[0]["id"]

        print("[PASS] Healthy release activated")

        print("\n=== SCENARIO 3 | UNHEALTHY RELEASE ===")

        run, history = publish(
            "Version 3 unhealthy",
            "unhealthy",
        )

        assert run["status"] == "passed"
        assert history[0]["status"] == "failed"
        assert history[0]["active"] is False

        active = [
            deployment
            for deployment in history
            if deployment["active"]
        ]

        assert len(active) == 1
        assert active[0]["id"] == active_id
        assert "Version 2" in read_site()

        print("[PASS] Unhealthy candidate rejected")
        print("[PASS] Previous healthy release preserved")

        print("\n=== SCENARIO 4 | FAILED CI QUALITY GATE ===")

        run, history = publish(
            "Version 4 defective",
            "ok",
            valid=False,
        )

        assert run["status"] == "failed"

        assert not any(
            d["run_id"] == run["id"]
            for d in history
        )

        assert "Version 2" in read_site()

        print("[PASS] Failed test blocked deployment")
        print("[PASS] Existing application unaffected")

        print("\n=== FINAL DEPLOYMENT EVIDENCE ===")

        for deployment in history:
            print(
                f"Deployment #{deployment['id']} | "
                f"{deployment['environment']} | "
                f"{deployment['status']} | "
                f"active={deployment['active']}"
            )

        print("\nLIVE APPLICATION:")
        print(site_url)

        print("\n=== STRATUM CONTINUOUS DEPLOYMENT VERIFIED ===")

finally:
    api("/api/v1/auth/logout", {}, token)
