"""Tests for foundational models, error envelopes, CORS, and settings."""

import json

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.main import create_app
from app.models import AuditEvent, Role, User


def test_cors_allows_configured_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health/live",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_blocks_unconfigured_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health/live",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers


def test_unknown_route_uses_standard_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["status"] == "error"
    assert body["data"] is None
    assert body["error"]["code"] == "HTTP_404"
    assert body["meta"]["request_id"]


def test_app_error_handler_serializes_standard_envelope() -> None:
    app = create_app(Settings(environment="test", log_level="WARNING"))

    @app.get("/api/v1/_test_app_error")
    async def raise_app_error() -> None:
        raise AppError(
            message="Invalid workflow transition",
            code="INVALID_TRANSITION",
            status_code=409,
            details={"from": "open", "to": "merged"},
        )

    with TestClient(app) as test_client:
        response = test_client.get("/api/v1/_test_app_error")
    assert response.status_code == 409
    body = response.json()
    assert body["status"] == "error"
    assert body["error"]["code"] == "INVALID_TRANSITION"
    assert body["error"]["details"] == {"from": "open", "to": "merged"}


def test_settings_parses_comma_separated_cors_origins() -> None:
    cfg = Settings(backend_cors_origins="http://localhost:5173, https://app.example.com")
    assert cfg.backend_cors_origins == ["http://localhost:5173", "https://app.example.com"]


def test_foundational_models_persist_role_user_and_audit_event(db_session: Session) -> None:
    role = Role(name="engineer", description="Engineering contributor")
    db_session.add(role)
    db_session.flush()

    user = User(
        email="engineer@resolveai.local",
        display_name="Test Engineer",
        role_id=role.id,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    audit = AuditEvent(
        actor_id=user.id,
        action="system.initialized",
        entity_type="system",
        entity_id="phase-0",
        details_json=json.dumps({"phase": 0}),
        request_id="req-123",
    )
    db_session.add(audit)
    db_session.commit()

    saved_user = db_session.query(User).filter_by(email="engineer@resolveai.local").one()
    assert saved_user.role.name == "engineer"
    saved_audit = db_session.query(AuditEvent).filter_by(action="system.initialized").one()
    assert saved_audit.actor_id == saved_user.id
