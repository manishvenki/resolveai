"""Deterministic UTC elapsed-time SLA calculation engine (excluding waiting pauses)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models.operations import (
    SLAHealthState,
    SLAPolicyRecord,
    SupportTicketRecord,
    TicketPriority,
)
from app.models.voice_ai import EscalationPriority
from app.schemas.operations import TicketSLAStatus


def escalation_priority_to_ticket_priority(priority: EscalationPriority) -> TicketPriority:
    """Map escalation priority to normalized SLA TicketPriority."""
    mapping: dict[EscalationPriority, TicketPriority] = {
        "low": "LOW",
        "medium": "NORMAL",
        "high": "HIGH",
        "urgent": "URGENT",
    }
    return mapping.get(priority, "NORMAL")


def compute_initial_deadlines(
    *,
    created_at: datetime,
    priority: TicketPriority,
    policy: SLAPolicyRecord,
) -> tuple[datetime, datetime]:
    """Compute initial first-response and resolution UTC deadlines from SLA targets."""
    target = policy.targets[priority]
    return (
        created_at + timedelta(minutes=target.first_response_minutes),
        created_at + timedelta(minutes=target.resolution_minutes),
    )


def evaluate_ticket_sla(
    ticket: SupportTicketRecord,
    policy: SLAPolicyRecord,
    *,
    now: datetime | None = None,
) -> TicketSLAStatus:
    """Evaluate elapsed UTC SLA status, excluding waiting intervals."""
    current = now or datetime.now(UTC)
    target = policy.targets[ticket.priority]

    waiting_paused_sec = ticket.total_waiting_seconds
    if ticket.waiting_started_at is not None:
        waiting_paused_sec += max(0, int((current - ticket.waiting_started_at).total_seconds()))

    # First-response SLA state
    if ticket.first_response_at is not None:
        fr_state: SLAHealthState = (
            "met" if ticket.first_response_at <= ticket.first_response_due_at else "breached"
        )
    else:
        fr_total_sec = max(1, target.first_response_minutes * 60)
        fr_remaining = int((ticket.first_response_due_at - current).total_seconds())
        if fr_remaining <= 0:
            fr_state = "breached"
        elif (fr_total_sec - fr_remaining) / fr_total_sec >= policy.approaching_threshold_percent:
            fr_state = "approaching_deadline"
        else:
            fr_state = "on_track"

    # Resolution SLA state
    res_total_sec = max(1, target.resolution_minutes * 60)
    if ticket.resolved_at is not None:
        res_state: SLAHealthState = (
            "met" if ticket.resolved_at <= ticket.resolution_due_at else "breached"
        )
        time_remaining = int((ticket.resolution_due_at - ticket.resolved_at).total_seconds())
    elif ticket.status in {"RESOLVED", "CLOSED"}:
        end_ref = ticket.closed_at or ticket.updated_at
        res_state = "met" if end_ref <= ticket.resolution_due_at else "breached"
        time_remaining = int((ticket.resolution_due_at - end_ref).total_seconds())
    elif ticket.waiting_started_at is not None:
        # Pause countdown deterministically while awaiting customer/internal dependency
        effective_remaining = int(
            (ticket.resolution_due_at - ticket.waiting_started_at).total_seconds()
        )
        time_remaining = effective_remaining
        if effective_remaining <= 0:
            res_state = "breached"
        elif (
            res_total_sec - effective_remaining
        ) / res_total_sec >= policy.approaching_threshold_percent:
            res_state = "approaching_deadline"
        else:
            res_state = "on_track"
    else:
        time_remaining = int((ticket.resolution_due_at - current).total_seconds())
        if time_remaining <= 0:
            res_state = "breached"
        elif (
            res_total_sec - time_remaining
        ) / res_total_sec >= policy.approaching_threshold_percent:
            res_state = "approaching_deadline"
        else:
            res_state = "on_track"

    if fr_state == "breached" or res_state == "breached":
        overall: SLAHealthState = "breached"
    elif res_state == "approaching_deadline" or fr_state == "approaching_deadline":
        overall = "approaching_deadline"
    elif ticket.status in {"RESOLVED", "CLOSED"}:
        overall = "met"
    else:
        overall = "on_track"

    end_age = ticket.closed_at or ticket.resolved_at or current
    ticket_age_seconds = max(0, int((end_age - ticket.created_at).total_seconds()))

    return TicketSLAStatus(
        first_response_state=fr_state,
        resolution_state=res_state,
        overall_state=overall,
        first_response_due_at=ticket.first_response_due_at,
        resolution_due_at=ticket.resolution_due_at,
        time_remaining_seconds=time_remaining,
        ticket_age_seconds=ticket_age_seconds,
        waiting_duration_seconds=waiting_paused_sec,
        calculation_basis="utc_elapsed_excluding_waiting",
    )
