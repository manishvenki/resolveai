"""Health and readiness endpoints."""

from __future__ import annotations

import time
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.api.dependencies import AiRegistryDep, DbManagerDep, SettingsDep
from app.core.responses import ApiResponse, ok
from app.services.ai.base import ProviderHealth

router = APIRouter(tags=["Health"])

OverallStatus = Literal["healthy", "degraded", "unhealthy"]


class DependencyStatusPayload(BaseModel):
    """Status summary for external dependencies."""

    status: str
    latency_ms: float | None = None
    detail: str | None = None


class HealthDependencies(BaseModel):
    """Grouped dependency readiness details."""

    database: DependencyStatusPayload
    ai_providers: dict[str, ProviderHealth]


class HealthPayload(BaseModel):
    """Health check response payload."""

    service: str
    environment: str
    version: str
    status: OverallStatus
    uptime_seconds: float
    dependencies: HealthDependencies


@router.get(
    "/health",
    response_model=ApiResponse[HealthPayload],
    summary="Service health and dependency readiness",
)
async def health_check(
    request: Request,
    settings: SettingsDep,
    db_manager: DbManagerDep,
    ai_registry: AiRegistryDep,
) -> ApiResponse[HealthPayload]:
    """Return application liveness, database connectivity, and AI provider readiness."""
    started_at: float = getattr(request.app.state, "started_at", time.monotonic())
    uptime_seconds = round(max(0.0, time.monotonic() - started_at), 2)

    db_health = await db_manager.health_check()
    ai_health = await ai_registry.check_all()

    overall_status: OverallStatus = "healthy"
    if db_health.status == "unhealthy":
        overall_status = "degraded"

    payload = HealthPayload(
        service=settings.app_name,
        environment=settings.app_env,
        version=settings.app_version,
        status=overall_status,
        uptime_seconds=uptime_seconds,
        dependencies=HealthDependencies(
            database=DependencyStatusPayload(
                status=db_health.status,
                latency_ms=db_health.latency_ms,
                detail=db_health.detail,
            ),
            ai_providers=ai_health,
        ),
    )
    return ok(payload, version=settings.app_version)
