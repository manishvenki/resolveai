"""Abstract database client interfaces and health reporting models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel

DatabaseState = Literal["healthy", "degraded", "unhealthy", "unconfigured"]


class DatabaseHealth(BaseModel):
    """Health snapshot for the configured database backend."""

    status: DatabaseState
    driver: str
    database: str
    latency_ms: float | None = None
    detail: str | None = None


class DatabaseClient(ABC):
    """Abstract lifecycle and health interface for asynchronous database adapters."""

    @abstractmethod
    async def connect(self) -> None:
        """Initialize the underlying client pool and verify connectivity if required."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Close the underlying client pool cleanly."""

    @abstractmethod
    async def health_check(self) -> DatabaseHealth:
        """Run a lightweight connectivity check and return structured status."""
