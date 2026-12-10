"""Support ticket queue, assignment, lifecycle, replies, notes & AI Agent Assist APIs."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.dependencies import (
    AIAssistServiceDep,
    RateLimiterDep,
    SettingsDep,
    TicketServiceDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.operations import TicketInternalNoteRecord, TicketPriority, TicketStatus
from app.models.user import UserRecord
from app.schemas.operations import (
    AgentWorkspaceSummaryPayload,
    AIAssistPayload,
    AssignTicketRequest,
    CreateTicketRequest,
    InternalNoteRequest,
    PaginatedTicketsPayload,
    TicketDetailPayload,
    TicketPublic,
    TicketReplyRequest,
    UpdateTicketPriorityRequest,
    UpdateTicketStatusRequest,
)

router = APIRouter(prefix="/tickets", tags=["Support Tickets"])


@router.get(
    "",
    response_model=ApiResponse[PaginatedTicketsPayload],
    summary="List paginated support tickets within authorized queue scope",
)
async def list_tickets(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_READ))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    queue: Annotated[Literal["all", "assigned_to_me", "unassigned", "mine"], Query()] = "all",
    ticket_status: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: Annotated[TicketPriority | None, Query()] = None,
    issue_category: Annotated[str | None, Query(max_length=64)] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    sort_by: Annotated[
        Literal["created_at", "updated_at", "resolution_due_at"], Query()
    ] = "updated_at",
    sort_order: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 15,
) -> ApiResponse[PaginatedTicketsPayload]:
    payload = await ticket_service.list_tickets(
        actor=actor,
        queue=queue,
        status=ticket_status,
        priority=priority,
        issue_category=issue_category,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return ok(payload, version=settings.app_version)


@router.get(
    "/agent-summary",
    response_model=ApiResponse[AgentWorkspaceSummaryPayload],
    summary="Real-time operational queue summary for the current support agent",
)
async def get_agent_workspace_summary(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_READ))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
) -> ApiResponse[AgentWorkspaceSummaryPayload]:
    payload = await ticket_service.get_agent_workspace_summary(actor)
    return ok(payload, version=settings.app_version)


@router.post(
    "",
    response_model=ApiResponse[TicketPublic],
    status_code=status.HTTP_201_CREATED,
    summary="Create a manual or conversation-linked support ticket",
)
async def create_ticket(
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_CREATE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
    payload: CreateTicketRequest,
) -> ApiResponse[TicketPublic]:
    created = await ticket_service.create_manual_ticket(
        actor=actor,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(created, version=settings.app_version)


@router.get(
    "/{ticket_id}",
    response_model=ApiResponse[TicketDetailPayload],
    summary="Inspect ticket transcript, SLA status, histories, and permitted internal notes",
)
async def get_ticket_detail(
    ticket_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_READ))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
) -> ApiResponse[TicketDetailPayload]:
    detail = await ticket_service.get_ticket_detail(actor=actor, ticket_id=ticket_id)
    return ok(detail, version=settings.app_version)


@router.post(
    "/{ticket_id}/claim",
    response_model=ApiResponse[TicketPublic],
    summary="Atomically accept an unassigned ticket from the support queue",
)
async def claim_ticket(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_UPDATE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[TicketPublic]:
    updated = await ticket_service.claim_ticket(
        actor=actor,
        ticket_id=ticket_id,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.post(
    "/{ticket_id}/assign",
    response_model=ApiResponse[TicketPublic],
    summary="Assign or reassign a support ticket (SUPERVISOR / SUPER_ADMIN)",
)
async def assign_ticket(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_ASSIGN))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
    payload: AssignTicketRequest,
) -> ApiResponse[TicketPublic]:
    updated = await ticket_service.assign_ticket(
        actor=actor,
        ticket_id=ticket_id,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.patch(
    "/{ticket_id}/status",
    response_model=ApiResponse[TicketPublic],
    summary="Transition ticket status according to centralized lifecycle rules",
)
async def update_ticket_status(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_UPDATE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
    payload: UpdateTicketStatusRequest,
) -> ApiResponse[TicketPublic]:
    updated = await ticket_service.update_status(
        actor=actor,
        ticket_id=ticket_id,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.patch(
    "/{ticket_id}/priority",
    response_model=ApiResponse[TicketPublic],
    summary="Update ticket SLA priority",
)
async def update_ticket_priority(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_PRIORITY))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
    payload: UpdateTicketPriorityRequest,
) -> ApiResponse[TicketPublic]:
    updated = await ticket_service.update_priority(
        actor=actor,
        ticket_id=ticket_id,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.post(
    "/{ticket_id}/reply",
    response_model=ApiResponse[TicketDetailPayload],
    summary="Send human-agent reply to customer conversation",
)
async def reply_to_ticket(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_WRITE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
    payload: TicketReplyRequest,
) -> ApiResponse[TicketDetailPayload]:
    detail = await ticket_service.reply_to_customer(
        actor=actor,
        ticket_id=ticket_id,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(detail, version=settings.app_version)


@router.post(
    "/{ticket_id}/internal-notes",
    response_model=ApiResponse[TicketInternalNoteRecord],
    status_code=status.HTTP_201_CREATED,
    summary="Add a private staff-only internal note (never visible to customers or AI)",
)
async def add_internal_note(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_INTERNAL_NOTE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
    payload: InternalNoteRequest,
) -> ApiResponse[TicketInternalNoteRecord]:
    note = await ticket_service.add_internal_note(
        actor=actor,
        ticket_id=ticket_id,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(note, version=settings.app_version)


@router.post(
    "/{ticket_id}/ai-assist",
    response_model=ApiResponse[AIAssistPayload],
    summary="Generate optional advisory summary, KB links & draft reply for human review",
)
async def generate_ai_assist(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.AI_ASSIST))],
    settings: SettingsDep,
    ai_assist_service: AIAssistServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[AIAssistPayload]:
    await rate_limiter.enforce(
        scope="ai_assist",
        request=request,
        identifier=actor.id,
        max_requests=settings.voice_rate_limit_max_requests,
    )
    suggestion = await ai_assist_service.generate_for_ticket(
        actor=actor,
        ticket_id=ticket_id,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(suggestion, version=settings.app_version)


@router.post(
    "/{ticket_id}/handoff-to-ai",
    response_model=ApiResponse[TicketDetailPayload],
    summary="Explicitly hand a human-owned conversation back to ResolveAI",
)
async def handoff_to_ai(
    ticket_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_UPDATE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[TicketDetailPayload]:
    detail = await ticket_service.handoff_to_ai(
        actor=actor,
        ticket_id=ticket_id,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(detail, version=settings.app_version)
