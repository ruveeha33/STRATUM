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
name: STRATUM Execution Verification
on:
  push:
    branches:
      - main
image: python:3.12-slim
steps:
  - name: Build
    run: python -m compileall -q app
  - name: Test
    run: python -m unittest discover -s tests -v
  - name: Package
    run: tar -czf /tmp/application.tar.gz app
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

name = "security-test"

api("/api/v1/repositories", {
    "name": name,
    "description": "Mandatory security gate verification",
}, token)

base = f"/api/v1/repositories/{username}/{name}"
remote = f"{BASE}/git/{username}/{name}.git"

try:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)

        git(root, "init", "-b", "main")
        git(root, "config", "user.name", "STRATUM Test")
        git(
            root, "config", "user.email",
            "test@stratum.local",
        )

        for folder in [".stratum", "app", "tests"]:
            (root / folder).mkdir()

        workflow = WORKFLOW.replace(
            "image: python:3.12-slim\nsteps:",
            "image: python:3.12-slim\n"
            "artifact: application.tar.gz\nsteps:",
        )

        (root / ".stratum/pipeline.yml").write_text(
            workflow
        )

        (root / "app/__init__.py").write_text("")

        (root / "app/calculator.py").write_text(
            "def add(a, b):\n    return a + b\n"
        )

        (root / "tests/test_calculator.py").write_text(
            "import unittest\n"
            "from app.calculator import add\n\n"
            "class TestCalculator(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
        )

        git(root, "remote", "add", "origin", remote)

        def publish(message):
            git(root, "add", ".")
            git(root, "commit", "-m", message)

            git(
                root, "push", "-u", "origin", "main",
                auth=auth,
            )

            return execute_pipeline(
                token,
                base + "/pipelines",
                git(root, "rev-parse", "HEAD"),
            )

        def scan(run):
            return api(
                base + "/security/" + str(run["id"]),
                token=token,
            )

        print("\n=== SCENARIO 1 | CLEAN SOURCE ===")

        clean = publish("Clean source")

        assert clean["status"] == "passed", clean
        assert scan(clean)["status"] == "passed"

        print("[PASS] Clean source passed security inspection")
        print("[PASS] Build and tests permitted")

        print("\n=== SCENARIO 2 | EXPOSED CREDENTIAL ===")

        # Deliberately synthetic, non-functional test token.
        synthetic = "ghp_" + "A" * 36

        (root / "credentials.txt").write_text(synthetic)

        # Attempt to exclude the fixture from Git archives.
        (root / ".gitattributes").write_text(
            "credentials.txt export-ignore\n"
        )

        blocked = publish("Synthetic security fixture")

        assert blocked["status"] == "failed", blocked

        evidence = scan(blocked)

        assert evidence["status"] == "blocked"
        assert evidence["finding_count"] >= 1
        assert synthetic not in json.dumps(evidence)

        assert all(
            step["status"] == "skipped"
            for step in blocked["steps"]
        )

        releases = api(
            base + "/releases",
            token=token,
        )

        assert len(releases) == 1
        assert releases[0]["run_id"] == clean["id"]

        print("[PASS] Exposed credential pattern detected")
        print("[PASS] Archive exclusion cannot bypass scanner")
        print("[PASS] Credential value excluded from findings")
        print("[PASS] Workflow execution blocked")
        print("[PASS] Release generation prevented")

        print("\n=== SECURITY FINDINGS ===")

        for finding in evidence["findings"]:
            print(json.dumps(finding, indent=2))

        print("\n=== SCENARIO 3 | REMEDIATED SOURCE ===")

        (root / "credentials.txt").unlink()
        (root / ".gitattributes").unlink()

        repaired = publish("Remove synthetic credential")

        assert repaired["status"] == "passed", repaired
        assert scan(repaired)["status"] == "passed"

        print("[PASS] Remediated commit passed security gate")

        print(
            "NOTE: Snapshot remediation does not remove "
            "credentials from earlier Git history."
        )

        print("\n=== STRATUM SECURITY ENGINE VERIFIED ===")

finally:
    api("/api/v1/auth/logout", {}, token)
