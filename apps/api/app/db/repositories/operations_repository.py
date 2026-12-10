"""MongoDB & in-memory persistence for Tickets, Notes, SLA, Presence & Notifications."""

from __future__ import annotations

import asyncio
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Literal

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.models.operations import (
    AgentPresenceRecord,
    NotificationRecord,
    SLAPolicyRecord,
    SupportTicketRecord,
    TicketInternalNoteRecord,
    TicketPriority,
    TicketStatus,
)
from app.models.user import utc_now


class OperationsRepository(ABC):
    """Persistence contract for support tickets, notes, SLA policy, presence & notifications."""

    @abstractmethod
    async def ensure_indexes(self) -> None:
        """Create indexes supporting fast queues, SLA deadlines, presence & notifications."""

    # Tickets
    @abstractmethod
    async def create_ticket(self, ticket: SupportTicketRecord) -> SupportTicketRecord:
        """Insert a new support ticket."""

    @abstractmethod
    async def get_ticket_by_id(self, ticket_id: str) -> SupportTicketRecord | None:
        """Fetch ticket by ID."""

    @abstractmethod
    async def get_ticket_by_conversation_id(
        self, conversation_id: str
    ) -> SupportTicketRecord | None:
        """Fetch ticket linked to a conversation."""

    @abstractmethod
    async def get_ticket_by_escalation_id(self, escalation_id: str) -> SupportTicketRecord | None:
        """Fetch ticket linked to an escalation."""

    @abstractmethod
    async def update_ticket_fields(
        self, ticket_id: str, fields: dict[str, Any]
    ) -> SupportTicketRecord | None:
        """Update ticket fields cleanly."""

    @abstractmethod
    async def assign_ticket_atomically(
        self,
        *,
        ticket_id: str,
        expected_assigned_agent_id: str | None,
        require_unassigned: bool,
        fields: dict[str, Any],
    ) -> SupportTicketRecord | None:
        """Atomically assign/reassign a ticket preventing concurrent double-assignment races."""

    @abstractmethod
    async def query_tickets(
        self,
        *,
        customer_user_id: str | None = None,
        assigned_agent_id: str | None = None,
        unassigned_only: bool = False,
        include_unassigned_for_agent_id: str | None = None,
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        issue_category: str | None = None,
        search: str | None = None,
        sort_by: Literal["created_at", "updated_at", "resolution_due_at"] = "updated_at",
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[SupportTicketRecord], int]:
        """Search, filter, sort, and paginate support tickets."""

    @abstractmethod
    async def list_all_tickets_since(
        self,
        *,
        since: datetime | None = None,
        limit: int = 2000,
    ) -> list[SupportTicketRecord]:
        """Load bounded tickets for real-time operational & SLA analytics."""

    # Internal Notes (physically isolated from customer messages)
    @abstractmethod
    async def add_internal_note(self, note: TicketInternalNoteRecord) -> TicketInternalNoteRecord:
        """Persist a staff-only internal note."""

    @abstractmethod
    async def list_internal_notes(
        self, ticket_id: str, *, limit: int = 200
    ) -> list[TicketInternalNoteRecord]:
        """List chronological internal notes for a ticket."""

    # SLA Policies
    @abstractmethod
    async def get_sla_policy(self) -> SLAPolicyRecord:
        """Return active SLA policy configuration."""

    @abstractmethod
    async def save_sla_policy(self, policy: SLAPolicyRecord) -> SLAPolicyRecord:
        """Upsert active SLA policy configuration."""

    # Agent Presence
    @abstractmethod
    async def upsert_presence(self, presence: AgentPresenceRecord) -> AgentPresenceRecord:
        """Create or update an agent's presence state."""

    @abstractmethod
    async def get_presence(self, user_id: str) -> AgentPresenceRecord | None:
        """Get presence for a single agent."""

    @abstractmethod
    async def list_presences(self) -> list[AgentPresenceRecord]:
        """List all persisted agent presence rows."""

    # Notifications
    @abstractmethod
    async def create_notification(self, notification: NotificationRecord) -> NotificationRecord:
        """Persist an in-app notification."""

    @abstractmethod
    async def query_notifications(
        self,
        *,
        recipient_user_id: str,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[NotificationRecord], int, int]:
        """Return (items, total_matching, unread_count) for recipient."""

    @abstractmethod
    async def mark_notification_read(
        self, *, notification_id: str, recipient_user_id: str
    ) -> NotificationRecord | None:
        """Mark a single notification read scoped strictly to recipient."""

    @abstractmethod
    async def mark_all_notifications_read(self, *, recipient_user_id: str) -> int:
        """Mark all notifications read for recipient."""


