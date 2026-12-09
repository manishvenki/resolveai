"""Voice endpoints: supported languages, STT transcription, TTS synthesis & sessions."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import Response

from app.api.dependencies import (
    ConversationServiceDep,
    RateLimiterDep,
    SettingsDep,
    VoiceServiceDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.schemas.voice_ai import (
    ConversationDetailPayload,
    CreateConversationRequest,
    LanguageCapabilityPublic,
    SynthesizeSpeechRequest,
    TranscriptionPayload,
)

router = APIRouter(prefix="/voice", tags=["Voice Intelligence"])


@router.get(
    "/languages",
    response_model=ApiResponse[list[LanguageCapabilityPublic]],
    summary="List enabled languages with runtime STT, LLM, and Piper TTS availability",
)
async def list_supported_languages(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    voice_service: VoiceServiceDep,
) -> ApiResponse[list[LanguageCapabilityPublic]]:
    languages = await voice_service.get_supported_languages()
    return ok(languages, version=settings.app_version)


@router.post(
    "/transcribe",
    response_model=ApiResponse[TranscriptionPayload],
    summary="Transcribe an uploaded audio turn via configured STTProvider (turn-based)",
)
async def transcribe_audio(
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_WRITE))],
    settings: SettingsDep,
    voice_service: VoiceServiceDep,
    rate_limiter: RateLimiterDep,
    file: Annotated[UploadFile, File()],
    language: Annotated[str | None, Form()] = None,
) -> ApiResponse[TranscriptionPayload]:
    await rate_limiter.enforce(
        scope="voice_stt",
        request=request,
        identifier=actor.id,
        max_requests=settings.voice_rate_limit_max_requests,
    )
    raw_bytes = await file.read()
    payload = await voice_service.transcribe_audio(
        audio_bytes=raw_bytes,
        mime_type=file.content_type or "audio/webm",
        filename=file.filename or "recording.webm",
        language_hint=language,
    )
    return ok(payload, version=settings.app_version)


@router.post(
    "/synthesize",
    summary="Synthesize speech audio (WAV) using available local Piper voice models",
)
async def synthesize_speech(
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    voice_service: VoiceServiceDep,
    rate_limiter: RateLimiterDep,
    payload: SynthesizeSpeechRequest,
) -> Response:
    await rate_limiter.enforce(
        scope="voice_tts",
        request=request,
        identifier=actor.id,
        max_requests=settings.voice_rate_limit_max_requests,
    )
    result = await voice_service.synthesize_speech(payload)
    return Response(
        content=result.audio_bytes,
        media_type=result.mime_type,
        headers={
            "X-TTS-Provider": result.provider_id,
            "X-Sample-Rate": str(result.sample_rate_hz),
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/sessions",
    response_model=ApiResponse[ConversationDetailPayload],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new voice support conversation session",
)
async def create_voice_session(
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_WRITE))],
    settings: SettingsDep,
    conversation_service: ConversationServiceDep,
    rate_limiter: RateLimiterDep,
    payload: CreateConversationRequest,
) -> ApiResponse[ConversationDetailPayload]:
    detail = await conversation_service.start_conversation(
        actor=actor,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(detail, version=settings.app_version)


@router.get(
    "/sessions/{session_id}",
    response_model=ApiResponse[ConversationDetailPayload],
    summary="Retrieve an active or completed voice support session by conversation ID",
)
async def get_voice_session(
    session_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    conversation_service: ConversationServiceDep,
) -> ApiResponse[ConversationDetailPayload]:
    detail = await conversation_service.get_conversation_detail(
        actor=actor,
        conversation_id=session_id,
    )
    return ok(detail, version=settings.app_version)
