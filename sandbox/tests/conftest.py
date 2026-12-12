"""Isolated fixtures for sandbox collection_app tests."""

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from sandbox.collection_app.api import create_sandbox_app
from sandbox.collection_app.database import init_and_seed_sandbox


@pytest.fixture()
def sandbox_workspace(tmp_path: Path) -> Path:
    init_and_seed_sandbox(tmp_path, reset=True)
    return tmp_path


@pytest.fixture()
def sandbox_client(sandbox_workspace: Path) -> Generator[TestClient, None, None]:
    app = create_sandbox_app(sandbox_workspace)
    with TestClient(app) as client:
        yield client
