"""Tests for MongoDB PyMongo Async database manager lifecycle and health checks."""

from __future__ import annotations

import pytest
from app.core.config import Settings
from app.db.mongodb import MongoDatabaseManager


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
