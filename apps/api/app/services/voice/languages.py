"""Centralized multilingual configuration mapped to verified AI/TTS capabilities."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SupportedLanguageConfig:
    """Verified metadata and provider voice mapping for an enabled language."""

    code: str
    name: str
    native_name: str
    bcp47_tag: str
    piper_voice_id: str
    whisper_aliases: tuple[str, ...]


LANGUAGE_CATALOG: dict[str, SupportedLanguageConfig] = {
    "en": SupportedLanguageConfig(
        code="en",
        name="English",
        native_name="English",
        bcp47_tag="en-US",
        piper_voice_id="en_US-lessac-medium",
        whisper_aliases=("en", "english"),
    ),
    "hi": SupportedLanguageConfig(
        code="hi",
        name="Hindi",
        native_name="हिन्दी",
        bcp47_tag="hi-IN",
        piper_voice_id="hi_IN-rohan-medium",
        whisper_aliases=("hi", "hindi"),
    ),
    "ta": SupportedLanguageConfig(
        code="ta",
        name="Tamil",
        native_name="தமிழ்",
        bcp47_tag="ta-IN",
        piper_voice_id="ta_IN-google-medium",
        whisper_aliases=("ta", "tamil"),
    ),
    "kn": SupportedLanguageConfig(
        code="kn",
        name="Kannada",
        native_name="ಕನ್ನಡ",
        bcp47_tag="kn-IN",
        piper_voice_id="kn_IN-google-medium",
        whisper_aliases=("kn", "kannada"),
    ),
    "ml": SupportedLanguageConfig(
        code="ml",
        name="Malayalam",
        native_name="മലയാളം",
        bcp47_tag="ml-IN",
        piper_voice_id="ml_IN-meera-medium",
        whisper_aliases=("ml", "malayalam"),
    ),
    "te": SupportedLanguageConfig(
        code="te",
        name="Telugu",
        native_name="తెలుగు",
        bcp47_tag="te-IN",
        piper_voice_id="te_IN-maya-medium",
        whisper_aliases=("te", "telugu"),
    ),
}


def normalize_language_code(raw_code: str | None) -> str | None:
    """Normalize ISO-639-1 code, BCP-47 tag, or Whisper language name to catalog code."""
    if not raw_code:
        return None
    cleaned = raw_code.strip().lower().replace("_", "-")
    base = cleaned.split("-", 1)[0]
    if base in LANGUAGE_CATALOG:
        return base
    for code, cfg in LANGUAGE_CATALOG.items():
        if cleaned in cfg.whisper_aliases:
            return code
    return None
