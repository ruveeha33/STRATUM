import argparse
import fcntl
import json
import os
import selectors
import subprocess
import time

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

COMPOSE = [
    "docker", "compose", "exec", "-T",
    "api", "python", "-m", "workers.bridge",
]

ALLOWED_IMAGES = {
    "python:3.12-slim",
    "node:22-alpine",
    "alpine:3.21",
}

MAX_LOG = 128 * 1024
MAX_ARCHIVE = 64 * 1024 * 1024

STEP_TIMEOUT = 120
RUN_TIMEOUT = 600

LABEL = "stratum.local.runner=managed"


def log(message):
    print(
        time.strftime("[%H:%M:%S]"),
        message,
        flush=True,
    )


def bridge(action, data=None):
    result = subprocess.run(
        COMPOSE + [action],
        input=json.dumps(data) if data is not None else None,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )

    return json.loads(result.stdout)


def docker(*args, timeout=60, data=None):
    return subprocess.run(
        ["docker", *args],
        cwd=ROOT,
        input=data,
        capture_output=True,
        check=True,
        timeout=timeout,
    ).stdout


def capture(command, timeout, limit, fail_on_limit=False, binary=False):
    process = subprocess.Popen(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL if binary else subprocess.STDOUT,
        start_new_session=True,
    )

    output = bytearray()
    truncated = False
    deadline = time.monotonic() + timeout

    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)

    try:
        while True:
            remaining = deadline - time.monotonic()

            if remaining <= 0:
                return 124, bytes(output), True

            events = selector.select(min(remaining, 0.5))

            for key, _ in events:
                chunk = os.read(key.fileobj.fileno(), 65536)

                if not chunk:
                    selector.unregister(key.fileobj)
                    code = process.wait(timeout=max(1, remaining))
                    return code, bytes(output), truncated

                available = limit - len(output)

                if len(chunk) > available:
                    truncated = True

                    if fail_on_limit:
                        raise RuntimeError(
                            "Repository archive exceeds limit"
                        )

                output.extend(chunk[:max(0, available)])

    finally:
        selector.close()

        if process.poll() is None:
            process.kill()
            process.wait()

        process.stdout.close()


def update(run_id, step_id, status, code=None, output=""):
    bridge("step", {
        "run_id": run_id,
        "step_id": step_id,
        "status": status,
        "exit_code": code,
        "output": output,
    })


def finish(run_id, status, error=None):
    bridge("finish", {
        "run_id": run_id,
        "status": status,
        "error": error,
    })


def cleanup(container):
    result = subprocess.run(
        ["docker", "rm", "-f", container],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )

    if result.returncode != 0:
        if "No such container" not in result.stderr:
            raise RuntimeError(
                "Runner container cleanup failed"
            )


