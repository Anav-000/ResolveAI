"""Shared pytest fixtures for ResolveAI Phase 0 tests."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.health import get_db_engine
from app.core.config import Settings
from app.core.database import create_db_engine
from app.main import create_app
from app.models import Base


@pytest.fixture()
def test_engine(tmp_path: Path) -> Generator[Engine, None, None]:
    """Create an isolated temporary SQLite database with foundational schema."""
    db_file = tmp_path / "test_resolveai.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session bound to the isolated test database."""
    TestingSession = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


def auth_headers(
    client: TestClient,
    email: str = "pm-lead@resolveai.local",
    password: str | None = None,
) -> dict[str, str]:
    """Authenticate cleanly via the real login endpoint and return Bearer headers."""
    pw = password if password is not None else Settings().demo_account_password
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": pw},
    )
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    token = res.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def client(test_engine: Engine) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test database."""
    test_settings = Settings(
        app_name="ResolveAI",
        app_version="0.1.0",
        environment="test",
        log_level="WARNING",
        backend_cors_origins=["http://localhost:5173"],
    )
    app = create_app(custom_settings=test_settings)
    app.dependency_overrides[get_db_engine] = lambda: test_engine
    with TestClient(app) as test_client:
        yield test_client
