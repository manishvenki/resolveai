"""Tests for MongoDB PyMongo Async database manager lifecycle and health checks."""

from __future__ import annotations

import pytest
from app.core.config import Settings
from app.db.mongodb import MongoDatabaseManager
from app.main import create_app
from fastapi.testclient import TestClient
from pymongo.errors import OperationFailure


async def test_unconfigured_mongodb_reports_unconfigured() -> None:
    manager = MongoDatabaseManager(Settings(_env_file=None, auth_enabled=False, mongodb_uri=None))
    await manager.connect()
    health = await manager.health_check()

    assert manager.is_connected is False
    assert health.status == "unconfigured"
    assert health.driver == "pymongo.AsyncMongoClient"
    await manager.disconnect()


async def test_required_mongodb_raises_when_missing() -> None:
    manager = MongoDatabaseManager(
        Settings(
            _env_file=None,
            auth_enabled=False,
            mongodb_uri=None,
            mongodb_required_on_startup=True,
        )
    )
    with pytest.raises(RuntimeError, match="MONGODB_URI is required"):
        await manager.connect()


async def test_failed_ping_marks_manager_not_ready_and_lifespan_survives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        auth_enabled=True,
        auth_access_token_secret="test-access-secret-key-at-least-32-chars-long-001",
        auth_refresh_token_secret="test-refresh-secret-key-at-least-32-chars-long-002",
        mongodb_uri="mongodb://127.0.0.1:27017/resolveai_test",
        mongodb_required_on_startup=False,
    )

    class _FailingAdmin:
        async def command(self, _cmd: str) -> dict[str, object]:
            raise OperationFailure("bad auth : authentication failed")

    class _FailingDb:
        def __getitem__(self, _col: str) -> object:
            return object()

    class _FailingClient:
        admin = _FailingAdmin()

        def __getitem__(self, _name: str) -> _FailingDb:
            return _FailingDb()

        async def close(self) -> None:
            return None

    monkeypatch.setattr("app.db.mongodb.AsyncMongoClient", lambda *_a, **_kw: _FailingClient())

    app = create_app(settings=settings)
    with TestClient(app) as client:
        assert app.state.db_manager.is_connected is True
        assert app.state.db_manager.is_ready is False
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        assert res.json()["data"]["status"] == "degraded"
        assert res.json()["data"]["dependencies"]["database"]["status"] == "unhealthy"
