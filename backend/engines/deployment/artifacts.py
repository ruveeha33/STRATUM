import hashlib
import hmac

from auth.identity import connect


MAX_ARTIFACT_SIZE = 16 * 1024 * 1024
ARTIFACT_NAME = "application.tar.gz"


def initialize_artifact_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS release_artifacts (
                id BIGSERIAL PRIMARY KEY,
                run_id BIGINT NOT NULL UNIQUE
                    REFERENCES pipeline_runs(id)
                    ON DELETE CASCADE,
                filename TEXT NOT NULL,
                sha256 VARCHAR(64) NOT NULL,
                size_bytes BIGINT NOT NULL,
                content BYTEA NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)


def store_artifact(run_id, content):
    if not content:
        raise ValueError("Artifact is empty")

    if len(content) > MAX_ARTIFACT_SIZE:
        raise ValueError("Artifact exceeds 16 MiB")

    checksum = hashlib.sha256(content).hexdigest()

    with connect() as db:
        run = db.execute(
            """
            SELECT id
            FROM pipeline_runs
            WHERE id = %s
              AND status = 'running'
            FOR UPDATE
            """,
            (run_id,),
        ).fetchone()

        if not run:
            raise RuntimeError("Pipeline is not running")

        security = db.execute(
            """
            SELECT status FROM security_scans
            WHERE run_id = %s
            """,
            (run_id,),
        ).fetchone()

        if not security or security["status"] != "passed":
            raise RuntimeError(
                "Security gate not satisfied"
            )

        supply = db.execute(
            """
            SELECT status FROM supply_chain_scans
            WHERE run_id = %s
            """,
            (run_id,),
        ).fetchone()

        if not supply or supply["status"] != "passed":
            raise RuntimeError(
                "Supply chain security gate not satisfied"
            )

        incomplete = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM pipeline_steps
            WHERE run_id = %s
              AND status <> 'passed'
            """,
            (run_id,),
        ).fetchone()["count"]

        if incomplete:
            raise RuntimeError("Quality gate not satisfied")

        artifact = db.execute(
            """
            INSERT INTO release_artifacts (
                run_id,
                filename,
                sha256,
                size_bytes,
                content
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, filename, sha256, size_bytes
            """,
            (
                run_id,
                ARTIFACT_NAME,
                checksum,
                len(content),
                content,
            ),
        ).fetchone()

    return artifact


def list_releases(repository_id):
    with connect() as db:
        return db.execute(
            """
            SELECT artifacts.id,
                   artifacts.run_id,
                   artifacts.filename,
                   artifacts.sha256,
                   artifacts.size_bytes,
                   artifacts.created_at,
                   runs.commit_sha,
                   runs.branch,
                   CONCAT('release-', runs.id) AS version
            FROM release_artifacts AS artifacts
            JOIN pipeline_runs AS runs
                ON runs.id = artifacts.run_id
            WHERE runs.repository_id = %s
              AND runs.status = 'passed'
            ORDER BY artifacts.id DESC
            LIMIT 100
            """,
            (repository_id,),
        ).fetchall()


def get_artifact(repository_id, artifact_id):
    with connect() as db:
        return db.execute(
            """
            SELECT artifacts.*,
                   runs.commit_sha,
                   runs.branch
            FROM release_artifacts AS artifacts
            JOIN pipeline_runs AS runs
                ON runs.id = artifacts.run_id
            WHERE artifacts.id = %s
              AND runs.repository_id = %s
              AND runs.status = 'passed'
            """,
            (artifact_id, repository_id),
        ).fetchone()


def verify_artifact(artifact):
    actual = hashlib.sha256(
        artifact["content"]
    ).hexdigest()

    return (
        hmac.compare_digest(
            actual,
            artifact["sha256"],
        )
        and len(artifact["content"])
        == artifact["size_bytes"]
    )
