import hashlib

from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from main import app
from auth.identity import connect

from engines.security.audit import (
    record_event,
    verify_chain,
    fingerprint,
)

from engines.security import protection


@pytest.fixture
def account():
    username = "hardening-" + uuid4().hex[:8]
    password = uuid4().hex

    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "username": username,
                "password": password,
            },
        )

        assert registered.status_code == 201

        def login():
            response = client.post(
                "/api/v1/auth/login",
                json={
                    "username": username,
                    "password": password,
                },
            )

            assert response.status_code == 200, response.text

            return response.json()["access_token"]

        token = login()

        headers = {
            "Authorization": "Bearer " + token,
        }

        with connect() as db:
            actor = db.execute(
                "SELECT id FROM users WHERE username=%s",
                (username,),
            ).fetchone()["id"]

        try:
            yield client, headers, login, actor

        finally:
            with connect() as db:
                db.execute(
                    "DELETE FROM audit_events WHERE scope_id=%s",
                    (actor,),
                )

                db.execute(
                    "DELETE FROM users WHERE id=%s",
                    (actor,),
                )


def test_security_headers():
    with TestClient(app) as client:
        response = client.get("/")

        assert response.status_code == 200

        assert response.headers[
            "x-content-type-options"
        ] == "nosniff"

        assert response.headers[
            "x-frame-options"
        ] == "DENY"


def test_account_authentication():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/account/overview"
        )

        assert response.status_code == 401


def test_session_listing(account):
    client, headers, login, actor = account

    response = client.get(
        "/api/v1/account/sessions",
        headers=headers,
    )

    assert response.status_code == 200

    sessions = response.json()

    assert len(sessions) == 1
    assert sessions[0]["current"] is True
    assert "token_hash" not in sessions[0]


def test_session_revocation(account):
    client, headers, login, actor = account

    secondary = login()

    sessions = client.get(
        "/api/v1/account/sessions",
        headers=headers,
    ).json()

    target = next(
        item for item in sessions
        if not item["current"]
    )

    response = client.delete(
        f"/api/v1/account/sessions/{target['id']}",
        headers=headers,
    )

    assert response.status_code == 200

    rejected = client.get(
        "/api/v1/account/sessions",
        headers={
            "Authorization": "Bearer " + secondary,
        },
    )

    assert rejected.status_code == 401


def test_other_account_session_rejected(account):
    client, headers, login, actor = account

    response = client.delete(
        "/api/v1/account/sessions/999999999",
        headers=headers,
    )

    assert response.status_code == 404


def test_audit_fingerprint_deterministic():
    first = fingerprint(
        "0" * 64,
        {"b": 2, "a": 1},
    )

    second = fingerprint(
        "0" * 64,
        {"a": 1, "b": 2},
    )

    assert first == second


def test_audit_activity(account):
    client, headers, login, actor = account

    client.delete(
        "/api/v1/account/sessions/999999999",
        headers=headers,
    )

    response = client.get(
        "/api/v1/account/audit",
        headers=headers,
    )

    assert response.status_code == 200

    events = response.json()

    assert len(events) >= 1
    assert events[0]["payload"]["status_code"] == 404
    assert events[0]["payload"]["actor_id"] == actor


def test_audit_chain_verification(account):
    client, headers, login, actor = account

    record_event(
        actor, "test.event", "POST", "/test", 200
    )

    record_event(
        actor, "test.event", "POST", "/test", 201
    )

    result = verify_chain(actor)

    assert result["integrity"] == "verified"
    assert result["verified_events"] == 2


def test_audit_tamper_detection(account):
    client, headers, login, actor = account

    record_event(
        actor, "test.event", "POST", "/test", 200
    )

    with connect() as db:
        db.execute(
            """
            UPDATE audit_events
            SET payload = jsonb_set(
                payload,
                '{status_code}',
                '500'::jsonb
            )
            WHERE scope_id = %s
            """,
            (actor,),
        )

    result = verify_chain(actor)

    assert result["integrity"] == "failed"


def test_rate_limiting(monkeypatch):
    monkeypatch.setattr(
        protection, "LOGIN_LIMIT", 2
    )

    address = "test-" + uuid4().hex

    digest = hashlib.sha256(
        address.encode()
    ).hexdigest()

    key = f"stratum:rate:login:{digest}"

    try:
        assert protection.check_rate(
            "login", address
        )[0] is True

        assert protection.check_rate(
            "login", address
        )[0] is True

        assert protection.check_rate(
            "login", address
        )[0] is False

    finally:
        protection.redis_client.delete(key)


def test_account_overview(account):
    client, headers, login, actor = account

    response = client.get(
        "/api/v1/account/overview",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["repositories"] == 0
    assert data["pipelines"] == 0
    assert data["releases"] == 0
    assert data["active_deployments"] == 0
    assert data["pipeline_success_rate"] is None


def test_authenticated_cache_protection(account):
    client, headers, login, actor = account

    response = client.get(
        "/api/v1/account/sessions",
        headers=headers,
    )

    assert response.headers["cache-control"] == (
        "private, no-store"
    )
