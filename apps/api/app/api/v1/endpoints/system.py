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
    """Describes an active platform module in ResolveAI."""

    id: str
    name: str
    route_prefix: str
    readiness: ModuleReadiness
    description: str


class SystemArchitecturePayload(BaseModel):
    """Exposes authoritative ResolveAI five-module catalog and runtime metadata."""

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
        id="tts",
        name="Text-to-Speech",
        route_prefix="/api/v1/tts",
        readiness="active",
        description=(
            "Multilingual neural speech synthesis with built-in and custom Piper ONNX voice models."
        ),
    ),
    PlatformModuleDescriptor(
        id="stt",
        name="Speech-to-Text",
        route_prefix="/api/v1/stt",
        readiness="active",
        description=(
            "Audio recording and upload transcription via external Groq Whisper API with "
            "language detection."
        ),
    ),
    PlatformModuleDescriptor(
        id="translate",
        name="Language Translation",
        route_prefix="/api/v1/translate",
        readiness="active",
        description=(
            "Multilingual text translation across supported languages powered by Google Gemini API."
        ),
    ),
    PlatformModuleDescriptor(
        id="qa",
        name="English Questions & Answers",
        route_prefix="/api/v1/qa",
        readiness="active",
        description=(
            "Multi-turn English conversational Q&A powered by configurable Google Gemini models."
        ),
    ),
    PlatformModuleDescriptor(
        id="settings",
        name="Settings",
        route_prefix="/api/v1/settings",
        readiness="active",
        description=(
            "Persisted speech defaults, built-in and custom Piper voice models, STT, and AI "
            "model configuration."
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
    """Return active five-module catalog without obsolete stage placeholders."""
    payload = SystemArchitecturePayload(
        product="ResolveAI",
        tagline="Multilingual Speech, Translation, English Q&A & Custom Voice Studio",
        api_version=settings.app_version,
        environment=settings.app_env,
        platform_status="operational",
        websocket_ready=False,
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
