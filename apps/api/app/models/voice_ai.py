"""Persistent models for Knowledge Base, Conversations, Issue Resolution & Escalations."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.user import utc_now

ResolutionStatus = Literal[
    "NEW",
    "UNDERSTANDING",
    "INVESTIGATING",
    "AWAITING_CUSTOMER",
    "RESOLUTION_PROPOSED",
    "RESOLVED",
    "ESCALATED",
    "CLOSED",
]

MessageType = Literal[
    "USER_TEXT",
    "USER_AUDIO_TRANSCRIPTION",
    "AI_TEXT",
    "AI_AUDIO_RESPONSE",
    "AGENT_TEXT",
    "SYSTEM_EVENT",
]

ConversationStatus = Literal["active", "ended"]
HandlingMode = Literal["ai", "human"]
KnowledgeArticleStatus = Literal["draft", "published", "archived"]
EscalationPriority = Literal["low", "medium", "high", "urgent"]
EscalationStatus = Literal[
    "open",
    "assigned",
    "in_progress",
    "waiting",
    "in_review",
    "resolved",
    "closed",
]


class KnowledgeArticleRecord(BaseModel):
    """Persistent support knowledge article stored in MongoDB `knowledge_articles`."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    category: str
    description: str
    content: str
    keywords: list[str] = Field(default_factory=list)
    language: str = "en"
    status: KnowledgeArticleStatus = "draft"
    version: int = 1
    created_by: str
    updated_by: str
    published_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ConversationRecord(BaseModel):
    """Persistent voice/text support session stored in `conversations`."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    language: str = "en"
    status: ConversationStatus = "active"
    resolution_status: ResolutionStatus = "NEW"
    issue_category: str | None = None
    intent_id: str | None = None
    troubleshooting_step_index: int = 0
    attempted_steps: list[str] = Field(default_factory=list)
    unresolved_attempts: int = 0
    referenced_article_ids: list[str] = Field(default_factory=list)
    escalation_id: str | None = None
    linked_ticket_id: str | None = None
    handling_mode: HandlingMode = "ai"
    summary: str | None = None
    message_count: int = 0
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    ended_at: datetime | None = None


class ConversationMessageRecord(BaseModel):
    """Single conversation turn or event stored in `conversation_messages` (no raw audio)."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    conversation_id: str
    user_id: str
    message_type: MessageType
    sender_role: Literal["customer", "assistant", "agent", "system"]
    content: str
    language: str = "en"
    detected_language: str | None = None
    transcript_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    intent: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    referenced_article_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class IssueResolutionRecord(BaseModel):
    """Structured issue resolution tracking linked 1:1 with a conversation."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    conversation_id: str
    user_id: str
    category: str = "general_enquiries"
    intent_id: str = "general_enquiry"
    status: ResolutionStatus = "NEW"
    collected_entities: dict[str, str] = Field(default_factory=dict)
    attempted_steps: list[str] = Field(default_factory=list)
    knowledge_article_ids: list[str] = Field(default_factory=list)
    resolution_summary: str | None = None
    confirmed_by_customer: bool = False
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None


class EscalationRecord(BaseModel):
    """Persistent human-agent handoff record queued for Stage 4/Prompt 3 operations."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    conversation_id: str
    issue_id: str | None = None
    user_id: str
    issue_category: str
    summary: str
    original_customer_messages: list[str] = Field(default_factory=list)
    ai_responses: list[str] = Field(default_factory=list)
    attempted_steps: list[str] = Field(default_factory=list)
    knowledge_article_ids: list[str] = Field(default_factory=list)
    reason: str
    priority: EscalationPriority = "medium"
    status: EscalationStatus = "open"
    assigned_agent_id: str | None = None
    ticket_id: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
