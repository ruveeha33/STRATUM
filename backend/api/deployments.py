from fastapi import APIRouter, Depends

from api.platform import current_user
from engines.git.repositories import get_repository
from engines.deployment.hosting import deployment_history


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}/deployments",
    tags=["Continuous deployment"],
)


@router.get("")
def deployments(
    owner: str,
    name: str,
    user=Depends(current_user),
):
    repository = get_repository(user, owner, name)

    history = deployment_history(repository["id"])

    for deployment in history:
        deployment["url"] = (
            f"http://localhost:8766/apps/"
            f"{repository['id']}/"
            f"{deployment['environment']}/"
        ) if deployment["active"] else None

    return history
