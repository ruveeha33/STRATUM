from uuid import uuid4

from fastapi.testclient import TestClient
from main import app


def create_user(client):
    username = "test-" + uuid4().hex[:12]
    password = uuid4().hex

    response = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": password},
    )
    assert response.status_code == 201

    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200

    token = response.json()["access_token"]

    return username, {"Authorization": f"Bearer {token}"}


def test_repository_access_and_identity():
    with TestClient(app) as client:
        owner, headers = create_user(client)

        response = client.get(
            "/api/v1/auth/me", headers=headers
        )
        assert response.json()["username"] == owner

        response = client.post(
            "/api/v1/repositories",
            json={"name": "hello-stratum"},
            headers=headers,
        )
        assert response.status_code == 201

        response = client.get(
            f"/api/v1/repositories/{owner}/hello-stratum",
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["empty"] is True

        _, other_headers = create_user(client)

        response = client.get(
            f"/api/v1/repositories/{owner}/hello-stratum",
            headers=other_headers,
        )
        assert response.status_code == 404


def test_unauthenticated_access():
    with TestClient(app) as client:
        assert client.get(
            "/api/v1/repositories"
        ).status_code == 401

        assert client.get(
            "/git/unknown/example.git/info/refs",
            params={"service": "git-upload-pack"},
        ).status_code == 401


def test_token_revocation():
    with TestClient(app) as client:
        _, headers = create_user(client)

        assert client.post(
            "/api/v1/auth/logout", headers=headers
        ).status_code == 200

        assert client.get(
            "/api/v1/auth/me", headers=headers
        ).status_code == 401
