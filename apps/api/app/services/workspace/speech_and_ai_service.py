"""Orchestration service for TTS, STT, Language Translation, and English Q&A modules."""

from __future__ import annotations

import re

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, ValidationAppError
from app.models.workspace import list_allowed_gemini_models, list_allowed_stt_models
from app.schemas.workspace import (
    EnglishQARequest,
    EnglishQAResponsePayload,
    TranscriptionPayload,
    TranslateRequest,
    TranslateResponsePayload,
    TTSSynthesizeRequest,
)
from app.services.ai.base import (
    LLMMessage,
    LLMRequest,
    SynthesisRequest,
    SynthesisResult,
    TranscriptionRequest,
)
from app.services.ai.providers import parse_llm_json_object
from app.services.ai.registry import AIProviderRegistry
from app.services.voice.languages import (
    LANGUAGE_CATALOG,
    TRANSLATION_LANGUAGES,
    normalize_language_code,
    normalize_translation_language,
)
from app.services.voice.service import VoiceService
from app.services.workspace.custom_models_service import CustomVoiceModelService
from app.services.workspace.settings_service import WorkspaceSettingsService

LATIN_SCRIPT_LANGUAGES: frozenset[str] = frozenset(
    {"en", "fr", "es", "de", "it", "pt", "nl", "tr"}
)
_LATIN_LETTER_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]")
_NON_LATIN_SCRIPT_RE = re.compile(
    r"[\u0400-\u04FF\u0600-\u06FF\u0900-\u0D7F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]"
)


def _is_valid_latin_transliteration(value: str | None) -> bool:
    """Confirm transliteration uses Latin letters cleanly without unromanized target script."""
    if not value:
        return False
    cleaned = value.strip()
    if not cleaned:
        return False
    if _NON_LATIN_SCRIPT_RE.search(cleaned):
        return False
    return bool(_LATIN_LETTER_RE.search(cleaned))