class MongoOperationsRepository(OperationsRepository):
    """PyMongo Async operations persistence across MongoDB collections."""

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._tickets = database["support_tickets"]
        self._notes = database["ticket_internal_notes"]
        self._sla = database["sla_policies"]
        self._presence = database["agent_presence"]
        self._notifications = database["notifications"]

    async def ensure_indexes(self) -> None:
        await self._tickets.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_tickets_id"),
                IndexModel([("ticket_number", ASCENDING)], unique=True, name="uq_tickets_number"),
                IndexModel(
                    [("conversation_id", ASCENDING)],
                    sparse=True,
                    name="idx_tickets_conv",
                ),
                IndexModel(
                    [("escalation_id", ASCENDING)],
                    sparse=True,
                    name="idx_tickets_escalation",
                ),
                IndexModel(
                    [("customer_user_id", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_tickets_customer_created",
                ),
                IndexModel(
                    [
                        ("assigned_agent_id", ASCENDING),
                        ("status", ASCENDING),
                        ("updated_at", DESCENDING),
                    ],
                    name="idx_tickets_agent_status_updated",
                ),
                IndexModel(
                    [
                        ("status", ASCENDING),
                        ("priority", ASCENDING),
                        ("resolution_due_at", ASCENDING),
                    ],
                    name="idx_tickets_status_priority_sla",
                ),
            ]
        )
        await self._notes.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_ticket_notes_id"),
                IndexModel(
                    [("ticket_id", ASCENDING), ("created_at", ASCENDING)],
                    name="idx_ticket_notes_ticket_created",
                ),
            ]
        )
        await self._sla.create_indexes(
            [IndexModel([("id", ASCENDING)], unique=True, name="uq_sla_policy_id")]
        )
        await self._presence.create_indexes(
            [
                IndexModel([("user_id", ASCENDING)], unique=True, name="uq_presence_user_id"),
                IndexModel(
                    [("status", ASCENDING), ("updated_at", DESCENDING)], name="idx_presence_status"
                ),
            ]
        )
        await self._notifications.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_notifications_id"),
                IndexModel(
                    [
                        ("recipient_user_id", ASCENDING),
                        ("is_read", ASCENDING),
                        ("created_at", DESCENDING),
                    ],
                    name="idx_notifications_recipient_read_created",
                ),
            ]
        )

    async def create_ticket(self, ticket: SupportTicketRecord) -> SupportTicketRecord:
        await self._tickets.insert_one(ticket.model_dump(mode="python"))
        return ticket

    async def get_ticket_by_id(self, ticket_id: str) -> SupportTicketRecord | None:
        doc = await self._tickets.find_one({"id": ticket_id}, {"_id": 0})
        return SupportTicketRecord.model_validate(doc) if doc else None

    async def get_ticket_by_conversation_id(
        self, conversation_id: str
    ) -> SupportTicketRecord | None:
        doc = await self._tickets.find_one({"conversation_id": conversation_id}, {"_id": 0})
        return SupportTicketRecord.model_validate(doc) if doc else None

    async def get_ticket_by_escalation_id(self, escalation_id: str) -> SupportTicketRecord | None:
        doc = await self._tickets.find_one({"escalation_id": escalation_id}, {"_id": 0})
        return SupportTicketRecord.model_validate(doc) if doc else None

    async def update_ticket_fields(
        self, ticket_id: str, fields: dict[str, Any]
    ) -> SupportTicketRecord | None:
        now = utc_now()
        doc = await self._tickets.find_one_and_update(
            {"id": ticket_id},
            {"$set": {**fields, "updated_at": now}},
            projection={"_id": 0},
            return_document=True,
        )
        return SupportTicketRecord.model_validate(doc) if doc else None

    async def assign_ticket_atomically(
        self,
        *,
        ticket_id: str,
        expected_assigned_agent_id: str | None,
        require_unassigned: bool,
        fields: dict[str, Any],
    ) -> SupportTicketRecord | None:
        flt: dict[str, Any] = {"id": ticket_id}
        if require_unassigned:
            flt["assigned_agent_id"] = None
        elif expected_assigned_agent_id is not None:
            flt["assigned_agent_id"] = expected_assigned_agent_id
        now = utc_now()
        doc = await self._tickets.find_one_and_update(
            flt,
            {"$set": {**fields, "updated_at": now, "last_activity_at": now}},
            projection={"_id": 0},
            return_document=True,
        )
        return SupportTicketRecord.model_validate(doc) if doc else None

    async def query_tickets(
        self,
        *,
        customer_user_id: str | None = None,
        assigned_agent_id: str | None = None,
        unassigned_only: bool = False,
        include_unassigned_for_agent_id: str | None = None,
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        issue_category: str | None = None,
        search: str | None = None,
        sort_by: Literal["created_at", "updated_at", "resolution_due_at"] = "updated_at",
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[SupportTicketRecord], int]:
        conditions: list[dict[str, Any]] = []
        if customer_user_id:
            conditions.append({"customer_user_id": customer_user_id})
        if unassigned_only:
            conditions.append({"assigned_agent_id": None})
        elif assigned_agent_id:
            conditions.append({"assigned_agent_id": assigned_agent_id})
        elif include_unassigned_for_agent_id:
            conditions.append(
                {
                    "$or": [
                        {"assigned_agent_id": include_unassigned_for_agent_id},
                        {"assigned_agent_id": None},
                    ]
                }
            )
        if status:
            conditions.append({"status": status})
        if priority:
            conditions.append({"priority": priority})
        if issue_category and issue_category.strip():
            conditions.append({"issue_category": issue_category.strip()})
        if search and search.strip():
            escaped = re.escape(search.strip())
            conditions.append(
                {
                    "$or": [
                        {"ticket_number": {"$regex": escaped, "$options": "i"}},
                        {"subject": {"$regex": escaped, "$options": "i"}},
                        {"summary": {"$regex": escaped, "$options": "i"}},
                        {"customer_email": {"$regex": escaped, "$options": "i"}},
                        {"customer_name": {"$regex": escaped, "$options": "i"}},
                    ]
                }
            )

        flt: dict[str, Any] = {"$and": conditions} if conditions else {}
        total = await self._tickets.count_documents(flt)
        direction = ASCENDING if sort_order == "asc" else DESCENDING
        skip = max(0, (page - 1) * page_size)
        cursor = (
            self._tickets.find(flt, {"_id": 0}).sort(sort_by, direction).skip(skip).limit(page_size)
        )
        items = [SupportTicketRecord.model_validate(doc) async for doc in cursor]
        return items, int(total)

    async def list_all_tickets_since(
        self,
        *,
        since: datetime | None = None,
        limit: int = 2000,
    ) -> list[SupportTicketRecord]:
        flt: dict[str, Any] = {"created_at": {"$gte": since}} if since else {}
        cursor = self._tickets.find(flt, {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        return [SupportTicketRecord.model_validate(doc) async for doc in cursor]

    async def add_internal_note(self, note: TicketInternalNoteRecord) -> TicketInternalNoteRecord:
        await self._notes.insert_one(note.model_dump(mode="python"))
        return note

    async def list_internal_notes(
        self, ticket_id: str, *, limit: int = 200
    ) -> list[TicketInternalNoteRecord]:
        cursor = (
            self._notes.find({"ticket_id": ticket_id}, {"_id": 0})
            .sort("created_at", ASCENDING)
            .limit(limit)
        )
        return [TicketInternalNoteRecord.model_validate(doc) async for doc in cursor]

    async def get_sla_policy(self) -> SLAPolicyRecord:
        doc = await self._sla.find_one({"id": "default"}, {"_id": 0})
        if doc is None:
            default_policy = SLAPolicyRecord()
            await self._sla.update_one(
                {"id": "default"},
                {"$setOnInsert": default_policy.model_dump(mode="python")},
                upsert=True,
            )
            return default_policy
        return SLAPolicyRecord.model_validate(doc)

    async def save_sla_policy(self, policy: SLAPolicyRecord) -> SLAPolicyRecord:
        updated = policy.model_copy(update={"id": "default", "updated_at": utc_now()})
        await self._sla.update_one(
            {"id": "default"},
            {"$set": updated.model_dump(mode="python")},
            upsert=True,
        )
        return updated

    async def upsert_presence(self, presence: AgentPresenceRecord) -> AgentPresenceRecord:
        await self._presence.update_one(
            {"user_id": presence.user_id},
            {"$set": presence.model_dump(mode="python")},
            upsert=True,
        )
        return presence

    async def get_presence(self, user_id: str) -> AgentPresenceRecord | None:
        doc = await self._presence.find_one({"user_id": user_id}, {"_id": 0})
        return AgentPresenceRecord.model_validate(doc) if doc else None

    async def list_presences(self) -> list[AgentPresenceRecord]:
        cursor = self._presence.find({}, {"_id": 0})
        return [AgentPresenceRecord.model_validate(doc) async for doc in cursor]

    async def create_notification(self, notification: NotificationRecord) -> NotificationRecord:
        await self._notifications.insert_one(notification.model_dump(mode="python"))
        return notification

    async def query_notifications(
        self,
        *,
        recipient_user_id: str,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[NotificationRecord], int, int]:
        base_flt: dict[str, Any] = {"recipient_user_id": recipient_user_id}
        unread_count = await self._notifications.count_documents({**base_flt, "is_read": False})
        flt = {**base_flt, "is_read": False} if unread_only else base_flt
        total = await self._notifications.count_documents(flt)
        skip = max(0, (page - 1) * page_size)
        cursor = (
            self._notifications.find(flt, {"_id": 0})
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = [NotificationRecord.model_validate(doc) async for doc in cursor]
        return items, int(total), int(unread_count)

    async def mark_notification_read(
        self, *, notification_id: str, recipient_user_id: str
    ) -> NotificationRecord | None:
        doc = await self._notifications.find_one_and_update(
            {"id": notification_id, "recipient_user_id": recipient_user_id},
            {"$set": {"is_read": True, "read_at": utc_now()}},
            projection={"_id": 0},
            return_document=True,
        )
        return NotificationRecord.model_validate(doc) if doc else None

    async def mark_all_notifications_read(self, *, recipient_user_id: str) -> int:
        res = await self._notifications.update_many(
            {"recipient_user_id": recipient_user_id, "is_read": False},
            {"$set": {"is_read": True, "read_at": utc_now()}},
        )
        return int(res.modified_count)


class InMemoryOperationsRepository(OperationsRepository):
    """Thread/async-safe deterministic in-memory parity implementation."""

    def __init__(self) -> None:
        self._tickets: dict[str, SupportTicketRecord] = {}
        self._notes: dict[str, list[TicketInternalNoteRecord]] = {}
        self._sla: SLAPolicyRecord = SLAPolicyRecord()
        self._presence: dict[str, AgentPresenceRecord] = {}
        self._notifications: dict[str, NotificationRecord] = {}
        self._lock = asyncio.Lock()

    async def ensure_indexes(self) -> None:
        return None

    async def create_ticket(self, ticket: SupportTicketRecord) -> SupportTicketRecord:
        async with self._lock:
            stored = ticket.model_copy(deep=True)
            self._tickets[stored.id] = stored
            return stored.model_copy(deep=True)

    async def get_ticket_by_id(self, ticket_id: str) -> SupportTicketRecord | None:
        t = self._tickets.get(ticket_id)
        return t.model_copy(deep=True) if t else None

    async def get_ticket_by_conversation_id(
        self, conversation_id: str
    ) -> SupportTicketRecord | None:
        for t in self._tickets.values():
            if t.conversation_id == conversation_id:
                return t.model_copy(deep=True)
        return None

    async def get_ticket_by_escalation_id(self, escalation_id: str) -> SupportTicketRecord | None:
        for t in self._tickets.values():
            if t.escalation_id == escalation_id:
                return t.model_copy(deep=True)
        return None

    async def update_ticket_fields(
        self, ticket_id: str, fields: dict[str, Any]
    ) -> SupportTicketRecord | None:
        async with self._lock:
            existing = self._tickets.get(ticket_id)
            if existing is None:
                return None
            merged = {**existing.model_dump(mode="python"), **fields, "updated_at": utc_now()}
            updated = SupportTicketRecord.model_validate(merged)
            self._tickets[ticket_id] = updated
            return updated.model_copy(deep=True)

    async def assign_ticket_atomically(
        self,
        *,
        ticket_id: str,
        expected_assigned_agent_id: str | None,
        require_unassigned: bool,
        fields: dict[str, Any],
    ) -> SupportTicketRecord | None:
        async with self._lock:
            existing = self._tickets.get(ticket_id)
            if existing is None:
                return None
            if require_unassigned and existing.assigned_agent_id is not None:
                return None
            if (
                not require_unassigned
                and expected_assigned_agent_id is not None
                and existing.assigned_agent_id != expected_assigned_agent_id
            ):
                return None
            now = utc_now()
            merged = {
                **existing.model_dump(mode="python"),
                **fields,
                "updated_at": now,
                "last_activity_at": now,
            }
            updated = SupportTicketRecord.model_validate(merged)
            self._tickets[ticket_id] = updated
            return updated.model_copy(deep=True)

    async def query_tickets(
        self,
        *,
        customer_user_id: str | None = None,
        assigned_agent_id: str | None = None,
        unassigned_only: bool = False,
        include_unassigned_for_agent_id: str | None = None,
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        issue_category: str | None = None,
        search: str | None = None,
        sort_by: Literal["created_at", "updated_at", "resolution_due_at"] = "updated_at",
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[SupportTicketRecord], int]:
        needle = search.strip().lower() if search else ""
        filtered: list[SupportTicketRecord] = []
        for t in self._tickets.values():
            if customer_user_id and t.customer_user_id != customer_user_id:
                continue
            if unassigned_only and t.assigned_agent_id is not None:
                continue
            if assigned_agent_id and t.assigned_agent_id != assigned_agent_id:
                continue
            if include_unassigned_for_agent_id and t.assigned_agent_id not in (
                include_unassigned_for_agent_id,
                None,
            ):
                continue
            if status and t.status != status:
                continue
            if priority and t.priority != priority:
                continue
            if issue_category and t.issue_category != issue_category.strip():
                continue
            if needle:
                hay = " ".join(
                    [
                        t.ticket_number,
                        t.subject,
                        t.summary,
                        t.customer_email or "",
                        t.customer_name or "",
                    ]
                ).lower()
                if needle not in hay:
                    continue
            filtered.append(t.model_copy(deep=True))

        filtered.sort(key=lambda item: getattr(item, sort_by), reverse=(sort_order == "desc"))
        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], total

    async def list_all_tickets_since(
        self,
        *,
        since: datetime | None = None,
        limit: int = 2000,
    ) -> list[SupportTicketRecord]:
        items = [
            t.model_copy(deep=True)
            for t in self._tickets.values()
            if since is None or t.created_at >= since
        ]
        items.sort(key=lambda t: t.created_at, reverse=True)
        return items[:limit]

    async def add_internal_note(self, note: TicketInternalNoteRecord) -> TicketInternalNoteRecord:
        async with self._lock:
            stored = note.model_copy(deep=True)
            self._notes.setdefault(stored.ticket_id, []).append(stored)
            return stored.model_copy(deep=True)

    async def list_internal_notes(
        self, ticket_id: str, *, limit: int = 200
    ) -> list[TicketInternalNoteRecord]:
        return [n.model_copy(deep=True) for n in self._notes.get(ticket_id, [])[:limit]]

    async def get_sla_policy(self) -> SLAPolicyRecord:
        return self._sla.model_copy(deep=True)

    async def save_sla_policy(self, policy: SLAPolicyRecord) -> SLAPolicyRecord:
        async with self._lock:
            self._sla = policy.model_copy(update={"id": "default", "updated_at": utc_now()})
            return self._sla.model_copy(deep=True)

    async def upsert_presence(self, presence: AgentPresenceRecord) -> AgentPresenceRecord:
        async with self._lock:
            stored = presence.model_copy(deep=True)
            self._presence[stored.user_id] = stored
            return stored.model_copy(deep=True)

    async def get_presence(self, user_id: str) -> AgentPresenceRecord | None:
        p = self._presence.get(user_id)
        return p.model_copy(deep=True) if p else None

    async def list_presences(self) -> list[AgentPresenceRecord]:
        return [p.model_copy(deep=True) for p in self._presence.values()]

    async def create_notification(self, notification: NotificationRecord) -> NotificationRecord:
        async with self._lock:
            stored = notification.model_copy(deep=True)
            self._notifications[stored.id] = stored
            return stored.model_copy(deep=True)

    async def query_notifications(
        self,
        *,
        recipient_user_id: str,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[NotificationRecord], int, int]:
        mine = [
            n.model_copy(deep=True)
            for n in self._notifications.values()
            if n.recipient_user_id == recipient_user_id
        ]
        mine.sort(key=lambda n: n.created_at, reverse=True)
        unread_count = sum(1 for n in mine if not n.is_read)
        filtered = [n for n in mine if not n.is_read] if unread_only else mine
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], len(filtered), unread_count

    async def mark_notification_read(
        self, *, notification_id: str, recipient_user_id: str
    ) -> NotificationRecord | None:
        async with self._lock:
            notif = self._notifications.get(notification_id)
            if notif is None or notif.recipient_user_id != recipient_user_id:
                return None
            notif.is_read = True
            notif.read_at = utc_now()
            return notif.model_copy(deep=True)

    async def mark_all_notifications_read(self, *, recipient_user_id: str) -> int:
        async with self._lock:
            count = 0
            now = utc_now()
            for n in self._notifications.values():
                if n.recipient_user_id == recipient_user_id and not n.is_read:
                    n.is_read = True
                    n.read_at = now
                    count += 1
            return count
