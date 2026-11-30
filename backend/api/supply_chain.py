import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from api.platform import current_user
from engines.git.repositories import get_repository

from engines.security.supply_chain import (
    history,
    details,
)


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}/supply-chain",
    tags=["Supply chain security"],
)


@router.get("")
def reports(
    owner: str,
    name: str,
    user=Depends(current_user),
):
    repo = get_repository(user, owner, name)

    return history(repo["id"])


@router.get("/{run_id}")
def report(
    owner: str,
    name: str,
    run_id: int,
    user=Depends(current_user),
):
    repo = get_repository(user, owner, name)

    record = details(repo["id"], run_id)

    if not record:
        raise HTTPException(404, "Report not found")

    return record


@router.get("/{run_id}/sbom")
def download_sbom(
    owner: str,
    name: str,
    run_id: int,
    user=Depends(current_user),
):
    repo = get_repository(user, owner, name)

    record = details(repo["id"], run_id)

    if not record:
        raise HTTPException(404, "Report not found")

    return Response(
        content=json.dumps(
            record["sbom"],
            indent=2,
        ),
        media_type="application/vnd.cyclonedx+json",
        headers={
            "Content-Disposition":
                f'attachment; filename="sbom-{run_id}.json"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
