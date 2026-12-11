"""Provider-independent AI service contracts for LLM, STT, and TTS pipelines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Literal

from pydantic import BaseModel, Field

ProviderCategory = Literal["llm", "stt", "tts"]
ProviderHealthState = Literal["healthy", "configured", "degraded", "unhealthy", "unconfigured"]


class ProviderHealth(BaseModel):
    """Readiness status reported by a configured AI provider."""

    provider_id: str
    category: ProviderCategory
    status: ProviderHealthState
    detail: str
    verified: bool = False


class LLMMessage(BaseModel):
    """Normalized chat message passed to any LLMProvider implementation."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str


class LLMRequest(BaseModel):
    """Normalized inference request independent of vendor SDK payloads."""

    messages: list[LLMMessage] = Field(min_length=1)
    model: str | None = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=32768)
    language_code: str = Field(default="en")
    response_mime_type: Literal["text/plain", "application/json"] = Field(default="text/plain")


class LLMResponse(BaseModel):
    """Normalized inference response returned by any LLMProvider."""

    provider_id: str
    model: str
    content: str
    finish_reason: str | None = None


class TranscriptionRequest(BaseModel):
    """Normalized speech-to-text request."""

    audio_bytes: bytes = Field(min_length=1)
    filename: str = Field(default="audio.webm")
    mime_type: str = Field(default="audio/webm")
    language_hint: str | None = None
    model: str | None = None


class TranscriptionResult(BaseModel):
    """Normalized speech-to-text transcript output."""

    provider_id: str
    model: str | None = None
    text: str
    detected_language: str | None = None
    duration_seconds: float | None = Field(default=None, ge=0.0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class SynthesisRequest(BaseModel):
    """Normalized text-to-speech synthesis request."""

    text: str = Field(min_length=1, max_length=5000)
    voice_id: str | None = None
    language_code: str = Field(default="en")
    sample_rate_hz: int = Field(default=22050, ge=8000, le=48000)
    speaking_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    volume: float = Field(default=1.0, ge=0.1, le=2.0)
    sentence_silence: float = Field(default=0.0, ge=0.0, le=2.0)
    normalize_audio: bool = True
    model_path_override: str | None = None
    config_path_override: str | None = None


class SynthesisResult(BaseModel):
    """Normalized text-to-speech audio output."""

    provider_id: str
    audio_bytes: bytes
    mime_type: str = "audio/wav"
    sample_rate_hz: int
    voice_id: str | None = None


class AIProviderBase(ABC):
    """Common readiness contract implemented by all AI provider adapters."""

    provider_id: str
    category: ProviderCategory

    @abstractmethod
    async def check_readiness(self) -> ProviderHealth:
        """Report lightweight configuration & local binary readiness for execution."""

    async def verify_live(self) -> ProviderHealth:
        """Perform an active connectivity/execution probe (defaults to readiness check)."""
        return await self.check_readiness()


class LLMProvider(AIProviderBase):
    """Abstract interface for reasoning & response generation providers."""

    category: ProviderCategory = "llm"

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Execute a single-turn or multi-turn completion."""

    @abstractmethod
    def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """Stream incremental token chunks for low-latency voice responses."""


class STTProvider(AIProviderBase):
    """Abstract interface for speech-to-text transcription providers."""

    category: ProviderCategory = "stt"

    @abstractmethod
    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        """Transcribe an audio payload into normalized text and detected language."""


class TTSProvider(AIProviderBase):
    """Abstract interface for text-to-speech synthesis providers."""

    category: ProviderCategory = "tts"

    @abstractmethod
    async def synthesize(self, request: SynthesisRequest) -> SynthesisResult:
        """Synthesize spoken audio bytes from normalized text."""
