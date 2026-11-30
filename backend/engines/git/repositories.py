import os
import re
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import psycopg

from fastapi import HTTPException
from auth.identity import connect


ROOT = Path(
    os.environ.get("STORAGE_ROOT", "/data")
) / "repositories"


def git_command(path, *arguments):
    return subprocess.run(
        ["git", "--git-dir", str(path), *arguments],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout


def create_repository(user, name, description):
    name = name.strip().lower()

    if not re.fullmatch(
        r"[a-z0-9][a-z0-9_-]{0,79}", name
    ):
        raise HTTPException(
            400, "Invalid repository name"
        )

    ROOT.mkdir(parents=True, exist_ok=True)

    path = ROOT / f"{uuid4().hex}.git"

    try:
        subprocess.run(
            [
                "git", "init", "--bare",
                "--initial-branch=main", str(path)
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )

        git_command(
            path, "config", "http.receivepack", "true"
        )

        git_command(
            path, "config", "receive.fsckObjects", "true"
        )

        from engines.pipeline.engine import install_hook
        install_hook(path)

        with connect() as db:
            repo = db.execute(
                """
                INSERT INTO repositories
                    (owner_id, name, description, disk_path)
                VALUES (%s, %s, %s, %s)
                RETURNING id, name, description, created_at
                """,
                (
                    user["id"],
                    name,
                    description,
                    str(path),
                ),
            ).fetchone()

        return {
            **repo,
            "owner": user["username"],
            "visibility": "private",
        }

    except psycopg.errors.UniqueViolation:
        shutil.rmtree(path, ignore_errors=True)
        raise HTTPException(
            409, "Repository already exists"
        )

    except Exception:
        shutil.rmtree(path, ignore_errors=True)
        raise


def list_repositories(user):
    from engines.collaboration.membership import (
        accessible_repositories,
    )

    return accessible_repositories(user)


def get_repository(user, owner, name):
    from engines.collaboration.membership import (
        require_repository,
    )

    return require_repository(
        user, owner, name, "reader"
    )


def repository_details(user, owner, name):
    repo = get_repository(user, owner, name)
    path = Path(repo["disk_path"])

    branches = git_command(
        path,
        "for-each-ref",
        "--format=%(refname:short)",
        "refs/heads/",
    ).splitlines()

    return {
        "id": repo["id"],
        "owner": owner,
        "name": name,
        "description": repo["description"],
        "visibility": "private",
        "branches": branches,
        "empty": not bool(branches),
        "created_at": repo["created_at"],
        "role": repo["role"],
        "clone_path": f"/git/{owner}/{name}.git",
    }
