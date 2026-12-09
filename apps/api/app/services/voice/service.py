"""Voice orchestration: audio validation, STT transcription, TTS synthesis & languages."""

from __future__ import annotations

import asyncio
import io
import wave

from app.core.config import Settings
from app.core.exceptions import ValidationAppError
from app.schemas.voice_ai import (
    LanguageCapabilityPublic,
    SynthesizeSpeechRequest,
    TranscriptionPayload,
)
from app.services.ai.base import SynthesisRequest, SynthesisResult, TranscriptionRequest
from app.services.ai.providers import PiperTTSProvider
from app.services.ai.registry import AIProviderRegistry
from app.services.voice.languages import LANGUAGE_CATALOG, normalize_language_code

ALLOWED_AUDIO_MIME_TYPES: frozenset[str] = frozenset(
    {
        "audio/webm",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/mpeg",
        "audio/mp3",
        "audio/ogg",
        "audio/mp4",
        "audio/m4a",
        "audio/flac",
        "video/webm",  # Chrome MediaRecorder may tag audio-only webm containers as video/webm
    }
)


class VoiceService:
    """Validates audio payloads and delegates to registered STT/TTS providers cleanly."""

    def __init__(self, settings: Settings, registry: AIProviderRegistry) -> None:
        self._settings = settings
        self._registry = registry

    async def get_supported_languages(self) -> list[LanguageCapabilityPublic]:
        """Report honest runtime STT/LLM/TTS capabilities per enabled language."""
        llm_health = await self._registry.llm.check_readiness()
        stt_health = await self._registry.stt.check_readiness()
        tts_provider = self._registry.tts
        if isinstance(tts_provider, PiperTTSProvider):
            installed_tts = set(await asyncio.to_thread(tts_provider.available_languages))
        else:
            tts_health = await tts_provider.check_readiness()
            installed_tts = (
                set(self._settings.voice_supported_languages)
                if tts_health.status == "healthy"
                else set()
            )

        capabilities: list[LanguageCapabilityPublic] = []
        for raw_code in self._settings.voice_supported_languages:
            code = normalize_language_code(raw_code)
            if not code or code not in LANGUAGE_CATALOG:
                continue
            cfg = LANGUAGE_CATALOG[code]
            tts_ok = code in installed_tts
            capabilities.append(
                LanguageCapabilityPublic(
                    code=cfg.code,
                    name=cfg.name,
                    native_name=cfg.native_name,
                    bcp47_tag=cfg.bcp47_tag,
                    stt_supported=stt_health.status == "healthy",
                    llm_supported=llm_health.status == "healthy",
                    tts_supported=tts_ok,
                    tts_voice_id=cfg.piper_voice_id if tts_ok else None,
                    notes=(
                        None
                        if tts_ok
                        else f"Piper voice '{cfg.piper_voice_id}' not installed; text/STT active."
                    ),
                )
            )
        return capabilities

    def validate_audio_upload(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        filename: str,
    ) -> float | None:
        """Validate non-empty audio, size limit, MIME type, and WAV duration limits."""
        if not audio_bytes:
            raise ValidationAppError("Uploaded audio recording is empty.")

        max_bytes = self._settings.voice_max_audio_size_mb * 1024 * 1024
        if len(audio_bytes) > max_bytes:
            limit_mb = self._settings.voice_max_audio_size_mb
            raise ValidationAppError(
                f"Audio recording exceeds maximum allowed size of {limit_mb} MB."
            )

        clean_mime = mime_type.split(";", 1)[0].strip().lower()
        if clean_mime not in ALLOWED_AUDIO_MIME_TYPES:
            raise ValidationAppError(f"Unsupported audio MIME type '{clean_mime}'.")

        # Validate duration deterministically for PCM WAV uploads
        if clean_mime in {"audio/wav", "audio/x-wav", "audio/wave"} or filename.lower().endswith(
            ".wav"
        ):
            try:
                with wave.open(io.BytesIO(audio_bytes), "rb") as reader:
                    rate = reader.getframerate()
                    frames = reader.getnframes()
                    duration = (frames / float(rate)) if rate > 0 else 0.0
            except (wave.Error, EOFError) as exc:
                raise ValidationAppError("Invalid or corrupted WAV audio payload.") from exc

            if duration <= 0.15:
                raise ValidationAppError("Audio recording is too short or silent.")
            max_sec = self._settings.voice_max_duration_seconds
            if duration > max_sec:
                raise ValidationAppError(
                    f"Audio duration exceeds maximum {max_sec} seconds."
                )
            return round(duration, 2)

        return None

    async def transcribe_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        filename: str,
        language_hint: str | None = None,
    ) -> TranscriptionPayload:
        """Validate audio and transcribe via registered STTProvider (turn-based)."""
        measured_duration = self.validate_audio_upload(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
            filename=filename,
        )
        normalized_hint = normalize_language_code(language_hint)
        clean_mime = mime_type.split(";", 1)[0].strip().lower()
        result = await self._registry.stt.transcribe(
            TranscriptionRequest(
                audio_bytes=audio_bytes,
                filename=filename or "recording.webm",
                mime_type=clean_mime,
                language_hint=normalized_hint,
            )
        )

        if not result.text.strip():
            raise ValidationAppError(
                "No recognizable speech was detected. Please speak clearly and try again."
            )

        duration = result.duration_seconds or measured_duration
        max_sec = self._settings.voice_max_duration_seconds
        if duration is not None and duration > max_sec:
            raise ValidationAppError(
                f"Audio duration exceeds maximum {max_sec} seconds."
            )

        return TranscriptionPayload(
            provider_id=result.provider_id,
            text=result.text.strip(),
            detected_language=result.detected_language,
            duration_seconds=duration,
            confidence=result.confidence,
            mode="turn_based",
        )

    async def synthesize_speech(self, payload: SynthesizeSpeechRequest) -> SynthesisResult:
        """Synthesize spoken audio using available Piper TTS models."""
        return await self._registry.tts.synthesize(
            SynthesisRequest(
                text=payload.text.strip(),
                language_code=payload.language,
                voice_id=payload.voice_id,
            )
        )
