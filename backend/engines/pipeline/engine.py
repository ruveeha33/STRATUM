import json
import subprocess
from pathlib import Path

import yaml

from psycopg.types.json import Jsonb
from auth.identity import connect


WORKFLOW_PATH = ".stratum/pipeline.yml"

ALLOWED_IMAGES = {
    "python:3.12-slim",
    "node:22-alpine",
    "alpine:3.21",
}

HOOKS = Path(__file__).parent / "hooks"


def initialize_pipeline_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id BIGSERIAL PRIMARY KEY,
                repository_id BIGINT NOT NULL
                    REFERENCES repositories(id)
                    ON DELETE CASCADE,
                branch TEXT NOT NULL,
                commit_sha VARCHAR(64) NOT NULL,
                workflow_name TEXT NOT NULL,
                workflow JSONB NOT NULL,
                status VARCHAR(20) NOT NULL
                    CHECK (status IN (
                        'queued', 'running', 'passed',
                        'failed', 'cancelled'
                    )),
                error TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                started_at TIMESTAMPTZ,
                finished_at TIMESTAMPTZ,
                UNIQUE(repository_id, branch, commit_sha)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_steps (
                id BIGSERIAL PRIMARY KEY,
                run_id BIGINT NOT NULL
                    REFERENCES pipeline_runs(id)
                    ON DELETE CASCADE,
                position INTEGER NOT NULL,
                name TEXT NOT NULL,
                command TEXT NOT NULL,
                status VARCHAR(20) NOT NULL
                    DEFAULT 'pending',
                exit_code INTEGER,
                output TEXT NOT NULL DEFAULT '',
                started_at TIMESTAMPTZ,
                finished_at TIMESTAMPTZ,
                UNIQUE(run_id, position)
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
                pipeline_queue_index
            ON pipeline_runs(status, created_at)
        """)

        repositories = db.execute(
            "SELECT disk_path FROM repositories"
        ).fetchall()

    for repository in repositories:
        install_hook(repository["disk_path"])


def install_hook(path):
    subprocess.run(
        [
            "git",
            "--git-dir", str(path),
            "config",
            "core.hooksPath", str(HOOKS),
        ],
        check=True,
        capture_output=True,
        timeout=15,
    )


def validate_workflow(content):
    if len(content) > 65536:
        raise ValueError("Workflow exceeds 64 KiB")

    # BaseLoader preserves the literal YAML key "on".
    try:
        data = yaml.load(
            content,
            Loader=yaml.BaseLoader,
        )
    except yaml.YAMLError as error:
        raise ValueError("Invalid YAML workflow") from error

    if not isinstance(data, dict):
        raise ValueError("Workflow must be a mapping")

    if set(data) - {"name", "on", "image", "steps", "artifact", "deploy"}:
        raise ValueError("Unsupported workflow fields")

    name = data.get("name")
    image = data.get("image")
    trigger = data.get("on")
    steps = data.get("steps")

    if not isinstance(name, str) or not 1 <= len(name) <= 100:
        raise ValueError("Invalid workflow name")

    if not isinstance(image, str) or image not in ALLOWED_IMAGES:
        raise ValueError("Runner image is not permitted")

    if not isinstance(trigger, dict) or set(trigger) != {"push"}:
        raise ValueError("Only push triggers are supported")

    push = trigger["push"]

    if not isinstance(push, dict) or set(push) != {"branches"}:
        raise ValueError("Push requires a branches list")

    branches = push["branches"]

    if not isinstance(branches, list) or not 1 <= len(branches) <= 20:
        raise ValueError("Invalid branch list")

    if not all(
        isinstance(branch, str)
        and 1 <= len(branch) <= 255
        for branch in branches
    ):
        raise ValueError("Invalid branch name")

    if not isinstance(steps, list) or not 1 <= len(steps) <= 20:
        raise ValueError("Workflow requires 1-20 steps")

    artifact = data.get("artifact")

    if artifact not in (None, "application.tar.gz"):
        raise ValueError("Unsupported artifact declaration")

    deployment = data.get("deploy")

    if deployment not in (None, "staging", "production"):
        raise ValueError("Unsupported deployment environment")

    if deployment and artifact != "application.tar.gz":
        raise ValueError("Deployment requires an artifact")

    normalized = []

    for step in steps:
        if not isinstance(step, dict):
            raise ValueError("Invalid pipeline step")

        if set(step) != {"name", "run"}:
            raise ValueError("Each step requires name and run")

        step_name = step["name"]
        command = step["run"]

        if not isinstance(step_name, str) or not 1 <= len(step_name) <= 100:
            raise ValueError("Invalid step name")

        if not isinstance(command, str) or not 1 <= len(command) <= 4000:
            raise ValueError("Invalid step command")

        if "\x00" in command:
            raise ValueError("Invalid command character")

        normalized.append({
            "name": step_name,
            "run": command,
        })

    return {
        "name": name,
        "image": image,
        "branches": branches,
        "steps": normalized,
        "artifact": artifact,
        "deploy": deployment,
    }


def read_workflow(path, sha):
    target = f"{sha}:{WORKFLOW_PATH}"

    base = ["git", "--git-dir", str(path)]

    result = subprocess.run(
        base + ["cat-file", "-s", target],
        capture_output=True,
        timeout=15,
    )

    if result.returncode != 0:
        return None

    if int(result.stdout) > 65536:
        raise ValueError("Workflow exceeds 64 KiB")

    result = subprocess.run(
        base + ["cat-file", "blob", target],
        capture_output=True,
        check=True,
        timeout=15,
    )

    try:
        return result.stdout.decode("utf-8")
    except UnicodeError as error:
        raise ValueError("Workflow must be UTF-8") from error


def enqueue_push(path, branch, sha):
    with connect() as db:
        repository = db.execute(
            """
            SELECT id FROM repositories
            WHERE disk_path = %s
            """,
            (str(Path(path).resolve()),),
        ).fetchone()

        if not repository:
            return None

        error = None

        try:
            content = read_workflow(path, sha)

            if content is None:
                return None

            workflow = validate_workflow(content)

            if branch not in workflow["branches"]:
                return None

            status = "queued"

        except ValueError as exc:
            workflow = {
                "name": "Invalid workflow",
                "steps": [],
            }
            status = "failed"
            error = str(exc)

        run = db.execute(
            """
            INSERT INTO pipeline_runs (
                repository_id,
                branch,
                commit_sha,
                workflow_name,
                workflow,
                status,
                error,
                finished_at
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s,
                CASE WHEN %s = 'failed'
                    THEN NOW()
                    ELSE NULL
                END
            )
            ON CONFLICT (
                repository_id,
                branch,
                commit_sha
            ) DO NOTHING
            RETURNING id
            """,
            (
                repository["id"],
                branch,
                sha,
                workflow["name"],
                Jsonb(workflow),
                status,
                error,
                status,
            ),
        ).fetchone()

        if not run:
            return None

        for index, step in enumerate(workflow["steps"]):
            db.execute(
                """
                INSERT INTO pipeline_steps (
                    run_id,
                    position,
                    name,
                    command
                )
                VALUES (%s, %s, %s, %s)
                """,
                (
                    run["id"],
                    index,
                    step["name"],
                    step["run"],
                ),
            )

        return run["id"]


def claim_next_run():
    # Atomic claim prevents two workers taking the same run.
    with connect() as db:
        return db.execute("""
            WITH next_run AS (
                SELECT id
                FROM pipeline_runs
                WHERE status = 'queued'
                ORDER BY created_at, id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            UPDATE pipeline_runs AS runs
            SET status = 'running',
                started_at = NOW()
            FROM next_run
            WHERE runs.id = next_run.id
            RETURNING runs.*
        """).fetchone()


def list_runs(repository_id):
    with connect() as db:
        return db.execute(
            """
            SELECT id, branch, commit_sha,
                   workflow_name, status, error,
                   created_at, started_at, finished_at
            FROM pipeline_runs
            WHERE repository_id = %s
            ORDER BY id DESC
            LIMIT 100
            """,
            (repository_id,),
        ).fetchall()


def get_run(repository_id, run_id):
    with connect() as db:
        run = db.execute(
            """
            SELECT *
            FROM pipeline_runs
            WHERE repository_id = %s
              AND id = %s
            """,
            (repository_id, run_id),
        ).fetchone()

        if not run:
            return None

        run["steps"] = db.execute(
            """
            SELECT *
            FROM pipeline_steps
            WHERE run_id = %s
            ORDER BY position
            """,
            (run_id,),
        ).fetchall()

        return run
