"""Persistent domain models for Support Tickets, SLA Policies, Presence & Notifications."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.user import utc_now

TicketStatus = Literal[
    "OPEN",
    "ASSIGNED",
    "IN_PROGRESS",
    "WAITING_FOR_CUSTOMER",
    "WAITING_INTERNAL",
    "RESOLVED",
    "REOPENED",
    "CLOSED",
]

TicketPriority = Literal["LOW", "NORMAL", "HIGH", "URGENT"]
SLAHealthState = Literal["on_track", "approaching_deadline", "breached", "met"]
AgentPresenceStatus = Literal["AVAILABLE", "BUSY", "AWAY", "OFFLINE"]

VALID_TICKET_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    "OPEN": {
        "ASSIGNED",
        "IN_PROGRESS",
        "WAITING_FOR_CUSTOMER",
        "WAITING_INTERNAL",
        "RESOLVED",
        "CLOSED",
    },
    "ASSIGNED": {"IN_PROGRESS", "WAITING_FOR_CUSTOMER", "WAITING_INTERNAL", "RESOLVED", "CLOSED"},
    "IN_PROGRESS": {"WAITING_FOR_CUSTOMER", "WAITING_INTERNAL", "RESOLVED", "ASSIGNED", "CLOSED"},
    "WAITING_FOR_CUSTOMER": {"IN_PROGRESS", "RESOLVED", "CLOSED"},
    "WAITING_INTERNAL": {"IN_PROGRESS", "RESOLVED", "CLOSED"},
    "RESOLVED": {"REOPENED", "CLOSED"},
    "REOPENED": {
        "ASSIGNED",
        "IN_PROGRESS",
        "WAITING_FOR_CUSTOMER",
        "WAITING_INTERNAL",
        "RESOLVED",
        "CLOSED",
    },
    "CLOSED": {"REOPENED"},
}

ACTIVE_WORKLOAD_STATUSES: frozenset[TicketStatus] = frozenset(
    {
        "OPEN",
        "ASSIGNED",
        "IN_PROGRESS",
        "WAITING_FOR_CUSTOMER",
        "WAITING_INTERNAL",
        "REOPENED",
    }
)


class TicketStatusHistoryEntry(BaseModel):
    """Audit record of a single ticket lifecycle status transition."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    previous_status: TicketStatus | None = None
    new_status: TicketStatus
    actor_user_id: str
    actor_role: str
    reason: str | None = None
    changed_at: datetime = Field(default_factory=utc_now)


class TicketAssignmentHistoryEntry(BaseModel):
    """Audit record of a ticket assignment or reassignment."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    previous_agent_id: str | None = None
    new_agent_id: str | None = None
    new_agent_name: str | None = None
    assigned_by_user_id: str
    assigned_by_role: str
    reason: str | None = None
    assigned_at: datetime = Field(default_factory=utc_now)


class SupportTicketRecord(BaseModel):
    """Persistent human-agent support ticket linked to conversation, issue & escalation."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    ticket_number: str
    conversation_id: str | None = None
    issue_id: str | None = None
    escalation_id: str | None = None
    customer_user_id: str
    customer_name: str | None = None
    customer_email: str | None = None
    issue_category: str = "general_enquiries"
    subject: str
    summary: str
    escalation_reason: str | None = None
    status: TicketStatus = "OPEN"
    priority: TicketPriority = "NORMAL"
    assigned_agent_id: str | None = None
    assigned_agent_name: str | None = None
    created_by_user_id: str
    first_response_at: datetime | None = None
    first_response_due_at: datetime
    resolution_due_at: datetime
    waiting_started_at: datetime | None = None
    total_waiting_seconds: int = 0
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    last_activity_at: datetime = Field(default_factory=utc_now)
    attempted_steps: list[str] = Field(default_factory=list)
    referenced_article_ids: list[str] = Field(default_factory=list)
    status_history: list[TicketStatusHistoryEntry] = Field(default_factory=list)
    assignment_history: list[TicketAssignmentHistoryEntry] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class TicketInternalNoteRecord(BaseModel):
    """Private internal support note stored strictly isolated from customer views & AI context."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    ticket_id: str
    author_user_id: str
    author_name: str
    author_role: str
    content: str
    created_at: datetime = Field(default_factory=utc_now)


class SLAPriorityTarget(BaseModel):
    """Elapsed-time response and resolution SLA targets (in UTC minutes) per priority."""

    first_response_minutes: int = Field(ge=5, le=43200)
    resolution_minutes: int = Field(ge=10, le=129600)


def _default_sla_targets() -> dict[TicketPriority, SLAPriorityTarget]:
    return {
        "URGENT": SLAPriorityTarget(first_response_minutes=15, resolution_minutes=120),
        "HIGH": SLAPriorityTarget(first_response_minutes=60, resolution_minutes=480),
        "NORMAL": SLAPriorityTarget(first_response_minutes=240, resolution_minutes=1440),
        "LOW": SLAPriorityTarget(first_response_minutes=720, resolution_minutes=4320),
    }


class SLAPolicyRecord(BaseModel):
    """Persistent SLA policy configuration (uses elapsed UTC time, excluding waiting pauses)."""

    id: str = "default"
    targets: dict[TicketPriority, SLAPriorityTarget] = Field(default_factory=_default_sla_targets)
    approaching_threshold_percent: float = Field(default=0.75, ge=0.5, le=0.95)
    updated_by: str = "system"
    updated_at: datetime = Field(default_factory=utc_now)


class AgentPresenceRecord(BaseModel):
    """Support agent presence state persisted in `agent_presence`."""

    user_id: str
    status: AgentPresenceStatus = "OFFLINE"
    active_connection_count: int = 0
    last_seen_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class NotificationRecord(BaseModel):
    """Persistent recipient-scoped in-app notification in `notifications`."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    recipient_user_id: str
    notification_type: str
    title: str
    message: str
    link_path: str | None = None
    ticket_id: str | None = None
    conversation_id: str | None = None
    escalation_id: str | None = None
    is_read: bool = False
    read_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