class SpeechAndAIService:
    """Executes all four interactive AI/speech modules using persisted user preferences."""

    def __init__(
        self,
        settings: Settings,
        ai_registry: AIProviderRegistry,
        settings_service: WorkspaceSettingsService,
        custom_models_service: CustomVoiceModelService,
    ) -> None:
        self._settings = settings
        self._ai_registry = ai_registry
        self._settings_service = settings_service
        self._custom_models = custom_models_service

    async def synthesize_speech(
        self, *, user_id: str, payload: TTSSynthesizeRequest
    ) -> tuple[SynthesisResult, str]:
        user_cfg = await self._settings_service.get_or_create_record(user_id)

        lang_raw = payload.language_code or user_cfg.default_tts_language
        language_code = normalize_language_code(lang_raw)
        if language_code is None:
            raise ValidationAppError(
                f"Unsupported language '{lang_raw}'. Supported: {', '.join(LANGUAGE_CATALOG)}."
            )

        (
            voice_id,
            model_path_override,
            config_path_override,
            effective_model_id,
        ) = await self._custom_models.resolve_model_paths_for_synthesis(
            user_id=user_id,
            requested_model_id=payload.model_id,
            requested_language=language_code,
            saved_default_model_id=user_cfg.default_tts_model_id,
            saved_default_language=user_cfg.default_tts_language,
        )

        speaking_rate = (
            payload.speaking_rate if payload.speaking_rate is not None else user_cfg.speaking_rate
        )
        volume = payload.volume if payload.volume is not None else user_cfg.volume
        sentence_silence = (
            payload.sentence_silence
            if payload.sentence_silence is not None
            else user_cfg.sentence_silence
        )
        normalize_audio = (
            payload.normalize_audio
            if payload.normalize_audio is not None
            else user_cfg.normalize_audio
        )

        result = await self._ai_registry.tts.synthesize(
            SynthesisRequest(
                text=payload.text,
                voice_id=voice_id,
                language_code=language_code,
                speaking_rate=speaking_rate,
                volume=volume,
                sentence_silence=sentence_silence,
                normalize_audio=normalize_audio,
                model_path_override=model_path_override,
                config_path_override=config_path_override,
            )
        )
        return result, effective_model_id

    async def transcribe_speech(
        self,
        *,
        user_id: str,
        audio_bytes: bytes,
        filename: str,
        content_type: str | None,
        language_hint: str | None,
        model_override: str | None,
    ) -> TranscriptionPayload:
        user_cfg = await self._settings_service.get_or_create_record(user_id)
        clean_mime = (content_type or "audio/webm").split(";", 1)[0].strip().lower()
        measured_duration = VoiceService(self._settings, self._ai_registry).validate_audio_upload(
            audio_bytes=audio_bytes,
            mime_type=clean_mime,
            filename=filename or "audio.webm",
        )

        selected_model = (model_override or "").strip() or user_cfg.stt_model
        allowed_stt_ids = {m.id for m in list_allowed_stt_models(self._settings)}
        if selected_model not in allowed_stt_ids:
            allowed_list = ", ".join(sorted(allowed_stt_ids))
            raise ValidationAppError(
                f"Unsupported STT model '{selected_model}'. Allowed: {allowed_list}."
            )

        effective_lang: str | None = None
        if language_hint and language_hint.strip().lower() not in {"", "auto"}:
            normalized = normalize_language_code(language_hint)
            if normalized is None:
                raise ValidationAppError(f"Unsupported language hint '{language_hint}'.")
            effective_lang = normalized
        elif not user_cfg.stt_auto_detect_language and user_cfg.stt_default_language:
            effective_lang = user_cfg.stt_default_language

        result = await self._ai_registry.stt.transcribe(
            TranscriptionRequest(
                audio_bytes=audio_bytes,
                filename=filename or "audio.webm",
                mime_type=clean_mime,
                language_hint=effective_lang,
                model=selected_model,
            )
        )

        return TranscriptionPayload(
            provider_id=result.provider_id,
            model=result.model or selected_model,
            text=result.text,
            detected_language=result.detected_language,
            duration_seconds=result.duration_seconds or measured_duration,
            confidence=result.confidence,
            mode="external_api_turn_based",
        )

    async def translate_text(
        self, *, user_id: str, payload: TranslateRequest
    ) -> TranslateResponsePayload:
        user_cfg = await self._settings_service.get_or_create_record(user_id)

        target_cfg = normalize_translation_language(payload.target_language)
        if target_cfg is None:
            raise ValidationAppError(
                f"Unsupported target language '{payload.target_language}'. "
                f"Supported: {', '.join(TRANSLATION_LANGUAGES)}."
            )
        target_code = target_cfg.code

        source_cfg = None
        if payload.source_language and payload.source_language.strip().lower() not in {"", "auto"}:
            source_cfg = normalize_translation_language(payload.source_language)
            if source_cfg is None:
                raise ValidationAppError(
                    f"Unsupported source language '{payload.source_language}'."
                )
        source_code = source_cfg.code if source_cfg is not None else None

        selected_model = (payload.model or "").strip() or user_cfg.translation_model
        allowed_llm_ids = {m.id for m in list_allowed_gemini_models(self._settings)}
        if selected_model not in allowed_llm_ids:
            raise ValidationAppError(
                f"Unsupported translation model '{selected_model}'. "
                f"Allowed: {', '.join(sorted(allowed_llm_ids))}."
            )

        temperature = (
            payload.temperature
            if payload.temperature is not None
            else user_cfg.translation_temperature
        )
        include_translit = (
            payload.include_transliteration
            if payload.include_transliteration is not None
            else user_cfg.translation_transliteration_enabled
        )
        translit_style = (
            payload.transliteration_system or user_cfg.translation_transliteration_system
        )
        target_is_latin = target_code in LATIN_SCRIPT_LANGUAGES
        request_translit = include_translit and not target_is_latin

        source_instruction = (
            f"from {source_cfg.name} ({source_cfg.code}) "
            if source_cfg is not None
            else "automatically detecting the source language "
        )
        style_guidance = {
            "standard": (
                "natural phonetic Latin spelling readable by English speakers "
                "(e.g. 'आप कैसे हैं?' -> 'Aap kaise hain?', 'お元気ですか？' -> 'Ogenki desu ka?')"
            ),
            "iso": (
                "scholarly ISO/standard romanization preserving exact phoneme distinctions "
                "(e.g. ISO 15919 / Hepburn / Revised Romanization)"
            ),
            "simplified": (
                "plain ASCII Latin letters without diacritical marks "
                "using natural syllable pronunciation"
            ),
        }.get(translit_style, "natural phonetic Latin spelling")

        if request_translit:
            translit_rules = (
                f"- Also produce 'transliteration': the phonetic pronunciation of "
                f"'translated_text' written in Latin/English characters using {style_guidance}.\n"
                "- CRITICAL: 'transliteration' MUST pronounce the translated_text in the "
                "target language — NEVER return an English translation as transliteration.\n"
                "- Set 'transliteration_system' to the convention used (or null if unavailable).\n"
            )
            schema_example = (
                '{"detected_source_language": "<2-letter code>", '
                '"translated_text": "<translation in target native script>", '
                '"transliteration": "<phonetic Latin script or null>", '
                '"transliteration_system": "<convention name or null>"}'
            )
        else:
            translit_rules = (
                "- Set 'transliteration' to null and 'transliteration_system' to null.\n"
            )
            schema_example = (
                '{"detected_source_language": "<2-letter code>", '
                '"translated_text": "<translation in target native script>", '
                '"transliteration": null, '
                '"transliteration_system": null}'
            )

        system_prompt = (
            "You are a precise multilingual translator and phonetic romanization assistant.\n"
            f"Translate the user's text {source_instruction}"
            f"into {target_cfg.name} ({target_cfg.native_name}, "
            f"language code '{target_cfg.code}').\n"
            "Rules:\n"
            "- Write 'translated_text' strictly in the target language's native script.\n"
            "- Preserve proper nouns, product codes, URLs, numbers, and technical IDs cleanly.\n"
            "- Do NOT answer questions or add commentary; translate strictly.\n"
            f"{translit_rules}"
            f"- Respond ONLY with a valid JSON object matching: {schema_example}."
        )

        llm_response = await self._ai_registry.llm.generate(
            LLMRequest(
                messages=[
                    LLMMessage(role="system", content=system_prompt),
                    LLMMessage(role="user", content=payload.text),
                ],
                model=selected_model,
                temperature=temperature,
                max_tokens=2048,
                language_code=target_code,
                response_mime_type="application/json",
            )
        )

        try:
            parsed = parse_llm_json_object(llm_response.content)
        except ValueError as exc:
            raise ServiceUnavailableError(
                "Translation provider returned an invalid structured response."
            ) from exc

        translated_text = str(parsed.get("translated_text", "")).strip()
        if not translated_text:
            raise ServiceUnavailableError(
                "Translation provider returned an empty translated_text field."
            )

        detected_src = source_code or "auto"
        raw_src = parsed.get("detected_source_language")
        if source_code is None and isinstance(raw_src, str) and raw_src.strip():
            norm_src = normalize_translation_language(raw_src)
            detected_src = norm_src.code if norm_src else raw_src.strip().lower()[:16]

        transliteration: str | None = None
        translit_system: str | None = None
        translit_available = False
        translit_note: str | None = None

        if not include_translit:
            translit_note = "Transliteration is disabled in your settings."
        elif target_is_latin:
            translit_system = "latin_native"
            translit_note = "Target language already uses the Latin alphabet."
        else:
            raw_translit = parsed.get("transliteration")
            translit_candidate = str(raw_translit).strip() if isinstance(raw_translit, str) else ""
            raw_sys = parsed.get("transliteration_system")
            if _is_valid_latin_transliteration(translit_candidate):
                transliteration = translit_candidate
                translit_system = (
                    str(raw_sys).strip()[:80]
                    if isinstance(raw_sys, str) and raw_sys.strip()
                    else translit_style
                )
                translit_available = True
            else:
                translit_note = "Reliable Latin transliteration is unavailable for this output."

        return TranslateResponsePayload(
            provider_id=llm_response.provider_id,
            model=llm_response.model,
            source_language=detected_src,
            target_language=target_code,
            original_text=payload.text,
            translated_text=translated_text,
            transliteration=transliteration,
            transliteration_system=translit_system,
            transliteration_available=translit_available,
            transliteration_note=translit_note,
        )

    async def ask_english_qa(
        self, *, user_id: str, payload: EnglishQARequest
    ) -> EnglishQAResponsePayload:
        user_cfg = await self._settings_service.get_or_create_record(user_id)

        selected_model = (payload.model or "").strip() or user_cfg.qa_model
        allowed_llm_ids = {m.id for m in list_allowed_gemini_models(self._settings)}
        if selected_model not in allowed_llm_ids:
            raise ValidationAppError(
                f"Unsupported Q&A model '{selected_model}'. "
                f"Allowed: {', '.join(sorted(allowed_llm_ids))}."
            )

        temperature = (
            payload.temperature if payload.temperature is not None else user_cfg.qa_temperature
        )
        max_tokens = (
            payload.max_tokens if payload.max_tokens is not None else user_cfg.qa_max_tokens
        )

        messages: list[LLMMessage] = [
            LLMMessage(
                role="system",
                content=(
                    "You are ResolveAI's English Questions & Answers assistant.\n"
                    "Provide clear, structured, helpful, and accurate answers in English.\n"
                    "Maintain context across follow-up questions.\n"
                    "If information is unknown or depends on unverified external facts, "
                    "state that honestly instead of fabricating."
                ),
            )
        ]
        for turn in payload.history[-12:]:
            messages.append(LLMMessage(role=turn.role, content=turn.content))
        messages.append(LLMMessage(role="user", content=payload.question))

        llm_response = await self._ai_registry.llm.generate(
            LLMRequest(
                messages=messages,
                model=selected_model,
                temperature=temperature,
                max_tokens=max_tokens,
                language_code="en",
                response_mime_type="text/plain",
            )
        )

        return EnglishQAResponsePayload(
            provider_id=llm_response.provider_id,
            model=llm_response.model,
            question=payload.question,
            answer=llm_response.content,
            finish_reason=llm_response.finish_reason,
        )
