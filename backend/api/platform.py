import base64
import os
import subprocess

from pathlib import Path

from fastapi import (
    APIRouter, Depends, HTTPException, Request, Response
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from auth.identity import (
    authenticate, register, login, revoke
)
from engines.git.repositories import (
    create_repository,
    list_repositories,
    get_repository,
    repository_details,
)


router = APIRouter()
security = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class RepositoryInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=1000)


def get_token(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if not credentials:
        raise HTTPException(401, "Authentication required")

    return credentials.credentials


def current_user(token=Depends(get_token)):
    return authenticate(token)


@router.post("/api/v1/auth/register", status_code=201)
def register_user(body: Credentials):
    return register(body.username, body.password)


@router.post("/api/v1/auth/login")
def login_user(body: Credentials):
    return login(body.username, body.password)


@router.post("/api/v1/auth/logout")
def logout_user(token=Depends(get_token)):
    revoke(token)
    return {"status": "revoked"}


@router.get("/api/v1/auth/me")
def identity(user=Depends(current_user)):
    return user


@router.post("/api/v1/repositories", status_code=201)
def new_repository(
    body: RepositoryInput,
    user=Depends(current_user),
):
    return create_repository(
        user, body.name, body.description
    )


@router.get("/api/v1/repositories")
def repositories(user=Depends(current_user)):
    return list_repositories(user)


@router.get("/api/v1/repositories/{owner}/{name}")
def details(owner: str, name: str, user=Depends(current_user)):
    return repository_details(user, owner, name)


def git_authentication(request):
    authorization = request.headers.get(
        "authorization", ""
    )

    challenge = {"WWW-Authenticate": 'Basic realm="STRATUM"'}

    if not authorization.startswith("Basic "):
        raise HTTPException(
            401, "Git authentication required",
            headers=challenge,
        )

    try:
        value = base64.b64decode(
            authorization[6:], validate=True
        ).decode()

        username, token = value.split(":", 1)
        user = authenticate(token)

        if user["username"] != username:
            raise ValueError("Invalid user")

        return user

    except (ValueError, HTTPException):
        raise HTTPException(
            401, "Invalid Git credentials",
            headers=challenge,
        )


@router.api_route(
    "/git/{owner}/{name}.git/{operation:path}",
    methods=["GET", "POST"],
)
async def git_transport(
    owner: str,
    name: str,
    operation: str,
    request: Request,
):
    allowed = {
        ("GET", "info/refs"),
        ("POST", "git-upload-pack"),
        ("POST", "git-receive-pack"),
    }

    if (request.method, operation) not in allowed:
        raise HTTPException(404, "Unsupported Git operation")

    if operation == "info/refs":
        if request.query_params.get("service") not in {
            "git-upload-pack", "git-receive-pack"
        }:
            raise HTTPException(400, "Invalid Git service")

    user = await run_in_threadpool(
        git_authentication, request
    )

    from engines.collaboration.membership import (
        require_repository,
    )

    writing = (
        operation == "git-receive-pack"
        or (
            operation == "info/refs"
            and request.query_params.get("service")
                == "git-receive-pack"
        )
    )

    repo = await run_in_threadpool(
        require_repository,
        user,
        owner,
        name,
        "writer" if writing else "reader",
    )

    path = Path(repo["disk_path"])

    # Bound incoming requests for the initial private platform.
    limit = 64 * 1024 * 1024
    payload = bytearray()

    async for chunk in request.stream():
        if len(payload) + len(chunk) > limit:
            raise HTTPException(413, "Git request too large")
        payload.extend(chunk)

    environment = {
        "PATH": os.environ["PATH"],
        "DATABASE_URL": os.environ["DATABASE_URL"],
        "HOME": "/tmp",
        "GIT_PROJECT_ROOT": str(path.parent),
        "GIT_HTTP_EXPORT_ALL": "1",
        "PATH_INFO": f"/{path.name}/{operation}",
        "REQUEST_METHOD": request.method,
        "QUERY_STRING": request.url.query,
        "CONTENT_TYPE": request.headers.get("content-type", ""),
        "CONTENT_LENGTH": str(len(payload)),
        "REMOTE_USER": user["username"],
        "REMOTE_ADDR": request.client.host if request.client else "",
        "HTTP_GIT_PROTOCOL": request.headers.get("git-protocol", ""),
    }

    executable = str(
        Path(subprocess.check_output(
            ["git", "--exec-path"], text=True
        ).strip()) / "git-http-backend"
    )

    try:
        result = await run_in_threadpool(
            lambda: subprocess.run(
                [executable],
                input=bytes(payload),
                env=environment,
                capture_output=True,
                timeout=120,
            )
        )

    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Git operation timed out")

    head, separator, body = result.stdout.partition(b"\r\n\r\n")

    if not separator:
        raise HTTPException(502, "Invalid Git backend response")

    headers = {}
    status = 200

    for line in head.decode("latin-1").split("\r\n"):
        key, _, value = line.partition(":")
        value = value.strip()

        if key.lower() == "status":
            status = int(value.split()[0])
        elif key.lower() in {
            "content-type", "cache-control",
            "expires", "pragma"
        }:
            headers[key] = value

    return Response(
        content=body,
        status_code=status,
        headers=headers,
    )
