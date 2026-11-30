from fastapi import HTTPException
from auth.identity import connect


ROLE_LEVEL = {
    "reader": 1,
    "writer": 2,
    "owner": 3,
}


def initialize_collaboration_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS repository_members (
                repository_id BIGINT NOT NULL
                    REFERENCES repositories(id)
                    ON DELETE CASCADE,
                user_id BIGINT NOT NULL
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                role TEXT NOT NULL
                    CHECK (role IN ('reader', 'writer')),
                created_at TIMESTAMPTZ DEFAULT NOW(),
                PRIMARY KEY (repository_id, user_id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS repository_issues (
                id BIGSERIAL PRIMARY KEY,
                repository_id BIGINT NOT NULL
                    REFERENCES repositories(id)
                    ON DELETE CASCADE,
                number INTEGER NOT NULL,
                author_id BIGINT NOT NULL
                    REFERENCES users(id),
                assignee_id BIGINT
                    REFERENCES users(id)
                    ON DELETE SET NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'closed')),
                priority TEXT NOT NULL DEFAULT 'medium'
                    CHECK (
                        priority IN (
                            'low', 'medium', 'high', 'critical'
                        )
                    ),
                created_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE(repository_id, number)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS issue_comments (
                id BIGSERIAL PRIMARY KEY,
                issue_id BIGINT NOT NULL
                    REFERENCES repository_issues(id)
                    ON DELETE CASCADE,
                author_id BIGINT NOT NULL
                    REFERENCES users(id),
                body TEXT NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS membership_user_index
            ON repository_members(user_id)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS repository_issue_index
            ON repository_issues(repository_id, status, number)
        """)


def require_repository(
    user,
    owner,
    name,
    minimum="reader",
):
    with connect() as db:
        repository = db.execute(
            """
            SELECT p.*,
                   u.username AS owner,
                   CASE
                       WHEN p.owner_id = %s THEN 'owner'
                       ELSE m.role
                   END AS role
            FROM repositories p
            JOIN users u ON u.id = p.owner_id
            LEFT JOIN repository_members m
                ON m.repository_id = p.id
                AND m.user_id = %s
            WHERE u.username = %s
              AND p.name = %s
              AND (
                  p.owner_id = %s
                  OR m.user_id IS NOT NULL
              )
            """,
            (
                user["id"],
                user["id"],
                owner,
                name,
                user["id"],
            ),
        ).fetchone()

    if not repository:
        raise HTTPException(404, "Repository not found")

    if ROLE_LEVEL[repository["role"]] < ROLE_LEVEL[minimum]:
        raise HTTPException(403, "Insufficient repository permission")

    return repository


def accessible_repositories(user):
    with connect() as db:
        return db.execute(
            """
            SELECT p.id,
                   p.name,
                   p.description,
                   p.created_at,
                   u.username AS owner,
                   CASE
                       WHEN p.owner_id = %s THEN 'owner'
                       ELSE m.role
                   END AS role,
                   'private' AS visibility
            FROM repositories p
            JOIN users u ON u.id = p.owner_id
            LEFT JOIN repository_members m
                ON m.repository_id = p.id
                AND m.user_id = %s
            WHERE p.owner_id = %s
               OR m.user_id IS NOT NULL
            ORDER BY p.created_at DESC
            """,
            (
                user["id"],
                user["id"],
                user["id"],
            ),
        ).fetchall()


def list_members(repository_id):
    with connect() as db:
        return db.execute(
            """
            SELECT u.id AS user_id,
                   u.username,
                   'owner' AS role,
                   p.created_at
            FROM repositories p
            JOIN users u ON u.id = p.owner_id
            WHERE p.id = %s

            UNION ALL

            SELECT u.id,
                   u.username,
                   m.role,
                   m.created_at
            FROM repository_members m
            JOIN users u ON u.id = m.user_id
            WHERE m.repository_id = %s

            ORDER BY role, username
            """,
            (repository_id, repository_id),
        ).fetchall()


def grant_membership(repo, username, role):
    with connect() as db:
        target = db.execute(
            """
            SELECT id, username FROM users
            WHERE username = %s
            """,
            (username.strip().lower(),),
        ).fetchone()

        if not target:
            raise HTTPException(404, "User not found")

        if target["id"] == repo["owner_id"]:
            raise HTTPException(
                409, "Owner permissions cannot be modified"
            )

        db.execute(
            """
            INSERT INTO repository_members (
                repository_id,
                user_id,
                role
            )
            VALUES (%s,%s,%s)
            ON CONFLICT (repository_id, user_id)
            DO UPDATE SET role = EXCLUDED.role
            """,
            (repo["id"], target["id"], role),
        )

    return {
        "username": target["username"],
        "user_id": target["id"],
        "role": role,
    }


def remove_membership(repo, user_id):
    with connect() as db:
        removed = db.execute(
            """
            DELETE FROM repository_members
            WHERE repository_id = %s
              AND user_id = %s
            RETURNING user_id
            """,
            (repo["id"], user_id),
        ).fetchone()

        if not removed:
            raise HTTPException(404, "Membership not found")

        db.execute(
            """
            UPDATE repository_issues
            SET assignee_id = NULL,
                updated_at = NOW()
            WHERE repository_id = %s
              AND assignee_id = %s
            """,
            (repo["id"], user_id),
        )

    return {"removed": True}


def get_issue(db, repository_id, number):
    record = db.execute(
        """
        SELECT i.*,
               u.username AS author,
               a.username AS assignee
        FROM repository_issues i
        JOIN users u ON u.id = i.author_id
        LEFT JOIN users a ON a.id = i.assignee_id
        WHERE i.repository_id = %s
          AND i.number = %s
        """,
        (repository_id, number),
    ).fetchone()

    if not record:
        raise HTTPException(404, "Issue not found")

    return record