def execute(run):
    run_id = run["id"]
    image = run["image"]
    container = f"stratum-run-{run_id}"
    deadline = time.monotonic() + RUN_TIMEOUT

    log(f"Pipeline #{run_id} claimed")
    log(f"Commit: {run['commit_sha']}")

    status = "failed"
    error = "Execution did not complete"

    try:
        if image not in ALLOWED_IMAGES:
            raise RuntimeError("Runner image not permitted")

        log("Mandatory source security inspection")

        result = subprocess.run(
            COMPOSE + ["security-scan", str(run_id)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )

        security = json.loads(result.stdout)

        log(
            "Security status: "
            + security["status"].upper()
            + f" | findings={security['finding_count']}"
        )

        if security["status"] != "passed":
            status = "failed"
            error = (
                "Security gate blocked execution"
                if security["status"] == "blocked"
                else "Security inspection incomplete"
            )
            log(error)
            return

        log("Mandatory supply chain inspection")

        result = subprocess.run(
            COMPOSE + ["supply-chain-scan", str(run_id)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=240,
        )

        supply = json.loads(result.stdout)

        log(
            "Supply chain: "
            + supply["status"].upper()
            + f" | components={supply['component_count']}"
            + f" | vulnerabilities={supply['vulnerability_count']}"
        )

        if supply["status"] != "passed":
            status = "failed"
            error = (
                "Supply chain security gate blocked execution"
                if supply["status"] == "blocked"
                else "Supply chain inspection incomplete"
            )
            log(error)
            return

        # Read the exact committed source snapshot.
        code, source, _ = capture(
            COMPOSE + ["archive", str(run_id)],
            timeout=60,
            limit=MAX_ARCHIVE,
            fail_on_limit=True,
            binary=True,
        )

        if code != 0:
            raise RuntimeError("Source archive failed")

        # Only pull allowlisted images.
        result = subprocess.run(
            ["docker", "image", "inspect", image],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )

        if result.returncode != 0:
            log(f"Downloading runner image: {image}")
            docker("pull", image, timeout=180)

        # No host filesystem mounts.
        # No Docker socket.
        # No application/database credentials.
        # No network connectivity.
        docker(
            "create",
            "--name", container,
            "--label", LABEL,
            "--network", "none",
            "--memory", "512m",
            "--memory-swap", "512m",
            "--cpus", "1.0",
            "--pids-limit", "128",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges:true",
            "--user", "10001:10001",
            "--tmpfs",
            "/workspace:rw,exec,nosuid,nodev,size=128m,uid=10001,gid=10001",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=64m,uid=10001,gid=10001",
            "--workdir", "/workspace",
            "--env", "HOME=/tmp",
            "--log-driver", "none",
            "--entrypoint", "/bin/sh",
            image,
            "-c", "sleep 900",
        )

        docker("start", container)

        docker(
            "exec", "-i", container,
            "tar", "-xf", "-", "-C", "/workspace",
            data=source,
        )

        del source

        log("Isolated workspace prepared")

        status = "passed"
        error = None

        for step in run["steps"]:
            step_id = step["id"]

            remaining = deadline - time.monotonic()

            if remaining <= 0:
                status = "failed"
                error = "Pipeline execution timeout"
                break

            log(f"Executing step: {step['name']}")

            update(run_id, step_id, "running")

            code, output, truncated = capture(
                [
                    "docker", "exec", container,
                    "/bin/sh", "-ec", step["command"],
                ],
                timeout=min(STEP_TIMEOUT, remaining),
                limit=MAX_LOG,
            )

            text = output.decode(
                "utf-8", errors="replace"
            )

            if truncated:
                text += "\n[STRATUM: Output truncated or timed out]\n"

            if code == 124:
                text += "\n[STRATUM: Execution timeout]\n"

            step_status = (
                "passed" if code == 0 else "failed"
            )

            update(
                run_id,
                step_id,
                step_status,
                code,
                text,
            )

            log(
                f"{step_status.upper()} "
                f"— exit code {code}"
            )

            if code != 0:
                status = "failed"
                error = (
                    f"Step '{step['name']}' "
                    f"failed with exit code {code}"
                )
                break

        if status == "passed" and run.get("artifact"):
            log("Collecting verified release artifact")

            code, artifact, truncated = capture(
                [
                    "docker", "exec", container,
                    "cat", "/tmp/application.tar.gz",
                ],
                timeout=30,
                limit=16 * 1024 * 1024,
                fail_on_limit=True,
                binary=True,
            )

            if code != 0 or truncated or not artifact:
                raise RuntimeError("Artifact collection failed")

            result = subprocess.run(
                COMPOSE + ["artifact", str(run_id)],
                input=artifact,
                capture_output=True,
                check=True,
                timeout=60,
                cwd=ROOT,
            )

            metadata = json.loads(result.stdout)

            log(
                "Artifact stored: "
                + metadata["sha256"]
            )

    except Exception as exc:
        status = "failed"
        error = f"{type(exc).__name__}: execution infrastructure error"
        log(error)

    finally:
        try:
            cleanup(container)
        except Exception:
            status = "failed"
            error = "Container cleanup failed"

        finish(run_id, status, error)

    log(f"Pipeline #{run_id}: {status.upper()}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    lock_path = ROOT / "storage" / "worker.lock"
    lock_path.parent.mkdir(exist_ok=True)

    with lock_path.open("w") as lock:
        try:
            fcntl.flock(
                lock,
                fcntl.LOCK_EX | fcntl.LOCK_NB,
            )
        except BlockingIOError:
            raise SystemExit("A STRATUM worker is already running")

        # Remove containers abandoned by a previous worker.
        containers = docker(
            "ps", "-aq", "--filter", f"label={LABEL}"
        ).decode().splitlines()

        for container in containers:
            cleanup(container)

        recovered = bridge("recover")["recovered"]

        log(f"STRATUM worker online; recovered={recovered}")

        while True:
            run = bridge("claim")

            if run:
                execute(run)

            while True:
                deployment = bridge("deploy-next")

                if not deployment:
                    break

                log(
                    f"Deployment #{deployment['id']}: "
                    f"{deployment['status'].upper()}"
                )

            if not run and not args.once:
                time.sleep(2)

            if args.once:
                break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Worker stopped")
