import os
import shutil
import subprocess

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from main import app
from auth.identity import connect

from engines.pipeline.engine import (
    validate_workflow,
    enqueue_push,
    claim_next_run,
)


WORKFLOW = """
name: STRATUM verification
on:
  push:
    branches:
      - main
image: python:3.12-slim
steps:
  - name: Build
    run: python -m compileall app
  - name: Test
    run: python -m unittest discover -s tests
"""


def git(cwd, *args):
    return subprocess.check_output(
        ["git", *args],
        cwd=cwd,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=30,
    ).strip()


def test_valid_workflow():
    workflow = validate_workflow(WORKFLOW)

    assert workflow["name"] == "STRATUM verification"
    assert workflow["branches"] == ["main"]
    assert len(workflow["steps"]) == 2


def test_invalid_yaml():
    with pytest.raises(ValueError):
        validate_workflow("name: [")


def test_unapproved_image():
    with pytest.raises(ValueError):
        validate_workflow(
            WORKFLOW.replace(
                "python:3.12-slim",
                "unapproved/image:latest",
            )
        )


def test_invalid_steps():
    with pytest.raises(ValueError):
        validate_workflow(
            WORKFLOW.replace("run:", "unknown:")
        )


@pytest.fixture(scope="module")
def pipeline_project():
    username = "pipeline-" + uuid4().hex[:8]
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

        headers = {
            "Authorization":
                "Bearer " + response.json()["access_token"]
        }

        try:
            response = client.post(
                "/api/v1/repositories",
                json={"name": "pipeline-test"},
                headers=headers,
            )

            assert response.status_code == 201

            repo_id = response.json()["id"]

            with connect() as db:
                disk_path = db.execute(
                    """
                    SELECT disk_path
                    FROM repositories
                    WHERE id=%s
                    """,
                    (repo_id,),
                ).fetchone()["disk_path"]

            with TemporaryDirectory() as temporary:
                root = Path(temporary)

                git(root, "init", "-b", "main")

                git(root, "config", "user.name", "STRATUM Test")

                git(
                    root, "config", "user.email",
                    "test@stratum.local",
                )

                (root / ".stratum").mkdir()

                (root / ".stratum" / "pipeline.yml").write_text(
                    WORKFLOW
                )

                git(root, "add", ".")
                git(root, "commit", "-m", "Configure pipeline")

                sha = git(root, "rev-parse", "HEAD")

                git(root, "remote", "add", "origin", disk_path)
                git(root, "push", "-u", "origin", "main")

                yield {
                    "client": client,
                    "headers": headers,
                    "base": (
                        f"/api/v1/repositories/"
                        f"{username}/pipeline-test/pipelines"
                    ),
                    "repo_id": repo_id,
                    "sha": sha,
                    "path": disk_path,
                    "root": root,
                }

        finally:
            with connect() as db:
                db.execute(
                    "DELETE FROM users WHERE username=%s",
                    (username,),
                )

            if disk_path:
                shutil.rmtree(
                    disk_path,
                    ignore_errors=True,
                )


def get_runs(project):
    response = project["client"].get(
        project["base"],
        headers=project["headers"],
    )

    assert response.status_code == 200

    return response.json()


def test_push_triggers_pipeline(pipeline_project):
    runs = get_runs(pipeline_project)

    assert len(runs) == 1
    assert runs[0]["status"] == "queued"
    assert runs[0]["commit_sha"] == pipeline_project["sha"]
    assert runs[0]["branch"] == "main"


def test_pipeline_steps(pipeline_project):
    runs = get_runs(pipeline_project)

    response = pipeline_project["client"].get(
        pipeline_project["base"] + "/" + str(runs[0]["id"]),
        headers=pipeline_project["headers"],
    )

    assert response.status_code == 200

    steps = response.json()["steps"]

    assert len(steps) == 2
    assert steps[0]["name"] == "Build"
    assert steps[1]["name"] == "Test"
    assert steps[0]["status"] == "pending"


def test_duplicate_event(pipeline_project):
    enqueue_push(
        pipeline_project["path"],
        "main",
        pipeline_project["sha"],
    )

    assert len(get_runs(pipeline_project)) == 1


def test_unmatched_branch(pipeline_project):
    git(
        pipeline_project["root"],
        "push",
        "origin",
        "HEAD:refs/heads/development",
    )

    assert len(get_runs(pipeline_project)) == 1


def test_pipeline_requires_authentication(pipeline_project):
    response = pipeline_project["client"].get(
        pipeline_project["base"]
    )

    assert response.status_code == 401


def test_invalid_workflow_recorded(pipeline_project):
    root = pipeline_project["root"]

    (root / ".stratum" / "pipeline.yml").write_text(
        "name: ["
    )

    git(root, "add", ".")
    git(root, "commit", "-m", "Invalid workflow")
    git(root, "push", "origin", "main")

    runs = get_runs(pipeline_project)

    assert len(runs) == 2
    assert runs[0]["status"] == "failed"
    assert runs[0]["error"]
