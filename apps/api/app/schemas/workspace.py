"""Pydantic v2 request and response schemas for TTS, STT, Translation, Q&A, and Settings."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.workspace import (
    TransliterationConvention,
    VoiceModelSource,
    VoiceModelStatus,
)
from app.services.ai.base import ProviderHealth

CUSTOM_MODEL_ID_REGEX = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")


class LanguageCapabilityPublic(BaseModel):
    """Language support metadata returned to clients."""

    code: str
    name: str
    native_name: str
    bcp47_tag: str
    stt_supported: bool
    llm_supported: bool
    tts_supported: bool
    tts_voice_id: str | None
    notes: str | None = None


class TTSModelPublic(BaseModel):
    """Unified descriptor for both built-in and user-installed Piper voice models."""

    id: str
    model_identifier: str
    name: str
    voice_name: str
    language_code: str
    language_name: str = ""
    engine: Literal["piper_onnx"] = "piper_onnx"
    source: VoiceModelSource
    status: VoiceModelStatus
    description: str | None = None
    sample_rate_hz: int | None = None
    num_speakers: int | None = None
    onnx_size_bytes: int | None = None
    is_active: bool = False
    validation_error: str | None = None
    created_at: datetime | None = None


class SpeechEngineCapabilities(BaseModel):
    """Honest runtime capabilities of the Piper ONNX speech engine."""

    engine: Literal["piper_onnx"] = "piper_onnx"
    supports_speaking_rate: bool = True
    speaking_rate_min: float = 0.5
    speaking_rate_max: float = 2.0
    supports_pitch: bool = False
    pitch_note: str = "Pitch shifting is not supported natively by Piper ONNX synthesis."
    supports_volume: bool = True
    volume_min: float = 0.1
    volume_max: float = 2.0
    supports_tone_style: bool = False
    tone_note: str = (
        "Expressive voice tones and styles are not supported by standard "
        "single-speaker Piper models."
    )
    supports_sentence_silence: bool = True
    sentence_silence_min: float = 0.0
    sentence_silence_max: float = 1.5
    supports_normalize_audio: bool = True


class AIModelDescriptor(BaseModel):
    """Selectable LLM or STT model descriptor."""

    id: str
    label: str
    provider_id: str
    execution_mode: Literal["external_api", "local_runtime"]
    notes: str


class UserSettingsPublic(BaseModel):
    """Public view of user configuration persisted in MongoDB."""

    default_tts_language: str
    default_tts_model_id: str | None = None
    speaking_rate: float
    volume: float
    sentence_silence: float
    normalize_audio: bool
    auto_play_audio: bool
    audio_output_format: Literal["wav"] = "wav"
    stt_provider: str = "groq_whisper"
    stt_model: str
    stt_default_language: str | None = None
    stt_auto_detect_language: bool
    translation_provider: str = "gemini"
    translation_model: str
    translation_temperature: float
    translation_source_language: str | None = None
    translation_target_language: str
    translation_auto_translate: bool = False
    translation_auto_speak: bool = False
    translation_auto_detect_source: bool = True
    translation_transliteration_enabled: bool = True
    translation_transliteration_system: TransliterationConvention = "standard"
    qa_provider: str = "gemini"
    qa_model: str
    qa_temperature: float
    qa_max_tokens: int
    updated_at: datetime


class UpdateUserSettingsRequest(BaseModel):
    """Validated partial settings update payload."""

    default_tts_language: str | None = None
    default_tts_model_id: str | None = None
    speaking_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    volume: float | None = Field(default=None, ge=0.1, le=2.0)
    sentence_silence: float | None = Field(default=None, ge=0.0, le=1.5)
    normalize_audio: bool | None = None
    auto_play_audio: bool | None = None
    stt_model: str | None = None
    stt_default_language: str | None = None
    stt_auto_detect_language: bool | None = None
    translation_model: str | None = None
    translation_temperature: float | None = Field(default=None, ge=0.0, le=1.0)
    translation_source_language: str | None = None
    translation_target_language: str | None = None
    translation_auto_translate: bool | None = None
    translation_auto_speak: bool | None = None
    translation_auto_detect_source: bool | None = None
    translation_transliteration_enabled: bool | None = None
    translation_transliteration_system: TransliterationConvention | None = None
    qa_model: str | None = None
    qa_temperature: float | None = Field(default=None, ge=0.0, le=1.5)
    qa_max_tokens: int | None = Field(default=None, ge=128, le=4096)


class TranslationLanguageDescriptor(BaseModel):
    """Language descriptor exposed for Gemini translation selectors."""

    code: str
    name: str
    native_name: str
    tts_supported: bool = False


class SettingsWorkspacePayload(BaseModel):
    """Complete hydrated payload returned to the Settings UI."""

    settings: UserSettingsPublic
    capabilities: SpeechEngineCapabilities
    languages: list[LanguageCapabilityPublic]
    translation_languages: list[TranslationLanguageDescriptor]
    tts_models: list[TTSModelPublic]
    stt_models: list[AIModelDescriptor]
    llm_models: list[AIModelDescriptor]
    provider_readiness: dict[str, ProviderHealth]


class TTSSynthesizeRequest(BaseModel):
    """Request payload for POST /api/v1/tts/synthesize."""

    text: str = Field(min_length=1, max_length=5000)
    language_code: str | None = None
    model_id: str | None = None
    speaking_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    volume: float | None = Field(default=None, ge=0.1, le=2.0)
    sentence_silence: float | None = Field(default=None, ge=0.0, le=1.5)
    normalize_audio: bool | None = None

    @field_validator("text")
    @classmethod
    def clean_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Text to synthesize cannot be empty.")
        return cleaned


class TranscriptionPayload(BaseModel):
    """Response payload for POST /api/v1/stt/transcribe."""

    provider_id: str
    model: str
    text: str
    detected_language: str | None = None
    duration_seconds: float | None = None
    confidence: float | None = None
    mode: Literal["external_api_turn_based"] = "external_api_turn_based"


class TranslateRequest(BaseModel):
    """Request payload for POST /api/v1/translate."""

    text: str = Field(min_length=1, max_length=8000)
    source_language: str | None = None
    target_language: str = Field(min_length=2, max_length=16)
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=1.0)
    include_transliteration: bool | None = None
    transliteration_system: TransliterationConvention | None = None

    @field_validator("text")
    @classmethod
    def clean_source_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Text to translate cannot be empty.")
        return cleaned


class TranslateResponsePayload(BaseModel):
    """Response payload for POST /api/v1/translate."""

    provider_id: str
    model: str
    source_language: str
    target_language: str
    original_text: str
    translated_text: str
    transliteration: str | None = None
    transliteration_system: str | None = None
    transliteration_available: bool = False
    transliteration_note: str | None = None


class QAHistoryMessage(BaseModel):
    """Single message turn supplied as Q&A follow-up context."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class EnglishQARequest(BaseModel):
    """Request payload for POST /api/v1/qa/ask."""

    question: str = Field(min_length=1, max_length=4000)
    history: list[QAHistoryMessage] = Field(default_factory=list, max_length=20)
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=1.5)
    max_tokens: int | None = Field(default=None, ge=128, le=4096)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question cannot be empty.")
        return cleaned


class EnglishQAResponsePayload(BaseModel):
    """Response payload for POST /api/v1/qa/ask."""

    provider_id: str
    model: str
    question: str
    answer: str
    finish_reason: str | None = None
