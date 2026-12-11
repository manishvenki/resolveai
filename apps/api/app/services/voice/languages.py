"""Centralized multilingual configuration mapped to verified AI/TTS capabilities."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SupportedLanguageConfig:
    """Verified metadata and provider voice mapping for an enabled Piper TTS language."""

    code: str
    name: str
    native_name: str
    bcp47_tag: str
    piper_voice_id: str
    whisper_aliases: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TranslationLanguageConfig:
    """Metadata for languages supported by Gemini translation (beyond Piper TTS voices)."""

    code: str
    name: str
    native_name: str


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

TRANSLATION_LANGUAGES: dict[str, TranslationLanguageConfig] = {
    "en": TranslationLanguageConfig(code="en", name="English", native_name="English"),
    "hi": TranslationLanguageConfig(code="hi", name="Hindi", native_name="हिन्दी"),
    "ta": TranslationLanguageConfig(code="ta", name="Tamil", native_name="தமிழ்"),
    "kn": TranslationLanguageConfig(code="kn", name="Kannada", native_name="ಕನ್ನಡ"),
    "ml": TranslationLanguageConfig(code="ml", name="Malayalam", native_name="മലയാളം"),
    "te": TranslationLanguageConfig(code="te", name="Telugu", native_name="తెలుగు"),
    "fr": TranslationLanguageConfig(code="fr", name="French", native_name="Français"),
    "es": TranslationLanguageConfig(code="es", name="Spanish", native_name="Español"),
    "de": TranslationLanguageConfig(code="de", name="German", native_name="Deutsch"),
    "it": TranslationLanguageConfig(code="it", name="Italian", native_name="Italiano"),
    "pt": TranslationLanguageConfig(code="pt", name="Portuguese", native_name="Português"),
    "nl": TranslationLanguageConfig(code="nl", name="Dutch", native_name="Nederlands"),
    "ru": TranslationLanguageConfig(code="ru", name="Russian", native_name="Русский"),
    "ar": TranslationLanguageConfig(code="ar", name="Arabic", native_name="العربية"),
    "ja": TranslationLanguageConfig(code="ja", name="Japanese", native_name="日本語"),
    "ko": TranslationLanguageConfig(code="ko", name="Korean", native_name="한국어"),
    "zh": TranslationLanguageConfig(code="zh", name="Chinese", native_name="中文"),
    "tr": TranslationLanguageConfig(code="tr", name="Turkish", native_name="Türkçe"),
    "bn": TranslationLanguageConfig(code="bn", name="Bengali", native_name="বাংলা"),
    "mr": TranslationLanguageConfig(code="mr", name="Marathi", native_name="मराठी"),
    "gu": TranslationLanguageConfig(code="gu", name="Gujarati", native_name="ગુજરાતી"),
    "pa": TranslationLanguageConfig(code="pa", name="Punjabi", native_name="ਪੰਜਾਬੀ"),
    "ur": TranslationLanguageConfig(code="ur", name="Urdu", native_name="اردو"),
}


def normalize_language_code(raw_code: str | None) -> str | None:
    """Normalize ISO-639-1 code, BCP-47 tag, or Whisper language name to Piper TTS catalog code."""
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


def normalize_translation_language(raw_code: str | None) -> TranslationLanguageConfig | None:
    """Normalize a code or name against the expanded Gemini translation language catalog."""
    if not raw_code:
        return None
    cleaned = raw_code.strip().lower().replace("_", "-")
    base = cleaned.split("-", 1)[0]
    if base in TRANSLATION_LANGUAGES:
        return TRANSLATION_LANGUAGES[base]
    for cfg in TRANSLATION_LANGUAGES.values():
        if cleaned == cfg.name.lower() or cleaned == cfg.native_name.lower():
            return cfg
    return None
