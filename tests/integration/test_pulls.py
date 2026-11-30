import subprocess

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from auth.identity import connect

# Reuse the verified collaboration workspace.
from test_collaboration import workspace


@pytest.fixture
def pull_workspace(workspace):
    client, base, owner, writer, reader, outsider = workspace

    with connect() as db:
        repo = db.execute(
            """
            SELECT id, disk_path FROM repositories
            WHERE owner_id=%s AND name='team-project'
            """,
            (owner["id"],),
        ).fetchone()

    with TemporaryDirectory() as directory:
        root = Path(directory)

        def git(*args, check=True):
            result = subprocess.run(
                ["git", *args],
                cwd=root,
                capture_output=True,
                text=True,
                check=check,
                timeout=30,
            )

            return result

        git("init", "-b", "main")
        git("config", "user.name", "STRATUM Test")
        git("config", "user.email", "test@stratum.local")

        (root / "README.md").write_text("Initial version\n")

        git("add", ".")
        git("commit", "-m", "Initial commit")
        git("remote", "add", "origin", repo["disk_path"])
        git("push", "origin", "main")

        target_sha = git(
            "rev-parse", "HEAD"
        ).stdout.strip()

        git("checkout", "-b", "feature")

        (root / "README.md").write_text("Improved version\n")

        git("add", ".")
        git("commit", "-m", "Feature implementation")
        git("push", "origin", "feature")

        source_sha = git(
            "rev-parse", "HEAD"
        ).stdout.strip()

        response = client.post(
            base + "/pulls",
            json={
                "title": "Improve project",
                "source_branch": "feature",
                "target_branch": "main",
            },
            headers=writer["headers"],
        )

        assert response.status_code == 201, response.text

        response = client.post(
            base + "/protected-branches",
            json={"branch": "main"},
            headers=owner["headers"],
        )

        assert response.status_code == 201

        yield {
            "client": client,
            "base": base,
            "path": base + "/pulls/1",
            "owner": owner,
            "writer": writer,
            "reader": reader,
            "outsider": outsider,
            "repo": repo,
            "git": git,
            "root": root,
            "source": source_sha,
            "target": target_sha,
        }


def approve(w, actor="owner", decision="approved"):
    return w["client"].post(
        w["path"] + "/reviews",
        json={
            "decision": decision,
            "source_sha": w["source"],
            "target_sha": w["target"],
        },
        headers=w[actor]["headers"],
    )


def details(w):
    response = w["client"].get(
        w["path"],
        headers=w["owner"]["headers"],
    )

    assert response.status_code == 200

    return response.json()


def seed_quality_fixture(w):
    # Synthetic database fixture for merge-policy tests.
    # This does NOT prove actual CI execution.
    with connect() as db:
        run = db.execute(
            """
            INSERT INTO pipeline_runs (
                repository_id, branch, commit_sha,
                workflow_name, workflow, status
            )
            VALUES (
                %s, 'feature', %s,
                'Policy test fixture', '{}', 'passed'
            )
            RETURNING id
            """,
            (w["repo"]["id"], w["source"]),
        ).fetchone()

        db.execute(
            """
            INSERT INTO security_scans (
                run_id, scanner_version, status,
                files_scanned, bytes_scanned, finding_count,
                findings
            )
            VALUES (%s,'test','passed',1,10,0,'[]')
            """,
            (run["id"],),
        )

        db.execute(
            """
            INSERT INTO supply_chain_scans (
                run_id, engine_version, status,
                component_count, vulnerability_count,
                components, findings, coverage, sbom
            )
            VALUES (
                %s,'test','passed',0,0,
                '[]','[]','{}','{}'
            )
            """,
            (run["id"],),
        )


def test_pull_creation(pull_workspace):
    w = pull_workspace
    result = details(w)

    assert result["status"] == "open"
    assert result["verification"]["source_sha"] == w["source"]
    assert result["verification"]["mergeable"] is False


def test_actual_git_diff(pull_workspace):
    w = pull_workspace

    response = w["client"].get(
        w["path"] + "/diff",
        headers=w["reader"]["headers"],
    )

    assert response.status_code == 200
    assert "+Improved version" in response.json()["diff"]
    assert "-Initial version" in response.json()["diff"]


def test_self_review_rejected(pull_workspace):
    w = pull_workspace

    assert approve(w, "writer").status_code == 403


def test_reader_review_rejected(pull_workspace):
    w = pull_workspace

    assert approve(w, "reader").status_code == 403


def test_independent_approval(pull_workspace):
    w = pull_workspace

    assert approve(w).status_code == 200
    assert details(w)["verification"]["approval_count"] == 1


def test_missing_quality_gate(pull_workspace):
    w = pull_workspace

    assert approve(w).status_code == 200

    response = w["client"].post(
        w["path"] + "/merge",
        headers=w["owner"]["headers"],
    )

    assert response.status_code == 409
    assert details(w)["status"] == "open"


def test_protected_branch_push_rejected(pull_workspace):
    w = pull_workspace

    result = w["git"](
        "push", "origin", "feature:main",
        check=False,
    )

    assert result.returncode != 0
    assert "Protected branch" in result.stderr


def test_protected_branch_deletion_rejected(pull_workspace):
    w = pull_workspace

    result = w["git"](
        "push", "origin", "--delete", "main",
        check=False,
    )

    assert result.returncode != 0
    assert "Protected branch" in result.stderr


def test_stale_approval(pull_workspace):
    w = pull_workspace

    assert approve(w).status_code == 200

    (w["root"] / "README.md").write_text("New revision\n")

    w["git"]("add", ".")
    w["git"]("commit", "-m", "New revision")
    w["git"]("push", "origin", "feature")

    result = details(w)["verification"]

    assert result["approval_count"] == 0
    assert result["mergeable"] is False

    assert approve(w).status_code == 409


def test_change_request_blocks_merge(pull_workspace):
    w = pull_workspace

    seed_quality_fixture(w)

    assert approve(
        w, decision="changes_requested"
    ).status_code == 200

    result = details(w)["verification"]

    assert result["changes_requested"] == 1
    assert result["mergeable"] is False


def test_writer_cannot_merge(pull_workspace):
    w = pull_workspace

    response = w["client"].post(
        w["path"] + "/merge",
        headers=w["writer"]["headers"],
    )

    assert response.status_code == 403


def test_actual_fast_forward_merge(pull_workspace):
    w = pull_workspace

    seed_quality_fixture(w)

    assert approve(w).status_code == 200
    assert details(w)["verification"]["mergeable"] is True

    response = w["client"].post(
        w["path"] + "/merge",
        headers=w["owner"]["headers"],
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["merged_sha"] == w["source"]

    actual = subprocess.check_output(
        [
            "git", "--git-dir", w["repo"]["disk_path"],
            "rev-parse", "refs/heads/main",
        ],
        text=True,
    ).strip()

    assert actual == w["source"]
    assert details(w)["status"] == "merged"


def test_outsider_denied(pull_workspace):
    w = pull_workspace

    response = w["client"].get(
        w["path"],
        headers=w["outsider"]["headers"],
    )

    assert response.status_code == 404


def test_pull_closure(pull_workspace):
    w = pull_workspace

    response = w["client"].post(
        w["path"] + "/close",
        headers=w["writer"]["headers"],
    )

    assert response.status_code == 200
    assert details(w)["status"] == "closed"
