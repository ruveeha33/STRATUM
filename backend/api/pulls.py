from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.platform import current_user
from auth.identity import connect

from engines.collaboration.membership import (
    require_repository,
)

from engines.collaboration.pulls import (
    create_pull,
    get_pull,
    evaluate,
    compare_pull,
    review_pull,
    merge_pull,
    validate_branch,
    branch_sha,
)


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}",
    tags=["Pull requests and branch protection"],
)


class PullInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)
    source_branch: str = Field(min_length=1, max_length=200)
    target_branch: str = Field(default="main", max_length=200)


class ReviewInput(BaseModel):
    decision: Literal["approved", "changes_requested"]
    source_sha: str = Field(min_length=40, max_length=64)
    target_sha: str = Field(min_length=40, max_length=64)
    body: str = Field(default="", max_length=10000)


class ProtectionInput(BaseModel):
    branch: str = Field(min_length=1, max_length=200)


@router.get("/pulls")
def pulls(owner: str, name: str, user=Depends(current_user)):
    repo = require_repository(user, owner, name)

    with connect() as db:
        return db.execute(
            """
            SELECT p.*, u.username AS author
            FROM pull_requests p
            JOIN users u ON u.id=p.author_id
            WHERE p.repository_id=%s
            ORDER BY p.number DESC
            LIMIT 100
            """,
            (repo["id"],),
        ).fetchall()


@router.post("/pulls", status_code=201)
def open_pull(
    owner: str,
    name: str,
    body: PullInput,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name, "writer")

    return create_pull(repo, user, body)


@router.get("/pulls/{number}")
def pull_details(
    owner: str,
    name: str,
    number: int,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name)

    with connect() as db:
        pull = get_pull(db, repo, number)

        if pull["status"] == "open":
            pull["verification"] = evaluate(db, repo, pull)

        return pull


@router.get("/pulls/{number}/diff")
def pull_diff(
    owner: str,
    name: str,
    number: int,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name)

    with connect() as db:
        pull = get_pull(db, repo, number)

    return compare_pull(repo, pull)


@router.post("/pulls/{number}/reviews")
def review(
    owner: str,
    name: str,
    number: int,
    body: ReviewInput,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name, "writer")

    return review_pull(repo, user, number, body)


@router.post("/pulls/{number}/merge")
def merge(
    owner: str,
    name: str,
    number: int,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name, "owner")

    return merge_pull(repo, user, number)


@router.post("/pulls/{number}/close")
def close(
    owner: str,
    name: str,
    number: int,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name, "writer")

    with connect() as db:
        pull = get_pull(db, repo, number, lock=True)

        if (
            repo["role"] != "owner"
            and pull["author_id"] != user["id"]
        ):
            raise HTTPException(403, "Permission denied")

        if pull["status"] != "open":
            raise HTTPException(409, "Pull request is not open")

        db.execute(
            """
            UPDATE pull_requests
            SET status='closed', updated_at=NOW()
            WHERE id=%s
            """,
            (pull["id"],),
        )

    return {"status": "closed"}


@router.get("/protected-branches")
def protected(
    owner: str,
    name: str,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name)

    with connect() as db:
        return db.execute(
            """
            SELECT branch FROM protected_branches
            WHERE repository_id=%s
            ORDER BY branch
            """,
            (repo["id"],),
        ).fetchall()


@router.post("/protected-branches", status_code=201)
def protect(
    owner: str,
    name: str,
    body: ProtectionInput,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name, "owner")

    branch = validate_branch(body.branch)
    branch_sha(repo, branch)

    with connect() as db:
        db.execute(
            """
            INSERT INTO protected_branches (
                repository_id, branch
            )
            VALUES (%s,%s)
            ON CONFLICT DO NOTHING
            """,
            (repo["id"], branch),
        )

    return {"branch": branch, "protected": True}


@router.delete("/protected-branches/{branch:path}")
def unprotect(
    owner: str,
    name: str,
    branch: str,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name, "owner")

    validate_branch(branch)

    with connect() as db:
        db.execute(
            """
            DELETE FROM protected_branches
            WHERE repository_id=%s AND branch=%s
            """,
            (repo["id"], branch),
        )

    return {"branch": branch, "protected": False}
