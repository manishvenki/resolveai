"""System architecture metadata endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.dependencies import SettingsDep
from app.core.responses import ApiResponse, ok

router = APIRouter(prefix="/system", tags=["System"])

ModuleReadiness = Literal["foundation", "active", "planned_stage_2", "planned_stage_3"]


class PlatformModuleDescriptor(BaseModel):
    """Describes an architectural domain boundary in ResolveAI."""

    id: str
    name: str
    route_prefix: str
    readiness: ModuleReadiness
    description: str


class SystemArchitecturePayload(BaseModel):
    """Exposes authentic platform foundation metadata without mock operational metrics."""

    product: str
    tagline: str
    api_version: str
    stage: str
    websocket_ready: bool
    database_driver: str
    modules: list[PlatformModuleDescriptor]


PLATFORM_MODULES: list[PlatformModuleDescriptor] = [
    PlatformModuleDescriptor(
        id="auth",
        name="Authentication & Access",
        route_prefix="/api/v1/auth",
        readiness="active",
        description="Argon2id authentication, Google OAuth, rotating refresh sessions, and RBAC.",
    ),
    PlatformModuleDescriptor(
        id="calls",
        name="Voice Call Sessions",
        route_prefix="/api/v1/calls",
        readiness="planned_stage_2",
        description="Real-time WebSocket voice streaming and call lifecycle orchestration.",
    ),
    PlatformModuleDescriptor(
        id="translation",
        name="Multilingual Translation",
        route_prefix="/api/v1/translation",
        readiness="planned_stage_2",
        description="Low-latency speech transcription, translation, and neural TTS synthesis.",
    ),
    PlatformModuleDescriptor(
        id="agents",
        name="AI Agents",
        route_prefix="/api/v1/agents",
        readiness="planned_stage_2",
        description="Autonomous support reasoning pipelines and escalation guardrails.",
    ),
    PlatformModuleDescriptor(
        id="resolution",
        name="Issue Resolution Engine",
        route_prefix="/api/v1/resolution",
        readiness="planned_stage_3",
        description="Deterministic action execution, verification loops, and audit trails.",
    ),
    PlatformModuleDescriptor(
        id="customers",
        name="Customer Directory",
        route_prefix="/api/v1/customers",
        readiness="planned_stage_2",
        description="Customer profiles, locale preferences, and support context.",
    ),
    PlatformModuleDescriptor(
        id="tickets",
        name="Support Tickets",
        route_prefix="/api/v1/tickets",
        readiness="planned_stage_2",
        description="Structured incident tracking, priority routing, and handoff state.",
    ),
    PlatformModuleDescriptor(
        id="knowledge",
        name="Knowledge Base",
        route_prefix="/api/v1/knowledge",
        readiness="planned_stage_3",
        description="Indexed runbooks, policy retrieval, and grounded citation sources.",
    ),
    PlatformModuleDescriptor(
        id="analytics",
        name="Telemetry & Analytics",
        route_prefix="/api/v1/analytics",
        readiness="planned_stage_3",
        description="Resolution performance metrics, latency percentiles, and quality audits.",
    ),
]


@router.get(
    "/modules",
    response_model=ApiResponse[SystemArchitecturePayload],
    summary="List registered platform domain boundaries",
)
async def list_platform_modules(
    settings: SettingsDep,
) -> ApiResponse[SystemArchitecturePayload]:
    """Return the architectural module boundaries and Stage readiness state."""
    payload = SystemArchitecturePayload(
        product="ResolveAI",
        tagline="Intelligent Voice Support & Autonomous Issue Resolution",
        api_version=settings.app_version,
        stage="Phase 1 / Stage 2 — Authentication & Identity",
        websocket_ready=True,
        database_driver="pymongo.AsyncMongoClient",
        modules=PLATFORM_MODULES,
    )
    return ok(payload, version=settings.app_version)
