import base64
import mimetypes
import re

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from auth.identity import connect


app = FastAPI(
    title="STRATUM Application Hosting",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def serve(files, path):
    path = path or "index.html"

    if path not in files:
        raise HTTPException(404, "File not found")

    content = base64.b64decode(files[path])

    media_type = (
        mimetypes.guess_type(path)[0]
        or "application/octet-stream"
    )

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": (
                "sandbox allow-scripts; "
                "default-src 'none'; "
                "style-src 'unsafe-inline' http://localhost:8766 http://127.0.0.1:8766; "
                "script-src 'unsafe-inline' http://localhost:8766 http://127.0.0.1:8766; "
                "img-src data: http://localhost:8766 http://127.0.0.1:8766; "
                "connect-src 'none'; "
                "form-action 'none'; "
                "base-uri 'none'; "
                "frame-ancestors 'none'"
            ),
        },
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/candidate/{key}/{path:path}")
def candidate(key: str, path: str):
    with connect() as db:
        record = db.execute(
            """
            SELECT files FROM deployments
            WHERE candidate_key = %s
              AND status = 'verifying'
            """,
            (key,),
        ).fetchone()

    if not record:
        raise HTTPException(404, "Candidate not found")

    return serve(record["files"], path)


@app.get("/apps/{repository_id}/{environment}")
@app.get("/apps/{repository_id}/{environment}/{path:path}")
def application(
    repository_id: int,
    environment: str,
    path: str = "",
):
    if environment not in {"staging", "production"}:
        raise HTTPException(404, "Environment not found")

    with connect() as db:
        deployment = db.execute(
            """
            SELECT deployments.files
            FROM active_deployments
            JOIN deployments
                ON deployments.id =
                   active_deployments.deployment_id
            WHERE active_deployments.repository_id = %s
              AND active_deployments.environment = %s
            """,
            (repository_id, environment),
        ).fetchone()

    if not deployment:
        raise HTTPException(404, "Application not deployed")

    return serve(deployment["files"], path)
