import base64
import hashlib
import logging
import os

import redis

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from auth.identity import authenticate
from engines.security.audit import record_event


logger = logging.getLogger("stratum.security")

LOGIN_LIMIT = 20
REGISTER_LIMIT = 10
WINDOW_SECONDS = 60

redis_client = redis.Redis.from_url(
    os.environ["REDIS_URL"],
    socket_connect_timeout=2,
    socket_timeout=2,
)

RATE_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('TTL', KEYS[1])}
"""


def check_rate(action, address):
    digest = hashlib.sha256(
        address.encode()
    ).hexdigest()

    key = f"stratum:rate:{action}:{digest}"

    count, ttl = redis_client.eval(
        RATE_SCRIPT,
        1,
        key,
        WINDOW_SECONDS,
    )

    limit = (
        LOGIN_LIMIT
        if action == "login"
        else REGISTER_LIMIT
    )

    return count <= limit, max(ttl, 1)


def actor_from_request(request):
    authorization = request.headers.get(
        "authorization", ""
    )

    scheme, _, credential = authorization.partition(" ")

    try:
        if scheme.lower() == "bearer":
            return authenticate(credential)["id"]

        if (
            scheme.lower() == "basic"
            and request.url.path.startswith("/git/")
        ):
            decoded = base64.b64decode(
                credential,
                validate=True,
            ).decode()

            username, separator, token = decoded.partition(":")

            if not separator:
                return None

            user = authenticate(token)

            if user["username"] == username:
                return user["id"]

    except (HTTPException, ValueError, UnicodeError):
        return None

    return None


def secure_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    return response


async def audit_request(
    actor,
    event,
    method,
    route,
    status,
):
    try:
        await run_in_threadpool(
            record_event,
            actor,
            event,
            method,
            route,
            status,
        )

    except Exception:
        # Never log credentials or request bodies.
        logger.error("Audit persistence failed")


async def protection_middleware(request, call_next):
    path = request.url.path
    method = request.method

    action = None

    if method == "POST":
        if path.rstrip("/") == "/api/v1/auth/login":
            action = "login"

        elif path.rstrip("/") == "/api/v1/auth/register":
            action = "register"

    if action:
        address = (
            request.client.host
            if request.client
            else "unknown"
        )

        try:
            allowed, retry = await run_in_threadpool(
                check_rate,
                action,
                address,
            )

        except redis.RedisError:
            return secure_headers(
                JSONResponse(
                    status_code=503,
                    content={
                        "detail":
                            "Authentication protection unavailable"
                    },
                )
            )

        if not allowed:
            await audit_request(
                None,
                "authentication.rate_limited",
                method,
                "/api/v1/auth/" + action,
                429,
            )

            return secure_headers(
                JSONResponse(
                    status_code=429,
                    content={
                        "detail":
                            "Too many authentication attempts"
                    },
                    headers={
                        "Retry-After": str(retry),
                    },
                )
            )

    sensitive = (
        method in {"POST", "PUT", "PATCH", "DELETE"}
        or path.endswith("/download")
        or path.endswith("/sbom")
    )

    actor = None

    if sensitive:
        try:
            actor = await run_in_threadpool(
                actor_from_request,
                request,
            )

        except Exception:
            logger.error("Audit identity resolution failed")

    response = await call_next(request)

    if sensitive:
        route = request.scope.get("route")

        template = getattr(
            route,
            "path",
            "unmatched-route",
        )

        event = (
            "authentication." + action
            if action
            else "git.request"
            if path.startswith("/git/")
            else "platform.request"
        )

        await audit_request(
            actor,
            event,
            method,
            template,
            response.status_code,
        )

    if path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "private, no-store"

    return secure_headers(response)
