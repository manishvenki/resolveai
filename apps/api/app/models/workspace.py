"""Domain models and allowlists for user workspace settings and custom Piper TTS models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.core.config import Settings

VoiceModelSource = Literal["built_in", "custom"]
VoiceModelStatus = Literal["ready", "error"]
TransliterationConvention = Literal["standard", "iso", "simplified"]


@dataclass(frozen=True)
class ModelCatalogEntry:
    """Descriptor for an available external API AI/STT model."""

    id: str
    label: str
    provider_id: str
    execution_mode: Literal["external_api", "local_runtime"]
    notes: str


DEFAULT_GEMINI_MODELS: tuple[ModelCatalogEntry, ...] = (
    ModelCatalogEntry(
        id="gemini-3.5-flash-lite",
        label="Gemini 3.5 Flash Lite",
        provider_id="gemini",
        execution_mode="external_api",
        notes="Configured low-latency Gemini model via Google Generative Language API.",
    ),
    ModelCatalogEntry(
        id="gemini-2.5-flash",
        label="Gemini 2.5 Flash",
        provider_id="gemini",
        execution_mode="external_api",
        notes="Balanced speed and reasoning quality via external Gemini API.",
    ),
    ModelCatalogEntry(
        id="gemini-2.5-flash-lite",
        label="Gemini 2.5 Flash Lite",
        provider_id="gemini",
        execution_mode="external_api",
        notes="Fast lightweight Gemini tier via external Gemini API.",
    ),
    ModelCatalogEntry(
        id="gemini-2.5-pro",
        label="Gemini 2.5 Pro",
        provider_id="gemini",
        execution_mode="external_api",
        notes="Higher-capacity reasoning model via external Gemini API.",
    ),
)

DEFAULT_GROQ_STT_MODELS: tuple[ModelCatalogEntry, ...] = (
    ModelCatalogEntry(
        id="whisper-large-v3-turbo",
        label="Whisper Large v3 Turbo",
        provider_id="groq_whisper",
        execution_mode="external_api",
        notes="Fast multilingual turn-based speech transcription via external Groq Whisper API.",
    ),
    ModelCatalogEntry(
        id="whisper-large-v3",
        label="Whisper Large v3",
        provider_id="groq_whisper",
        execution_mode="external_api",
        notes="High-accuracy multilingual turn-based transcription via external Groq Whisper API.",
    ),
)


def list_allowed_gemini_models(settings: Settings) -> list[ModelCatalogEntry]:
    """Return selectable Gemini models ensuring configured default is always included."""
    entries = list(DEFAULT_GEMINI_MODELS)
    if all(entry.id != settings.gemini_model for entry in entries):
        entries.insert(
            0,
            ModelCatalogEntry(
                id=settings.gemini_model,
                label=settings.gemini_model,
                provider_id="gemini",
                execution_mode="external_api",
                notes="Configured environment default via external Gemini API.",
            ),
        )
    return entries


def list_allowed_stt_models(settings: Settings) -> list[ModelCatalogEntry]:
    """Return selectable Groq Whisper STT models ensuring configured default is included."""
    entries = list(DEFAULT_GROQ_STT_MODELS)
    if all(entry.id != settings.groq_whisper_model for entry in entries):
        entries.insert(
            0,
            ModelCatalogEntry(
                id=settings.groq_whisper_model,
                label=settings.groq_whisper_model,
                provider_id="groq_whisper",
                execution_mode="external_api",
                notes="Configured environment default via external Groq Whisper API.",
            ),
        )
    return entries


@dataclass
class UserSettingsRecord:
    """Per-user persisted configuration across all five ResolveAI modules."""

    user_id: str
    default_tts_language: str
    default_tts_model_id: str | None
    speaking_rate: float
    volume: float
    sentence_silence: float
    normalize_audio: bool
    auto_play_audio: bool
    stt_model: str
    stt_default_language: str | None
    stt_auto_detect_language: bool
    translation_model: str
    translation_temperature: float
    translation_source_language: str | None
    translation_target_language: str
    qa_model: str
    qa_temperature: float
    qa_max_tokens: int
    updated_at: datetime
    translation_auto_translate: bool = False
    translation_auto_speak: bool = False
    translation_auto_detect_source: bool = True
    translation_transliteration_enabled: bool = True
    translation_transliteration_system: TransliterationConvention = "standard"


@dataclass
class CustomVoiceModelRecord:
    """Persisted metadata for a user-uploaded custom Piper ONNX voice model."""

    id: str
    user_id: str
    model_identifier: str
    name: str
    voice_name: str
    language_code: str
    description: str | None
    onnx_path: str
    config_path: str
    onnx_size_bytes: int
    sample_rate_hz: int | None
    num_speakers: int | None
    status: VoiceModelStatus
    validation_error: str | None
    created_at: datetime
    updated_at: datetime


def build_default_settings(user_id: str, settings: Settings) -> UserSettingsRecord:
    """Create initial per-user defaults aligned with configured environment models."""
    return UserSettingsRecord(
        user_id=user_id,
        default_tts_language="en",
        default_tts_model_id=None,
        speaking_rate=1.0,
        volume=1.0,
        sentence_silence=0.0,
        normalize_audio=True,
        auto_play_audio=True,
        stt_model=settings.groq_whisper_model,
        stt_default_language="en",
        stt_auto_detect_language=True,
        translation_model=settings.gemini_model,
        translation_temperature=0.2,
        translation_source_language=None,
        translation_target_language="hi",
        translation_auto_translate=False,
        translation_auto_speak=False,
        translation_auto_detect_source=True,
        translation_transliteration_enabled=True,
        translation_transliteration_system="standard",
        qa_model=settings.gemini_model,
        qa_temperature=0.3,
        qa_max_tokens=1024,
        updated_at=datetime.now(UTC),
    )
