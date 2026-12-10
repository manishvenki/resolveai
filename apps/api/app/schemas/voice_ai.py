"""Pydantic v2 API request and response schemas for Voice, Knowledge, Conversations, and Issues."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.models.voice_ai import (
    ConversationMessageRecord,
    ConversationRecord,
    ConversationStatus,
    EscalationPriority,
    EscalationRecord,
    EscalationStatus,
    HandlingMode,
    IssueResolutionRecord,
    KnowledgeArticleRecord,
    KnowledgeArticleStatus,
    MessageType,
    ResolutionStatus,
)
from app.services.voice.languages import LANGUAGE_CATALOG, normalize_language_code


def _clean_language(value: str) -> str:
    normalized = normalize_language_code(value)
    if normalized is None or normalized not in LANGUAGE_CATALOG:
        supported = ", ".join(sorted(LANGUAGE_CATALOG.keys()))
        raise ValueError(f"Unsupported language code '{value}'. Supported: {supported}")
    return normalized


class LanguageCapabilityPublic(BaseModel):
    """Runtime capability matrix for each supported language."""

    code: str
    name: str
    native_name: str
    bcp47_tag: str
    stt_supported: bool
    llm_supported: bool
    tts_supported: bool
    tts_voice_id: str | None = None
    notes: str | None = None


class TranscriptionPayload(BaseModel):
    """Normalized STT transcription output returned to authenticated clients."""

    provider_id: str
    text: str
    detected_language: str | None = None
    duration_seconds: float | None = None
    confidence: float | None = None
    mode: Literal["turn_based"] = "turn_based"


class SynthesizeSpeechRequest(BaseModel):
    """TTS synthesis request payload."""

    text: str = Field(min_length=1, max_length=3000)
    language: str = Field(default="en")
    voice_id: str | None = Field(default=None, max_length=120)

    @field_validator("language")
    @classmethod
    def check_language(cls, value: str) -> str:
        return _clean_language(value)


class CreateKnowledgeArticleRequest(BaseModel):
    """Payload for creating a knowledge article."""

    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=5, max_length=500)
    content: str = Field(min_length=10, max_length=30000)
    keywords: list[str] = Field(default_factory=list, max_length=25)
    language: str = Field(default="en")

    @field_validator("language")
    @classmethod
    def check_language(cls, value: str) -> str:
        return _clean_language(value)


class UpdateKnowledgeArticleRequest(BaseModel):
    """Payload for editing an existing knowledge article."""

    title: str | None = Field(default=None, min_length=3, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, min_length=5, max_length=500)
    content: str | None = Field(default=None, min_length=10, max_length=30000)
    keywords: list[str] | None = Field(default=None, max_length=25)
    language: str | None = Field(default=None)

    @field_validator("language")
    @classmethod
    def check_language(cls, value: str | None) -> str | None:
        return _clean_language(value) if value is not None else None


class KnowledgeArticlePublic(BaseModel):
    """Serialized knowledge article."""

    id: str
    title: str
    category: str
    description: str
    content: str
    keywords: list[str]
    language: str
    status: KnowledgeArticleStatus
    version: int
    created_by: str
    updated_by: str
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: KnowledgeArticleRecord) -> KnowledgeArticlePublic:
        return cls(**record.model_dump())


class PaginatedKnowledgePayload(BaseModel):
    """Paginated knowledge search results."""

    items: list[KnowledgeArticlePublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class RetrievedKnowledgeSnippet(BaseModel):
    """Grounded KB reference returned alongside AI turns."""

    article_id: str
    title: str
    category: str
    language: str
    relevance_score: float
    excerpt: str


class CreateConversationRequest(BaseModel):
    """Start a new voice/text support conversation."""

    language: str = Field(default="en")
    initial_message: str | None = Field(default=None, max_length=4000)

    @field_validator("language")
    @classmethod
    def check_language(cls, value: str) -> str:
        return _clean_language(value)


class SendMessageRequest(BaseModel):
    """Submit a customer message or voice transcript turn."""

    content: str = Field(min_length=1, max_length=4000)
    message_type: Literal["USER_TEXT", "USER_AUDIO_TRANSCRIPTION"] = "USER_TEXT"
    language: str | None = None
    detected_language: str | None = None
    transcript_confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("language")
    @classmethod
    def check_language(cls, value: str | None) -> str | None:
        return _clean_language(value) if value is not None else None


class ConversationPublic(BaseModel):
    """Serialized conversation header."""

    id: str
    user_id: str
    session_id: str
    language: str
    status: ConversationStatus
    resolution_status: ResolutionStatus
    issue_category: str | None
    intent_id: str | None
    attempted_steps: list[str]
    referenced_article_ids: list[str]
    escalation_id: str | None
    linked_ticket_id: str | None = None
    handling_mode: HandlingMode = "ai"
    summary: str | None
    message_count: int
    created_at: datetime
    updated_at: datetime
    ended_at: datetime | None

    @classmethod
    def from_record(cls, record: ConversationRecord) -> ConversationPublic:
        return cls(**record.model_dump())


class ConversationMessagePublic(BaseModel):
    """Serialized conversation turn record."""

    id: str
    conversation_id: str
    user_id: str
    message_type: MessageType
    sender_role: Literal["customer", "assistant", "agent", "system"]
    content: str
    language: str
    detected_language: str | None
    transcript_confidence: float | None
    intent: str | None
    confidence: float | None
    referenced_article_ids: list[str]
    metadata: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_record(cls, record: ConversationMessageRecord) -> ConversationMessagePublic:
        return cls(**record.model_dump())


class IssueResolutionPublic(BaseModel):
    """Serialized autonomous issue resolution state."""

    id: str
    conversation_id: str
    user_id: str
    category: str
    intent_id: str
    status: ResolutionStatus
    collected_entities: dict[str, str]
    attempted_steps: list[str]
    knowledge_article_ids: list[str]
    resolution_summary: str | None
    confirmed_by_customer: bool
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None

    @classmethod
    def from_record(cls, record: IssueResolutionRecord) -> IssueResolutionPublic:
        return cls(**record.model_dump())


class EscalationPublic(BaseModel):
    """Serialized persistent escalation handoff record."""

    id: str
    conversation_id: str
    issue_id: str | None
    user_id: str
    issue_category: str
    summary: str
    original_customer_messages: list[str]
    ai_responses: list[str]
    attempted_steps: list[str]
    knowledge_article_ids: list[str]
    reason: str
    priority: EscalationPriority
    status: EscalationStatus
    assigned_agent_id: str | None = None
    ticket_id: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: EscalationRecord) -> EscalationPublic:
        return cls(**record.model_dump())


class PaginatedConversationsPayload(BaseModel):
    """Paginated conversation directory."""

    items: list[ConversationPublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class ConversationDetailPayload(BaseModel):
    """Full conversation bundle with ordered messages, resolution state, and optional escalation."""

    conversation: ConversationPublic
    messages: list[ConversationMessagePublic]
    issue: IssueResolutionPublic | None = None
    escalation: EscalationPublic | None = None


class ConversationTurnPayload(BaseModel):
    """Response emitted after processing a customer text or voice turn."""

    conversation: ConversationPublic
    customer_message: ConversationMessagePublic
    assistant_message: ConversationMessagePublic
    issue: IssueResolutionPublic
    escalation: EscalationPublic | None = None
    retrieved_knowledge: list[RetrievedKnowledgeSnippet] = Field(default_factory=list)
    suggested_next_action: str | None = None


class VoiceTurnPayload(BaseModel):
    """Combined STT + AI conversation turn result returned for recorded audio uploads."""

    transcription: TranscriptionPayload
    turn: ConversationTurnPayload


class PaginatedIssuesPayload(BaseModel):
    """Paginated issue resolutions."""

    items: list[IssueResolutionPublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class PaginatedEscalationsPayload(BaseModel):
    """Paginated human escalation records."""

    items: list[EscalationPublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class ResolveIssueRequest(BaseModel):
    """Explicit customer confirmation marking an issue resolved."""

    resolution_summary: str | None = Field(default=None, max_length=500)


class EscalateIssueRequest(BaseModel):
    """Request to escalate a conversation/issue to human support operations."""

    reason: str = Field(min_length=3, max_length=500)
    priority: EscalationPriority = "medium"
