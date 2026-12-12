"""Tests for liveness and readiness health endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.api.v1.health import get_db_engine
from app.core.config import Settings
from app.main import create_app


def test_liveness_returns_alive(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "success"
    assert body["error"] is None
    assert body["data"]["status"] == "alive"
    assert body["data"]["service"] == "ResolveAI"
    assert body["data"]["environment"] == "test"
    assert body["meta"]["request_id"]
    assert response.headers.get("X-Request-ID") == body["meta"]["request_id"]


def test_readiness_verifies_real_database_connection(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "success"
    assert body["error"] is None
    assert body["data"]["status"] == "ready"
    assert body["data"]["database"]["connected"] is True
    assert body["data"]["database"]["dialect"] == "sqlite"
    assert body["data"]["database"]["latency_ms"] >= 0.0
    assert body["data"]["database"]["error"] is None


def test_readiness_returns_503_when_database_fails() -> None:
    # Unreachable driver/path using invalid sqlite directory path
    bad_engine = create_engine("sqlite:///Z:/nonexistent_dir_resolveai_check/missing.db")
    test_settings = Settings(environment="test", log_level="WARNING")
    app = create_app(custom_settings=test_settings)
    app.dependency_overrides[get_db_engine] = lambda: bad_engine

    try:
        with TestClient(app) as failing_client:
            response = failing_client.get("/api/v1/health/ready")
        assert response.status_code == 503
        body = response.json()
        assert body["status"] == "error"
        assert body["data"] is None
        assert body["error"]["code"] == "DATABASE_UNAVAILABLE"
        assert body["error"]["details"]["status"] == "not_ready"
        assert body["error"]["details"]["database"]["connected"] is False
        assert body["error"]["details"]["database"]["error"] is not None
    finally:
        bad_engine.dispose()
