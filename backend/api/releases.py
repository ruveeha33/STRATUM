from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from api.platform import current_user
from engines.git.repositories import get_repository

from engines.deployment.artifacts import (
    list_releases,
    get_artifact,
    verify_artifact,
)


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}/releases",
    tags=["Release management"],
)


def authorized_artifact(user, owner, name, artifact_id):
    repo = get_repository(user, owner, name)

    artifact = get_artifact(
        repo["id"],
        artifact_id,
    )

    if not artifact:
        raise HTTPException(404, "Release not found")

    return artifact


@router.get("")
def releases(
    owner: str,
    name: str,
    user=Depends(current_user),
):
    repo = get_repository(user, owner, name)

    return list_releases(repo["id"])


@router.get("/{artifact_id}/verify")
def verify(
    owner: str,
    name: str,
    artifact_id: int,
    user=Depends(current_user),
):
    artifact = authorized_artifact(
        user, owner, name, artifact_id
    )

    verified = verify_artifact(artifact)

    return {
        "artifact_id": artifact_id,
        "run_id": artifact["run_id"],
        "commit_sha": artifact["commit_sha"],
        "sha256": artifact["sha256"],
        "size_bytes": artifact["size_bytes"],
        "integrity": (
            "verified" if verified else "failed"
        ),
    }


@router.get("/{artifact_id}/download")
def download(
    owner: str,
    name: str,
    artifact_id: int,
    user=Depends(current_user),
):
    artifact = authorized_artifact(
        user, owner, name, artifact_id
    )

    if not verify_artifact(artifact):
        raise HTTPException(
            409, "Artifact integrity verification failed"
        )

    return Response(
        content=bytes(artifact["content"]),
        media_type="application/gzip",
        headers={
            "Content-Disposition":
                'attachment; filename="application.tar.gz"',
            "X-Artifact-SHA256": artifact["sha256"],
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
