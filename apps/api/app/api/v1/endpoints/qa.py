"""English Questions & Answers conversational endpoint powered by Gemini."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import SettingsDep, SpeechAndAIServiceDep, require_permissions
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.schemas.workspace import EnglishQARequest, EnglishQAResponsePayload

router = APIRouter(prefix="/qa", tags=["English Q&A"])


@router.post(
    "/ask",
    response_model=ApiResponse[EnglishQAResponsePayload],
    summary="Ask an English question with multi-turn follow-up context via Gemini API",
)
async def ask_english_qa(
    payload: EnglishQARequest,
    user: Annotated[UserRecord, Depends(require_permissions(Permission.QA_USE))],
    settings: SettingsDep,
    speech_service: SpeechAndAIServiceDep,
) -> ApiResponse[EnglishQAResponsePayload]:
    result = await speech_service.ask_english_qa(user_id=user.id, payload=payload)
    return ok(result, version=settings.app_version)
