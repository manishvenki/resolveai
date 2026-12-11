"""Speech-to-Text transcription endpoint backed by Groq Whisper."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.dependencies import SettingsDep, SpeechAndAIServiceDep, require_permissions
from app.core.exceptions import ValidationAppError
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.schemas.workspace import TranscriptionPayload

router = APIRouter(prefix="/stt", tags=["Speech-to-Text"])


async def _read_limited_audio(upload: UploadFile, max_mb: int) -> bytes:
    """Read uploaded audio incrementally to cap memory usage cleanly."""
    max_bytes = max_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(512 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValidationAppError(
                f"Audio recording exceeds maximum allowed size of {max_mb} MB."
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/transcribe",
    response_model=ApiResponse[TranscriptionPayload],
    summary="Transcribe uploaded or recorded audio using external Groq Whisper API",
)
async def transcribe_audio(
    user: Annotated[UserRecord, Depends(require_permissions(Permission.STT_USE))],
    settings: SettingsDep,
    speech_service: SpeechAndAIServiceDep,
    audio: Annotated[UploadFile, File(...)],
    language: Annotated[str | None, Form()] = None,
    model: Annotated[str | None, Form()] = None,
) -> ApiResponse[TranscriptionPayload]:
    audio_bytes = await _read_limited_audio(audio, settings.voice_max_audio_size_mb)
    payload = await speech_service.transcribe_speech(
        user_id=user.id,
        audio_bytes=audio_bytes,
        filename=audio.filename or "audio.webm",
        content_type=audio.content_type,
        language_hint=language,
        model_override=model,
    )
    return ok(payload, version=settings.app_version)
