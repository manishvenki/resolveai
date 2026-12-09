"""MongoDB Atlas adapter powered by PyMongo's native AsyncMongoClient."""

from __future__ import annotations

import logging
import time
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.db.base import DatabaseClient, DatabaseHealth

logger = logging.getLogger(__name__)


class MongoDatabaseManager(DatabaseClient):
    """Manages the PyMongo AsyncMongoClient lifecycle and database handle."""

    DRIVER_NAME = "pymongo.AsyncMongoClient"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: AsyncMongoClient[dict[str, Any]] | None = None
        self._database: AsyncDatabase[dict[str, Any]] | None = None
        self._ping_succeeded: bool = False

    @property
    def database(self) -> AsyncDatabase[dict[str, Any]]:
        """Return the active async database handle, raising if not connected."""
        if self._database is None:
            raise RuntimeError("MongoDB client is not connected.")
        return self._database

    @property
    def is_connected(self) -> bool:
        """Return True when an AsyncMongoClient instance is initialized."""
        return self._client is not None

    @property
    def is_ready(self) -> bool:
        """Return True only when AsyncMongoClient is initialized and ping succeeded."""
        return self._client is not None and self._ping_succeeded

    async def connect(self) -> None:
        """Initialize AsyncMongoClient when MONGODB_URI is configured."""
        if not self._settings.is_mongodb_configured:
            if self._settings.mongodb_required_on_startup:
                raise RuntimeError(
                    "MONGODB_URI is required when MONGODB_REQUIRED_ON_STARTUP is enabled."
                )
            logger.info(
                "MongoDB URI is not configured; skipping database pool initialization",
                extra={"extra_fields": {"database": self._settings.mongodb_database}},
            )
            return

        assert self._settings.mongodb_uri is not None
        uri = self._settings.mongodb_uri.get_secret_value()
        self._client = AsyncMongoClient(
            uri,
            tz_aware=True,
            connectTimeoutMS=self._settings.mongodb_connect_timeout_ms,
            serverSelectionTimeoutMS=self._settings.mongodb_server_selection_timeout_ms,
        )
        self._database = self._client[self._settings.mongodb_database]

        try:
            await self._client.admin.command("ping")
            self._ping_succeeded = True
            logger.info(
                "Connected to MongoDB Atlas",
                extra={
                    "extra_fields": {
                        "driver": self.DRIVER_NAME,
                        "database": self._settings.mongodb_database,
                    }
                },
            )
        except PyMongoError as exc:
            self._ping_succeeded = False
            logger.error(
                "MongoDB connection ping failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            if self._settings.mongodb_required_on_startup:
                await self.disconnect()
                raise

    async def disconnect(self) -> None:
        """Close the AsyncMongoClient cleanly during shutdown."""
        if self._client is not None:
            await self._client.close()
            self._client = None
            self._database = None
            self._ping_succeeded = False
            logger.info("Closed MongoDB AsyncMongoClient connection")

    async def health_check(self) -> DatabaseHealth:
        """Verify MongoDB responsiveness with a ping command."""
        if not self._settings.is_mongodb_configured:
            return DatabaseHealth(
                status="unconfigured",
                driver=self.DRIVER_NAME,
                database=self._settings.mongodb_database,
                latency_ms=None,
                detail="MONGODB_URI is not configured.",
            )

        if self._client is None:
            return DatabaseHealth(
                status="unhealthy",
                driver=self.DRIVER_NAME,
                database=self._settings.mongodb_database,
                latency_ms=None,
                detail="MongoDB client has not been initialized.",
            )

        start = time.perf_counter()
        try:
            await self._client.admin.command("ping")
            self._ping_succeeded = True
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            return DatabaseHealth(
                status="healthy",
                driver=self.DRIVER_NAME,
                database=self._settings.mongodb_database,
                latency_ms=latency_ms,
                detail="Connected",
            )
        except PyMongoError as exc:
            self._ping_succeeded = False
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            return DatabaseHealth(
                status="unhealthy",
                driver=self.DRIVER_NAME,
                database=self._settings.mongodb_database,
                latency_ms=latency_ms,
                detail=f"Database ping failed ({type(exc).__name__}).",
            )
