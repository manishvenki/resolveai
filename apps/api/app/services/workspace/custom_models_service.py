"""Custom and built-in Piper ONNX voice model management with strict validation & safe storage."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationAppError,
)
from app.db.repositories.workspace_repository import WorkspaceRepository
from app.models.workspace import CustomVoiceModelRecord, build_default_settings
from app.schemas.workspace import CUSTOM_MODEL_ID_REGEX, TTSModelPublic
from app.services.ai.providers import PiperTTSProvider
from app.services.voice.languages import LANGUAGE_CATALOG, normalize_language_code

_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9_-]+")


class CustomVoiceModelService:
    """Manages built-in Piper ONNX voices and user-uploaded custom Piper ONNX models."""

    def __init__(
        self,
        settings: Settings,
        repository: WorkspaceRepository,
        tts_provider: PiperTTSProvider,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._tts_provider = tts_provider

    def _safe_user_dir_name(self, user_id: str) -> str:
        cleaned = _SAFE_SEGMENT_RE.sub("_", user_id.strip())
        if not cleaned:
            raise ValidationAppError("Invalid user context for custom model storage.")
        return cleaned

    def _custom_base_dir(self) -> Path:
        base_dir = Path(self._settings.custom_models_dir).resolve()
        builtin_dir = Path(self._settings.piper_models_dir).resolve()
        if base_dir == builtin_dir or base_dir.is_relative_to(builtin_dir):
            raise ServiceUnavailableError(
                "Server custom model storage directory must be separate from built-in models."
            )
        return base_dir

    def _read_onnx_json_metadata(self, cfg_path: Path) -> tuple[int | None, int | None, str | None]:
        if not cfg_path.exists():
            return None, None, "Matching .onnx.json configuration file is missing."
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None, None, "Configuration JSON file could not be parsed."
        if not isinstance(data, dict):
            return None, None, "Configuration JSON root must be an object."
        audio = data.get("audio")
        sample_rate: int | None = None
        if isinstance(audio, dict) and isinstance(audio.get("sample_rate"), int):
            sample_rate = int(audio["sample_rate"])
        else:
            return None, None, "Configuration JSON is missing audio.sample_rate."
        num_speakers_raw = data.get("num_speakers", 1)
        num_speakers = int(num_speakers_raw) if isinstance(num_speakers_raw, int) else 1
        return sample_rate, num_speakers, None

    def _build_builtin_descriptors(
        self,
        *,
        active_model_id: str | None,
        default_language: str,
    ) -> list[TTSModelPublic]:
        models_dir = Path(self._settings.piper_models_dir)
        items: list[TTSModelPublic] = []

        for lang_cfg in LANGUAGE_CATALOG.values():
            voice_id = lang_cfg.piper_voice_id
            prefixed_id = f"builtin:{voice_id}"
            onnx_path = models_dir / f"{voice_id}.onnx"
            cfg_path = models_dir / f"{voice_id}.onnx.json"

            sample_rate: int | None = None
            num_speakers: int | None = None
            onnx_size: int | None = None
            err: str | None = None
            status_val: str = "ready"

            if not onnx_path.exists() or onnx_path.stat().st_size == 0:
                status_val = "error"
                err = f"Model file '{voice_id}.onnx' is not present in local Piper directory."
            else:
                onnx_size = onnx_path.stat().st_size
                sample_rate, num_speakers, err = self._read_onnx_json_metadata(cfg_path)
                if err is not None:
                    status_val = "error"

            is_active = (
                active_model_id == prefixed_id
                if active_model_id is not None
                else lang_cfg.code == default_language
            )

            items.append(
                TTSModelPublic(
                    id=prefixed_id,
                    model_identifier=voice_id,
                    name=f"{lang_cfg.name} ({voice_id})",
                    voice_name=voice_id,
                    language_code=lang_cfg.code,
                    language_name=lang_cfg.name,
                    engine="piper_onnx",
                    source="built_in",
                    status="ready" if status_val == "ready" else "error",
                    description=f"Built-in neural Piper voice for {lang_cfg.name}.",
                    sample_rate_hz=sample_rate,
                    num_speakers=num_speakers,
                    onnx_size_bytes=onnx_size,
                    is_active=is_active,
                    validation_error=err,
                    created_at=None,
                )
            )
        return items

    def _to_custom_descriptor(
        self,
        record: CustomVoiceModelRecord,
        *,
        active_model_id: str | None,
    ) -> TTSModelPublic:
        prefixed_id = f"custom:{record.id}"
        lang_cfg = LANGUAGE_CATALOG.get(record.language_code)
        lang_name = lang_cfg.name if lang_cfg else record.language_code
        onnx_exists = Path(record.onnx_path).is_file() and Path(record.config_path).is_file()
        effective_status = record.status if onnx_exists else "error"
        effective_error = (
            record.validation_error
            if onnx_exists
            else "Custom ONNX model files are missing from local storage."
        )
        return TTSModelPublic(
            id=prefixed_id,
            model_identifier=record.model_identifier,
            name=record.name,
            voice_name=record.voice_name,
            language_code=record.language_code,
            language_name=lang_name,
            engine="piper_onnx",
            source="custom",
            status="ready" if effective_status == "ready" else "error",
            description=record.description,
            sample_rate_hz=record.sample_rate_hz,
            num_speakers=record.num_speakers,
            onnx_size_bytes=record.onnx_size_bytes,
            is_active=(active_model_id == prefixed_id),
            validation_error=effective_error,
            created_at=record.created_at,
        )

    async def list_all_models(
        self,
        *,
        user_id: str,
        active_model_id: str | None,
        default_language: str,
    ) -> list[TTSModelPublic]:
        builtins = await asyncio.to_thread(
            self._build_builtin_descriptors,
            active_model_id=active_model_id,
            default_language=default_language,
        )
        customs = await self._repository.list_custom_models(user_id)
        custom_items = [
            self._to_custom_descriptor(rec, active_model_id=active_model_id) for rec in customs
        ]
        return custom_items + builtins

    async def upload_custom_model(
        self,
        *,
        user_id: str,
        model_identifier: str,
        name: str,
        voice_name: str,
        language_code: str,
        description: str | None,
        onnx_filename: str,
        onnx_bytes: bytes,
        config_filename: str,
        config_bytes: bytes,
    ) -> TTSModelPublic:
        clean_identifier = model_identifier.strip().lower()
        if not CUSTOM_MODEL_ID_REGEX.match(clean_identifier) or ".." in clean_identifier:
            raise ValidationAppError(
                "Model identifier must be 2-64 characters of lowercase letters, "
                "digits, '.', '_', or '-'."
            )

        builtin_identifiers = {cfg.piper_voice_id.lower() for cfg in LANGUAGE_CATALOG.values()}
        if clean_identifier in builtin_identifiers:
            raise ConflictError(
                f"Identifier '{clean_identifier}' is reserved by a built-in Piper voice model."
            )

        existing_custom = await self._repository.get_custom_model_by_identifier(
            user_id, clean_identifier
        )
        if existing_custom is not None:
            raise ConflictError(
                f"A custom model with identifier '{clean_identifier}' already exists."
            )

        clean_name = " ".join(name.strip().split())
        clean_voice = " ".join(voice_name.strip().split())
        if len(clean_name) < 2 or len(clean_name) > 80:
            raise ValidationAppError("Model display name must be between 2 and 80 characters.")
        if len(clean_voice) < 2 or len(clean_voice) > 80:
            raise ValidationAppError("Voice name must be between 2 and 80 characters.")

        normalized_lang = normalize_language_code(language_code)
        if normalized_lang is None:
            raise ValidationAppError(
                f"Unsupported language '{language_code}'. Supported: {', '.join(LANGUAGE_CATALOG)}."
            )

        clean_desc = " ".join(description.strip().split())[:240] if description else None
        if clean_desc == "":
            clean_desc = None

        safe_onnx_name = Path(onnx_filename.strip()).name
        safe_cfg_name = Path(config_filename.strip()).name
        if (
            not onnx_filename
            or "/" in onnx_filename
            or "\\" in onnx_filename
            or ".." in onnx_filename
            or not safe_onnx_name.lower().endswith(".onnx")
        ):
            raise ValidationAppError("Model file must have a valid '.onnx' filename without paths.")

        if (
            not config_filename
            or "/" in config_filename
            or "\\" in config_filename
            or ".." in config_filename
            or not (
                safe_cfg_name.lower().endswith(".onnx.json")
                or safe_cfg_name.lower().endswith(".json")
            )
        ):
            raise ValidationAppError(
                "Configuration file must have a valid '.onnx.json' filename without paths."
            )

        max_onnx_bytes = self._settings.custom_model_max_size_mb * 1024 * 1024
        if not onnx_bytes:
            raise ValidationAppError("Uploaded .onnx model file cannot be empty.")
        if len(onnx_bytes) > max_onnx_bytes:
            raise ValidationAppError(
                "Uploaded .onnx file exceeds maximum size of "
                f"{self._settings.custom_model_max_size_mb} MB."
            )
        if not config_bytes:
            raise ValidationAppError("Uploaded .onnx.json configuration file cannot be empty.")
        if len(config_bytes) > 2 * 1024 * 1024:
            raise ValidationAppError("Configuration JSON file cannot exceed 2 MB.")

        model_id = str(uuid.uuid4())
        base_dir = self._custom_base_dir()
        user_dir = (base_dir / self._safe_user_dir_name(user_id)).resolve()
        target_dir = (user_dir / model_id).resolve()
        if not target_dir.is_relative_to(base_dir):
            raise ValidationAppError("Resolved custom model path violated storage boundary.")

        onnx_dest = target_dir / "model.onnx"
        cfg_dest = target_dir / "model.onnx.json"

        def _write_files() -> None:
            target_dir.mkdir(parents=True, exist_ok=True)
            onnx_dest.write_bytes(onnx_bytes)
            cfg_dest.write_bytes(config_bytes)

        await asyncio.to_thread(_write_files)

        try:
            sample_rate_hz, num_speakers = await asyncio.to_thread(
                self._tts_provider.verify_and_probe_model, onnx_dest, cfg_dest
            )
        except Exception:
            await asyncio.to_thread(shutil.rmtree, target_dir, True)
            raise

        now = datetime.now(UTC)
        record = CustomVoiceModelRecord(
            id=model_id,
            user_id=user_id,
            model_identifier=clean_identifier,
            name=clean_name,
            voice_name=clean_voice,
            language_code=normalized_lang,
            description=clean_desc,
            onnx_path=str(onnx_dest),
            config_path=str(cfg_dest),
            onnx_size_bytes=len(onnx_bytes),
            sample_rate_hz=sample_rate_hz,
            num_speakers=num_speakers,
            status="ready",
            validation_error=None,
            created_at=now,
            updated_at=now,
        )

        try:
            stored = await self._repository.create_custom_model(record)
        except Exception:
            await asyncio.to_thread(shutil.rmtree, target_dir, True)
            raise

        return self._to_custom_descriptor(stored, active_model_id=None)

    async def verify_model_availability(self, *, user_id: str, model_id: str) -> TTSModelPublic:
        if model_id.startswith("builtin:"):
            voice_id = model_id.removeprefix("builtin:")
            lang_cfg = next(
                (cfg for cfg in LANGUAGE_CATALOG.values() if cfg.piper_voice_id == voice_id),
                None,
            )
            if lang_cfg is None:
                raise NotFoundError(f"Built-in voice model '{voice_id}' was not found.")
            models_dir = Path(self._settings.piper_models_dir)
            onnx_path = models_dir / f"{voice_id}.onnx"
            cfg_path = models_dir / f"{voice_id}.onnx.json"
            sample_rate, num_speakers = await asyncio.to_thread(
                self._tts_provider.verify_and_probe_model, onnx_path, cfg_path
            )
            return TTSModelPublic(
                id=model_id,
                model_identifier=voice_id,
                name=f"{lang_cfg.name} ({voice_id})",
                voice_name=voice_id,
                language_code=lang_cfg.code,
                language_name=lang_cfg.name,
                engine="piper_onnx",
                source="built_in",
                status="ready",
                description=f"Built-in neural Piper voice for {lang_cfg.name}.",
                sample_rate_hz=sample_rate,
                num_speakers=num_speakers,
                onnx_size_bytes=onnx_path.stat().st_size,
                is_active=False,
                validation_error=None,
                created_at=None,
            )

        if not model_id.startswith("custom:"):
            raise ValidationAppError("Invalid voice model identifier format.")

        raw_id = model_id.removeprefix("custom:")
        record = await self._repository.get_custom_model(user_id, raw_id)
        if record is None:
            raise NotFoundError("Custom voice model was not found.")

        now = datetime.now(UTC)
        try:
            sample_rate, num_speakers = await asyncio.to_thread(
                self._tts_provider.verify_and_probe_model,
                Path(record.onnx_path),
                Path(record.config_path),
            )
            updated = await self._repository.update_custom_model(
                user_id,
                raw_id,
                {
                    "status": "ready",
                    "sample_rate_hz": sample_rate,
                    "num_speakers": num_speakers,
                    "validation_error": None,
                    "updated_at": now,
                },
            )
        except Exception as exc:
            updated = await self._repository.update_custom_model(
                user_id,
                raw_id,
                {
                    "status": "error",
                    "validation_error": str(exc),
                    "updated_at": now,
                },
            )
            raise

        assert updated is not None
        return self._to_custom_descriptor(updated, active_model_id=None)

    async def activate_model(self, *, user_id: str, model_id: str) -> TTSModelPublic:
        verified = await self.verify_model_availability(user_id=user_id, model_id=model_id)
        settings_rec = await self._repository.get_settings(user_id)
        if settings_rec is None:
            settings_rec = build_default_settings(user_id, self._settings)
        settings_rec.default_tts_model_id = verified.id
        settings_rec.default_tts_language = verified.language_code
        settings_rec.updated_at = datetime.now(UTC)
        await self._repository.upsert_settings(settings_rec)
        return verified.model_copy(update={"is_active": True})

    async def delete_custom_model(self, *, user_id: str, model_id: str) -> str:
        if model_id.startswith("builtin:"):
            raise ValidationAppError("Built-in Piper voice models cannot be deleted.")
        if not model_id.startswith("custom:"):
            raise ValidationAppError("Invalid custom voice model identifier.")

        raw_id = model_id.removeprefix("custom:")
        record = await self._repository.get_custom_model(user_id, raw_id)
        if record is None:
            raise NotFoundError("Custom voice model was not found.")

        base_dir = self._custom_base_dir()
        target_dir = Path(record.onnx_path).parent.resolve()
        if target_dir.is_relative_to(base_dir) and target_dir != base_dir:
            await asyncio.to_thread(shutil.rmtree, target_dir, True)

        await self._repository.delete_custom_model(user_id, raw_id)

        user_settings = await self._repository.get_settings(user_id)
        if user_settings is not None and user_settings.default_tts_model_id == model_id:
            user_settings.default_tts_model_id = None
            user_settings.updated_at = datetime.now(UTC)
            await self._repository.upsert_settings(user_settings)

        return f"Removed custom voice model '{record.name}'."

    async def resolve_model_paths_for_synthesis(
        self,
        *,
        user_id: str,
        requested_model_id: str | None,
        requested_language: str,
        saved_default_model_id: str | None,
        saved_default_language: str,
    ) -> tuple[str | None, str | None, str | None, str]:
        """Resolve (voice_id, model_path_override, config_path_override, effective_model_id)."""
        effective_model_id = requested_model_id
        if effective_model_id is None and saved_default_model_id is not None:
            if requested_language == saved_default_language:
                effective_model_id = saved_default_model_id
            elif saved_default_model_id.startswith("custom:"):
                raw_id = saved_default_model_id.removeprefix("custom:")
                custom_rec = await self._repository.get_custom_model(user_id, raw_id)
                if custom_rec is not None and custom_rec.language_code == requested_language:
                    effective_model_id = saved_default_model_id

        if effective_model_id and effective_model_id.startswith("custom:"):
            raw_id = effective_model_id.removeprefix("custom:")
            custom_rec = await self._repository.get_custom_model(user_id, raw_id)
            if custom_rec is None:
                raise NotFoundError("Selected custom voice model was not found.")
            if custom_rec.status != "ready":
                raise ValidationAppError(
                    custom_rec.validation_error or "Selected custom voice model is not ready."
                )
            onnx_file = Path(custom_rec.onnx_path)
            cfg_file = Path(custom_rec.config_path)
            files_ready = await asyncio.to_thread(
                lambda: onnx_file.is_file() and cfg_file.is_file()
            )
            if not files_ready:
                raise ServiceUnavailableError("Selected custom model files are missing on disk.")
            return None, str(onnx_file), str(cfg_file), effective_model_id

        if effective_model_id and effective_model_id.startswith("builtin:"):
            voice_id = effective_model_id.removeprefix("builtin:")
            return voice_id, None, None, effective_model_id

        lang_cfg = LANGUAGE_CATALOG.get(requested_language) or LANGUAGE_CATALOG["en"]
        return lang_cfg.piper_voice_id, None, None, f"builtin:{lang_cfg.piper_voice_id}"
