"""Tests verifying MongoAuthRepository index definitions and atomic MongoDB queries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.db.repositories.audit_repository import MongoAuditRepository
from app.db.repositories.auth_repository import MongoAuthRepository
from app.db.repositories.conversation_repository import MongoConversationRepository
from app.db.repositories.knowledge_repository import MongoKnowledgeRepository
from app.db.repositories.operations_repository import MongoOperationsRepository
from app.models.audit import AuditEventRecord
from app.models.operations import SupportTicketRecord
from app.models.user import AuthSessionRecord, SecurityTokenRecord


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


async def test_mongo_knowledge_and_conversation_repositories_create_expected_indexes() -> None:
    fake_db = _FakeAsyncDatabase()
    kb_repo = MongoKnowledgeRepository(fake_db)  # type: ignore[arg-type]
    conv_repo = MongoConversationRepository(fake_db)  # type: ignore[arg-type]

    await kb_repo.ensure_indexes()
    await conv_repo.ensure_indexes()

    kb_idx = {
        idx.document["name"]: idx.document for idx in fake_db["knowledge_articles"].indexes_created
    }
    assert kb_idx["uq_knowledge_id"]["unique"] is True
    assert kb_idx["txt_knowledge_search"]["default_language"] == "none"

    conv_idx = {
        idx.document["name"]: idx.document for idx in fake_db["conversations"].indexes_created
    }
    assert conv_idx["uq_conversations_id"]["unique"] is True
    assert "idx_conversations_user_created" in conv_idx

    msg_idx = {
        idx.document["name"]: idx.document
        for idx in fake_db["conversation_messages"].indexes_created
    }
    assert msg_idx["uq_conv_messages_id"]["unique"] is True

    issue_idx = {
        idx.document["name"]: idx.document for idx in fake_db["issue_resolutions"].indexes_created
    }
    assert issue_idx["uq_issues_conv"]["unique"] is True

    esc_idx = {idx.document["name"]: idx.document for idx in fake_db["escalations"].indexes_created}
    assert esc_idx["uq_escalations_id"]["unique"] is True
    assert "idx_escalations_status_priority" in esc_idx


async def test_mongo_operations_repository_creates_indexes_and_atomic_assignment() -> None:
    fake_db = _FakeAsyncDatabase()
    ops_repo = MongoOperationsRepository(fake_db)  # type: ignore[arg-type]

    await ops_repo.ensure_indexes()

    ticket_idx = {
        idx.document["name"]: idx.document for idx in fake_db["support_tickets"].indexes_created
    }
    assert ticket_idx["uq_tickets_id"]["unique"] is True
    assert ticket_idx["uq_tickets_number"]["unique"] is True
    assert "idx_tickets_escalation" in ticket_idx
    assert "idx_tickets_status_priority_sla" in ticket_idx
    assert "idx_tickets_agent_status_updated" in ticket_idx

    note_idx = {
        idx.document["name"]: idx.document
        for idx in fake_db["ticket_internal_notes"].indexes_created
    }
    assert note_idx["uq_ticket_notes_id"]["unique"] is True
    assert "idx_ticket_notes_ticket_created" in note_idx

    notif_idx = {
        idx.document["name"]: idx.document for idx in fake_db["notifications"].indexes_created
    }
    assert notif_idx["uq_notifications_id"]["unique"] is True
    assert "idx_notifications_recipient_read_created" in notif_idx

    presence_idx = {
        idx.document["name"]: idx.document for idx in fake_db["agent_presence"].indexes_created
    }
    assert presence_idx["uq_presence_user_id"]["unique"] is True

    # Ensure atomic claim query includes expected_current_agent_id=None condition
    now = datetime.now(UTC)
    ticket = SupportTicketRecord(
        id="tkt-1",
        ticket_number="RES-2026-0001",
        customer_user_id="cust-1",
        issue_category="login_problems",
        subject="Login loop",
        summary="Summary",
        status="OPEN",
        priority="NORMAL",
        created_by_user_id="cust-1",
        first_response_due_at=now + timedelta(minutes=60),
        resolution_due_at=now + timedelta(minutes=1440),
    )
    await ops_repo.create_ticket(ticket)
    await ops_repo.assign_ticket_atomically(
        ticket_id="tkt-1",
        expected_assigned_agent_id=None,
        require_unassigned=True,
        fields={
            "assigned_agent_id": "agent-1",
            "assigned_agent_name": "Agent One",
            "status": "ASSIGNED",
        },
    )
    assert len(fake_db["support_tickets"].find_one_and_update_calls) == 1
    flt, upd = fake_db["support_tickets"].find_one_and_update_calls[0]
    assert flt["id"] == "tkt-1"
    assert flt["assigned_agent_id"] is None
    assert upd["$set"]["assigned_agent_id"] == "agent-1"
