"""MongoDB Atlas & in-memory repositories for Conversations, Messages, Issues, and Escalations."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.models.user import utc_now
from app.models.voice_ai import (
    ConversationMessageRecord,
    ConversationRecord,
    ConversationStatus,
    EscalationRecord,
    EscalationStatus,
    IssueResolutionRecord,
    ResolutionStatus,
)


class ConversationRepository(ABC):
    """Persistence contract for conversations, messages, issue tracking, and escalations."""

    @abstractmethod
    async def ensure_indexes(self) -> None:
        """Create indexes across conversation and resolution collections."""

    # Conversations
    @abstractmethod
    async def create_conversation(self, conv: ConversationRecord) -> ConversationRecord:
        """Persist a new conversation."""

    @abstractmethod
    async def get_conversation_by_id(self, conversation_id: str) -> ConversationRecord | None:
        """Load a conversation by ID."""

    @abstractmethod
    async def update_conversation(
        self, conversation_id: str, fields: dict[str, Any]
    ) -> ConversationRecord | None:
        """Update conversation metadata and status."""

    @abstractmethod
    async def query_conversations(
        self,
        *,
        user_id: str | None = None,
        status: ConversationStatus | None = None,
        language: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[ConversationRecord], int]:
        """List paginated conversations ordered by newest activity."""

    # Messages
    @abstractmethod
    async def append_message(self, message: ConversationMessageRecord) -> ConversationMessageRecord:
        """Append a message record and increment parent message count."""

    @abstractmethod
    async def list_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 200,
    ) -> list[ConversationMessageRecord]:
        """List chronological messages for a conversation."""

    # Issue Resolutions
    @abstractmethod
    async def create_issue(self, issue: IssueResolutionRecord) -> IssueResolutionRecord:
        """Create an issue resolution record."""

    @abstractmethod
    async def get_issue_by_id(self, issue_id: str) -> IssueResolutionRecord | None:
        """Fetch an issue resolution by issue ID."""

    @abstractmethod
    async def get_issue_by_conversation_id(
        self, conversation_id: str
    ) -> IssueResolutionRecord | None:
        """Fetch an issue resolution by conversation ID."""

    @abstractmethod
    async def update_issue(
        self, issue_id: str, fields: dict[str, Any]
    ) -> IssueResolutionRecord | None:
        """Update an issue resolution record."""

    @abstractmethod
    async def query_issues(
        self,
        *,
        user_id: str | None = None,
        status: ResolutionStatus | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[IssueResolutionRecord], int]:
        """List paginated issue resolutions."""

    # Escalations
    @abstractmethod
    async def create_escalation(self, escalation: EscalationRecord) -> EscalationRecord:
        """Create a persistent human escalation record."""

    @abstractmethod
    async def get_escalation_by_id(self, escalation_id: str) -> EscalationRecord | None:
        """Fetch an escalation record by ID."""

    @abstractmethod
    async def get_escalation_by_conversation_id(
        self, conversation_id: str
    ) -> EscalationRecord | None:
        """Fetch escalation for a conversation if one exists."""

    @abstractmethod
    async def query_escalations(
        self,
        *,
        user_id: str | None = None,
        status: EscalationStatus | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[EscalationRecord], int]:
        """List paginated escalation records ordered by newest first."""

    @abstractmethod
    async def update_escalation(
        self, escalation_id: str, fields: dict[str, Any]
    ) -> EscalationRecord | None:
        """Update an escalation record cleanly."""

    @abstractmethod
    async def list_conversations_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[ConversationRecord]:
        """List bounded conversations for analytics aggregations."""

    @abstractmethod
    async def list_issues_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[IssueResolutionRecord]:
        """List bounded issues for analytics aggregations."""

    @abstractmethod
    async def list_escalations_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[EscalationRecord]:
        """List bounded escalations for analytics aggregations."""

    @abstractmethod
    async def list_messages_since(
        self, *, since: datetime | None = None, limit: int = 5000
    ) -> list[ConversationMessageRecord]:
        """List bounded messages for analytics aggregations."""


class MongoConversationRepository(ConversationRepository):
    """PyMongo Async persistence for voice conversations, issues, and escalations."""

    def __init__(self, database: AsyncDatabase[dict[str, Any]]) -> None:
        self._conversations = database["conversations"]
        self._messages = database["conversation_messages"]
        self._issues = database["issue_resolutions"]
        self._escalations = database["escalations"]

    async def ensure_indexes(self) -> None:
        await self._conversations.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_conversations_id"),
                IndexModel(
                    [("user_id", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_conversations_user_created",
                ),
                IndexModel(
                    [("status", ASCENDING), ("updated_at", DESCENDING)],
                    name="idx_conversations_status_updated",
                ),
            ]
        )
        await self._messages.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_conv_messages_id"),
                IndexModel(
                    [("conversation_id", ASCENDING), ("created_at", ASCENDING)],
                    name="idx_conv_messages_conv_created",
                ),
            ]
        )
        await self._issues.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_issues_id"),
                IndexModel([("conversation_id", ASCENDING)], unique=True, name="uq_issues_conv"),
                IndexModel(
                    [("user_id", ASCENDING), ("status", ASCENDING)],
                    name="idx_issues_user_status",
                ),
            ]
        )
        await self._escalations.create_indexes(
            [
                IndexModel([("id", ASCENDING)], unique=True, name="uq_escalations_id"),
                IndexModel(
                    [("conversation_id", ASCENDING)],
                    name="idx_escalations_conv",
                ),
                IndexModel(
                    [("status", ASCENDING), ("priority", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_escalations_status_priority",
                ),
            ]
        )

    async def create_conversation(self, conv: ConversationRecord) -> ConversationRecord:
        await self._conversations.insert_one(conv.model_dump(mode="python"))
        return conv

    async def get_conversation_by_id(self, conversation_id: str) -> ConversationRecord | None:
        doc = await self._conversations.find_one({"id": conversation_id}, {"_id": 0})
        return ConversationRecord.model_validate(doc) if doc else None

    async def update_conversation(
        self, conversation_id: str, fields: dict[str, Any]
    ) -> ConversationRecord | None:
        doc = await self._conversations.find_one_and_update(
            {"id": conversation_id},
            {"$set": {**fields, "updated_at": utc_now()}},
            projection={"_id": 0},
            return_document=True,
        )
        return ConversationRecord.model_validate(doc) if doc else None

    async def query_conversations(
        self,
        *,
        user_id: str | None = None,
        status: ConversationStatus | None = None,
        language: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[ConversationRecord], int]:
        flt: dict[str, Any] = {}
        if user_id:
            flt["user_id"] = user_id
        if status:
            flt["status"] = status
        if language:
            flt["language"] = language.lower()

        total = await self._conversations.count_documents(flt)
        skip = max(0, (page - 1) * page_size)
        cursor = (
            self._conversations.find(flt, {"_id": 0})
            .sort("updated_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = [ConversationRecord.model_validate(doc) async for doc in cursor]
        return items, int(total)

    async def append_message(self, message: ConversationMessageRecord) -> ConversationMessageRecord:
        await self._messages.insert_one(message.model_dump(mode="python"))
        await self._conversations.update_one(
            {"id": message.conversation_id},
            {"$inc": {"message_count": 1}, "$set": {"updated_at": utc_now()}},
        )
        return message

    async def list_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 200,
    ) -> list[ConversationMessageRecord]:
        cursor = (
            self._messages.find({"conversation_id": conversation_id}, {"_id": 0})
            .sort("created_at", ASCENDING)
            .limit(limit)
        )
        return [ConversationMessageRecord.model_validate(doc) async for doc in cursor]

    async def create_issue(self, issue: IssueResolutionRecord) -> IssueResolutionRecord:
        await self._issues.insert_one(issue.model_dump(mode="python"))
        return issue

    async def get_issue_by_id(self, issue_id: str) -> IssueResolutionRecord | None:
        doc = await self._issues.find_one({"id": issue_id}, {"_id": 0})
        return IssueResolutionRecord.model_validate(doc) if doc else None

    async def get_issue_by_conversation_id(
        self, conversation_id: str
    ) -> IssueResolutionRecord | None:
        doc = await self._issues.find_one({"conversation_id": conversation_id}, {"_id": 0})
        return IssueResolutionRecord.model_validate(doc) if doc else None

    async def update_issue(
        self, issue_id: str, fields: dict[str, Any]
    ) -> IssueResolutionRecord | None:
        doc = await self._issues.find_one_and_update(
            {"id": issue_id},
            {"$set": {**fields, "updated_at": utc_now()}},
            projection={"_id": 0},
            return_document=True,
        )
        return IssueResolutionRecord.model_validate(doc) if doc else None

    async def query_issues(
        self,
        *,
        user_id: str | None = None,
        status: ResolutionStatus | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[IssueResolutionRecord], int]:
        flt: dict[str, Any] = {}
        if user_id:
            flt["user_id"] = user_id
        if status:
            flt["status"] = status
        if category:
            flt["category"] = category

        total = await self._issues.count_documents(flt)
        skip = max(0, (page - 1) * page_size)
        cursor = (
            self._issues.find(flt, {"_id": 0})
            .sort("updated_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = [IssueResolutionRecord.model_validate(doc) async for doc in cursor]
        return items, int(total)

    async def create_escalation(self, escalation: EscalationRecord) -> EscalationRecord:
        await self._escalations.insert_one(escalation.model_dump(mode="python"))
        return escalation

    async def get_escalation_by_id(self, escalation_id: str) -> EscalationRecord | None:
        doc = await self._escalations.find_one({"id": escalation_id}, {"_id": 0})
        return EscalationRecord.model_validate(doc) if doc else None

    async def get_escalation_by_conversation_id(
        self, conversation_id: str
    ) -> EscalationRecord | None:
        doc = await self._escalations.find_one({"conversation_id": conversation_id}, {"_id": 0})
        return EscalationRecord.model_validate(doc) if doc else None

    async def query_escalations(
        self,
        *,
        user_id: str | None = None,
        status: EscalationStatus | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[EscalationRecord], int]:
        flt: dict[str, Any] = {}
        if user_id:
            flt["user_id"] = user_id
        if status:
            flt["status"] = status

        total = await self._escalations.count_documents(flt)
        skip = max(0, (page - 1) * page_size)
        cursor = (
            self._escalations.find(flt, {"_id": 0})
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = [EscalationRecord.model_validate(doc) async for doc in cursor]
        return items, int(total)

    async def update_escalation(
        self, escalation_id: str, fields: dict[str, Any]
    ) -> EscalationRecord | None:
        doc = await self._escalations.find_one_and_update(
            {"id": escalation_id},
            {"$set": {**fields, "updated_at": utc_now()}},
            projection={"_id": 0},
            return_document=True,
        )
        return EscalationRecord.model_validate(doc) if doc else None

    async def list_conversations_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[ConversationRecord]:
        flt: dict[str, Any] = {"created_at": {"$gte": since}} if since else {}
        cursor = (
            self._conversations.find(flt, {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        )
        return [ConversationRecord.model_validate(doc) async for doc in cursor]

    async def list_issues_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[IssueResolutionRecord]:
        flt: dict[str, Any] = {"created_at": {"$gte": since}} if since else {}
        cursor = self._issues.find(flt, {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        return [IssueResolutionRecord.model_validate(doc) async for doc in cursor]

    async def list_escalations_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[EscalationRecord]:
        flt: dict[str, Any] = {"created_at": {"$gte": since}} if since else {}
        cursor = self._escalations.find(flt, {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        return [EscalationRecord.model_validate(doc) async for doc in cursor]

    async def list_messages_since(
        self, *, since: datetime | None = None, limit: int = 5000
    ) -> list[ConversationMessageRecord]:
        flt: dict[str, Any] = {"created_at": {"$gte": since}} if since else {}
        cursor = self._messages.find(flt, {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        return [ConversationMessageRecord.model_validate(doc) async for doc in cursor]


class InMemoryConversationRepository(ConversationRepository):
    """Thread/async-safe isolated in-memory implementation matching MongoConversationRepository."""

    def __init__(self) -> None:
        self._conversations: dict[str, ConversationRecord] = {}
        self._messages: dict[str, list[ConversationMessageRecord]] = {}
        self._issues: dict[str, IssueResolutionRecord] = {}
        self._escalations: dict[str, EscalationRecord] = {}
        self._lock = asyncio.Lock()

    async def ensure_indexes(self) -> None:
        return None

    async def create_conversation(self, conv: ConversationRecord) -> ConversationRecord:
        async with self._lock:
            stored = conv.model_copy(deep=True)
            self._conversations[stored.id] = stored
            self._messages.setdefault(stored.id, [])
            return stored.model_copy(deep=True)

    async def get_conversation_by_id(self, conversation_id: str) -> ConversationRecord | None:
        conv = self._conversations.get(conversation_id)
        return conv.model_copy(deep=True) if conv else None

    async def update_conversation(
        self, conversation_id: str, fields: dict[str, Any]
    ) -> ConversationRecord | None:
        async with self._lock:
            existing = self._conversations.get(conversation_id)
            if existing is None:
                return None
            merged = {**existing.model_dump(mode="python"), **fields, "updated_at": utc_now()}
            updated = ConversationRecord.model_validate(merged)
            self._conversations[conversation_id] = updated
            return updated.model_copy(deep=True)

    async def query_conversations(
        self,
        *,
        user_id: str | None = None,
        status: ConversationStatus | None = None,
        language: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[ConversationRecord], int]:
        filtered = [
            c.model_copy(deep=True)
            for c in self._conversations.values()
            if (user_id is None or c.user_id == user_id)
            and (status is None or c.status == status)
            and (language is None or c.language.lower() == language.lower())
        ]
        filtered.sort(key=lambda c: c.updated_at, reverse=True)
        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], total

    async def append_message(self, message: ConversationMessageRecord) -> ConversationMessageRecord:
        async with self._lock:
            stored = message.model_copy(deep=True)
            self._messages.setdefault(stored.conversation_id, []).append(stored)
            parent = self._conversations.get(stored.conversation_id)
            if parent is not None:
                parent.message_count += 1
                parent.updated_at = utc_now()
            return stored.model_copy(deep=True)

    async def list_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 200,
    ) -> list[ConversationMessageRecord]:
        items = self._messages.get(conversation_id, [])
        return [m.model_copy(deep=True) for m in items[:limit]]

    async def create_issue(self, issue: IssueResolutionRecord) -> IssueResolutionRecord:
        async with self._lock:
            stored = issue.model_copy(deep=True)
            self._issues[stored.id] = stored
            return stored.model_copy(deep=True)

    async def get_issue_by_id(self, issue_id: str) -> IssueResolutionRecord | None:
        issue = self._issues.get(issue_id)
        return issue.model_copy(deep=True) if issue else None

    async def get_issue_by_conversation_id(
        self, conversation_id: str
    ) -> IssueResolutionRecord | None:
        for issue in self._issues.values():
            if issue.conversation_id == conversation_id:
                return issue.model_copy(deep=True)
        return None

    async def update_issue(
        self, issue_id: str, fields: dict[str, Any]
    ) -> IssueResolutionRecord | None:
        async with self._lock:
            existing = self._issues.get(issue_id)
            if existing is None:
                return None
            merged = {**existing.model_dump(mode="python"), **fields, "updated_at": utc_now()}
            updated = IssueResolutionRecord.model_validate(merged)
            self._issues[issue_id] = updated
            return updated.model_copy(deep=True)

    async def query_issues(
        self,
        *,
        user_id: str | None = None,
        status: ResolutionStatus | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[IssueResolutionRecord], int]:
        filtered = [
            i.model_copy(deep=True)
            for i in self._issues.values()
            if (user_id is None or i.user_id == user_id)
            and (status is None or i.status == status)
            and (category is None or i.category == category)
        ]
        filtered.sort(key=lambda i: i.updated_at, reverse=True)
        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], total

    async def create_escalation(self, escalation: EscalationRecord) -> EscalationRecord:
        async with self._lock:
            stored = escalation.model_copy(deep=True)
            self._escalations[stored.id] = stored
            return stored.model_copy(deep=True)

    async def get_escalation_by_id(self, escalation_id: str) -> EscalationRecord | None:
        esc = self._escalations.get(escalation_id)
        return esc.model_copy(deep=True) if esc else None

    async def get_escalation_by_conversation_id(
        self, conversation_id: str
    ) -> EscalationRecord | None:
        for esc in self._escalations.values():
            if esc.conversation_id == conversation_id:
                return esc.model_copy(deep=True)
        return None

    async def query_escalations(
        self,
        *,
        user_id: str | None = None,
        status: EscalationStatus | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> tuple[list[EscalationRecord], int]:
        items = [
            e.model_copy(deep=True)
            for e in self._escalations.values()
            if (user_id is None or e.user_id == user_id) and (status is None or e.status == status)
        ]
        items.sort(key=lambda e: e.created_at, reverse=True)
        total = len(items)
        start = max(0, (page - 1) * page_size)
        return items[start : start + page_size], total

    async def update_escalation(
        self, escalation_id: str, fields: dict[str, Any]
    ) -> EscalationRecord | None:
        async with self._lock:
            existing = self._escalations.get(escalation_id)
            if existing is None:
                return None
            merged = {**existing.model_dump(mode="python"), **fields, "updated_at": utc_now()}
            updated = EscalationRecord.model_validate(merged)
            self._escalations[escalation_id] = updated
            return updated.model_copy(deep=True)

    async def list_conversations_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[ConversationRecord]:
        items = [
            c.model_copy(deep=True)
            for c in self._conversations.values()
            if since is None or c.created_at >= since
        ]
        items.sort(key=lambda c: c.created_at, reverse=True)
        return items[:limit]

    async def list_issues_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[IssueResolutionRecord]:
        items = [
            i.model_copy(deep=True)
            for i in self._issues.values()
            if since is None or i.created_at >= since
        ]
        items.sort(key=lambda i: i.created_at, reverse=True)
        return items[:limit]

    async def list_escalations_since(
        self, *, since: datetime | None = None, limit: int = 2000
    ) -> list[EscalationRecord]:
        items = [
            e.model_copy(deep=True)
            for e in self._escalations.values()
            if since is None or e.created_at >= since
        ]
        items.sort(key=lambda e: e.created_at, reverse=True)
        return items[:limit]

    async def list_messages_since(
        self, *, since: datetime | None = None, limit: int = 5000
    ) -> list[ConversationMessageRecord]:
        flat = [
            m.model_copy(deep=True)
            for msgs in self._messages.values()
            for m in msgs
            if since is None or m.created_at >= since
        ]
        flat.sort(key=lambda m: m.created_at, reverse=True)
        return flat[:limit]
