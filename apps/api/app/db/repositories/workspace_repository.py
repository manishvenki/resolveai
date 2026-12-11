"""Persistence repositories for per-user workspace settings and custom Piper voice models."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Protocol

from pymongo import ASCENDING, DESCENDING, IndexModel, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.exceptions import ConflictError
from app.models.workspace import CustomVoiceModelRecord, UserSettingsRecord


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _settings_from_doc(doc: dict[str, Any]) -> UserSettingsRecord:
    return UserSettingsRecord(
        user_id=str(doc["user_id"]),
        default_tts_language=str(doc["default_tts_language"]),
        default_tts_model_id=(
            str(doc["default_tts_model_id"]) if doc.get("default_tts_model_id") else None
        ),
        speaking_rate=float(doc["speaking_rate"]),
        volume=float(doc["volume"]),
        sentence_silence=float(doc["sentence_silence"]),
        normalize_audio=bool(doc["normalize_audio"]),
        auto_play_audio=bool(doc["auto_play_audio"]),
        stt_model=str(doc["stt_model"]),
        stt_default_language=(
            str(doc["stt_default_language"]) if doc.get("stt_default_language") else None
        ),
        stt_auto_detect_language=bool(doc["stt_auto_detect_language"]),
        translation_model=str(doc["translation_model"]),
        translation_temperature=float(doc["translation_temperature"]),
        translation_source_language=(
            str(doc["translation_source_language"])
            if doc.get("translation_source_language")
            else None
        ),
        translation_target_language=str(doc["translation_target_language"]),
        translation_auto_translate=bool(doc.get("translation_auto_translate", False)),
        translation_auto_speak=bool(doc.get("translation_auto_speak", False)),
        translation_auto_detect_source=bool(doc.get("translation_auto_detect_source", True)),
        translation_transliteration_enabled=bool(
            doc.get("translation_transliteration_enabled", True)
        ),
        translation_transliteration_system=(
            doc["translation_transliteration_system"]
            if doc.get("translation_transliteration_system") in {"standard", "iso", "simplified"}
            else "standard"
        ),
        qa_model=str(doc["qa_model"]),
        qa_temperature=float(doc["qa_temperature"]),
        qa_max_tokens=int(doc["qa_max_tokens"]),
        updated_at=_as_utc(doc["updated_at"]),
    )


def _custom_model_from_doc(doc: dict[str, Any]) -> CustomVoiceModelRecord:
    return CustomVoiceModelRecord(
        id=str(doc["id"]),
        user_id=str(doc["user_id"]),
        model_identifier=str(doc["model_identifier"]),
        name=str(doc["name"]),
        voice_name=str(doc["voice_name"]),
        language_code=str(doc["language_code"]),
        description=str(doc["description"]) if doc.get("description") else None,
        onnx_path=str(doc["onnx_path"]),
        config_path=str(doc["config_path"]),
        onnx_size_bytes=int(doc["onnx_size_bytes"]),
        sample_rate_hz=(
            int(doc["sample_rate_hz"]) if doc.get("sample_rate_hz") is not None else None
        ),
        num_speakers=(int(doc["num_speakers"]) if doc.get("num_speakers") is not None else None),
        status="ready" if doc.get("status") == "ready" else "error",
        validation_error=(str(doc["validation_error"]) if doc.get("validation_error") else None),
        created_at=_as_utc(doc["created_at"]),
        updated_at=_as_utc(doc["updated_at"]),
    )


class WorkspaceRepository(Protocol):
    """Abstract storage contract for persisted settings and custom voice models."""

    async def ensure_indexes(self) -> None: ...

    async def get_settings(self, user_id: str) -> UserSettingsRecord | None: ...

    async def upsert_settings(self, record: UserSettingsRecord) -> UserSettingsRecord: ...

    async def delete_settings(self, user_id: str) -> bool: ...

    async def create_custom_model(
        self, record: CustomVoiceModelRecord
    ) -> CustomVoiceModelRecord: ...

    async def list_custom_models(self, user_id: str) -> list[CustomVoiceModelRecord]: ...

    async def get_custom_model(
        self, user_id: str, model_id: str
    ) -> CustomVoiceModelRecord | None: ...

    async def get_custom_model_by_identifier(
        self, user_id: str, model_identifier: str
    ) -> CustomVoiceModelRecord | None: ...

    async def update_custom_model(
        self, user_id: str, model_id: str, fields: dict[str, Any]
    ) -> CustomVoiceModelRecord | None: ...

    async def delete_custom_model(self, user_id: str, model_id: str) -> bool: ...


class MongoWorkspaceRepository:
    """MongoDB Atlas repository for user_settings and custom_voice_models."""

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._settings = database["user_settings"]
        self._custom_models = database["custom_voice_models"]

    async def ensure_indexes(self) -> None:
        await self._settings.create_indexes(
            [
                IndexModel(
                    [("user_id", ASCENDING)],
                    unique=True,
                    name="uq_user_settings_user_id",
                )
            ]
        )
        await self._custom_models.create_indexes(
            [
                IndexModel(
                    [("id", ASCENDING)],
                    unique=True,
                    name="uq_custom_voice_id",
                ),
                IndexModel(
                    [("user_id", ASCENDING), ("model_identifier", ASCENDING)],
                    unique=True,
                    name="uq_custom_voice_user_identifier",
                ),
                IndexModel(
                    [("user_id", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_custom_voice_user_created",
                ),
            ]
        )

    async def get_settings(self, user_id: str) -> UserSettingsRecord | None:
        doc = await self._settings.find_one({"user_id": user_id})
        return _settings_from_doc(doc) if doc is not None else None

    async def upsert_settings(self, record: UserSettingsRecord) -> UserSettingsRecord:
        payload = asdict(record)
        doc = await self._settings.find_one_and_update(
            {"user_id": record.user_id},
            {"$set": payload},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return _settings_from_doc(doc) if doc is not None else record

    async def delete_settings(self, user_id: str) -> bool:
        result = await self._settings.delete_one({"user_id": user_id})
        return bool(result.deleted_count > 0)

    async def create_custom_model(self, record: CustomVoiceModelRecord) -> CustomVoiceModelRecord:
        try:
            await self._custom_models.insert_one(asdict(record))
        except DuplicateKeyError as exc:
            raise ConflictError(
                f"A custom model with identifier '{record.model_identifier}' already exists."
            ) from exc
        return record

    async def list_custom_models(self, user_id: str) -> list[CustomVoiceModelRecord]:
        cursor = self._custom_models.find({"user_id": user_id}).sort("created_at", DESCENDING)
        docs = await cursor.to_list(length=200)
        return [_custom_model_from_doc(doc) for doc in docs]

    async def get_custom_model(self, user_id: str, model_id: str) -> CustomVoiceModelRecord | None:
        doc = await self._custom_models.find_one({"id": model_id, "user_id": user_id})
        return _custom_model_from_doc(doc) if doc is not None else None

    async def get_custom_model_by_identifier(
        self, user_id: str, model_identifier: str
    ) -> CustomVoiceModelRecord | None:
        doc = await self._custom_models.find_one(
            {"user_id": user_id, "model_identifier": model_identifier}
        )
        return _custom_model_from_doc(doc) if doc is not None else None

    async def update_custom_model(
        self, user_id: str, model_id: str, fields: dict[str, Any]
    ) -> CustomVoiceModelRecord | None:
        doc = await self._custom_models.find_one_and_update(
            {"id": model_id, "user_id": user_id},
            {"$set": fields},
            return_document=ReturnDocument.AFTER,
        )
        return _custom_model_from_doc(doc) if doc is not None else None

    async def delete_custom_model(self, user_id: str, model_id: str) -> bool:
        result = await self._custom_models.delete_one({"id": model_id, "user_id": user_id})
        return bool(result.deleted_count > 0)


class InMemoryWorkspaceRepository:
    """In-memory repository used in isolated unit tests."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._settings: dict[str, UserSettingsRecord] = {}
        self._custom_models: dict[str, CustomVoiceModelRecord] = {}

    async def ensure_indexes(self) -> None:
        return None

    async def get_settings(self, user_id: str) -> UserSettingsRecord | None:
        async with self._lock:
            record = self._settings.get(user_id)
            return UserSettingsRecord(**asdict(record)) if record is not None else None

    async def upsert_settings(self, record: UserSettingsRecord) -> UserSettingsRecord:
        async with self._lock:
            stored = UserSettingsRecord(**asdict(record))
            self._settings[record.user_id] = stored
            return UserSettingsRecord(**asdict(stored))

    async def delete_settings(self, user_id: str) -> bool:
        async with self._lock:
            return self._settings.pop(user_id, None) is not None

    async def create_custom_model(self, record: CustomVoiceModelRecord) -> CustomVoiceModelRecord:
        async with self._lock:
            for existing in self._custom_models.values():
                if (
                    existing.user_id == record.user_id
                    and existing.model_identifier == record.model_identifier
                ):
                    raise ConflictError(
                        f"A custom model with identifier '{record.model_identifier}' "
                        "already exists."
                    )
            stored = CustomVoiceModelRecord(**asdict(record))
            self._custom_models[record.id] = stored
            return CustomVoiceModelRecord(**asdict(stored))

    async def list_custom_models(self, user_id: str) -> list[CustomVoiceModelRecord]:
        async with self._lock:
            items = [
                CustomVoiceModelRecord(**asdict(m))
                for m in self._custom_models.values()
                if m.user_id == user_id
            ]
            items.sort(key=lambda m: m.created_at, reverse=True)
            return items

    async def get_custom_model(self, user_id: str, model_id: str) -> CustomVoiceModelRecord | None:
        async with self._lock:
            record = self._custom_models.get(model_id)
            if record is None or record.user_id != user_id:
                return None
            return CustomVoiceModelRecord(**asdict(record))

    async def get_custom_model_by_identifier(
        self, user_id: str, model_identifier: str
    ) -> CustomVoiceModelRecord | None:
        async with self._lock:
            for record in self._custom_models.values():
                if record.user_id == user_id and record.model_identifier == model_identifier:
                    return CustomVoiceModelRecord(**asdict(record))
            return None

    async def update_custom_model(
        self, user_id: str, model_id: str, fields: dict[str, Any]
    ) -> CustomVoiceModelRecord | None:
        async with self._lock:
            record = self._custom_models.get(model_id)
            if record is None or record.user_id != user_id:
                return None
            updated_data = asdict(record)
            updated_data.update(fields)
            updated = CustomVoiceModelRecord(**updated_data)
            self._custom_models[model_id] = updated
            return CustomVoiceModelRecord(**asdict(updated))

    async def delete_custom_model(self, user_id: str, model_id: str) -> bool:
        async with self._lock:
            record = self._custom_models.get(model_id)
            if record is None or record.user_id != user_id:
                return False
            del self._custom_models[model_id]
            return True
