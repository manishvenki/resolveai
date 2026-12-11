"""Tests verifying MongoAuthRepository index definitions and atomic MongoDB queries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.db.repositories.audit_repository import MongoAuditRepository
from app.db.repositories.auth_repository import MongoAuthRepository
from app.db.repositories.workspace_repository import MongoWorkspaceRepository
from app.models.audit import AuditEventRecord
from app.models.user import AuthSessionRecord, SecurityTokenRecord
from app.models.workspace import CustomVoiceModelRecord, UserSettingsRecord


class _FakeAsyncCollection:
    def __init__(self, name: str) -> None:
        self.name = name
        self.indexes_created: list[Any] = []
        self.find_one_and_update_calls: list[tuple[dict[str, Any], dict[str, Any]]] = []
        self.update_many_calls: list[tuple[dict[str, Any], dict[str, Any]]] = []
        self.docs: list[dict[str, Any]] = []

    async def create_indexes(self, indexes: list[Any]) -> list[str]:
        self.indexes_created.extend(indexes)
        return [idx.document.get("name", "") for idx in indexes]

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(doc)

    async def find_one(self, flt: dict[str, Any]) -> dict[str, Any] | None:
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in flt.items()):
                return doc
        return None

    async def find_one_and_update(
        self, flt: dict[str, Any], update: dict[str, Any], **_kwargs: Any
    ) -> dict[str, Any] | None:
        self.find_one_and_update_calls.append((flt, update))
        if "$inc" in update:
            return {"count": 1}
        return None

    async def update_many(self, flt: dict[str, Any], update: dict[str, Any]) -> Any:
        self.update_many_calls.append((flt, update))
        return type("Res", (), {"modified_count": 1})()


class _FakeAsyncDatabase:
    def __init__(self) -> None:
        self.collections: dict[str, _FakeAsyncCollection] = {}

    def __getitem__(self, name: str) -> _FakeAsyncCollection:
        if name not in self.collections:
            self.collections[name] = _FakeAsyncCollection(name)
        return self.collections[name]


async def test_mongo_repository_creates_expected_unique_and_ttl_indexes() -> None:
    fake_db = _FakeAsyncDatabase()
    repo = MongoAuthRepository(fake_db)  # type: ignore[arg-type]

    await repo.ensure_indexes()

    users_idx = {idx.document["name"]: idx.document for idx in fake_db["users"].indexes_created}
    assert users_idx["uq_users_email"]["unique"] is True
    assert users_idx["uq_users_google_subject"]["unique"] is True
    assert users_idx["uq_users_google_subject"]["sparse"] is True
    assert "idx_users_role_active_created" in users_idx
    assert "idx_users_status_created" in users_idx
    assert "idx_users_verified_created" in users_idx

    sessions_idx = {
        idx.document["name"]: idx.document for idx in fake_db["auth_sessions"].indexes_created
    }
    assert sessions_idx["uq_sessions_refresh_hash"]["unique"] is True
    assert sessions_idx["ttl_sessions_expires_at"]["expireAfterSeconds"] == 0
    assert "idx_sessions_user_revoked_expires" in sessions_idx

    verif_idx = {
        idx.document["name"]: idx.document
        for idx in fake_db["email_verification_tokens"].indexes_created
    }
    assert verif_idx["uq_email_verif_token_hash"]["unique"] is True
    assert verif_idx["ttl_email_verif_expires_at"]["expireAfterSeconds"] == 0

    reset_idx = {
        idx.document["name"]: idx.document
        for idx in fake_db["password_reset_tokens"].indexes_created
    }
    assert reset_idx["uq_pwd_reset_token_hash"]["unique"] is True
    assert reset_idx["ttl_pwd_reset_expires_at"]["expireAfterSeconds"] == 0

    rate_idx = {
        idx.document["name"]: idx.document for idx in fake_db["rate_limits"].indexes_created
    }
    assert rate_idx["uq_rate_limits_key"]["unique"] is True
    assert rate_idx["ttl_rate_limits_expires_at"]["expireAfterSeconds"] == 0


async def test_mongo_repository_atomic_token_consumption_and_reuse_revocation() -> None:
    fake_db = _FakeAsyncDatabase()
    repo = MongoAuthRepository(fake_db)  # type: ignore[arg-type]
    now = datetime.now(UTC)

    await repo.consume_security_token(
        kind="password_reset",
        token_hash="abc123hash",
        now=now,
    )
    assert len(fake_db["password_reset_tokens"].find_one_and_update_calls) == 1
    flt, upd = fake_db["password_reset_tokens"].find_one_and_update_calls[0]
    assert flt["token_hash"] == "abc123hash"
    assert flt["used_at"] is None
    assert upd["$set"]["used_at"] == now

    # Simulate an already-revoked session being replayed -> family revocation triggered
    fake_db["auth_sessions"].docs.append(
        {
            "id": "sess-1",
            "user_id": "u-1",
            "family_id": "fam-99",
            "refresh_token_hash": "revoked-hash",
            "is_revoked": True,
            "created_at": now,
            "last_used_at": now,
            "expires_at": now + timedelta(days=1),
        }
    )
    outcome, _ = await repo.rotate_session(
        current_token_hash="revoked-hash",
        new_session=AuthSessionRecord(
            id="sess-2",
            user_id="u-1",
            family_id="fam-99",
            refresh_token_hash="new-hash",
            expires_at=now + timedelta(days=7),
        ),
        now=now,
    )
    assert outcome == "reused"
    assert len(fake_db["auth_sessions"].update_many_calls) == 1
    rev_flt, rev_upd = fake_db["auth_sessions"].update_many_calls[0]
    assert rev_flt["family_id"] == "fam-99"
    assert rev_upd["$set"]["revoked_reason"] == "token_reuse_detected"

    # Unused import check guard
    _ = SecurityTokenRecord


async def test_mongo_audit_repository_creates_expected_indexes_and_appends() -> None:
    fake_db = _FakeAsyncDatabase()
    audit_repo = MongoAuditRepository(fake_db)  # type: ignore[arg-type]

    await audit_repo.ensure_indexes()

    audit_idx = {
        idx.document["name"]: idx.document for idx in fake_db["security_audit_logs"].indexes_created
    }
    assert audit_idx["uq_audit_id"]["unique"] is True
    assert "idx_audit_created_at" in audit_idx
    assert "idx_audit_event_created" in audit_idx
    assert "idx_audit_actor_created" in audit_idx
    assert "idx_audit_outcome_created" in audit_idx

    record = AuditEventRecord(
        id="evt-1",
        event_type="LOGIN",
        actor_user_id="user-1",
        actor_role="SUPPORT_AGENT",
        outcome="success",
        request_id="req-123",
    )
    await audit_repo.append_event(record)
    assert len(fake_db["security_audit_logs"].docs) == 1
    assert fake_db["security_audit_logs"].docs[0]["id"] == "evt-1"


async def test_mongo_workspace_repository_creates_expected_indexes_and_persists() -> None:
    fake_db = _FakeAsyncDatabase()
    workspace_repo = MongoWorkspaceRepository(fake_db)  # type: ignore[arg-type]

    await workspace_repo.ensure_indexes()

    settings_idx = {
        idx.document["name"]: idx.document for idx in fake_db["user_settings"].indexes_created
    }
    assert settings_idx["uq_user_settings_user_id"]["unique"] is True

    custom_idx = {
        idx.document["name"]: idx.document for idx in fake_db["custom_voice_models"].indexes_created
    }
    assert custom_idx["uq_custom_voice_id"]["unique"] is True
    assert custom_idx["uq_custom_voice_user_identifier"]["unique"] is True
    assert "idx_custom_voice_user_created" in custom_idx

    now = datetime.now(UTC)
    cfg = UserSettingsRecord(
        user_id="user-1",
        default_tts_language="en",
        default_tts_model_id=None,
        speaking_rate=1.25,
        volume=1.1,
        sentence_silence=0.1,
        normalize_audio=True,
        auto_play_audio=True,
        stt_model="whisper-large-v3",
        stt_default_language="en",
        stt_auto_detect_language=False,
        translation_model="gemini-2.5-flash",
        translation_temperature=0.15,
        translation_source_language="en",
        translation_target_language="ta",
        qa_model="gemini-2.5-flash",
        qa_temperature=0.35,
        qa_max_tokens=1536,
        updated_at=now,
    )
    await workspace_repo.upsert_settings(cfg)
    assert len(fake_db["user_settings"].find_one_and_update_calls) == 1
    flt, upd = fake_db["user_settings"].find_one_and_update_calls[0]
    assert flt == {"user_id": "user-1"}
    assert upd["$set"]["speaking_rate"] == 1.25

    model = CustomVoiceModelRecord(
        id="m-1",
        user_id="user-1",
        model_identifier="custom_en_voice",
        name="Custom English",
        voice_name="custom-lessac",
        language_code="en",
        description="Support test voice",
        onnx_path="./custom_models/u1/m-1/model.onnx",
        config_path="./custom_models/u1/m-1/model.onnx.json",
        onnx_size_bytes=1024,
        sample_rate_hz=22050,
        num_speakers=1,
        status="ready",
        validation_error=None,
        created_at=now,
        updated_at=now,
    )
    await workspace_repo.create_custom_model(model)
    assert len(fake_db["custom_voice_models"].docs) == 1
    assert fake_db["custom_voice_models"].docs[0]["model_identifier"] == "custom_en_voice"
