import hashlib

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
)

from api.platform import current_user
from auth.identity import connect

from engines.security.audit import (
    list_events,
    verify_chain,
)


router = APIRouter(
    prefix="/api/v1/account",
    tags=["Account and platform intelligence"],
)


def request_token_hash(request):
    authorization = request.headers.get(
        "authorization", ""
    )

    _, _, token = authorization.partition(" ")

    return hashlib.sha256(
        token.encode()
    ).hexdigest()


@router.get("/sessions")
def sessions(
    request: Request,
    user=Depends(current_user),
):
    current_hash = request_token_hash(request)

    with connect() as db:
        return db.execute(
            """
            SELECT id,
                   created_at,
                   expires_at,
                   token_hash = %s AS current
            FROM access_tokens
            WHERE user_id = %s
              AND expires_at > NOW()
            ORDER BY created_at DESC
            """,
            (current_hash, user["id"]),
        ).fetchall()


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: int,
    user=Depends(current_user),
):
    with connect() as db:
        result = db.execute(
            """
            DELETE FROM access_tokens
            WHERE id = %s
              AND user_id = %s
            RETURNING id
            """,
            (session_id, user["id"]),
        ).fetchone()

    if not result:
        raise HTTPException(404, "Session not found")

    return {
        "revoked": True,
        "session_id": session_id,
    }


@router.get("/audit")
def audit(
    limit: int = Query(default=100, ge=1, le=500),
    user=Depends(current_user),
):
    return list_events(user["id"], limit)


@router.get("/audit/verify")
def audit_integrity(
    user=Depends(current_user),
):
    return verify_chain(user["id"])


@router.get("/overview")
def overview(
    user=Depends(current_user),
):
    actor = user["id"]

    with connect() as db:
        repositories = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM repositories
            WHERE owner_id = %s
            """,
            (actor,),
        ).fetchone()["count"]

        pipelines = db.execute(
            """
            SELECT r.status, COUNT(*) AS count
            FROM pipeline_runs r
            JOIN repositories p
                ON p.id = r.repository_id
            WHERE p.owner_id = %s
            GROUP BY r.status
            """,
            (actor,),
        ).fetchall()

        releases = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM release_artifacts a
            JOIN pipeline_runs r
                ON r.id = a.run_id
            JOIN repositories p
                ON p.id = r.repository_id
            WHERE p.owner_id = %s
              AND r.status = 'passed'
            """,
            (actor,),
        ).fetchone()["count"]

        deployments = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM active_deployments a
            JOIN repositories p
                ON p.id = a.repository_id
            WHERE p.owner_id = %s
            """,
            (actor,),
        ).fetchone()["count"]

        source_findings = db.execute(
            """
            SELECT COALESCE(
                SUM(s.finding_count), 0
            ) AS count
            FROM security_scans s
            JOIN pipeline_runs r
                ON r.id = s.run_id
            JOIN repositories p
                ON p.id = r.repository_id
            WHERE p.owner_id = %s
            """,
            (actor,),
        ).fetchone()["count"]

        vulnerabilities = db.execute(
            """
            SELECT COALESCE(
                SUM(s.vulnerability_count), 0
            ) AS count
            FROM supply_chain_scans s
            JOIN pipeline_runs r
                ON r.id = s.run_id
            JOIN repositories p
                ON p.id = r.repository_id
            WHERE p.owner_id = %s
            """,
            (actor,),
        ).fetchone()["count"]

    distribution = {
        status: 0
        for status in [
            "queued",
            "running",
            "passed",
            "failed",
            "cancelled",
        ]
    }

    for row in pipelines:
        distribution[row["status"]] = row["count"]

    total = sum(distribution.values())

    completed = (
        distribution["passed"]
        + distribution["failed"]
    )

    return {
        "repositories": repositories,
        "pipelines": total,
        "pipeline_status": distribution,
        "pipeline_success_rate": (
            round(
                distribution["passed"] / completed * 100,
                2,
            )
            if completed else None
        ),
        "releases": releases,
        "active_deployments": deployments,
        "historical_source_findings": source_findings,
        "historical_vulnerability_records": vulnerabilities,
    }
