"""User settings workspace and provider connectivity endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    AiRegistryDep,
    SettingsDep,
    WorkspaceSettingsServiceDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.schemas.workspace import (
    SettingsWorkspacePayload,
    UpdateUserSettingsRequest,
    UserSettingsPublic,
)
from app.services.ai.base import ProviderHealth

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get(
    "",
    response_model=ApiResponse[SettingsWorkspacePayload],
    summary="Fetch persisted user settings, capabilities, models, and provider readiness",
)
async def get_settings_workspace(
    user: Annotated[UserRecord, Depends(require_permissions(Permission.SETTINGS_READ))],
    settings: SettingsDep,
    settings_service: WorkspaceSettingsServiceDep,
) -> ApiResponse[SettingsWorkspacePayload]:
    payload = await settings_service.get_workspace_payload(user_id=user.id)
    return ok(payload, version=settings.app_version)


@router.put(
    "",
    response_model=ApiResponse[UserSettingsPublic],
    summary="Validate and persist updated speech, STT, and AI settings",
)
async def update_settings(
    payload: UpdateUserSettingsRequest,
    user: Annotated[UserRecord, Depends(require_permissions(Permission.SETTINGS_WRITE))],
    settings: SettingsDep,
    settings_service: WorkspaceSettingsServiceDep,
) -> ApiResponse[UserSettingsPublic]:
    updated = await settings_service.update_settings(user_id=user.id, payload=payload)
    return ok(updated, version=settings.app_version)


@router.post(
    "/reset",
    response_model=ApiResponse[UserSettingsPublic],
    summary="Reset user workspace preferences back to defaults",
)
async def reset_settings(
    user: Annotated[UserRecord, Depends(require_permissions(Permission.SETTINGS_WRITE))],
    settings: SettingsDep,
    settings_service: WorkspaceSettingsServiceDep,
) -> ApiResponse[UserSettingsPublic]:
    reset = await settings_service.reset_settings(user_id=user.id)
    return ok(reset, version=settings.app_version)


@router.post(
    "/verify-providers",
    response_model=ApiResponse[dict[str, ProviderHealth]],
    summary="Run live connectivity checks across Gemini, Groq Whisper, and Piper TTS",
)
async def verify_settings_providers(
    _user: Annotated[UserRecord, Depends(require_permissions(Permission.SETTINGS_READ))],
    settings: SettingsDep,
    ai_registry: AiRegistryDep,
) -> ApiResponse[dict[str, ProviderHealth]]:
    results = await ai_registry.verify_all_live()
    return ok(results, version=settings.app_version)
