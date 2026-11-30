from fastapi import APIRouter, Depends, HTTPException

from api.platform import current_user
from engines.git.repositories import get_repository
from engines.pipeline.engine import list_runs, get_run


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}/pipelines",
    tags=["Continuous integration"],
)


@router.get("")
def pipelines(
    owner: str,
    name: str,
    user=Depends(current_user),
):
    repository = get_repository(user, owner, name)

    return list_runs(repository["id"])


@router.get("/{run_id}")
def pipeline_details(
    owner: str,
    name: str,
    run_id: int,
    user=Depends(current_user),
):
    repository = get_repository(user, owner, name)

    run = get_run(repository["id"], run_id)

    if not run:
        raise HTTPException(404, "Pipeline not found")

    return run
