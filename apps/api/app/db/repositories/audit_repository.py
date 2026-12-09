"""Append-only security audit log repository (MongoDB Atlas + isolated test implementation)."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime
from typing import Any, Protocol

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.models.audit import AuditEventRecord, AuditOutcome


class AuditRepository(Protocol):
    """Append-only persistence interface for security audit events."""

    async def ensure_indexes(self) -> None: ...

    async def append_event(self, event: AuditEventRecord) -> AuditEventRecord: ...

    async def query_events(
        self,
        *,
        event_type: str | None = None,
        outcome: AuditOutcome | None = None,
        actor_user_id: str | None = None,
        target_user_id: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditEventRecord], int]: ...


class MongoAuditRepository:
    """PyMongo Async append-only audit store with query-aligned compound indexes."""

    COLLECTION_NAME = "security_audit_logs"

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._collection = database[self.COLLECTION_NAME]

    async def ensure_indexes(self) -> None:
        """Create indexes supporting fast time-ordered filtering by event, actor, and outcome."""
        await self._collection.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_audit_id"),
                IndexModel([("created_at", DESCENDING)], name="idx_audit_created_at"),
                IndexModel(
                    [("event_type", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_audit_event_created",
                ),
                IndexModel(
                    [("actor_user_id", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_audit_actor_created",
                ),
                IndexModel(
                    [("outcome", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_audit_outcome_created",
                ),
            ]
        )

    async def append_event(self, event: AuditEventRecord) -> AuditEventRecord:
        """Append a single immutable audit event record."""
        await self._collection.insert_one(event.model_dump(mode="python"))
        return event

    async def query_events(
        self,
        *,
        event_type: str | None = None,
        outcome: AuditOutcome | None = None,
        actor_user_id: str | None = None,
        target_user_id: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditEventRecord], int]:
        conditions: list[dict[str, Any]] = []

        if event_type and event_type.strip():
            conditions.append({"event_type": event_type.strip()})
        if outcome is not None:
            conditions.append({"outcome": outcome})
        if actor_user_id and actor_user_id.strip():
            conditions.append({"actor_user_id": actor_user_id.strip()})
        if target_user_id and target_user_id.strip():
            conditions.append({"target_user_id": target_user_id.strip()})

        if date_from is not None or date_to is not None:
            date_filter: dict[str, Any] = {}
            if date_from is not None:
                date_filter["$gte"] = date_from
            if date_to is not None:
                date_filter["$lte"] = date_to
            conditions.append({"created_at": date_filter})

        if search and search.strip():
            escaped = re.escape(search.strip())
            conditions.append(
                {
                    "$or": [
                        {"event_type": {"$regex": escaped, "$options": "i"}},
                        {"actor_user_id": {"$regex": escaped, "$options": "i"}},
                        {"target_user_id": {"$regex": escaped, "$options": "i"}},
                        {"request_id": {"$regex": escaped, "$options": "i"}},
                    ]
                }
            )

        flt: dict[str, Any] = {"$and": conditions} if conditions else {}
        total = int(await self._collection.count_documents(flt))
        if total == 0:
            return [], 0

        skip = max(0, (page - 1) * page_size)
        cursor = (
            self._collection.find(flt).sort("created_at", DESCENDING).skip(skip).limit(page_size)
        )
        docs = await cursor.to_list(length=page_size)
        return [
            AuditEventRecord.model_validate({k: v for k, v in d.items() if k != "_id"})
            for d in docs
        ], total


class InMemoryAuditRepository:
    """In-memory append-only audit store for isolated unit & API tests."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._events: list[AuditEventRecord] = []

    async def ensure_indexes(self) -> None:
        return None

    async def append_event(self, event: AuditEventRecord) -> AuditEventRecord:
        async with self._lock:
            self._events.append(event.model_copy(deep=True))
            return event.model_copy(deep=True)

    async def query_events(
        self,
        *,
        event_type: str | None = None,
        outcome: AuditOutcome | None = None,
        actor_user_id: str | None = None,
        target_user_id: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditEventRecord], int]:
        needle = search.strip().lower() if search and search.strip() else None
        filtered: list[AuditEventRecord] = []

        for ev in self._events:
            if event_type and event_type.strip() and ev.event_type != event_type.strip():
                continue
            if outcome is not None and ev.outcome != outcome:
                continue
            if (
                actor_user_id
                and actor_user_id.strip()
                and ev.actor_user_id != actor_user_id.strip()
            ):
                continue
            if (
                target_user_id
                and target_user_id.strip()
                and ev.target_user_id != target_user_id.strip()
            ):
                continue
            if date_from is not None and ev.created_at < date_from:
                continue
            if date_to is not None and ev.created_at > date_to:
                continue
            if needle:
                haystack = " ".join(
                    filter(
                        None,
                        [ev.event_type, ev.actor_user_id, ev.target_user_id, ev.request_id],
                    )
                ).lower()
                if needle not in haystack:
                    continue
            filtered.append(ev.model_copy(deep=True))

        filtered.sort(key=lambda e: e.created_at, reverse=True)
        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], total
