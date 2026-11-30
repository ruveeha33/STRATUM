from fastapi import APIRouter, Depends, HTTPException

from api.platform import current_user
from engines.git.repositories import get_repository

from engines.security.scanner import (
    security_history,
    security_details,
)


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}/security",
    tags=["Security intelligence"],
)


@router.get("")
def scans(
    owner: str,
    name: str,
    user=Depends(current_user),
):
    repository = get_repository(user, owner, name)

    return security_history(repository["id"])


@router.get("/{run_id}")
def scan_details(
    owner: str,
    name: str,
    run_id: int,
    user=Depends(current_user),
):
    repository = get_repository(user, owner, name)

    result = security_details(
        repository["id"],
        run_id,
    )

    if not result:
        raise HTTPException(
            404, "Security scan not found"
        )

    return result
