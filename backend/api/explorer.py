from fastapi import APIRouter, Depends, Query

from api.platform import current_user
from engines.git.repositories import get_repository
from engines.git.explorer import (
    references,
    tree,
    file_content,
    commits,
    commit_detail,
    commit_diff,
)


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}",
    tags=["Repository intelligence"],
)


@router.get("/branches")
def branches(owner: str, name: str, user=Depends(current_user)):
    repo = get_repository(user, owner, name)
    return references(repo, "refs/heads/")


@router.get("/tags")
def tags(owner: str, name: str, user=Depends(current_user)):
    repo = get_repository(user, owner, name)
    return references(repo, "refs/tags/")


@router.get("/tree")
def browse_tree(
    owner: str,
    name: str,
    ref: str = "HEAD",
    path: str = "",
    user=Depends(current_user),
):
    return tree(
        get_repository(user, owner, name), ref, path
    )


@router.get("/file")
def browse_file(
    owner: str,
    name: str,
    path: str,
    ref: str = "HEAD",
    user=Depends(current_user),
):
    return file_content(
        get_repository(user, owner, name), ref, path
    )


@router.get("/commits")
def history(
    owner: str,
    name: str,
    ref: str = "HEAD",
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    user=Depends(current_user),
):
    return commits(
        get_repository(user, owner, name),
        ref, limit, offset,
    )


@router.get("/commits/{sha}")
def details(
    owner: str,
    name: str,
    sha: str,
    user=Depends(current_user),
):
    return commit_detail(
        get_repository(user, owner, name), sha
    )


@router.get("/commits/{sha}/diff")
def diff(
    owner: str,
    name: str,
    sha: str,
    user=Depends(current_user),
):
    return commit_diff(
        get_repository(user, owner, name), sha
    )
