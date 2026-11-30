from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_platform_identity():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["platform"] == "STRATUM"


def test_liveness():
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_infrastructure_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "operational"
    assert data["services"]["postgresql"] is True
    assert data["services"]["redis"] is True


def test_degraded_database(monkeypatch):
    monkeypatch.setattr("main.database_ready", lambda: False)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
