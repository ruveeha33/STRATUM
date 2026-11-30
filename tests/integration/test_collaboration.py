import base64
import shutil

from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from main import app
from auth.identity import connect


@pytest.fixture
def workspace():
    accounts = []
    disk_path = None

    with TestClient(app) as client:

        def account():
            username = "collab-" + uuid4().hex[:12]
            password = uuid4().hex

            response = client.post(
                "/api/v1/auth/register",
                json={
                    "username": username,
                    "password": password,
                },
            )

            assert response.status_code == 201

            token = client.post(
                "/api/v1/auth/login",
                json={
                    "username": username,
                    "password": password,
                },
            ).json()["access_token"]

            headers = {
                "Authorization": "Bearer " + token
            }

            identity = client.get(
                "/api/v1/auth/me",
                headers=headers,
            ).json()

            result = {
                "username": username,
                "id": identity["id"],
                "headers": headers,
                "token": token,
            }

            accounts.append(result)

            return result

        try:
            owner = account()
            writer = account()
            reader = account()
            outsider = account()

            response = client.post(
                "/api/v1/repositories",
                json={"name": "team-project"},
                headers=owner["headers"],
            )

            assert response.status_code == 201

            repo_id = response.json()["id"]

            with connect() as db:
                disk_path = db.execute(
                    """
                    SELECT disk_path FROM repositories
                    WHERE id = %s
                    """,
                    (repo_id,),
                ).fetchone()["disk_path"]

            base = (
                "/api/v1/repositories/"
                + owner["username"]
                + "/team-project"
            )

            for member, role in [
                (writer, "writer"),
                (reader, "reader"),
            ]:
                response = client.post(
                    base + "/members",
                    json={
                        "username": member["username"],
                        "role": role,
                    },
                    headers=owner["headers"],
                )

                assert response.status_code == 201

            yield client, base, owner, writer, reader, outsider

        finally:
            with connect() as db:
                for item in accounts:
                    db.execute(
                        "DELETE FROM audit_events WHERE scope_id=%s",
                        (item["id"],),
                    )

                # Remove test-owned repositories first.
                # Their dependent issues and comments cascade.
                if disk_path:
                    db.execute(
                        "DELETE FROM repositories WHERE disk_path=%s",
                        (disk_path,),
                    )

                # User deletion is safe after repository cleanup.
                for item in accounts:
                    db.execute(
                        "DELETE FROM users WHERE id=%s",
                        (item["id"],),
                    )

            if disk_path:
                shutil.rmtree(
                    disk_path,
                    ignore_errors=True,
                )


def test_member_access(workspace):
    client, base, owner, writer, reader, outsider = workspace

    for member, role in [
        (owner, "owner"),
        (writer, "writer"),
        (reader, "reader"),
    ]:
        result = client.get(
            base,
            headers=member["headers"],
        )

        assert result.status_code == 200
        assert result.json()["role"] == role


def test_outsider_access_denied(workspace):
    client, base, owner, writer, reader, outsider = workspace

    result = client.get(
        base,
        headers=outsider["headers"],
    )

    assert result.status_code == 404


def test_member_administration_denied(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.post(
        base + "/members",
        json={
            "username": outsider["username"],
            "role": "writer",
        },
        headers=writer["headers"],
    )

    assert response.status_code == 403


def test_shared_repository_discovery(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.get(
        "/api/v1/repositories",
        headers=writer["headers"],
    )

    assert response.status_code == 200

    assert any(
        item["name"] == "team-project"
        and item["owner"] == owner["username"]
        and item["role"] == "writer"
        for item in response.json()
    )


def test_git_transport_permissions(workspace):
    client, base, owner, writer, reader, outsider = workspace

    path = (
        "/git/"
        + owner["username"]
        + "/team-project.git/info/refs"
    )

    def request(member, service):
        auth = base64.b64encode(
            (
                member["username"]
                + ":"
                + member["token"]
            ).encode()
        ).decode()

        return client.get(
            path,
            params={"service": service},
            headers={
                "Authorization": "Basic " + auth
            },
        )

    assert request(
        reader, "git-upload-pack"
    ).status_code == 200

    assert request(
        reader, "git-receive-pack"
    ).status_code == 403

    assert request(
        writer, "git-receive-pack"
    ).status_code == 200

    assert request(
        outsider, "git-upload-pack"
    ).status_code == 404


def test_issue_lifecycle(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.post(
        base + "/issues",
        json={
            "title": "Improve deployment reliability",
            "description": "Add additional verification.",
            "priority": "high",
        },
        headers=writer["headers"],
    )

    assert response.status_code == 201

    issue = response.json()

    assert issue["number"] == 1
    assert issue["status"] == "open"

    path = base + "/issues/1"

    response = client.patch(
        path,
        json={
            "assignee_id": writer["id"]
        },
        headers=owner["headers"],
    )

    assert response.status_code == 200
    assert response.json()["assignee_id"] == writer["id"]

    response = client.post(
        path + "/comments",
        json={"body": "Verification implemented."},
        headers=writer["headers"],
    )

    assert response.status_code == 201

    response = client.patch(
        path,
        json={"status": "closed"},
        headers=writer["headers"],
    )

    assert response.json()["status"] == "closed"

    details = client.get(
        path,
        headers=reader["headers"],
    ).json()

    assert details["status"] == "closed"
    assert len(details["comments"]) == 1

    filtered = client.get(
        base + "/issues",
        params={"status": "open"},
        headers=reader["headers"],
    ).json()

    assert filtered == []


def test_reader_cannot_create_issue(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.post(
        base + "/issues",
        json={"title": "Unauthorized modification"},
        headers=reader["headers"],
    )

    assert response.status_code == 403


def test_invalid_assignee_rejected(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.post(
        base + "/issues",
        json={"title": "Assignment test"},
        headers=owner["headers"],
    )

    assert response.status_code == 201

    response = client.patch(
        base + "/issues/1",
        json={"assignee_id": outsider["id"]},
        headers=owner["headers"],
    )

    assert response.status_code == 400


def test_membership_revocation(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.delete(
        base + "/members/" + str(writer["id"]),
        headers=owner["headers"],
    )

    assert response.status_code == 200

    response = client.get(
        base,
        headers=writer["headers"],
    )

    assert response.status_code == 404


def test_role_downgrade(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.post(
        base + "/members",
        json={
            "username": writer["username"],
            "role": "reader",
        },
        headers=owner["headers"],
    )

    assert response.status_code == 201

    response = client.post(
        base + "/issues",
        json={"title": "Write access revoked"},
        headers=writer["headers"],
    )

    assert response.status_code == 403


def test_owner_permissions_immutable(workspace):
    client, base, owner, writer, reader, outsider = workspace

    response = client.post(
        base + "/members",
        json={
            "username": owner["username"],
            "role": "reader",
        },
        headers=owner["headers"],
    )

    assert response.status_code == 409
