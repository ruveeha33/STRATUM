from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from pydantic import BaseModel, Field

from api.platform import current_user
from auth.identity import connect

from engines.collaboration.membership import (
    require_repository,
    list_members,
    grant_membership,
    remove_membership,
    get_issue,
)


router = APIRouter(
    prefix="/api/v1/repositories/{owner}/{name}",
    tags=["Repository collaboration"],
)


class MembershipInput(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    role: Literal["reader", "writer"]


class IssueInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)
    priority: Literal[
        "low", "medium", "high", "critical"
    ] = "medium"


class IssueUpdate(BaseModel):
    status: Literal["open", "closed"] | None = None
    priority: Literal[
        "low", "medium", "high", "critical"
    ] | None = None
    assignee_id: int | None = None


class CommentInput(BaseModel):
    body: str = Field(min_length=1, max_length=10000)


@router.get("/members")
def members(
    owner: str,
    name: str,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name)

    return list_members(repo["id"])


@router.post("/members", status_code=201)
def add_member(
    owner: str,
    name: str,
    body: MembershipInput,
    user=Depends(current_user),
):
    repo = require_repository(
        user, owner, name, "owner"
    )

    return grant_membership(
        repo, body.username, body.role
    )


@router.delete("/members/{user_id}")
def delete_member(
    owner: str,
    name: str,
    user_id: int,
    user=Depends(current_user),
):
    repo = require_repository(
        user, owner, name, "owner"
    )

    return remove_membership(repo, user_id)


@router.get("/issues")
def issues(
    owner: str,
    name: str,
    status: Literal["all", "open", "closed"] = "all",
    limit: int = Query(default=100, ge=1, le=100),
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name)

    with connect() as db:
        return db.execute(
            """
            SELECT i.*,
                   u.username AS author,
                   a.username AS assignee
            FROM repository_issues i
            JOIN users u ON u.id = i.author_id
            LEFT JOIN users a ON a.id = i.assignee_id
            WHERE i.repository_id = %s
              AND (%s = 'all' OR i.status = %s)
            ORDER BY i.number DESC
            LIMIT %s
            """,
            (
                repo["id"],
                status,
                status,
                limit,
            ),
        ).fetchall()


@router.post("/issues", status_code=201)
def create_issue(
    owner: str,
    name: str,
    body: IssueInput,
    user=Depends(current_user),
):
    repo = require_repository(
        user, owner, name, "writer"
    )

    title = body.title.strip()

    if not title or "\x00" in title + body.description:
        raise HTTPException(400, "Invalid issue content")

    with connect() as db:
        # Serialize issue numbering per repository.
        db.execute(
            """
            SELECT id FROM repositories
            WHERE id = %s
            FOR UPDATE
            """,
            (repo["id"],),
        )

        number = db.execute(
            """
            SELECT COALESCE(MAX(number), 0) + 1 AS next
            FROM repository_issues
            WHERE repository_id = %s
            """,
            (repo["id"],),
        ).fetchone()["next"]

        db.execute(
            """
            INSERT INTO repository_issues (
                repository_id,
                number,
                author_id,
                title,
                description,
                priority
            )
            VALUES (%s,%s,%s,%s,%s,%s)
            """,
            (
                repo["id"],
                number,
                user["id"],
                title,
                body.description,
                body.priority,
            ),
        )

        return get_issue(
            db, repo["id"], number
        )


@router.get("/issues/{number}")
def issue_details(
    owner: str,
    name: str,
    number: int,
    user=Depends(current_user),
):
    repo = require_repository(user, owner, name)

    with connect() as db:
        issue = get_issue(
            db, repo["id"], number
        )

        issue["comments"] = db.execute(
            """
            SELECT c.*,
                   u.username AS author
            FROM issue_comments c
            JOIN users u ON u.id = c.author_id
            WHERE c.issue_id = %s
            ORDER BY c.id
            LIMIT 500
            """,
            (issue["id"],),
        ).fetchall()

        return issue


@router.patch("/issues/{number}")
def update_issue(
    owner: str,
    name: str,
    number: int,
    body: IssueUpdate,
    user=Depends(current_user),
):
    repo = require_repository(
        user, owner, name, "writer"
    )

    changes = body.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(400, "No changes provided")

    if any(
        key in changes and changes[key] is None
        for key in ("status", "priority")
    ):
        raise HTTPException(400, "Invalid issue update")

    with connect() as db:
        db.execute(
            """
            SELECT id FROM repositories
            WHERE id = %s
            FOR UPDATE
            """,
            (repo["id"],),
        )

        issue = get_issue(
            db, repo["id"], number
        )

        if (
            "assignee_id" in changes
            and changes["assignee_id"] is not None
        ):
            target = changes["assignee_id"]

            allowed = (
                target == repo["owner_id"]
                or db.execute(
                    """
                    SELECT user_id
                    FROM repository_members
                    WHERE repository_id = %s
                      AND user_id = %s
                      AND role = 'writer'
                    """,
                    (repo["id"], target),
                ).fetchone() is not None
            )

            if not allowed:
                raise HTTPException(
                    400, "Assignee must have write access"
                )

        fields = []
        values = []

        for key in ("status", "priority", "assignee_id"):
            if key in changes:
                fields.append(f"{key} = %s")
                values.append(changes[key])

        values.append(issue["id"])

        db.execute(
            "UPDATE repository_issues SET "
            + ", ".join(fields)
            + ", updated_at = NOW() WHERE id = %s",
            tuple(values),
        )

        return get_issue(
            db, repo["id"], number
        )


@router.post(
    "/issues/{number}/comments",
    status_code=201,
)
def add_comment(
    owner: str,
    name: str,
    number: int,
    body: CommentInput,
    user=Depends(current_user),
):
    repo = require_repository(
        user, owner, name, "writer"
    )

    content = body.body.strip()

    if not content or "\x00" in content:
        raise HTTPException(400, "Invalid comment")

    with connect() as db:
        issue = get_issue(
            db, repo["id"], number
        )

        comment = db.execute(
            """
            INSERT INTO issue_comments (
                issue_id,
                author_id,
                body
            )
            VALUES (%s,%s,%s)
            RETURNING *
            """,
            (issue["id"], user["id"], content),
        ).fetchone()

        db.execute(
            """
            UPDATE repository_issues
            SET updated_at = NOW()
            WHERE id = %s
            """,
            (issue["id"],),
        )

        return {
            **comment,
            "author": user["username"],
        }
