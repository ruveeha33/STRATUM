import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from main import app
from auth.identity import connect


def git(cwd, *args):
    return subprocess.check_output(
        ["git", *args],
        cwd=cwd,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
    ).strip()


@pytest.fixture(scope="module")
def project():
    username = "explorer-" + uuid4().hex[:8]
    password = uuid4().hex
    disk_path = None

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "username": username,
                "password": password,
            },
        )
        assert response.status_code == 201

        response = client.post(
            "/api/v1/auth/login",
            json={
                "username": username,
                "password": password,
            },
        )
        token = response.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        try:
            response = client.post(
                "/api/v1/repositories",
                json={"name": "explorer-test"},
                headers=headers,
            )
            assert response.status_code == 201

            repo_id = response.json()["id"]

            with connect() as db:
                disk_path = db.execute(
                    "SELECT disk_path FROM repositories WHERE id=%s",
                    (repo_id,),
                ).fetchone()["disk_path"]

            with TemporaryDirectory() as temporary:
                root = Path(temporary)

                git(root, "init", "-b", "main")
                git(root, "config", "user.name", "STRATUM Test")
                git(root, "config", "user.email", "test@stratum.local")

                (root / "README.md").write_text("# STRATUM\n")
                (root / "src").mkdir()
                (root / "src" / "main.py").write_text(
                    "print('hello')\n"
                )

                git(root, "add", ".")
                git(root, "commit", "-m", "Initial project")

                first_sha = git(root, "rev-parse", "HEAD")

                (root / "README.md").write_text(
                    "# STRATUM\n\nVerified update.\n"
                )
                git(root, "add", ".")
                git(root, "commit", "-m", "Update documentation")

                sha = git(root, "rev-parse", "HEAD")

                git(root, "branch", "development")
                git(root, "tag", "v0.1.0")
                git(root, "remote", "add", "origin", disk_path)
                git(root, "push", "--all", "origin")
                git(root, "push", "--tags", "origin")

            yield {
                "client": client,
                "headers": headers,
                "base": (
                    f"/api/v1/repositories/"
                    f"{username}/explorer-test"
                ),
                "sha": sha,
                "first_sha": first_sha,
            }

        finally:
            with connect() as db:
                db.execute(
                    "DELETE FROM users WHERE username=%s",
                    (username,),
                )

            if disk_path:
                shutil.rmtree(disk_path, ignore_errors=True)


def read(project, endpoint, params=None):
    response = project["client"].get(
        project["base"] + endpoint,
        params=params,
        headers=project["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_root_tree(project):
    data = read(project, "/tree")
    assert {x["name"] for x in data["entries"]} == {
        "README.md", "src"
    }


def test_nested_tree(project):
    data = read(project, "/tree", {"path": "src"})
    assert data["entries"][0]["name"] == "main.py"


def test_file_content(project):
    data = read(
        project, "/file", {"path": "src/main.py"}
    )
    assert data["content"] == "print('hello')\n"
    assert data["encoding"] == "utf-8"


def test_branch_discovery(project):
    data = read(project, "/branches")
    assert {x["name"] for x in data} == {
        "main", "development"
    }


def test_tags(project):
    data = read(project, "/tags")
    assert data[0]["name"] == "v0.1.0"


def test_commit_history(project):
    data = read(project, "/commits")
    assert len(data) == 2
    assert data[0]["sha"] == project["sha"]
    assert data[1]["sha"] == project["first_sha"]


def test_commit_details(project):
    data = read(
        project, "/commits/" + project["sha"]
    )
    assert data["message"] == "Update documentation"
    assert data["files"][0]["path"] == "README.md"


def test_commit_diff(project):
    data = read(
        project, "/commits/" + project["sha"] + "/diff"
    )
    assert "+Verified update." in data["diff"]


def test_historical_file(project):
    data = read(
        project,
        "/file",
        {
            "path": "README.md",
            "ref": project["first_sha"],
        },
    )
    assert data["content"] == "# STRATUM\n"


def test_invalid_path(project):
    response = project["client"].get(
        project["base"] + "/file",
        params={"path": "../../etc/passwd"},
        headers=project["headers"],
    )
    assert response.status_code == 400


def test_unauthorized_explorer(project):
    response = project["client"].get(
        project["base"] + "/tree"
    )
    assert response.status_code == 401


def test_unknown_reference(project):
    response = project["client"].get(
        project["base"] + "/tree",
        params={"ref": "nonexistent-branch"},
        headers=project["headers"],
    )
    assert response.status_code == 404
