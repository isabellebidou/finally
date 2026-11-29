"""Pytest configuration. Async tests run via asyncio_mode = "auto" (pyproject.toml)."""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def db_env(tmp_path, monkeypatch):
    """Point DB_PATH at a fresh temp file and force the simulator."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    return path


@pytest.fixture
def client(db_env):
    """TestClient on a fresh app with a temp DB and the real simulator running."""
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
