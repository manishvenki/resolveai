"""Support Ticket operations, atomic agent assignment, SLA tracking, handoff & presence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.security import Permission, UserRole, get_permissions_for_role
from app.db.repositories.auth_repository import AuthRepository
from app.db.repositories.conversation_repository import ConversationRepository
from app.db.repositories.operations_repository import OperationsRepository
from app.models.operations import (
    ACTIVE_WORKLOAD_STATUSES,
    VALID_TICKET_TRANSITIONS,
    AgentPresenceRecord,
    AgentPresenceStatus,
    SLAPolicyRecord,
    SupportTicketRecord,
    TicketAssignmentHistoryEntry,
    TicketInternalNoteRecord,
    TicketPriority,
    TicketStatus,
    TicketStatusHistoryEntry,
)
from app.models.user import UserRecord, utc_now
from app.models.voice_ai import (
    ConversationMessageRecord,
    ConversationRecord,
    EscalationRecord,
    EscalationStatus,
    IssueResolutionRecord,
)
from app.schemas.operations import (
    AgentWorkloadItem,
    AgentWorkspaceSummaryPayload,
    AssignTicketRequest,
    CreateTicketRequest,
    InternalNoteRequest,
    PaginatedTicketsPayload,
    ProductOverviewPayload,
    SLAPolicyUpdateRequest,
    SupervisorDashboardPayload,
    TicketDetailPayload,
    TicketPublic,
    TicketReplyRequest,
    UpdatePresenceRequest,
    UpdateTicketPriorityRequest,
    UpdateTicketStatusRequest,
    format_ticket_number,
)
from app.schemas.voice_ai import (
    ConversationMessagePublic,
    EscalationPublic,
    IssueResolutionPublic,
)
from app.services.audit.service import AuditService
from app.services.operations.notifications import NotificationService
from app.services.operations.sla import (
    compute_initial_deadlines,
    escalation_priority_to_ticket_priority,
    evaluate_ticket_sla,
)
from app.services.realtime.ws_manager import WebSocketConnectionManager

_WAITING_STATUSES: frozenset[TicketStatus] = frozenset({"WAITING_FOR_CUSTOMER", "WAITING_INTERNAL"})


class TicketService:
    """Orchestrates ticket queue, assignment, lifecycle transitions, SLA, presence & handoff."""

    def __init__(
        self,
        *,
        ops_repo: OperationsRepository,
        conv_repo: ConversationRepository,
        auth_repo: AuthRepository,
        audit_service: AuditService,
        notification_service: NotificationService,
        ws_manager: WebSocketConnectionManager,
    ) -> None:
        self._ops = ops_repo
        self._conv = conv_repo
        self._auth = auth_repo
        self._audit = audit_service
        self._notify = notification_service
        self._ws = ws_manager

    @staticmethod
    def _perms(actor: UserRecord) -> frozenset[Permission]:
        return get_permissions_for_role(actor.role)

    @classmethod
    def _is_supervisor_or_admin(cls, actor: UserRecord) -> bool:
        return Permission.TICKETS_ASSIGN in cls._perms(actor)

    async def _emit_ops(self, event: str, payload: dict[str, Any]) -> None:
        await self._ws.broadcast_to_ops(
            {
                "event": event,
                "timestamp": datetime.now(UTC).isoformat(),
                **payload,
            }
        )

    async def _emit_conv(
        self, conversation_id: str | None, event: str, payload: dict[str, Any]
    ) -> None:
        if not conversation_id:
            return
        await self._ws.broadcast_to_conversation(
            conversation_id,
            {
                "event": event,
                "conversation_id": conversation_id,
                "timestamp": datetime.now(UTC).isoformat(),
                **payload,
            },
        )

    def _to_public(self, record: SupportTicketRecord, policy: SLAPolicyRecord) -> TicketPublic:
        sla = evaluate_ticket_sla(record, policy)
        return TicketPublic(**record.model_dump(), sla=sla)

    def _assert_ticket_read_access(self, actor: UserRecord, ticket: SupportTicketRecord) -> None:
        if self._is_supervisor_or_admin(actor):
            return
        # Agent scope: own submitted ticket, assigned-to-self ticket, or unassigned queue
        if (
            ticket.customer_user_id == actor.id
            or ticket.assigned_agent_id == actor.id
            or ticket.assigned_agent_id is None
        ):
            return
        raise ForbiddenError("You do not have permission to access another agent's ticket.")

    def _assert_ticket_handler_access(self, actor: UserRecord, ticket: SupportTicketRecord) -> None:
        if self._is_supervisor_or_admin(actor):
            return
        if ticket.assigned_agent_id == actor.id:
            return
        raise ForbiddenError("Only the assigned agent or a supervisor may modify this ticket.")

    async def create_ticket_from_escalation(
        self,
        *,
        actor: UserRecord,
        conversation: ConversationRecord,
        issue: IssueResolutionRecord,
        escalation: EscalationRecord,
    ) -> SupportTicketRecord:
        """Create or return an existing ticket for a persistent escalation & switch handoff mode."""
        existing = await self._ops.get_ticket_by_escalation_id(escalation.id)
        if existing is not None:
            return existing

        policy = await self._ops.get_sla_policy()
        now = utc_now()
        priority = escalation_priority_to_ticket_priority(escalation.priority)
        fr_due, res_due = compute_initial_deadlines(
            created_at=now, priority=priority, policy=policy
        )
        ticket_id = str(uuid.uuid4())
        customer = await self._auth.get_user_by_id(conversation.user_id)

        ticket = SupportTicketRecord(
            id=ticket_id,
            ticket_number=format_ticket_number(ticket_id, now),
            conversation_id=conversation.id,
            issue_id=issue.id,
            escalation_id=escalation.id,
            customer_user_id=conversation.user_id,
            customer_name=customer.full_name if customer else None,
            customer_email=customer.email if customer else None,
            issue_category=issue.category,
            subject=f"[{issue.category}] {escalation.reason[:110]}",
            summary=escalation.summary,
            escalation_reason=escalation.reason,
            status="OPEN",
            priority=priority,
            created_by_user_id=actor.id,
            first_response_due_at=fr_due,
            resolution_due_at=res_due,
            attempted_steps=list(escalation.attempted_steps),
            referenced_article_ids=list(escalation.knowledge_article_ids),
            status_history=[
                TicketStatusHistoryEntry(
                    previous_status=None,
                    new_status="OPEN",
                    actor_user_id=actor.id,
                    actor_role=actor.role.value,
                    reason="Escalated from AI support conversation.",
                    changed_at=now,
                )
            ],
            created_at=now,
            updated_at=now,
            last_activity_at=now,
        )
        created = await self._ops.create_ticket(ticket)
        await self._conv.update_escalation(escalation.id, {"ticket_id": created.id})
        await self._conv.update_conversation(
            conversation.id,
            {"linked_ticket_id": created.id, "handling_mode": "human"},
        )
        await self._conv.append_message(
            ConversationMessageRecord(
                conversation_id=conversation.id,
                user_id=conversation.user_id,
                message_type="SYSTEM_EVENT",
                sender_role="system",
                content=f"Support ticket {created.ticket_number} created for human review.",
                language=conversation.language,
            )
        )
        await self._emit_ops(
            "ticket.created",
            {"ticket_id": created.id, "ticket_number": created.ticket_number, "priority": priority},
        )
        await self._emit_conv(
            conversation.id,
            "conversation.handoff.started",
            {"ticket_id": created.id, "ticket_number": created.ticket_number},
        )

        # Notify online/active supervisors about incoming escalation ticket
        supervisors, _ = await self._auth.query_users(
            role=UserRole.SUPERVISOR, status="active", page=1, page_size=25
        )
        for sup in supervisors:
            await self._notify.notify_user(
                recipient_user_id=sup.id,
                notification_type="escalation.created",
                title=f"New Escalation {created.ticket_number}",
                message=f"Priority {priority}: {created.subject}",
                link_path=f"/tickets/{created.id}",
                ticket_id=created.id,
                conversation_id=conversation.id,
                escalation_id=escalation.id,
            )

        return created

    async def create_manual_ticket(
        self,
        *,
        actor: UserRecord,
        payload: CreateTicketRequest,
        ip_address: str | None = None,
    ) -> TicketPublic:
        """Create a support ticket manually (linked optionally to a conversation)."""
        conv: ConversationRecord | None = None
        if payload.conversation_id:
            conv = await self._conv.get_conversation_by_id(payload.conversation_id)
            if conv is None:
                raise NotFoundError("Referenced conversation not found.")
            if conv.user_id != actor.id and not self._is_supervisor_or_admin(actor):
                raise ForbiddenError("Cannot create a ticket for another user's conversation.")

        policy = await self._ops.get_sla_policy()
        now = utc_now()
        fr_due, res_due = compute_initial_deadlines(
            created_at=now, priority=payload.priority, policy=policy
        )
        ticket_id = str(uuid.uuid4())
        customer_id = conv.user_id if conv else actor.id
        customer = await self._auth.get_user_by_id(customer_id)

        assigned_agent: UserRecord | None = None
        if payload.assigned_agent_id:
            if not self._is_supervisor_or_admin(actor):
                raise ForbiddenError("Only supervisors or administrators can assign on creation.")
            assigned_agent = await self._validate_target_agent(actor, payload.assigned_agent_id)

        initial_status: TicketStatus = "ASSIGNED" if assigned_agent else "OPEN"
        ticket = SupportTicketRecord(
            id=ticket_id,
            ticket_number=format_ticket_number(ticket_id, now),
            conversation_id=conv.id if conv else None,
            customer_user_id=customer_id,
            customer_name=customer.full_name if customer else actor.full_name,
            customer_email=customer.email if customer else actor.email,
            issue_category=payload.issue_category.strip(),
            subject=payload.subject.strip(),
            summary=payload.summary.strip(),
            status=initial_status,
            priority=payload.priority,
            assigned_agent_id=assigned_agent.id if assigned_agent else None,
            assigned_agent_name=assigned_agent.full_name if assigned_agent else None,
            created_by_user_id=actor.id,
            first_response_due_at=fr_due,
            resolution_due_at=res_due,
            status_history=[
                TicketStatusHistoryEntry(
                    previous_status=None,
                    new_status=initial_status,
                    actor_user_id=actor.id,
                    actor_role=actor.role.value,
                    reason="Ticket created manually.",
                    changed_at=now,
                )
            ],
            assignment_history=(
                [
                    TicketAssignmentHistoryEntry(
                        previous_agent_id=None,
                        new_agent_id=assigned_agent.id,
                        new_agent_name=assigned_agent.full_name,
                        assigned_by_user_id=actor.id,
                        assigned_by_role=actor.role.value,
                        changed_at=now,
                    )
                ]
                if assigned_agent
                else []
            ),
            created_at=now,
            updated_at=now,
            last_activity_at=now,
        )
        created = await self._ops.create_ticket(ticket)
        if conv is not None:
            await self._conv.update_conversation(
                conv.id, {"linked_ticket_id": created.id, "handling_mode": "human"}
            )
        await self._audit.record(
            event_type="ticket.created",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"ticket_id": created.id, "ticket_number": created.ticket_number},
        )
        await self._emit_ops(
            "ticket.created",
            {"ticket_id": created.id, "ticket_number": created.ticket_number},
        )
        if assigned_agent:
            await self._notify.notify_user(
                recipient_user_id=assigned_agent.id,
                notification_type="ticket.assigned",
                title=f"Assigned {created.ticket_number}",
                message=created.subject,
                link_path=f"/tickets/{created.id}",
                ticket_id=created.id,
                conversation_id=created.conversation_id,
            )
        return self._to_public(created, policy)

    async def list_tickets(
        self,
        *,
        actor: UserRecord,
        queue: Literal["all", "assigned_to_me", "unassigned", "mine"] = "all",
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        issue_category: str | None = None,
        search: str | None = None,
        sort_by: Literal["created_at", "updated_at", "resolution_due_at"] = "updated_at",
        sort_order: Literal["asc", "desc"] = "desc",
        page: int = 1,
        page_size: int = 15,
    ) -> PaginatedTicketsPayload:
        is_supervisor = self._is_supervisor_or_admin(actor)
        customer_user_id: str | None = None
        assigned_agent_id: str | None = None
        unassigned_only = False
        include_unassigned_for_agent_id: str | None = None

        if queue == "mine":
            customer_user_id = actor.id
        elif queue == "assigned_to_me":
            assigned_agent_id = actor.id
        elif queue == "unassigned":
            unassigned_only = True
        else:
            if not is_supervisor:
                include_unassigned_for_agent_id = actor.id

        records, total = await self._ops.query_tickets(
            customer_user_id=customer_user_id,
            assigned_agent_id=assigned_agent_id,
            unassigned_only=unassigned_only,
            include_unassigned_for_agent_id=include_unassigned_for_agent_id,
            status=status,
            priority=priority,
            issue_category=issue_category,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )
        policy = await self._ops.get_sla_policy()
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return PaginatedTicketsPayload(
            items=[self._to_public(r, policy) for r in records],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_ticket_detail(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
    ) -> TicketDetailPayload:
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        self._assert_ticket_read_access(actor, ticket)

        policy = await self._ops.get_sla_policy()
        messages: list[ConversationMessagePublic] = []
        handling_mode: Literal["ai", "human"] = "human"
        issue_pub: IssueResolutionPublic | None = None
        esc_pub: EscalationPublic | None = None

        if ticket.conversation_id:
            conv = await self._conv.get_conversation_by_id(ticket.conversation_id)
            if conv:
                handling_mode = conv.handling_mode
            raw_msgs = await self._conv.list_messages(ticket.conversation_id)
            messages = [ConversationMessagePublic.from_record(m) for m in raw_msgs]
            raw_issue = await self._conv.get_issue_by_conversation_id(ticket.conversation_id)
            if raw_issue:
                issue_pub = IssueResolutionPublic.from_record(raw_issue)
            raw_esc = await self._conv.get_escalation_by_conversation_id(ticket.conversation_id)
            if raw_esc:
                esc_pub = EscalationPublic.from_record(raw_esc)

        # Strict isolation: internal notes shown ONLY to assigned staff or supervisors/admins
        can_see_notes = Permission.TICKETS_INTERNAL_NOTE in self._perms(actor) and (
            self._is_supervisor_or_admin(actor)
            or ticket.assigned_agent_id == actor.id
            or (ticket.assigned_agent_id is None and ticket.customer_user_id != actor.id)
        )
        notes = await self._ops.list_internal_notes(ticket.id) if can_see_notes else []

        return TicketDetailPayload(
            ticket=self._to_public(ticket, policy),
            handling_mode=handling_mode,
            messages=messages,
            internal_notes=notes,
            status_history=ticket.status_history,
            assignment_history=ticket.assignment_history,
            issue=issue_pub,
            escalation=esc_pub,
        )

    async def _validate_target_agent(self, actor: UserRecord, target_user_id: str) -> UserRecord:
        target = await self._auth.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("Target agent account was not found.")
        if not target.is_active or target.status != "active":
            raise ConflictError("Cannot assign tickets to a suspended or deactivated user.")
        if actor.role == UserRole.SUPERVISOR and target.role == UserRole.SUPER_ADMIN:
            raise ForbiddenError("Supervisors cannot assign tickets to SUPER_ADMIN accounts.")
        return target

    async def claim_ticket(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        ip_address: str | None = None,
    ) -> TicketPublic:
        """Allow an authorized SUPPORT_AGENT to atomically claim an unassigned ticket."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        if ticket.assigned_agent_id is not None:
            raise ConflictError("Ticket is already assigned to an agent.")
        if ticket.status == "CLOSED":
            raise ConflictError("Closed tickets must be reopened before claiming.")

        now = utc_now()
        new_status: TicketStatus = "ASSIGNED" if ticket.status == "OPEN" else ticket.status
        entry = TicketAssignmentHistoryEntry(
            previous_agent_id=None,
            new_agent_id=actor.id,
            new_agent_name=actor.full_name,
            assigned_by_user_id=actor.id,
            assigned_by_role=actor.role.value,
            reason="Claimed by agent from unassigned queue.",
            assigned_at=now,
        )
        status_history = list(ticket.status_history)
        if new_status != ticket.status:
            status_history.append(
                TicketStatusHistoryEntry(
                    previous_status=ticket.status,
                    new_status=new_status,
                    actor_user_id=actor.id,
                    actor_role=actor.role.value,
                    reason="Ticket claimed.",
                    changed_at=now,
                )
            )

        updated = await self._ops.assign_ticket_atomically(
            ticket_id=ticket.id,
            expected_assigned_agent_id=None,
            require_unassigned=True,
            fields={
                "assigned_agent_id": actor.id,
                "assigned_agent_name": actor.full_name,
                "status": new_status,
                "assignment_history": [
                    *[e.model_dump(mode="python") for e in ticket.assignment_history],
                    entry.model_dump(mode="python"),
                ],
                "status_history": [e.model_dump(mode="python") for e in status_history],
            },
        )
        if updated is None:
            raise ConflictError("Ticket was claimed concurrently by another agent.")

        await self._sync_escalation_fields(
            ticket.escalation_id,
            {"assigned_agent_id": actor.id, "status": "assigned"},
        )
        if ticket.conversation_id:
            await self._conv.update_conversation(ticket.conversation_id, {"handling_mode": "human"})

        await self._audit.record(
            event_type="ticket.claimed",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"ticket_id": updated.id, "ticket_number": updated.ticket_number},
        )
        await self._emit_ops(
            "ticket.assigned",
            {
                "ticket_id": updated.id,
                "assigned_agent_id": actor.id,
                "assigned_agent_name": actor.full_name,
            },
        )
        policy = await self._ops.get_sla_policy()
        return self._to_public(updated, policy)

    async def assign_ticket(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        payload: AssignTicketRequest,
        ip_address: str | None = None,
    ) -> TicketPublic:
        """Assign or reassign a ticket atomically (SUPERVISOR / SUPER_ADMIN)."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        target = await self._validate_target_agent(actor, payload.agent_id)
        if ticket.assigned_agent_id == target.id:
            policy = await self._ops.get_sla_policy()
            return self._to_public(ticket, policy)

        was_assigned = ticket.assigned_agent_id is not None
        if was_assigned and Permission.TICKETS_REASSIGN not in self._perms(actor):
            raise ForbiddenError("Insufficient permissions to reassign an already-assigned ticket.")

        now = utc_now()
        new_status: TicketStatus = "ASSIGNED" if ticket.status == "OPEN" else ticket.status
        assign_entry = TicketAssignmentHistoryEntry(
            previous_agent_id=ticket.assigned_agent_id,
            new_agent_id=target.id,
            new_agent_name=target.full_name,
            assigned_by_user_id=actor.id,
            assigned_by_role=actor.role.value,
            reason=payload.reason.strip() if payload.reason else None,
            assigned_at=now,
        )
        status_history = list(ticket.status_history)
        if new_status != ticket.status:
            status_history.append(
                TicketStatusHistoryEntry(
                    previous_status=ticket.status,
                    new_status=new_status,
                    actor_user_id=actor.id,
                    actor_role=actor.role.value,
                    reason="Assigned by operations lead.",
                    changed_at=now,
                )
            )

        updated = await self._ops.assign_ticket_atomically(
            ticket_id=ticket.id,
            expected_assigned_agent_id=ticket.assigned_agent_id,
            require_unassigned=(ticket.assigned_agent_id is None),
            fields={
                "assigned_agent_id": target.id,
                "assigned_agent_name": target.full_name,
                "status": new_status,
                "assignment_history": [
                    *[e.model_dump(mode="python") for e in ticket.assignment_history],
                    assign_entry.model_dump(mode="python"),
                ],
                "status_history": [e.model_dump(mode="python") for e in status_history],
            },
        )
        if updated is None:
            raise ConflictError("Concurrent assignment conflict detected; refresh and retry.")

        await self._sync_escalation_fields(
            ticket.escalation_id,
            {"assigned_agent_id": target.id, "status": "assigned"},
        )
        if ticket.conversation_id:
            await self._conv.update_conversation(ticket.conversation_id, {"handling_mode": "human"})

        event_name = "ticket.reassigned" if was_assigned else "ticket.assigned"
        await self._audit.record(
            event_type=event_name,
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            target_user_id=target.id,
            ip_address=ip_address,
            metadata={
                "ticket_id": updated.id,
                "previous_agent_id": ticket.assigned_agent_id,
                "new_agent_id": target.id,
            },
        )
        await self._emit_ops(
            event_name,
            {
                "ticket_id": updated.id,
                "assigned_agent_id": target.id,
                "assigned_agent_name": target.full_name,
            },
        )
        await self._notify.notify_user(
            recipient_user_id=target.id,
            notification_type=event_name,
            title=f"Ticket {updated.ticket_number} assigned to you",
            message=updated.subject,
            link_path=f"/tickets/{updated.id}",
            ticket_id=updated.id,
            conversation_id=updated.conversation_id,
            escalation_id=updated.escalation_id,
        )
        policy = await self._ops.get_sla_policy()
        return self._to_public(updated, policy)

    async def update_status(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        payload: UpdateTicketStatusRequest,
        ip_address: str | None = None,
    ) -> TicketPublic:
        """Transition ticket lifecycle status, adjusting SLA pauses and syncing issue/escalation."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        self._assert_ticket_handler_access(actor, ticket)

        new_status = payload.status
        if new_status == ticket.status:
            policy = await self._ops.get_sla_policy()
            return self._to_public(ticket, policy)

        allowed = VALID_TICKET_TRANSITIONS.get(ticket.status, set())
        if new_status not in allowed:
            raise ValidationAppError(
                f"Invalid ticket transition from '{ticket.status}' to '{new_status}'."
            )

        if new_status == "CLOSED" and Permission.TICKETS_CLOSE not in self._perms(actor):
            raise ForbiddenError("Insufficient permissions to close ticket.")
        if new_status == "REOPENED" and Permission.TICKETS_REOPEN not in self._perms(actor):
            raise ForbiddenError("Insufficient permissions to reopen ticket.")

        now = utc_now()
        updates: dict[str, Any] = {
            "status": new_status,
            "last_activity_at": now,
            "status_history": [
                *[e.model_dump(mode="python") for e in ticket.status_history],
                TicketStatusHistoryEntry(
                    previous_status=ticket.status,
                    new_status=new_status,
                    actor_user_id=actor.id,
                    actor_role=actor.role.value,
                    reason=payload.reason.strip() if payload.reason else None,
                    changed_at=now,
                ).model_dump(mode="python"),
            ],
        }

        # Manage SLA waiting pause accounting cleanly
        if ticket.waiting_started_at is not None and new_status not in _WAITING_STATUSES:
            paused_sec = max(0, int((now - ticket.waiting_started_at).total_seconds()))
            updates["waiting_started_at"] = None
            updates["total_waiting_seconds"] = ticket.total_waiting_seconds + paused_sec
            updates["resolution_due_at"] = ticket.resolution_due_at + timedelta(seconds=paused_sec)
        elif ticket.waiting_started_at is None and new_status in _WAITING_STATUSES:
            updates["waiting_started_at"] = now

        if new_status == "RESOLVED":
            updates["resolved_at"] = now
        elif new_status == "CLOSED":
            updates["closed_at"] = now
            if ticket.resolved_at is None:
                updates["resolved_at"] = now
        elif new_status == "REOPENED":
            updates["resolved_at"] = None
            updates["closed_at"] = None

        updated = await self._ops.update_ticket_fields(ticket.id, updates)
        if updated is None:
            raise NotFoundError("Support ticket not found.")

        await self._sync_linked_lifecycle_after_status(updated, actor, now)
        await self._audit.record(
            event_type="ticket.status.updated",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={
                "ticket_id": updated.id,
                "previous_status": ticket.status,
                "new_status": new_status,
            },
        )
        await self._emit_ops(
            "ticket.status.updated",
            {"ticket_id": updated.id, "previous_status": ticket.status, "new_status": new_status},
        )
        await self._emit_conv(
            updated.conversation_id,
            "ticket.status.updated",
            {"ticket_id": updated.id, "status": new_status},
        )
        if updated.customer_user_id != actor.id and new_status in {
            "RESOLVED",
            "WAITING_FOR_CUSTOMER",
            "CLOSED",
        }:
            await self._notify.notify_user(
                recipient_user_id=updated.customer_user_id,
                notification_type="ticket.status.updated",
                title=f"Ticket {updated.ticket_number}: {new_status}",
                message=payload.reason or f"Your support ticket status updated to {new_status}.",
                link_path=(
                    f"/conversations/{updated.conversation_id}"
                    if updated.conversation_id
                    else f"/tickets/{updated.id}"
                ),
                ticket_id=updated.id,
                conversation_id=updated.conversation_id,
            )

        policy = await self._ops.get_sla_policy()
        return self._to_public(updated, policy)

    async def _sync_escalation_fields(
        self, escalation_id: str | None, fields: dict[str, Any]
    ) -> None:
        if escalation_id:
            await self._conv.update_escalation(escalation_id, fields)

    async def _sync_linked_lifecycle_after_status(
        self, ticket: SupportTicketRecord, actor: UserRecord, now: datetime
    ) -> None:
        esc_map: dict[TicketStatus, EscalationStatus] = {
            "OPEN": "open",
            "ASSIGNED": "assigned",
            "IN_PROGRESS": "in_progress",
            "WAITING_FOR_CUSTOMER": "waiting",
            "WAITING_INTERNAL": "waiting",
            "RESOLVED": "resolved",
            "REOPENED": "in_progress",
            "CLOSED": "closed",
        }
        if ticket.escalation_id:
            esc_fields: dict[str, Any] = {"status": esc_map[ticket.status]}
            if ticket.status in {"RESOLVED", "CLOSED"}:
                esc_fields["resolved_at"] = now
            await self._conv.update_escalation(ticket.escalation_id, esc_fields)

        if ticket.issue_id:
            if ticket.status == "RESOLVED":
                await self._conv.update_issue(
                    ticket.issue_id,
                    {"status": "RESOLVED", "resolved_at": now},
                )
                if ticket.conversation_id:
                    await self._conv.update_conversation(
                        ticket.conversation_id, {"resolution_status": "RESOLVED"}
                    )
            elif ticket.status == "CLOSED":
                await self._conv.update_issue(
                    ticket.issue_id,
                    {"status": "CLOSED"},
                )
                if ticket.conversation_id:
                    await self._conv.update_conversation(
                        ticket.conversation_id, {"resolution_status": "CLOSED"}
                    )
            elif ticket.status == "REOPENED":
                await self._conv.update_issue(
                    ticket.issue_id,
                    {"status": "INVESTIGATING", "resolved_at": None},
                )
                if ticket.conversation_id:
                    await self._conv.update_conversation(
                        ticket.conversation_id, {"resolution_status": "INVESTIGATING"}
                    )

        if ticket.conversation_id and ticket.status in {"RESOLVED", "CLOSED", "REOPENED"}:
            await self._conv.append_message(
                ConversationMessageRecord(
                    conversation_id=ticket.conversation_id,
                    user_id=actor.id,
                    message_type="SYSTEM_EVENT",
                    sender_role="system",
                    content=f"Support ticket {ticket.ticket_number} marked {ticket.status}.",
                )
            )

    async def update_priority(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        payload: UpdateTicketPriorityRequest,
        ip_address: str | None = None,
    ) -> TicketPublic:
        """Adjust ticket SLA priority and recalculate response/resolution deadlines cleanly."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        self._assert_ticket_handler_access(actor, ticket)

        policy = await self._ops.get_sla_policy()
        fr_due, res_due = compute_initial_deadlines(
            created_at=ticket.created_at, priority=payload.priority, policy=policy
        )
        res_due = res_due + timedelta(seconds=ticket.total_waiting_seconds)

        updated = await self._ops.update_ticket_fields(
            ticket.id,
            {
                "priority": payload.priority,
                "first_response_due_at": fr_due,
                "resolution_due_at": res_due,
                "last_activity_at": utc_now(),
            },
        )
        if updated is None:
            raise NotFoundError("Support ticket not found.")

        await self._audit.record(
            event_type="ticket.priority.updated",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={
                "ticket_id": updated.id,
                "previous_priority": ticket.priority,
                "new_priority": payload.priority,
            },
        )
        await self._emit_ops(
            "ticket.priority.updated",
            {"ticket_id": updated.id, "priority": payload.priority},
        )
        return self._to_public(updated, policy)

    async def reply_to_customer(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        payload: TicketReplyRequest,
        ip_address: str | None = None,
    ) -> TicketDetailPayload:
        """Send a human-agent reply into conversation_messages while holding human handoff lock."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        self._assert_ticket_handler_access(actor, ticket)
        if ticket.status == "CLOSED":
            raise ConflictError("Cannot reply to a closed ticket; reopen first.")

        now = utc_now()
        updates: dict[str, Any] = {"last_activity_at": now}
        if ticket.first_response_at is None:
            updates["first_response_at"] = now

        if ticket.assigned_agent_id is None:
            updates["assigned_agent_id"] = actor.id
            updates["assigned_agent_name"] = actor.full_name

        if ticket.status in {"OPEN", "ASSIGNED", "REOPENED", "WAITING_FOR_CUSTOMER"}:
            if ticket.waiting_started_at is not None:
                paused = max(0, int((now - ticket.waiting_started_at).total_seconds()))
                updates["waiting_started_at"] = None
                updates["total_waiting_seconds"] = ticket.total_waiting_seconds + paused
                updates["resolution_due_at"] = ticket.resolution_due_at + timedelta(seconds=paused)
            updates["status"] = "IN_PROGRESS"
            updates["status_history"] = [
                *[e.model_dump(mode="python") for e in ticket.status_history],
                TicketStatusHistoryEntry(
                    previous_status=ticket.status,
                    new_status="IN_PROGRESS",
                    actor_user_id=actor.id,
                    actor_role=actor.role.value,
                    reason="Human agent replied to customer.",
                    changed_at=now,
                ).model_dump(mode="python"),
            ]

        if payload.record_troubleshooting_step and payload.record_troubleshooting_step.strip():
            step = payload.record_troubleshooting_step.strip()
            steps = list(ticket.attempted_steps)
            if step not in steps:
                steps.append(step)
                updates["attempted_steps"] = steps
                if ticket.issue_id:
                    await self._conv.update_issue(ticket.issue_id, {"attempted_steps": steps})

        await self._ops.update_ticket_fields(ticket.id, updates)

        if ticket.conversation_id:
            await self._conv.update_conversation(ticket.conversation_id, {"handling_mode": "human"})
            msg = await self._conv.append_message(
                ConversationMessageRecord(
                    conversation_id=ticket.conversation_id,
                    user_id=actor.id,
                    message_type="AGENT_TEXT",
                    sender_role="agent",
                    content=payload.content.strip(),
                    metadata={"agent_name": actor.full_name, "ticket_id": ticket.id},
                )
            )
            await self._emit_conv(
                ticket.conversation_id,
                "ticket.message.created",
                {"ticket_id": ticket.id, "message_id": msg.id, "sender_role": "agent"},
            )

        await self._sync_escalation_fields(ticket.escalation_id, {"status": "in_progress"})
        await self._audit.record(
            event_type="ticket.reply.sent",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"ticket_id": ticket.id},
        )
        await self._emit_ops("ticket.message.created", {"ticket_id": ticket.id})

        if ticket.customer_user_id != actor.id:
            await self._notify.notify_user(
                recipient_user_id=ticket.customer_user_id,
                notification_type="ticket.reply.received",
                title=f"Support Agent replied on {ticket.ticket_number}",
                message=payload.content.strip()[:140],
                link_path=(
                    f"/conversations/{ticket.conversation_id}"
                    if ticket.conversation_id
                    else f"/tickets/{ticket.id}"
                ),
                ticket_id=ticket.id,
                conversation_id=ticket.conversation_id,
            )

        return await self.get_ticket_detail(actor=actor, ticket_id=ticket.id)

    async def add_internal_note(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        payload: InternalNoteRequest,
        ip_address: str | None = None,
    ) -> TicketInternalNoteRecord:
        """Persist private internal agent/supervisor note isolated from customers & AI."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        self._assert_ticket_handler_access(actor, ticket)

        note = await self._ops.add_internal_note(
            TicketInternalNoteRecord(
                ticket_id=ticket.id,
                author_user_id=actor.id,
                author_name=actor.full_name,
                author_role=actor.role.value,
                content=payload.content.strip(),
            )
        )
        await self._ops.update_ticket_fields(ticket.id, {"last_activity_at": utc_now()})
        await self._audit.record(
            event_type="ticket.internal_note.created",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"ticket_id": ticket.id, "note_id": note.id},
        )
        # Emit ONLY to authorized ops room (NEVER to customer conversation room!)
        await self._emit_ops(
            "ticket.internal_note.created",
            {"ticket_id": ticket.id, "note_id": note.id},
        )
        return note

    async def handoff_to_ai(
        self,
        *,
        actor: UserRecord,
        ticket_id: str,
        ip_address: str | None = None,
    ) -> TicketDetailPayload:
        """Explicitly return conversation ownership from human handler back to ResolveAI."""
        ticket = await self._ops.get_ticket_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError("Support ticket not found.")
        self._assert_ticket_handler_access(actor, ticket)
        if not ticket.conversation_id:
            raise ConflictError("Ticket does not have a linked conversation.")

        await self._conv.update_conversation(ticket.conversation_id, {"handling_mode": "ai"})
        await self._conv.append_message(
            ConversationMessageRecord(
                conversation_id=ticket.conversation_id,
                user_id=actor.id,
                message_type="SYSTEM_EVENT",
                sender_role="system",
                content="Human agent handed conversation back to ResolveAI assistant.",
            )
        )
        await self._audit.record(
            event_type="conversation.handoff.returned_to_ai",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"ticket_id": ticket.id, "conversation_id": ticket.conversation_id},
        )
        await self._emit_conv(
            ticket.conversation_id,
            "conversation.handoff.completed",
            {"handling_mode": "ai", "ticket_id": ticket.id},
        )
        return await self.get_ticket_detail(actor=actor, ticket_id=ticket.id)

    async def update_presence(
        self,
        *,
        actor: UserRecord,
        payload: UpdatePresenceRequest,
    ) -> AgentPresenceRecord:
        now = utc_now()
        record = AgentPresenceRecord(
            user_id=actor.id,
            status=payload.status,
            active_connection_count=self._ws.active_connections_for_user(actor.id),
            last_seen_at=now,
            updated_at=now,
        )
        saved = await self._ops.upsert_presence(record)
        await self._emit_ops(
            "agent.presence.updated",
            {"user_id": actor.id, "status": payload.status},
        )
        return saved

    async def get_my_presence(self, actor: UserRecord) -> AgentPresenceStatus:
        rec = await self._ops.get_presence(actor.id)
        return rec.status if rec else "OFFLINE"

    async def get_agent_workspace_summary(self, actor: UserRecord) -> AgentWorkspaceSummaryPayload:
        all_tickets = await self._ops.list_all_tickets_since(limit=2000)
        policy = await self._ops.get_sla_policy()
        now = utc_now()
        my_assigned = [t for t in all_tickets if t.assigned_agent_id == actor.id]
        unassigned_open = [
            t
            for t in all_tickets
            if t.assigned_agent_id is None and t.status in {"OPEN", "REOPENED"}
        ]
        in_progress = [t for t in my_assigned if t.status == "IN_PROGRESS"]
        waiting = [t for t in my_assigned if t.status == "WAITING_FOR_CUSTOMER"]
        resolved_by_me = [t for t in my_assigned if t.status in {"RESOLVED", "CLOSED"}]
        breached = sum(
            1
            for t in my_assigned
            if evaluate_ticket_sla(t, policy, now=now).overall_state == "breached"
        )
        presence = await self.get_my_presence(actor)
        return AgentWorkspaceSummaryPayload(
            my_assigned_count=len(my_assigned),
            unassigned_open_count=len(unassigned_open),
            in_progress_count=len(in_progress),
            waiting_for_customer_count=len(waiting),
            resolved_by_me_count=len(resolved_by_me),
            breached_sla_count=breached,
            presence_status=presence,
        )

    async def list_agent_workloads(self) -> list[AgentWorkloadItem]:
        """Compute genuine agent workload from active tickets + persisted presence."""
        users, _ = await self._auth.query_users(page=1, page_size=200)
        presences = {p.user_id: p for p in await self._ops.list_presences()}
        tickets = await self._ops.list_all_tickets_since(limit=2000)

        items: list[AgentWorkloadItem] = []
        for u in users:
            if u.role not in {UserRole.SUPPORT_AGENT, UserRole.SUPERVISOR, UserRole.SUPER_ADMIN}:
                continue
            assigned = [t for t in tickets if t.assigned_agent_id == u.id]
            open_cnt = sum(1 for t in assigned if t.status in ACTIVE_WORKLOAD_STATUSES)
            in_prog_cnt = sum(1 for t in assigned if t.status == "IN_PROGRESS")
            res_cnt = sum(1 for t in assigned if t.status in {"RESOLVED", "CLOSED"})
            pres = presences.get(u.id)
            items.append(
                AgentWorkloadItem(
                    user_id=u.id,
                    full_name=u.full_name,
                    email=u.email,
                    role=u.role.value,
                    is_active=u.is_active,
                    presence_status=pres.status if pres else "OFFLINE",
                    last_seen_at=pres.last_seen_at if pres else None,
                    assigned_open_tickets=open_cnt,
                    in_progress_tickets=in_prog_cnt,
                    resolved_tickets=res_cnt,
                )
            )
        return items

    async def get_supervisor_dashboard(
        self, *, window_days: int = 30
    ) -> SupervisorDashboardPayload:
        now = utc_now()
        since = now - timedelta(days=window_days)
        tickets = await self._ops.list_all_tickets_since(since=since, limit=2000)
        escalations = await self._conv.list_escalations_since(since=since, limit=2000)
        policy = await self._ops.get_sla_policy()
        workloads = await self.list_agent_workloads()

        fr_samples: list[float] = []
        res_samples: list[float] = []
        sla_approaching = 0
        sla_breached = 0

        for t in tickets:
            sla = evaluate_ticket_sla(t, policy, now=now)
            if t.status not in {"RESOLVED", "CLOSED"}:
                if sla.overall_state == "approaching_deadline":
                    sla_approaching += 1
                elif sla.overall_state == "breached":
                    sla_breached += 1
            if t.first_response_at is not None:
                fr_samples.append(max(0.0, (t.first_response_at - t.created_at).total_seconds()))
            if t.resolved_at is not None:
                active_res_sec = max(
                    0.0,
                    (t.resolved_at - t.created_at).total_seconds() - t.total_waiting_seconds,
                )
                res_samples.append(active_res_sec)

        return SupervisorDashboardPayload(
            open_tickets=sum(1 for t in tickets if t.status in ACTIVE_WORKLOAD_STATUSES),
            unassigned_tickets=sum(
                1
                for t in tickets
                if t.assigned_agent_id is None and t.status in ACTIVE_WORKLOAD_STATUSES
            ),
            assigned_tickets=sum(
                1
                for t in tickets
                if t.assigned_agent_id is not None and t.status in ACTIVE_WORKLOAD_STATUSES
            ),
            in_progress_tickets=sum(1 for t in tickets if t.status == "IN_PROGRESS"),
            waiting_tickets=sum(1 for t in tickets if t.status in _WAITING_STATUSES),
            resolved_tickets=sum(1 for t in tickets if t.status == "RESOLVED"),
            closed_tickets=sum(1 for t in tickets if t.status == "CLOSED"),
            open_escalations=sum(1 for e in escalations if e.status not in {"resolved", "closed"}),
            sla_approaching_count=sla_approaching,
            sla_breached_count=sla_breached,
            avg_first_response_seconds=(
                round(sum(fr_samples) / len(fr_samples), 1) if fr_samples else None
            ),
            avg_resolution_seconds=(
                round(sum(res_samples) / len(res_samples), 1) if res_samples else None
            ),
            first_response_sample_size=len(fr_samples),
            resolution_sample_size=len(res_samples),
            window_days=window_days,
            agent_workloads=workloads,
            sla_policy=policy,
        )

    async def get_product_overview(self, actor: UserRecord) -> ProductOverviewPayload:
        """Compute genuine role-scoped product overview metrics from live repositories."""
        my_convs, _ = await self._conv.query_conversations(user_id=actor.id, page=1, page_size=500)
        my_issues, _ = await self._conv.query_issues(user_id=actor.id, page=1, page_size=500)
        my_tickets, _ = await self._ops.query_tickets(
            assigned_agent_id=actor.id, page=1, page_size=500
        )

        my_active_convs = sum(1 for c in my_convs if c.status == "active")
        my_resolved = sum(1 for i in my_issues if i.status in {"RESOLVED", "CLOSED"})
        my_open_tickets = sum(1 for t in my_tickets if t.status in ACTIVE_WORKLOAD_STATUSES)

        if not self._is_supervisor_or_admin(actor):
            # Support agents receive unassigned queue counts without org escalations/analytics
            unassigned, _ = await self._ops.query_tickets(
                unassigned_only=True, page=1, page_size=500
            )
            return ProductOverviewPayload(
                role=actor.role.value,
                my_active_conversations=my_active_convs,
                my_resolved_issues=my_resolved,
                my_open_tickets=my_open_tickets,
                org_metrics_visible=False,
                unassigned_tickets=sum(
                    1 for t in unassigned if t.status in ACTIVE_WORKLOAD_STATUSES
                ),
            )

        since = utc_now() - timedelta(days=30)
        convs = await self._conv.list_conversations_since(since=since, limit=2000)
        issues = await self._conv.list_issues_since(since=since, limit=2000)
        escalations = await self._conv.list_escalations_since(since=since, limit=2000)
        tickets = await self._ops.list_all_tickets_since(since=since, limit=2000)
        policy = await self._ops.get_sla_policy()
        workloads = await self.list_agent_workloads()
        now = utc_now()

        sla_breached = sum(
            1
            for t in tickets
            if t.status not in {"RESOLVED", "CLOSED"}
            and evaluate_ticket_sla(t, policy, now=now).overall_state == "breached"
        )
        return ProductOverviewPayload(
            role=actor.role.value,
            my_active_conversations=my_active_convs,
            my_resolved_issues=my_resolved,
            my_open_tickets=my_open_tickets,
            org_metrics_visible=True,
            active_conversations=sum(1 for c in convs if c.status == "active"),
            total_tickets=len(tickets),
            unassigned_tickets=sum(
                1
                for t in tickets
                if t.assigned_agent_id is None and t.status in ACTIVE_WORKLOAD_STATUSES
            ),
            open_escalations=sum(1 for e in escalations if e.status not in {"resolved", "closed"}),
            resolved_issues=sum(1 for i in issues if i.status in {"RESOLVED", "CLOSED"}),
            ai_resolved_issues=sum(1 for i in issues if i.confirmed_by_customer),
            human_resolved_tickets=sum(1 for t in tickets if t.status in {"RESOLVED", "CLOSED"}),
            sla_breached_count=sla_breached,
            available_agents_count=sum(
                1 for w in workloads if w.is_active and w.presence_status == "AVAILABLE"
            ),
            total_agents_count=sum(1 for w in workloads if w.is_active),
        )

    async def get_sla_policy(self) -> SLAPolicyRecord:
        return await self._ops.get_sla_policy()

    async def update_sla_policy(
        self,
        *,
        actor: UserRecord,
        payload: SLAPolicyUpdateRequest,
        ip_address: str | None = None,
    ) -> SLAPolicyRecord:
        required_priorities: set[TicketPriority] = {"LOW", "NORMAL", "HIGH", "URGENT"}
        if set(payload.targets.keys()) != required_priorities:
            raise ValidationAppError(
                "SLA policy must define targets for LOW, NORMAL, HIGH, URGENT."
            )
        saved = await self._ops.save_sla_policy(
            SLAPolicyRecord(
                targets=payload.targets,
                approaching_threshold_percent=payload.approaching_threshold_percent,
                updated_by=actor.id,
            )
        )
        await self._audit.record(
            event_type="sla.policy.updated",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"approaching_threshold_percent": payload.approaching_threshold_percent},
        )
        return saved
