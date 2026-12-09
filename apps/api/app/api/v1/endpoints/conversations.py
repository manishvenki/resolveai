"""Authenticated conversation endpoints for multilingual AI turns and voice turn uploads."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status

from app.api.dependencies import (
    ConversationServiceDep,
    RateLimiterDep,
    SettingsDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.models.voice_ai import ConversationStatus
from app.schemas.voice_ai import (
    ConversationDetailPayload,
    ConversationPublic,
    ConversationTurnPayload,
    CreateConversationRequest,
    PaginatedConversationsPayload,
    SendMessageRequest,
    VoiceTurnPayload,
)

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.post(
    "",
    response_model=ApiResponse[ConversationDetailPayload],
    status_code=status.HTTP_201_CREATED,
    summary="Start a new multilingual support conversation",
)
async def create_conversation(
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
    "",
    response_model=ApiResponse[PaginatedConversationsPayload],
    summary="List paginated support conversations with ownership enforcement",
)
async def list_conversations(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    conversation_service: ConversationServiceDep,
    scope_all: Annotated[bool, Query()] = False,
    conv_status: Annotated[ConversationStatus | None, Query(alias="status")] = None,
    language: Annotated[str | None, Query(max_length=16)] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 15,
) -> ApiResponse[PaginatedConversationsPayload]:
    payload = await conversation_service.list_conversations(
        actor=actor,
        scope_all=scope_all,
        status=conv_status,
        language=language,
        page=page,
        page_size=page_size,
    )
    return ok(payload, version=settings.app_version)


@router.get(
    "/{conversation_id}",
    response_model=ApiResponse[ConversationDetailPayload],
    summary="Get conversation transcript, issue resolution status, and escalation state",
)
async def get_conversation(
    conversation_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    conversation_service: ConversationServiceDep,
) -> ApiResponse[ConversationDetailPayload]:
    detail = await conversation_service.get_conversation_detail(
        actor=actor,
        conversation_id=conversation_id,
    )
    return ok(detail, version=settings.app_version)


@router.post(
    "/{conversation_id}/messages",
    response_model=ApiResponse[ConversationTurnPayload],
    summary="Send a customer message or transcript turn for RAG + Gemini resolution",
)
async def send_message(
    conversation_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_WRITE))],
    settings: SettingsDep,
    conversation_service: ConversationServiceDep,
    rate_limiter: RateLimiterDep,
    payload: SendMessageRequest,
) -> ApiResponse[ConversationTurnPayload]:
    await rate_limiter.enforce(
        scope="conversation_turn",
        request=request,
        identifier=actor.id,
        max_requests=settings.voice_rate_limit_max_requests,
    )
    result = await conversation_service.process_turn(
        actor=actor,
        conversation_id=conversation_id,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(result, version=settings.app_version)


@router.post(
    "/{conversation_id}/voice-turn",
    response_model=ApiResponse[VoiceTurnPayload],
    summary="Upload audio turn -> Groq Whisper STT -> RAG + Gemini resolution response",
)
async def send_voice_turn(
    conversation_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_WRITE))],
    settings: SettingsDep,
    conversation_service: ConversationServiceDep,
    rate_limiter: RateLimiterDep,
    file: Annotated[UploadFile, File()],
    language: Annotated[str | None, Form()] = None,
) -> ApiResponse[VoiceTurnPayload]:
    await rate_limiter.enforce(
        scope="voice_turn",
        request=request,
        identifier=actor.id,
        max_requests=settings.voice_rate_limit_max_requests,
    )
    raw_bytes = await file.read()
    result = await conversation_service.process_voice_turn(
        actor=actor,
        conversation_id=conversation_id,
        audio_bytes=raw_bytes,
        mime_type=file.content_type or "audio/webm",
        filename=file.filename or "recording.webm",
        language_hint=language,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(result, version=settings.app_version)


@router.post(
    "/{conversation_id}/end",
    response_model=ApiResponse[ConversationPublic],
    summary="End an active support conversation",
)
async def end_conversation(
    conversation_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_WRITE))],
    settings: SettingsDep,
    conversation_service: ConversationServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ConversationPublic]:
    result = await conversation_service.end_conversation(
        actor=actor,
        conversation_id=conversation_id,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(result, version=settings.app_version)
