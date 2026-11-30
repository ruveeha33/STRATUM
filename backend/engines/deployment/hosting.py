import base64
import gzip
import io
import json
import secrets
import tarfile
import urllib.request

from pathlib import PurePosixPath

from psycopg.types.json import Jsonb

from auth.identity import connect
from engines.deployment.artifacts import verify_artifact


MAX_EXPANDED = 32 * 1024 * 1024
MAX_FILES = 500


def initialize_deployment_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS deployments (
                id BIGSERIAL PRIMARY KEY,
                repository_id BIGINT NOT NULL
                    REFERENCES repositories(id)
                    ON DELETE CASCADE,
                run_id BIGINT NOT NULL UNIQUE
                    REFERENCES pipeline_runs(id)
                    ON DELETE CASCADE,
                environment TEXT NOT NULL
                    CHECK (environment IN ('staging', 'production')),
                status TEXT NOT NULL DEFAULT 'queued',
                candidate_key TEXT NOT NULL UNIQUE,
                files JSONB NOT NULL DEFAULT '{}',
                error TEXT,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                started_at TIMESTAMPTZ,
                finished_at TIMESTAMPTZ
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS active_deployments (
                repository_id BIGINT NOT NULL
                    REFERENCES repositories(id)
                    ON DELETE CASCADE,
                environment TEXT NOT NULL,
                deployment_id BIGINT NOT NULL
                    REFERENCES deployments(id)
                    ON DELETE CASCADE,
                activated_at TIMESTAMPTZ DEFAULT NOW(),
                PRIMARY KEY (repository_id, environment)
            )
        """)


def queue_deployment(db, run_id):
    run = db.execute(
        """
        SELECT repository_id, workflow
        FROM pipeline_runs
        WHERE id = %s AND status = 'passed'
        """,
        (run_id,),
    ).fetchone()

    if not run:
        return

    environment = run["workflow"].get("deploy")

    if not environment:
        return

    db.execute(
        """
        INSERT INTO deployments (
            repository_id,
            run_id,
            environment,
            candidate_key
        )
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (run_id) DO NOTHING
        """,
        (
            run["repository_id"],
            run_id,
            environment,
            secrets.token_urlsafe(32),
        ),
    )


def unpack_artifact(content):
    # Never extract untrusted archives onto the host.
    with gzip.GzipFile(
        fileobj=io.BytesIO(content)
    ) as compressed:
        expanded = compressed.read(MAX_EXPANDED + 1)

    if len(expanded) > MAX_EXPANDED:
        raise ValueError("Expanded artifact exceeds limit")

    files = {}

    with tarfile.open(
        fileobj=io.BytesIO(expanded),
        mode="r:",
    ) as package:

        for index, member in enumerate(package):

            if index >= MAX_FILES:
                raise ValueError("Archive contains too many entries")

            path = PurePosixPath(member.name)

            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in member.name
            ):
                raise ValueError("Unsafe archive path")

            if member.isdir():
                continue

            if not member.isfile():
                raise ValueError("Unsupported archive entry")

            if not path.parts or path.parts[0] != "site":
                raise ValueError("Files must be inside site/")

            relative = "/".join(path.parts[1:])

            if not relative or relative in files:
                raise ValueError("Invalid or duplicate file")

            if member.size > 4 * 1024 * 1024:
                raise ValueError("Individual file exceeds limit")

            stream = package.extractfile(member)

            if stream is None:
                raise ValueError("Unreadable archive entry")

            files[relative] = base64.b64encode(
                stream.read()
            ).decode()

    if "index.html" not in files:
        raise ValueError("Missing site/index.html")

    if "health.json" not in files:
        raise ValueError("Missing site/health.json")

    return files


def deploy_next():
    with connect() as db:
        deployment = db.execute("""
            WITH pending AS (
                SELECT id FROM deployments
                WHERE status = 'queued'
                ORDER BY id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            UPDATE deployments AS deployments
            SET status = 'verifying',
                started_at = NOW()
            FROM pending
            WHERE deployments.id = pending.id
            RETURNING deployments.*
        """).fetchone()

    if not deployment:
        return None

    deployment_id = deployment["id"]

    try:
        with connect() as db:
            artifact = db.execute(
                """
                SELECT *
                FROM release_artifacts
                WHERE run_id = %s
                """,
                (deployment["run_id"],),
            ).fetchone()

        if not artifact or not verify_artifact(artifact):
            raise ValueError("Artifact integrity check failed")

        files = unpack_artifact(artifact["content"])

        with connect() as db:
            db.execute(
                """
                UPDATE deployments
                SET files = %s
                WHERE id = %s
                """,
                (Jsonb(files), deployment_id),
            )

        candidate = (
            "http://hosting:8000/candidate/"
            + deployment["candidate_key"]
        )

        # Verify actual HTTP responses from the hosting service.
        with urllib.request.urlopen(
            candidate + "/health.json",
            timeout=10,
        ) as response:
            health = json.loads(response.read(4096))

        if health != {"status": "ok"}:
            raise ValueError("Application health check failed")

        with urllib.request.urlopen(
            candidate + "/index.html",
            timeout=10,
        ) as response:
            body = response.read(4 * 1024 * 1024 + 1)

        expected = base64.b64decode(files["index.html"])

        if not body or body != expected:
            raise ValueError("Application content verification failed")

        # Activate only after the candidate has been verified.
        with connect() as db:
            db.execute(
                """
                INSERT INTO active_deployments (
                    repository_id,
                    environment,
                    deployment_id
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (repository_id, environment)
                DO UPDATE SET
                    deployment_id = EXCLUDED.deployment_id,
                    activated_at = NOW()
                """,
                (
                    deployment["repository_id"],
                    deployment["environment"],
                    deployment_id,
                ),
            )

            db.execute(
                """
                UPDATE deployments
                SET status = 'deployed',
                    finished_at = NOW()
                WHERE id = %s
                """,
                (deployment_id,),
            )

        return {
            "id": deployment_id,
            "status": "deployed",
        }

    except Exception as error:
        # The existing active deployment is never replaced
        # if candidate verification fails.
        with connect() as db:
            db.execute(
                """
                UPDATE deployments
                SET status = 'failed',
                    error = %s,
                    files = '{}',
                    finished_at = NOW()
                WHERE id = %s
                """,
                (
                    str(error)[:500].replace("\x00", ""),
                    deployment_id,
                ),
            )

        return {
            "id": deployment_id,
            "status": "failed",
            "error": str(error)[:500],
        }


def recover_deployments():
    with connect() as db:
        db.execute("""
            UPDATE deployments
            SET status = 'queued',
                files = '{}',
                started_at = NULL
            WHERE status = 'verifying'
        """)


def deployment_history(repository_id):
    with connect() as db:
        return db.execute(
            """
            SELECT d.id,
                   d.run_id,
                   d.environment,
                   d.status,
                   d.error,
                   d.created_at,
                   d.started_at,
                   d.finished_at,
                   r.commit_sha,
                   COALESCE(
                       a.deployment_id = d.id, FALSE
                   ) AS active
            FROM deployments d
            JOIN pipeline_runs r ON r.id = d.run_id
            LEFT JOIN active_deployments a
                ON a.repository_id = d.repository_id
                AND a.environment = d.environment
            WHERE d.repository_id = %s
            ORDER BY d.id DESC
            LIMIT 100
            """,
            (repository_id,),
        ).fetchall()
