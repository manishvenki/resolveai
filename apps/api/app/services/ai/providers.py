"""Stage 1 adapter skeletons for Gemini, Groq Whisper, and Piper TTS.

These adapters enforce strict provider-independent interfaces and report real
configuration readiness. Live inference calls are deferred to Stage 2.
"""

from __future__ import annotations

import asyncio
import importlib.util
from collections.abc import AsyncIterator
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import ModuleNotImplementedError
from app.services.ai.base import (
    LLMProvider,
    LLMRequest,
    LLMResponse,
    ProviderHealth,
    STTProvider,
    SynthesisRequest,
    SynthesisResult,
    TranscriptionRequest,
    TranscriptionResult,
    TTSProvider,
)


class GeminiLLMProvider(LLMProvider):
    """Gemini reasoning adapter boundary (Stage 2 inference implementation)."""

    provider_id = "gemini"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def check_readiness(self) -> ProviderHealth:
        if self._settings.gemini_api_key is None:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail="GEMINI_API_KEY is not configured (Stage 2 integration).",
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="healthy",
            detail=f"Configured for model '{self._settings.gemini_model}'.",
        )

    async def generate(self, request: LLMRequest) -> LLMResponse:
        raise ModuleNotImplementedError("gemini_llm", "Stage 2")

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        raise ModuleNotImplementedError("gemini_llm_stream", "Stage 2")
        yield ""  # pragma: no cover


class GroqWhisperSTTProvider(STTProvider):
    """Groq Whisper transcription adapter boundary (Stage 2 inference implementation)."""

    provider_id = "groq_whisper"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def check_readiness(self) -> ProviderHealth:
        if self._settings.groq_api_key is None:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail="GROQ_API_KEY is not configured (Stage 2 integration).",
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="healthy",
            detail=f"Configured for model '{self._settings.groq_whisper_model}'.",
        )

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        raise ModuleNotImplementedError("groq_whisper_stt", "Stage 2")


class PiperTTSProvider(TTSProvider):
    """Local Piper neural TTS adapter boundary (Stage 2 synthesis implementation)."""

    provider_id = "piper_tts"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def check_readiness(self) -> ProviderHealth:
        piper_installed = importlib.util.find_spec("piper") is not None
        model_path = Path(self._settings.piper_voice_model_path)
        if not piper_installed:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail="Piper TTS runtime package is not installed in this environment.",
            )
        model_exists = await asyncio.to_thread(model_path.exists)
        if not model_exists:
            return ProviderHealth(
                provider_id=self.provider_id,
                category=self.category,
                status="unconfigured",
                detail=(
                    "Piper voice model not present at "
                    f"'{self._settings.piper_voice_model_path}'."
                ),
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            category=self.category,
            status="healthy",
            detail=f"Piper runtime and voice model '{model_path.name}' ready.",
        )

    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        raise ModuleNotImplementedError("piper_tts", "Stage 2")
