"""Persisted user settings management across Speech, STT, Translation, and English Q&A."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.config import Settings
from app.core.exceptions import ValidationAppError
from app.db.repositories.workspace_repository import WorkspaceRepository
from app.models.workspace import (
    UserSettingsRecord,
    build_default_settings,
    list_allowed_gemini_models,
    list_allowed_stt_models,
)
from app.schemas.workspace import (
    AIModelDescriptor,
    LanguageCapabilityPublic,
    SettingsWorkspacePayload,
    SpeechEngineCapabilities,
    TranslationLanguageDescriptor,
    UpdateUserSettingsRequest,
    UserSettingsPublic,
)
from app.services.ai.providers import PiperTTSProvider
from app.services.ai.registry import AIProviderRegistry
from app.services.voice.languages import (
    LANGUAGE_CATALOG,
    TRANSLATION_LANGUAGES,
    normalize_language_code,
    normalize_translation_language,
)
from app.services.workspace.custom_models_service import CustomVoiceModelService


def settings_to_public(record: UserSettingsRecord) -> UserSettingsPublic:
    """Map internal UserSettingsRecord to API response schema."""
    return UserSettingsPublic(
        default_tts_language=record.default_tts_language,
        default_tts_model_id=record.default_tts_model_id,
        speaking_rate=record.speaking_rate,
        volume=record.volume,
        sentence_silence=record.sentence_silence,
        normalize_audio=record.normalize_audio,
        auto_play_audio=record.auto_play_audio,
        audio_output_format="wav",
        stt_provider="groq_whisper",
        stt_model=record.stt_model,
        stt_default_language=record.stt_default_language,
        stt_auto_detect_language=record.stt_auto_detect_language,
        translation_provider="gemini",
        translation_model=record.translation_model,
        translation_temperature=record.translation_temperature,
        translation_source_language=record.translation_source_language,
        translation_target_language=record.translation_target_language,
        translation_auto_translate=record.translation_auto_translate,
        translation_auto_speak=record.translation_auto_speak,
        translation_auto_detect_source=record.translation_auto_detect_source,
        translation_transliteration_enabled=record.translation_transliteration_enabled,
        translation_transliteration_system=record.translation_transliteration_system,
        qa_provider="gemini",
        qa_model=record.qa_model,
        qa_temperature=record.qa_temperature,
        qa_max_tokens=record.qa_max_tokens,
        updated_at=record.updated_at,
    )


class WorkspaceSettingsService:
    """Reads, validates, and persists user preferences in MongoDB."""

    def __init__(
        self,
        settings: Settings,
        repository: WorkspaceRepository,
        ai_registry: AIProviderRegistry,
        custom_model_service: CustomVoiceModelService,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._ai_registry = ai_registry
        self._custom_models = custom_model_service

    async def get_or_create_record(self, user_id: str) -> UserSettingsRecord:
        existing = await self._repository.get_settings(user_id)
        if existing is not None:
            return existing
        return build_default_settings(user_id, self._settings)

    async def get_public_settings(self, user_id: str) -> UserSettingsPublic:
        return settings_to_public(await self.get_or_create_record(user_id))

    def _validate_required_language(self, raw: str, field_name: str) -> str:
        norm = normalize_language_code(raw)
        if norm is None:
            raise ValidationAppError(
                f"Unsupported language '{raw}' for '{field_name}'. "
                f"Supported: {', '.join(LANGUAGE_CATALOG)}."
            )
        return norm

    def _validate_optional_language(self, raw: str | None, field_name: str) -> str | None:
        if raw is None:
            return None
        cleaned = raw.strip().lower()
        if cleaned in {"", "auto"}:
            return None
        return self._validate_required_language(cleaned, field_name)

    async def update_settings(
        self, *, user_id: str, payload: UpdateUserSettingsRequest
    ) -> UserSettingsPublic:
        current = await self.get_or_create_record(user_id)
        data = payload.model_dump(exclude_unset=True)

        allowed_stt_ids = {m.id for m in list_allowed_stt_models(self._settings)}
        allowed_llm_ids = {m.id for m in list_allowed_gemini_models(self._settings)}

        if "default_tts_language" in data and data["default_tts_language"] is not None:
            current.default_tts_language = self._validate_required_language(
                data["default_tts_language"], "default_tts_language"
            )

        if "default_tts_model_id" in data:
            model_id = data["default_tts_model_id"]
            if model_id is None or model_id == "":
                current.default_tts_model_id = None
            else:
                verified = await self._custom_models.verify_model_availability(
                    user_id=user_id, model_id=str(model_id)
                )
                current.default_tts_model_id = verified.id
                if "default_tts_language" not in data:
                    current.default_tts_language = verified.language_code

        if "speaking_rate" in data and data["speaking_rate"] is not None:
            current.speaking_rate = round(float(data["speaking_rate"]), 2)
        if "volume" in data and data["volume"] is not None:
            current.volume = round(float(data["volume"]), 2)
        if "sentence_silence" in data and data["sentence_silence"] is not None:
            current.sentence_silence = round(float(data["sentence_silence"]), 2)
        if "normalize_audio" in data and data["normalize_audio"] is not None:
            current.normalize_audio = bool(data["normalize_audio"])
        if "auto_play_audio" in data and data["auto_play_audio"] is not None:
            current.auto_play_audio = bool(data["auto_play_audio"])

        if "stt_model" in data and data["stt_model"] is not None:
            stt_model = str(data["stt_model"]).strip()
            if stt_model not in allowed_stt_ids:
                allowed_list = ", ".join(sorted(allowed_stt_ids))
                raise ValidationAppError(
                    f"Unsupported STT model '{stt_model}'. Allowed: {allowed_list}."
                )
            current.stt_model = stt_model

        if "stt_default_language" in data:
            current.stt_default_language = self._validate_optional_language(
                data["stt_default_language"], "stt_default_language"
            )

        if "stt_auto_detect_language" in data and data["stt_auto_detect_language"] is not None:
            current.stt_auto_detect_language = bool(data["stt_auto_detect_language"])

        if "translation_model" in data and data["translation_model"] is not None:
            tr_model = str(data["translation_model"]).strip()
            if tr_model not in allowed_llm_ids:
                raise ValidationAppError(
                    f"Unsupported Gemini translation model '{tr_model}'. "
                    f"Allowed: {', '.join(sorted(allowed_llm_ids))}."
                )
            current.translation_model = tr_model

        if "translation_temperature" in data and data["translation_temperature"] is not None:
            current.translation_temperature = round(float(data["translation_temperature"]), 2)

        if "translation_source_language" in data:
            raw_src = data["translation_source_language"]
            if raw_src is None or str(raw_src).strip().lower() in {"", "auto"}:
                current.translation_source_language = None
            else:
                src_cfg = normalize_translation_language(str(raw_src))
                if src_cfg is None:
                    raise ValidationAppError(
                        f"Unsupported language '{raw_src}' for 'translation_source_language'."
                    )
                current.translation_source_language = src_cfg.code

        if (
            "translation_target_language" in data
            and data["translation_target_language"] is not None
        ):
            raw_tgt = str(data["translation_target_language"])
            tgt_cfg = normalize_translation_language(raw_tgt)
            if tgt_cfg is None:
                raise ValidationAppError(
                    f"Unsupported language '{raw_tgt}' for 'translation_target_language'."
                )
            current.translation_target_language = tgt_cfg.code

        if (
            "translation_auto_translate" in data
            and data["translation_auto_translate"] is not None
        ):
            current.translation_auto_translate = bool(data["translation_auto_translate"])

        if "translation_auto_speak" in data and data["translation_auto_speak"] is not None:
            current.translation_auto_speak = bool(data["translation_auto_speak"])

        if (
            "translation_auto_detect_source" in data
            and data["translation_auto_detect_source"] is not None
        ):
            current.translation_auto_detect_source = bool(data["translation_auto_detect_source"])

        if (
            "translation_transliteration_enabled" in data
            and data["translation_transliteration_enabled"] is not None
        ):
            current.translation_transliteration_enabled = bool(
                data["translation_transliteration_enabled"]
            )

        if (
            "translation_transliteration_system" in data
            and data["translation_transliteration_system"] is not None
        ):
            sys_val = str(data["translation_transliteration_system"])
            if sys_val not in {"standard", "iso", "simplified"}:
                raise ValidationAppError(
                    f"Unsupported transliteration convention '{sys_val}'."
                )
            current.translation_transliteration_system = sys_val  # type: ignore[assignment]

        if "qa_model" in data and data["qa_model"] is not None:
            qa_model = str(data["qa_model"]).strip()
            if qa_model not in allowed_llm_ids:
                raise ValidationAppError(
                    f"Unsupported Gemini Q&A model '{qa_model}'. "
                    f"Allowed: {', '.join(sorted(allowed_llm_ids))}."
                )
            current.qa_model = qa_model

        if "qa_temperature" in data and data["qa_temperature"] is not None:
            current.qa_temperature = round(float(data["qa_temperature"]), 2)

        if "qa_max_tokens" in data and data["qa_max_tokens"] is not None:
            current.qa_max_tokens = int(data["qa_max_tokens"])

        current.updated_at = datetime.now(UTC)
        saved = await self._repository.upsert_settings(current)
        return settings_to_public(saved)

    async def reset_settings(self, *, user_id: str) -> UserSettingsPublic:
        defaults = build_default_settings(user_id, self._settings)
        saved = await self._repository.upsert_settings(defaults)
        return settings_to_public(saved)

    async def list_supported_languages(self) -> list[LanguageCapabilityPublic]:
        stt_health = await self._ai_registry.stt.check_readiness()
        llm_health = await self._ai_registry.llm.check_readiness()
        stt_ready = stt_health.status in {"healthy", "configured"}
        llm_ready = llm_health.status in {"healthy", "configured"}
        piper = self._ai_registry.tts

        items: list[LanguageCapabilityPublic] = []
        for cfg in LANGUAGE_CATALOG.values():
            model_exists = False
            if isinstance(piper, PiperTTSProvider):
                model_exists = piper.resolve_model_path(cfg.code) is not None
            items.append(
                LanguageCapabilityPublic(
                    code=cfg.code,
                    name=cfg.name,
                    native_name=cfg.native_name,
                    bcp47_tag=cfg.bcp47_tag,
                    stt_supported=stt_ready,
                    llm_supported=llm_ready,
                    tts_supported=model_exists,
                    tts_voice_id=cfg.piper_voice_id if model_exists else None,
                    notes=(
                        None
                        if model_exists
                        else f"Piper voice model '{cfg.piper_voice_id}.onnx' not installed."
                    ),
                )
            )
        return items

    async def get_workspace_payload(self, *, user_id: str) -> SettingsWorkspacePayload:
        record = await self.get_or_create_record(user_id)
        tts_models = await self._custom_models.list_all_models(
            user_id=user_id,
            active_model_id=record.default_tts_model_id,
            default_language=record.default_tts_language,
        )
        languages = await self.list_supported_languages()
        readiness = await self._ai_registry.check_all()
        stt_catalog = [
            AIModelDescriptor(
                id=m.id,
                label=m.label,
                provider_id=m.provider_id,
                execution_mode=m.execution_mode,
                notes=m.notes,
            )
            for m in list_allowed_stt_models(self._settings)
        ]
        llm_catalog = [
            AIModelDescriptor(
                id=m.id,
                label=m.label,
                provider_id=m.provider_id,
                execution_mode=m.execution_mode,
                notes=m.notes,
            )
            for m in list_allowed_gemini_models(self._settings)
        ]

        tts_supported_codes = {lang.code for lang in languages if lang.tts_supported}
        translation_catalog = [
            TranslationLanguageDescriptor(
                code=cfg.code,
                name=cfg.name,
                native_name=cfg.native_name,
                tts_supported=cfg.code in tts_supported_codes,
            )
            for cfg in TRANSLATION_LANGUAGES.values()
        ]

        return SettingsWorkspacePayload(
            settings=settings_to_public(record),
            capabilities=SpeechEngineCapabilities(),
            languages=languages,
            translation_languages=translation_catalog,
            tts_models=tts_models,
            stt_models=stt_catalog,
            llm_models=llm_catalog,
            provider_readiness=readiness,
        )
