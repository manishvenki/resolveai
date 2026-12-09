"""Distributed database-backed rate limiter for sensitive authentication endpoints."""

from __future__ import annotations

from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import RateLimitError
from app.db.repositories.auth_repository import AuthRepository
from app.models.user import utc_now


class RateLimiterService:
    """Enforces fixed-window rate limits backed by MongoDB (with test-only in-memory adapter)."""

    def __init__(self, settings: Settings, repository: AuthRepository) -> None:
        self._settings = settings
        self._repository = repository

    @staticmethod
    def client_ip(request: Request) -> str:
        """Extract client IP while handling reverse-proxy forwarded headers conservatively."""
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip[:64]
        if request.client and request.client.host:
            return request.client.host[:64]
        return "unknown"

    async def enforce(
        self,
        *,
        scope: str,
        request: Request,
        identifier: str | None = None,
        max_requests: int | None = None,
    ) -> None:
        """Check and increment request budget, raising RateLimitError (429) when exceeded."""
        if not self._settings.rate_limit_enabled:
            return

        ip = self.client_ip(request)
        limit = max_requests or self._settings.rate_limit_sensitive_max_requests
        key = f"{scope}:{ip}"
        if identifier:
            key = f"{key}:{identifier.strip().lower()}"

        allowed, _ = await self._repository.check_and_increment_rate_limit(
            key=key,
            limit=limit,
            window_seconds=self._settings.rate_limit_window_seconds,
            now=utc_now(),
        )
        if not allowed:
            raise RateLimitError()
