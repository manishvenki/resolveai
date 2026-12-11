"""Text-to-Speech synthesis and language listing endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import (
    SettingsDep,
    SpeechAndAIServiceDep,
    WorkspaceSettingsServiceDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.schemas.workspace import LanguageCapabilityPublic, TTSSynthesizeRequest

router = APIRouter(prefix="/tts", tags=["Text-to-Speech"])


@router.get(
    "/languages",
    response_model=ApiResponse[list[LanguageCapabilityPublic]],
    summary="List supported speech and AI languages with real Piper model readiness",
)
async def list_languages(
    _user: Annotated[UserRecord, Depends(require_permissions(Permission.TTS_USE))],
    settings: SettingsDep,
    settings_service: WorkspaceSettingsServiceDep,
) -> ApiResponse[list[LanguageCapabilityPublic]]:
    items = await settings_service.list_supported_languages()
    return ok(items, version=settings.app_version)


@router.post(
    "/synthesize",
    summary="Synthesize speech WAV audio using active Piper voice and saved speech settings",
)
async def synthesize_speech(
    payload: TTSSynthesizeRequest,
    user: Annotated[UserRecord, Depends(require_permissions(Permission.TTS_USE))],
    speech_service: SpeechAndAIServiceDep,
) -> Response:
    result, effective_model_id = await speech_service.synthesize_speech(
        user_id=user.id, payload=payload
    )
    return Response(
        content=result.audio_bytes,
        media_type=result.mime_type,
        headers={
            "X-Audio-Sample-Rate": str(result.sample_rate_hz),
            "X-Voice-Model": effective_model_id,
            "Content-Disposition": 'inline; filename="resolveai-speech.wav"',
        },
    )
