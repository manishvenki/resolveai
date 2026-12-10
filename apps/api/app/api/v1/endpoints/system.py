"""System metadata and authorized live provider verification endpoints."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import AiRegistryDep, SettingsDep, require_permissions
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.services.ai.base import ProviderHealth

router = APIRouter(prefix="/system", tags=["System"])

ModuleReadiness = Literal["active"]


class PlatformModuleDescriptor(BaseModel):
    """Describes an active platform capability module in ResolveAI."""

    id: str
    name: str
    route_prefix: str
    readiness: ModuleReadiness
    description: str


class SystemArchitecturePayload(BaseModel):
    """Exposes authoritative platform metadata and active module catalog."""

    product: str
    tagline: str
    api_version: str
    environment: str
    platform_status: str
    websocket_ready: bool
    database_driver: str
    modules: list[PlatformModuleDescriptor]


PLATFORM_MODULES: list[PlatformModuleDescriptor] = [
    PlatformModuleDescriptor(
        id="auth",
        name="Authentication & Access",
        route_prefix="/api/v1/auth",
        readiness="active",
        description="Argon2id credentials, Google OAuth, rotating refresh sessions, and RBAC.",
    ),
    PlatformModuleDescriptor(
        id="voice",
        name="Multilingual Voice Support",
        route_prefix="/api/v1/voice",
        readiness="active",
        description=(
            "Turn-based Groq Whisper STT and localized neural Piper TTS across 6 languages."
        ),
    ),
    PlatformModuleDescriptor(
        id="conversations",
        name="AI Conversation Engine",
        route_prefix="/api/v1/conversations",
        readiness="active",
        description=(
            "Gemini structured reasoning, multilingual history, and realtime WebSocket events."
        ),
    ),
    PlatformModuleDescriptor(
        id="knowledge",
        name="Knowledge Base & RAG",
        route_prefix="/api/v1/knowledge",
        readiness="active",
        description=(
            "Published troubleshooting runbooks, text search, and grounded citation context."
        ),
    ),
    PlatformModuleDescriptor(
        id="resolution",
        name="Issue Resolution & Escalations",
        route_prefix="/api/v1/issues",
        readiness="active",
        description=(
            "Autonomous resolution workflows, customer confirmations, and human escalations."
        ),
    ),
    PlatformModuleDescriptor(
        id="tickets",
        name="Human Agent Ticket Queue",
        route_prefix="/api/v1/tickets",
        readiness="active",
        description=(
            "Support ticket lifecycle, atomic claim/assignment, handoff lock & internal notes."
        ),
    ),
    PlatformModuleDescriptor(
        id="operations",
        name="Supervisor Operations & SLAs",
        route_prefix="/api/v1/ops",
        readiness="active",
        description=(
            "Elapsed-time UTC SLA targets, agent presence/workload & persistent notifications."
        ),
    ),
    PlatformModuleDescriptor(
        id="analytics",
        name="Operational & AI Analytics",
        route_prefix="/api/v1/ops/analytics",
        readiness="active",
        description=(
            "Server-aggregated resolution, SLA, escalation metrics and sanitized CSV export."
        ),
    ),
]


@router.get(
    "/modules",
    response_model=ApiResponse[SystemArchitecturePayload],
    summary="List active platform capabilities",
)
async def list_platform_modules(
    settings: SettingsDep,
) -> ApiResponse[SystemArchitecturePayload]:
    """Return active ResolveAI service capabilities without obsolete stage placeholders."""
    payload = SystemArchitecturePayload(
        product="ResolveAI",
        tagline="Intelligent Voice Support & Autonomous Issue Resolution",
        api_version=settings.app_version,
        environment=settings.app_env,
        platform_status="operational",
        websocket_ready=True,
        database_driver="pymongo.AsyncMongoClient",
        modules=PLATFORM_MODULES,
    )
    return ok(payload, version=settings.app_version)


@router.post(
    "/verify-providers",
    response_model=ApiResponse[dict[str, ProviderHealth]],
    summary="Actively verify live Gemini, Groq Whisper & Piper TTS readiness",
)
async def verify_ai_providers_live(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.SYSTEM_READ))],
    settings: SettingsDep,
    ai_registry: AiRegistryDep,
) -> ApiResponse[dict[str, ProviderHealth]]:
    """Run live provider connectivity and local synthesis checks (supervisor/admin only)."""
    results = await ai_registry.verify_all_live()
    return ok(results, version=settings.app_version)
