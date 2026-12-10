"""Autonomous issue resolution lifecycle and persistent human escalation service."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import Permission, get_permissions_for_role
from app.db.repositories.conversation_repository import ConversationRepository
from app.models.user import UserRecord, utc_now
from app.models.voice_ai import (
    ConversationRecord,
    EscalationPriority,
    EscalationRecord,
    EscalationStatus,
    IssueResolutionRecord,
    ResolutionStatus,
)
from app.schemas.voice_ai import (
    EscalationPublic,
    IssueResolutionPublic,
    PaginatedEscalationsPayload,
    PaginatedIssuesPayload,
)
from app.services.audit.service import AuditService

if TYPE_CHECKING:
    from app.services.operations.tickets import TicketService


class IssueResolutionService:
    """Manages issue lifecycle states, customer confirmation, and persistent escalation creation."""

    def __init__(
        self,
        repository: ConversationRepository,
        audit_service: AuditService,
        ticket_service: TicketService | None = None,
    ) -> None:
        self._repository = repository
        self._audit = audit_service
        self._ticket_service = ticket_service

    @staticmethod
    def _has_escalation_read(actor: UserRecord) -> bool:
        return Permission.ESCALATIONS_READ in get_permissions_for_role(actor.role)

    def _assert_issue_access(self, actor: UserRecord, issue: IssueResolutionRecord) -> None:
        if issue.user_id != actor.id and not self._has_escalation_read(actor):
            raise ForbiddenError("You do not have permission to access this issue record.")

    async def list_issues(
        self,
        *,
        actor: UserRecord,
        scope_all: bool = False,
        status: ResolutionStatus | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> PaginatedIssuesPayload:
        user_filter: str | None = actor.id
        if scope_all:
            if not self._has_escalation_read(actor):
                raise ForbiddenError("Insufficient permissions to inspect all organization issues.")
            user_filter = None

        records, total = await self._repository.query_issues(
            user_id=user_filter,
            status=status,
            category=category,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return PaginatedIssuesPayload(
            items=[IssueResolutionPublic.from_record(r) for r in records],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_issue(self, *, actor: UserRecord, issue_id: str) -> IssueResolutionPublic:
        issue = await self._repository.get_issue_by_id(issue_id)
        if issue is None:
            raise NotFoundError("Issue resolution record not found.")
        self._assert_issue_access(actor, issue)
        return IssueResolutionPublic.from_record(issue)

    async def confirm_resolved(
        self,
        *,
        actor: UserRecord,
        issue_id: str,
        resolution_summary: str | None = None,
        ip_address: str | None = None,
    ) -> IssueResolutionPublic:
        issue = await self._repository.get_issue_by_id(issue_id)
        if issue is None:
            raise NotFoundError("Issue resolution record not found.")
        self._assert_issue_access(actor, issue)
        if issue.status == "ESCALATED":
            raise ConflictError("Escalated issues cannot be auto-resolved without review.")

        summary_text = (
            resolution_summary.strip()
            if resolution_summary and resolution_summary.strip()
            else issue.resolution_summary or "Confirmed resolved by customer."
        )
        now = utc_now()
        updated = await self._repository.update_issue(
            issue.id,
            {
                "status": "RESOLVED",
                "confirmed_by_customer": True,
                "resolution_summary": summary_text,
                "resolved_at": now,
            },
        )
        if updated is None:
            raise NotFoundError("Issue resolution record not found.")

        await self._repository.update_conversation(
            issue.conversation_id,
            {"resolution_status": "RESOLVED", "summary": summary_text},
        )
        await self._audit.record(
            event_type="issue.resolved",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={"issue_id": updated.id, "conversation_id": updated.conversation_id},
        )
        return IssueResolutionPublic.from_record(updated)

    async def escalate_issue(
        self,
        *,
        actor: UserRecord,
        issue_id: str,
        reason: str,
        priority: EscalationPriority = "medium",
        ip_address: str | None = None,
    ) -> EscalationPublic:
        issue = await self._repository.get_issue_by_id(issue_id)
        if issue is None:
            raise NotFoundError("Issue resolution record not found.")
        self._assert_issue_access(actor, issue)

        conv = await self._repository.get_conversation_by_id(issue.conversation_id)
        if conv is None:
            raise NotFoundError("Linked conversation was not found.")

        existing_esc = await self._repository.get_escalation_by_conversation_id(conv.id)
        if existing_esc is not None:
            return EscalationPublic.from_record(existing_esc)

        escalation = await self.create_escalation_record(
            actor=actor,
            conversation=conv,
            issue=issue,
            reason=reason.strip(),
            priority=priority,
            ip_address=ip_address,
        )
        return EscalationPublic.from_record(escalation)

    async def create_escalation_record(
        self,
        *,
        actor: UserRecord,
        conversation: ConversationRecord,
        issue: IssueResolutionRecord,
        reason: str,
        priority: EscalationPriority,
        ip_address: str | None = None,
    ) -> EscalationRecord:
        existing = await self._repository.get_escalation_by_conversation_id(conversation.id)
        if existing is not None:
            return existing

        messages = await self._repository.list_messages(conversation.id)
        customer_msgs = [m.content for m in messages if m.sender_role == "customer"][-10:]
        ai_msgs = [m.content for m in messages if m.sender_role == "assistant"][-10:]

        summary = (
            f"Category: {issue.category}. Customer turns: {len(customer_msgs)}. Reason: {reason}"
        )
        record = EscalationRecord(
            conversation_id=conversation.id,
            issue_id=issue.id,
            user_id=conversation.user_id,
            issue_category=issue.category,
            summary=summary,
            original_customer_messages=customer_msgs,
            ai_responses=ai_msgs,
            attempted_steps=list(issue.attempted_steps),
            knowledge_article_ids=list(issue.knowledge_article_ids),
            reason=reason,
            priority=priority,
            status="open",
        )
        created = await self._repository.create_escalation(record)
        await self._repository.update_issue(issue.id, {"status": "ESCALATED"})
        await self._repository.update_conversation(
            conversation.id,
            {
                "resolution_status": "ESCALATED",
                "escalation_id": created.id,
                "summary": summary,
            },
        )
        await self._audit.record(
            event_type="issue.escalated",
            outcome="success",
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            ip_address=ip_address,
            metadata={
                "escalation_id": created.id,
                "issue_id": issue.id,
                "conversation_id": conversation.id,
                "priority": priority,
            },
        )
        if self._ticket_service is not None:
            ticket = await self._ticket_service.create_ticket_from_escalation(
                actor=actor,
                conversation=conversation,
                issue=issue,
                escalation=created,
            )
            created.ticket_id = ticket.id

        return created

    async def list_escalations(
        self,
        *,
        actor: UserRecord,
        scope_all: bool = False,
        status: EscalationStatus | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> PaginatedEscalationsPayload:
        user_filter: str | None = actor.id
        if scope_all or self._has_escalation_read(actor):
            user_filter = None if self._has_escalation_read(actor) else actor.id

        records, total = await self._repository.query_escalations(
            user_id=user_filter,
            status=status,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return PaginatedEscalationsPayload(
            items=[EscalationPublic.from_record(r) for r in records],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )
