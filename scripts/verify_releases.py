import base64
import hashlib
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
artifact: application.tar.gz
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

name = "execution-test"

api("/api/v1/repositories", {
    "name": name,
    "description": "Real CI/CD execution evidence",
}, token)

path = f"/api/v1/repositories/{username}/{name}/pipelines"
remote = f"{BASE}/git/{username}/{name}.git"

try:
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory)

        git(source, "init", "-b", "main")
        git(source, "config", "user.name", "STRATUM Test")
        git(source, "config", "user.email", "test@stratum.local")

        for folder in [".stratum", "app", "tests"]:
            (source / folder).mkdir()

        (source / ".stratum/pipeline.yml").write_text(
            WORKFLOW
        )

        (source / "app/__init__.py").write_text("")

        (source / "app/calculator.py").write_text(
            "def add(a, b):\n"
            "    return a + b\n"
        )

        (source / "tests/test_calculator.py").write_text(
            "import unittest\n"
            "from app.calculator import add\n\n"
            "class CalculatorTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
        )

        git(source, "add", ".")
        git(source, "commit", "-m", "Working application")

        git(source, "remote", "add", "origin", remote)

        git(
            source,
            "push", "-u", "origin", "main",
            auth=auth,
        )

        sha = git(source, "rev-parse", "HEAD")

        print("\n=== SCENARIO 1 | VALID RELEASE ===", flush=True)

        passed = execute_pipeline(token, path, sha)

        assert passed["status"] == "passed", passed

        assert [s["status"] for s in passed["steps"]] == [
            "passed", "passed", "passed"
        ]

        assert "Ran 1 test" in passed["steps"][1]["output"]

        print("[PASS] Actual build execution")
        print("[PASS] Actual unit test execution")
        print("[PASS] Actual packaging command")
        print("[PASS] Successful pipeline recorded")

        releases_path = (
            f"/api/v1/repositories/"
            f"{username}/{name}/releases"
        )

        releases = api(
            releases_path,
            token=token,
        )

        assert len(releases) == 1

        release = releases[0]
        assert release["run_id"] == passed["id"]
        assert release["commit_sha"] == sha
        assert release["size_bytes"] > 0

        artifact_path = (
            releases_path + "/" + str(release["id"])
        )

        verified = api(
            artifact_path + "/verify",
            token=token,
        )

        assert verified["integrity"] == "verified"

        request = urllib.request.Request(
            BASE + artifact_path + "/download",
            headers={
                "Authorization": "Bearer " + token,
            },
        )

        with urllib.request.urlopen(
            request, timeout=30
        ) as response:
            artifact = response.read()

        checksum = hashlib.sha256(
            artifact
        ).hexdigest()

        assert checksum == release["sha256"]
        assert len(artifact) == release["size_bytes"]

        import io
        import tarfile

        with tarfile.open(
            fileobj=io.BytesIO(artifact),
            mode="r:gz",
        ) as package:
            assert "app/calculator.py" in package.getnames()

        print("[PASS] Persistent release artifact")
        print("[PASS] SHA-256 integrity verification")
        print("[PASS] Authenticated artifact download")
        print("[PASS] Real archive contents verified")

        print("Release:", release["version"])
        print("Artifact size:", release["size_bytes"])
        print("SHA-256:", checksum)


        # Introduce a deliberate application defect.
        (source / "app/calculator.py").write_text(
            "def add(a, b):\n"
            "    return a - b\n"
        )

        git(source, "add", ".")
        git(source, "commit", "-m", "Introduce test failure")
        git(source, "push", auth=auth)

        sha = git(source, "rev-parse", "HEAD")

        print("\n=== SCENARIO 2 | DEFECTIVE RELEASE ===", flush=True)

        failed = execute_pipeline(token, path, sha)

        assert failed["status"] == "failed", failed

        assert [s["status"] for s in failed["steps"]] == [
            "passed", "failed", "skipped"
        ]

        assert failed["steps"][1]["exit_code"] != 0
        assert "FAILED" in failed["steps"][1]["output"]

        print("[PASS] Real application defect detected")
        print("[PASS] Failed pipeline recorded")
        print("[PASS] Quality gate blocked packaging")

        releases_after_failure = api(
            releases_path,
            token=token,
        )

        assert len(releases_after_failure) == 1
        assert releases_after_failure[0]["id"] == release["id"]

        print("[PASS] Defective pipeline produced no release")


        print("\n=== EXECUTION EVIDENCE ===")

        for run in [passed, failed]:
            print(f"\nPipeline #{run['id']}: {run['status']}")

            for step in run["steps"]:
                print(
                    f"  {step['name']}: "
                    f"{step['status']} "
                    f"(exit={step['exit_code']})"
                )

                if step["output"]:
                    print(step["output"])

        containers = subprocess.check_output(
            [
                "docker", "ps", "-aq",
                "--filter",
                "label=stratum.local.runner=managed",
            ],
            text=True,
        ).strip()

        assert not containers, "Runner containers remain"

        print("\n[PASS] Runner containers cleaned up")
        print("=== STRATUM RELEASE ENGINE VERIFIED ===")

finally:
    api("/api/v1/auth/logout", {}, token)
