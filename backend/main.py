import os
from datetime import datetime, timezone

import psycopg
import redis

from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(
    title="STRATUM API",
    description="Independent Software Engineering Infrastructure",
    version="0.1.0",
)


def database_ready():
    try:
        with psycopg.connect(
            os.environ["DATABASE_URL"],
            connect_timeout=3,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
    except Exception:
        return False


def redis_ready():
    try:
        client = redis.Redis.from_url(
            os.environ["REDIS_URL"],
            socket_connect_timeout=3,
            socket_timeout=3,
        )
        try:
            return bool(client.ping())
        finally:
            client.close()
    except Exception:
        return False


@app.get("/")
def root():
    return {
        "platform": "STRATUM",
        "version": "0.1.0",
        "description": "Independent Software Engineering Infrastructure",
    }


@app.get("/api/v1/health/live")
def liveness():
    return {"status": "alive"}


@app.get("/api/v1/health")
def health():
    services = {
        "api": True,
        "postgresql": database_ready(),
        "redis": redis_ready(),
    }

    healthy = all(services.values())

    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "platform": "STRATUM",
            "status": "operational" if healthy else "degraded",
            "services": services,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


from api.platform import router as platform_router
from auth.identity import initialize_schema

app.include_router(platform_router)


@app.on_event("startup")
def prepare_platform():
    initialize_schema()
    from engines.pipeline.engine import initialize_pipeline_schema
    initialize_pipeline_schema()
    from engines.deployment.artifacts import initialize_artifact_schema
    initialize_artifact_schema()
    from engines.deployment.hosting import initialize_deployment_schema
    initialize_deployment_schema()
    from engines.security.scanner import initialize_security_schema
    initialize_security_schema()
    from engines.security.supply_chain import initialize_supply_chain_schema
    initialize_supply_chain_schema()
    from engines.security.audit import initialize_audit_schema
    initialize_audit_schema()
    from engines.collaboration.membership import initialize_collaboration_schema
    initialize_collaboration_schema()
    from engines.collaboration.pulls import initialize_pull_schema
    initialize_pull_schema()


from api.explorer import router as explorer_router

app.include_router(explorer_router)


from api.pipelines import router as pipeline_router
app.include_router(pipeline_router)


from api.releases import router as release_router
app.include_router(release_router)


from api.deployments import router as deployment_router
app.include_router(deployment_router)


from api.security import router as security_router
app.include_router(security_router)


from api.supply_chain import router as supply_chain_router
app.include_router(supply_chain_router)


from api.account import router as account_router
from engines.security.protection import protection_middleware

app.include_router(account_router)
app.middleware("http")(protection_middleware)


from api.collaboration import router as collaboration_router
app.include_router(collaboration_router)


from api.pulls import router as pulls_router
app.include_router(pulls_router)
