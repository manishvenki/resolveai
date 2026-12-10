"""Pydantic v2 schemas for Support Operations, SLA, Presence, Notifications & Analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.operations import (
    AgentPresenceStatus,
    SLAHealthState,
    SLAPolicyRecord,
    SLAPriorityTarget,
    SupportTicketRecord,
    TicketAssignmentHistoryEntry,
    TicketInternalNoteRecord,
    TicketPriority,
    TicketStatus,
    TicketStatusHistoryEntry,
)
from app.schemas.voice_ai import (
    ConversationMessagePublic,
    EscalationPublic,
    IssueResolutionPublic,
    RetrievedKnowledgeSnippet,
)


class CreateTicketRequest(BaseModel):
    """Create a manual or linked support ticket."""

    subject: str = Field(min_length=3, max_length=160)
    summary: str = Field(min_length=5, max_length=2000)
    issue_category: str = Field(default="general_enquiries", max_length=64)
    priority: TicketPriority = "NORMAL"
    conversation_id: str | None = None
    assigned_agent_id: str | None = None


class AssignTicketRequest(BaseModel):
    """Assign or reassign a ticket to an active support agent/supervisor."""

    agent_id: str = Field(min_length=1, max_length=64)
    reason: str | None = Field(default=None, max_length=300)


class UpdateTicketStatusRequest(BaseModel):
    """Transition a support ticket lifecycle status."""

    status: TicketStatus
    reason: str | None = Field(default=None, max_length=300)


class UpdateTicketPriorityRequest(BaseModel):
    """Update support ticket SLA priority."""

    priority: TicketPriority
    reason: str | None = Field(default=None, max_length=300)


class TicketReplyRequest(BaseModel):
    """Agent reply sent to customer conversation."""

    content: str = Field(min_length=1, max_length=4000)
    record_troubleshooting_step: str | None = Field(default=None, max_length=250)


class InternalNoteRequest(BaseModel):
    """Private internal support note (never exposed to customer views or AI)."""

    content: str = Field(min_length=1, max_length=4000)


class TicketSLAStatus(BaseModel):
    """Computed UTC elapsed-time SLA posture (excluding waiting pause intervals)."""

    first_response_state: SLAHealthState
    resolution_state: SLAHealthState
    overall_state: SLAHealthState
    first_response_due_at: datetime
    resolution_due_at: datetime
    time_remaining_seconds: int
    ticket_age_seconds: int
    waiting_duration_seconds: int
    calculation_basis: str = "utc_elapsed_excluding_waiting"


class TicketPublic(BaseModel):
    """Serialized support ticket with live SLA evaluation."""

    id: str
    ticket_number: str
    conversation_id: str | None
    issue_id: str | None
    escalation_id: str | None
    customer_user_id: str
    customer_name: str | None
    customer_email: str | None
    issue_category: str
    subject: str
    summary: str
    escalation_reason: str | None
    status: TicketStatus
    priority: TicketPriority
    assigned_agent_id: str | None
    assigned_agent_name: str | None
    created_by_user_id: str
    first_response_at: datetime | None
    first_response_due_at: datetime
    resolution_due_at: datetime
    waiting_started_at: datetime | None
    total_waiting_seconds: int
    resolved_at: datetime | None
    closed_at: datetime | None
    last_activity_at: datetime
    attempted_steps: list[str]
    referenced_article_ids: list[str]
    sla: TicketSLAStatus
    created_at: datetime
    updated_at: datetime


class TicketDetailPayload(BaseModel):
    """Complete operational ticket inspection bundle."""

    ticket: TicketPublic
    handling_mode: Literal["ai", "human"]
    messages: list[ConversationMessagePublic]
    internal_notes: list[TicketInternalNoteRecord]
    status_history: list[TicketStatusHistoryEntry]
    assignment_history: list[TicketAssignmentHistoryEntry]
    issue: IssueResolutionPublic | None = None
    escalation: EscalationPublic | None = None


class PaginatedTicketsPayload(BaseModel):
    """Paginated support ticket queue response."""

    items: list[TicketPublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class AgentWorkspaceSummaryPayload(BaseModel):
    """Real operational counters for the authenticated agent dashboard."""

    my_assigned_count: int
    unassigned_open_count: int
    in_progress_count: int
    waiting_for_customer_count: int
    resolved_by_me_count: int
    breached_sla_count: int
    presence_status: AgentPresenceStatus


class UpdatePresenceRequest(BaseModel):
    """Agent availability update payload."""

    status: AgentPresenceStatus


class AgentWorkloadItem(BaseModel):
    """Real per-agent workload & presence row for supervisor assignment & monitoring."""

    user_id: str
    full_name: str
    email: str
    role: str
    is_active: bool
    presence_status: AgentPresenceStatus
    last_seen_at: datetime | None = None
    assigned_open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int


class SLAPolicyUpdateRequest(BaseModel):
    """Supervisor/admin SLA policy target update."""

    targets: dict[TicketPriority, SLAPriorityTarget]
    approaching_threshold_percent: float = Field(default=0.75, ge=0.5, le=0.95)


class NotificationPublic(BaseModel):
    """Persistent in-app notification payload."""

    id: str
    recipient_user_id: str
    notification_type: str
    title: str
    message: str
    link_path: str | None
    ticket_id: str | None
    conversation_id: str | None
    escalation_id: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class PaginatedNotificationsPayload(BaseModel):
    """Paginated notifications with real unread count."""

    items: list[NotificationPublic]
    total: int
    unread_count: int
    page: int
    page_size: int
    total_pages: int


class SupervisorDashboardPayload(BaseModel):
    """Real MongoDB/repository operational snapshot for Supervisor Operations."""

    open_tickets: int
    unassigned_tickets: int
    assigned_tickets: int
    in_progress_tickets: int
    waiting_tickets: int
    resolved_tickets: int
    closed_tickets: int
    open_escalations: int
    sla_approaching_count: int
    sla_breached_count: int
    avg_first_response_seconds: float | None = None
    avg_resolution_seconds: float | None = None
    first_response_sample_size: int
    resolution_sample_size: int
    window_days: int
    agent_workloads: list[AgentWorkloadItem]
    sla_policy: SLAPolicyRecord


class AIAssistPayload(BaseModel):
    """Advisory AI Agent Assist output (requires human review; never auto-sends)."""

    ticket_id: str
    advisory_only: bool = True
    conversation_summary: str
    likely_issue_category: str
    missing_information: list[str]
    suggested_troubleshooting_steps: list[str]
    draft_customer_reply: str
    recommended_resolution: str | None = None
    recommend_escalation: bool = False
    retrieved_knowledge: list[RetrievedKnowledgeSnippet] = Field(default_factory=list)


class AnalyticsOverviewPayload(BaseModel):
    """Genuine server-aggregated support analytics distinguishing AI vs Human outcomes."""

    window_days: int
    generated_at: datetime
    # Conversation metrics
    total_conversations: int
    active_conversations: int
    ended_conversations: int
    ai_handled_conversations: int
    human_escalated_conversations: int
    conversation_resolution_rate_percent: float | None = None
    # Issue metrics
    issues_by_category: dict[str, int]
    issues_by_status: dict[str, int]
    reopened_tickets_count: int
    escalation_reasons_top: dict[str, int]
    # Agent & SLA metrics
    total_tickets: int
    human_resolved_tickets: int
    avg_first_response_seconds: float | None = None
    avg_resolution_seconds: float | None = None
    sla_met_count: int
    sla_breached_count: int
    # AI metrics (explicitly distinct outcomes)
    ai_generated_responses_count: int
    ai_proposed_resolutions_count: int
    customer_confirmed_ai_resolutions_count: int
    human_escalation_rate_percent: float | None = None
    knowledge_retrieval_covered_turns: int
    provider_failure_events_count: int


class ProductOverviewPayload(BaseModel):
    """Permission-scoped real operational snapshot for the ResolveAI home dashboard."""

    role: str
    my_active_conversations: int
    my_resolved_issues: int
    my_open_tickets: int
    org_metrics_visible: bool
    active_conversations: int | None = None
    total_tickets: int | None = None
    unassigned_tickets: int | None = None
    open_escalations: int | None = None
    resolved_issues: int | None = None
    ai_resolved_issues: int | None = None
    human_resolved_tickets: int | None = None
    sla_breached_count: int | None = None
    available_agents_count: int | None = None
    total_agents_count: int | None = None


def format_ticket_number(ticket_id: str, created_at: datetime) -> str:
    """Generate deterministic readable ticket identifier from UTC date + UUID prefix."""
    return f"TKT-{created_at.strftime('%Y%m%d')}-{ticket_id[:6].upper()}"


def sanitize_ticket_record_type_hint(_r: SupportTicketRecord) -> None:
    """No-op helper preserving typed import cleanly."""
