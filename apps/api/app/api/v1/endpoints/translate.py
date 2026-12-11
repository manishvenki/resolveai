"""Language Translation endpoint powered by configurable Gemini models."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import SettingsDep, SpeechAndAIServiceDep, require_permissions
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.schemas.workspace import TranslateRequest, TranslateResponsePayload

router = APIRouter(prefix="/translate", tags=["Language Translation"])


@router.post(
    "",
    response_model=ApiResponse[TranslateResponsePayload],
    summary="Translate text across supported languages via external Gemini API",
)
async def translate_text(
    payload: TranslateRequest,
    user: Annotated[UserRecord, Depends(require_permissions(Permission.TRANSLATE_USE))],
    settings: SettingsDep,
    speech_service: SpeechAndAIServiceDep,
) -> ApiResponse[TranslateResponsePayload]:
    result = await speech_service.translate_text(user_id=user.id, payload=payload)
    return ok(result, version=settings.app_version)
