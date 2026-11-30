import re
import subprocess

from fastapi import HTTPException
from auth.identity import connect
from engines.pipeline.engine import enqueue_push


def initialize_pull_schema():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS protected_branches (
                repository_id BIGINT NOT NULL
                    REFERENCES repositories(id)
                    ON DELETE CASCADE,
                branch TEXT NOT NULL,
                PRIMARY KEY (repository_id, branch)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS pull_requests (
                id BIGSERIAL PRIMARY KEY,
                repository_id BIGINT NOT NULL
                    REFERENCES repositories(id)
                    ON DELETE CASCADE,
                number INTEGER NOT NULL,
                author_id BIGINT NOT NULL REFERENCES users(id),
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                source_branch TEXT NOT NULL,
                target_branch TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open','closed','merged')),
                merged_sha TEXT,
                merged_by BIGINT REFERENCES users(id),
                created_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE(repository_id, number)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS pull_reviews (
                id BIGSERIAL PRIMARY KEY,
                pull_id BIGINT NOT NULL
                    REFERENCES pull_requests(id)
                    ON DELETE CASCADE,
                reviewer_id BIGINT NOT NULL REFERENCES users(id),
                source_sha TEXT NOT NULL,
                target_sha TEXT NOT NULL,
                decision TEXT NOT NULL
                    CHECK (
                        decision IN (
                            'approved',
                            'changes_requested'
                        )
                    ),
                body TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE(pull_id, reviewer_id)
            )
        """)


def validate_branch(branch):
    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}",
        branch,
    ):
        raise HTTPException(400, "Invalid branch name")

    result = subprocess.run(
        ["git", "check-ref-format", "refs/heads/" + branch],
        capture_output=True,
        timeout=5,
    )

    if result.returncode:
        raise HTTPException(400, "Invalid Git reference")

    return branch


def git(repo, *args, check=True):
    try:
        result = subprocess.run(
            ["git", "--git-dir", repo["disk_path"], *args],
            capture_output=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Git operation timed out")

    if check and result.returncode:
        raise HTTPException(409, "Git operation rejected")

    return result


def branch_sha(repo, branch):
    validate_branch(branch)

    result = git(
        repo,
        "rev-parse",
        "--verify",
        "--end-of-options",
        "refs/heads/" + branch + "^{commit}",
    )

    return result.stdout.decode().strip()


def is_ancestor(repo, target, source):
    result = git(
        repo,
        "merge-base",
        "--is-ancestor",
        target,
        source,
        check=False,
    )

    if result.returncode not in (0, 1):
        raise HTTPException(409, "Unable to compare commits")

    return result.returncode == 0


def get_pull(db, repo, number, lock=False):
    sql = """
        SELECT p.*, u.username AS author
        FROM pull_requests p
        JOIN users u ON u.id = p.author_id
        WHERE p.repository_id = %s
          AND p.number = %s
    """

    if lock:
        sql += " FOR UPDATE OF p"

    record = db.execute(
        sql,
        (repo["id"], number),
    ).fetchone()

    if not record:
        raise HTTPException(404, "Pull request not found")

    return record


def current_reviewers(db, repo, pull):
    return db.execute(
        """
        SELECT v.*, u.username AS reviewer
        FROM pull_reviews v
        JOIN users u ON u.id = v.reviewer_id
        LEFT JOIN repository_members m
            ON m.repository_id = %s
            AND m.user_id = v.reviewer_id
        WHERE v.pull_id = %s
          AND (
              v.reviewer_id = %s
              OR m.role = 'writer'
          )
        ORDER BY v.id
        """,
        (
            repo["id"],
            pull["id"],
            repo["owner_id"],
        ),
    ).fetchall()


def quality_gate(db, repo, branch, sha):
    run = db.execute(
        """
        SELECT r.id,
               r.status,
               s.status AS source_security,
               c.status AS supply_chain
        FROM pipeline_runs r
        LEFT JOIN security_scans s
            ON s.run_id = r.id
        LEFT JOIN supply_chain_scans c
            ON c.run_id = r.id
        WHERE r.repository_id = %s
          AND r.branch = %s
          AND r.commit_sha = %s
        ORDER BY r.id DESC
        LIMIT 1
        """,
        (repo["id"], branch, sha),
    ).fetchone()

    passed = bool(
        run
        and run["status"] == "passed"
        and run["source_security"] == "passed"
        and run["supply_chain"] == "passed"
    )

    return passed, run


def evaluate(db, repo, pull):
    source = branch_sha(repo, pull["source_branch"])
    target = branch_sha(repo, pull["target_branch"])

    reviews = current_reviewers(db, repo, pull)

    for review in reviews:
        review["current"] = (
            review["source_sha"] == source
            and review["target_sha"] == target
        )

    approvals = [
        review for review in reviews
        if review["current"]
        and review["decision"] == "approved"
        and review["reviewer_id"] != pull["author_id"]
    ]

    objections = [
        review for review in reviews
        if review["current"]
        and review["decision"] == "changes_requested"
    ]

    quality, run = quality_gate(
        db, repo, pull["source_branch"], source
    )

    fast_forward = is_ancestor(
        repo, target, source
    )

    reasons = []

    if pull["status"] != "open":
        reasons.append("Pull request is not open")

    if source == target:
        reasons.append("No changes to merge")

    if not fast_forward:
        reasons.append("Source branch must be updated")

    if not approvals:
        reasons.append("Independent approval required")

    if objections:
        reasons.append("Changes have been requested")

    if not quality:
        reasons.append(
            "Passing CI and both security scans required"
        )

    return {
        "source_sha": source,
        "target_sha": target,
        "fast_forward": fast_forward,
        "approval_count": len(approvals),
        "changes_requested": len(objections),
        "quality_passed": quality,
        "pipeline": run,
        "reviews": reviews,
        "mergeable": not reasons,
        "blocking_reasons": reasons,
    }


def create_pull(repo, user, body):
    source = validate_branch(body.source_branch)
    target = validate_branch(body.target_branch)

    if source == target:
        raise HTTPException(
            400, "Source and target must differ"
        )

    title = body.title.strip()

    if not title or "\x00" in title + body.description:
        raise HTTPException(400, "Invalid content")

    if branch_sha(repo, source) == branch_sha(repo, target):
        raise HTTPException(409, "No changes to compare")

    with connect() as db:
        db.execute(
            "SELECT id FROM repositories WHERE id=%s FOR UPDATE",
            (repo["id"],),
        )

        duplicate = db.execute(
            """
            SELECT number FROM pull_requests
            WHERE repository_id=%s
              AND source_branch=%s
              AND target_branch=%s
              AND status='open'
            """,
            (repo["id"], source, target),
        ).fetchone()

        if duplicate:
            raise HTTPException(
                409, "An open pull request already exists"
            )

        number = db.execute(
            """
            SELECT COALESCE(MAX(number),0)+1 AS next
            FROM pull_requests
            WHERE repository_id=%s
            """,
            (repo["id"],),
        ).fetchone()["next"]

        db.execute(
            """
            INSERT INTO pull_requests (
                repository_id, number, author_id,
                title, description,
                source_branch, target_branch
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                repo["id"],
                number,
                user["id"],
                title,
                body.description,
                source,
                target,
            ),
        )

        return get_pull(db, repo, number)


def review_pull(repo, user, number, body):
    with connect() as db:
        pull = get_pull(db, repo, number, lock=True)

        if pull["status"] != "open":
            raise HTTPException(409, "Pull request is closed")

        if pull["author_id"] == user["id"]:
            raise HTTPException(
                403, "Self-review is not permitted"
            )

        source = branch_sha(repo, pull["source_branch"])
        target = branch_sha(repo, pull["target_branch"])

        if (
            source != body.source_sha
            or target != body.target_sha
        ):
            raise HTTPException(
                409, "Commits changed; review the latest diff"
            )

        if "\x00" in body.body:
            raise HTTPException(400, "Invalid review body")

        return db.execute(
            """
            INSERT INTO pull_reviews (
                pull_id, reviewer_id,
                source_sha, target_sha,
                decision, body
            )
            VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (pull_id, reviewer_id)
            DO UPDATE SET
                source_sha=EXCLUDED.source_sha,
                target_sha=EXCLUDED.target_sha,
                decision=EXCLUDED.decision,
                body=EXCLUDED.body,
                created_at=NOW()
            RETURNING *
            """,
            (
                pull["id"],
                user["id"],
                source,
                target,
                body.decision,
                body.body,
            ),
        ).fetchone()


def compare_pull(repo, pull):
    source = branch_sha(repo, pull["source_branch"])
    target = branch_sha(repo, pull["target_branch"])

    base = git(
        repo,
        "merge-base",
        target,
        source,
    ).stdout.decode().strip()

    result = git(
        repo,
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        base,
        source,
        "--",
    )

    output = result.stdout
    limit = 512 * 1024

    return {
        "source_sha": source,
        "target_sha": target,
        "merge_base": base,
        "diff": output[:limit].decode(
            "utf-8", errors="replace"
        ),
        "truncated": len(output) > limit,
    }


def merge_pull(repo, user, number):
    # Owner-only operation. Git compare-and-swap protects
    # both branch references during the actual merge.
    if repo["role"] != "owner":
        raise HTTPException(403, "Owner permission required")

    with connect() as db:
        db.execute(
            "SELECT id FROM repositories WHERE id=%s FOR UPDATE",
            (repo["id"],),
        )

        pull = get_pull(db, repo, number, lock=True)
        result = evaluate(db, repo, pull)

        if not result["mergeable"]:
            raise HTTPException(
                409,
                detail=result["blocking_reasons"],
            )

        source = result["source_sha"]
        target = result["target_sha"]

        source_ref = "refs/heads/" + pull["source_branch"]
        target_ref = "refs/heads/" + pull["target_branch"]

        transaction = (
            "start\n"
            f"verify {source_ref} {source}\n"
            f"update {target_ref} {source} {target}\n"
            "prepare\n"
            "commit\n"
        )

        updated = subprocess.run(
            [
                "git", "--git-dir", repo["disk_path"],
                "update-ref", "--stdin",
            ],
            input=transaction.encode(),
            capture_output=True,
            timeout=30,
        )

        if updated.returncode:
            raise HTTPException(
                409, "Branches changed during merge"
            )

        db.execute(
            """
            UPDATE pull_requests
            SET status='merged',
                merged_sha=%s,
                merged_by=%s,
                updated_at=NOW()
            WHERE id=%s
            """,
            (source, user["id"], pull["id"]),
        )

    # update-ref does not invoke post-receive.
    # Explicitly enqueue the target-branch workflow.
    pipeline_id = None
    enqueue_error = None

    try:
        pipeline_id = enqueue_push(
            repo["disk_path"],
            pull["target_branch"],
            source,
        )
    except Exception:
        enqueue_error = (
            "Merge completed but pipeline enqueue failed"
        )

    return {
        "status": "merged",
        "merged_sha": source,
        "target_branch": pull["target_branch"],
        "pipeline_id": pipeline_id,
        "enqueue_error": enqueue_error,
    }
