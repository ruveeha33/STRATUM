import json
import subprocess
import sys

from auth.identity import connect
from engines.pipeline.engine import claim_next_run


def claim():
    run = claim_next_run()

    if not run:
        return None

    with connect() as db:
        repository = db.execute(
            """
            SELECT disk_path
            FROM repositories
            WHERE id = %s
            """,
            (run["repository_id"],),
        ).fetchone()

        steps = db.execute(
            """
            SELECT id, position, name, command
            FROM pipeline_steps
            WHERE run_id = %s
            ORDER BY position
            """,
            (run["id"],),
        ).fetchall()

    return {
        "id": run["id"],
        "repository_id": run["repository_id"],
        "commit_sha": run["commit_sha"],
        "image": run["workflow"]["image"],
        "artifact": run["workflow"].get("artifact"),
        "disk_path": repository["disk_path"],
        "steps": steps,
    }


def archive(run_id):
    with connect() as db:
        run = db.execute(
            """
            SELECT runs.commit_sha, repositories.disk_path
            FROM pipeline_runs AS runs
            JOIN repositories
                ON repositories.id = runs.repository_id
            WHERE runs.id = %s
              AND runs.status = 'running'
            """,
            (run_id,),
        ).fetchone()

    if not run:
        raise RuntimeError("Active pipeline not found")

    subprocess.run(
        [
            "git",
            "--git-dir", run["disk_path"],
            "archive",
            "--format=tar",
            run["commit_sha"],
        ],
        stdout=sys.stdout.buffer,
        check=True,
        timeout=60,
    )


def update_step(data):
    with connect() as db:
        result = db.execute(
            """
            UPDATE pipeline_steps
            SET status = %s,
                exit_code = %s,
                output = %s,
                started_at = CASE
                    WHEN %s = 'running' THEN NOW()
                    ELSE started_at
                END,
                finished_at = CASE
                    WHEN %s IN ('passed', 'failed', 'skipped')
                    THEN NOW()
                    ELSE NULL
                END
            WHERE id = %s
              AND run_id = %s
              AND EXISTS (
                SELECT 1 FROM pipeline_runs
                WHERE id = %s AND status = 'running'
              )
            """,
            (
                data["status"],
                data.get("exit_code"),
                data.get("output", "").replace("\x00", "\\0"),
                data["status"],
                data["status"],
                data["step_id"],
                data["run_id"],
                data["run_id"],
            ),
        )

        if result.rowcount != 1:
            raise RuntimeError("Step update rejected")


def finish(data):
    with connect() as db:
        if data["status"] == "passed":
            scan = db.execute(
                """
                SELECT status FROM security_scans
                WHERE run_id = %s
                """,
                (data["run_id"],),
            ).fetchone()

            if not scan or scan["status"] != "passed":
                data["status"] = "failed"
                data["error"] = "Mandatory security gate not satisfied"

        if data["status"] == "passed":
            supply = db.execute(
                """
                SELECT status FROM supply_chain_scans
                WHERE run_id = %s
                """,
                (data["run_id"],),
            ).fetchone()

            if not supply or supply["status"] != "passed":
                data["status"] = "failed"
                data["error"] = "Supply chain gate not satisfied"

        result = db.execute(
            """
            UPDATE pipeline_runs
            SET status = %s,
                error = %s,
                finished_at = NOW()
            WHERE id = %s
              AND status = 'running'
            """,
            (
                data["status"],
                data.get("error"),
                data["run_id"],
            ),
        )

        if result.rowcount != 1:
            raise RuntimeError("Run update rejected")

        if data["status"] == "passed":
            from engines.deployment.hosting import queue_deployment
            queue_deployment(db, data["run_id"])

        if data["status"] != "passed":
            db.execute(
                "DELETE FROM release_artifacts WHERE run_id = %s",
                (data["run_id"],),
            )

        db.execute(
            """
            UPDATE pipeline_steps
            SET status = CASE
                WHEN status = 'running' THEN 'failed'
                ELSE 'skipped'
            END,
            finished_at = NOW()
            WHERE run_id = %s
              AND status IN ('running', 'pending')
            """,
            (data["run_id"],),
        )


def recover():
    # Single-worker recovery after an interrupted execution.
    with connect() as db:
        runs = db.execute("""
            UPDATE pipeline_runs
            SET status = 'failed',
                error = 'Worker interrupted before completion',
                finished_at = NOW()
            WHERE status = 'running'
            RETURNING id
        """).fetchall()

        for run in runs:
            db.execute(
                "DELETE FROM release_artifacts WHERE run_id = %s",
                (run["id"],),
            )
            db.execute(
                """
                UPDATE pipeline_steps
                SET status = CASE
                    WHEN status = 'running' THEN 'failed'
                    ELSE 'skipped'
                END,
                finished_at = NOW()
                WHERE run_id = %s
                  AND status IN ('running', 'pending')
                """,
                (run["id"],),
            )

    return len(runs)


def main():
    action = sys.argv[1]

    if action == "claim":
        print(json.dumps(claim()))

    elif action == "supply-chain-scan":
        from engines.security.supply_chain import scan_run

        print(json.dumps(
            scan_run(int(sys.argv[2]))
        ))

    elif action == "security-scan":
        from engines.security.scanner import scan_run

        print(json.dumps(
            scan_run(int(sys.argv[2]))
        ))

    elif action == "archive":
        archive(int(sys.argv[2]))

    elif action == "step":
        update_step(json.load(sys.stdin))
        print("{}")

    elif action == "finish":
        finish(json.load(sys.stdin))
        print("{}")

    elif action == "artifact":
        from engines.deployment.artifacts import (
            store_artifact, MAX_ARTIFACT_SIZE
        )

        content = sys.stdin.buffer.read(
            MAX_ARTIFACT_SIZE + 1
        )

        result = store_artifact(
            int(sys.argv[2]), content
        )

        print(json.dumps(result))

    elif action == "deploy-next":
        from engines.deployment.hosting import deploy_next
        print(json.dumps(deploy_next()))

    elif action == "recover":
        from engines.deployment.hosting import recover_deployments
        recover_deployments()
        print(json.dumps({"recovered": recover()}))

    else:
        raise RuntimeError("Unknown bridge operation")


if __name__ == "__main__":
    main()
