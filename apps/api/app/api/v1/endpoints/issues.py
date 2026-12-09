"""Autonomous issue resolution & human escalation endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import (
    IssueResolutionServiceDep,
    RateLimiterDep,
    SettingsDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.user import UserRecord
from app.models.voice_ai import EscalationStatus, ResolutionStatus
from app.schemas.voice_ai import (
    EscalateIssueRequest,
    EscalationPublic,
    IssueResolutionPublic,
    PaginatedEscalationsPayload,
    PaginatedIssuesPayload,
    ResolveIssueRequest,
)

router = APIRouter(prefix="/issues", tags=["Issue Resolution"])


@router.get(
    "",
    response_model=ApiResponse[PaginatedIssuesPayload],
    summary="List paginated issue resolutions owned by caller or organization-wide for supervisors",
)
async def list_issues(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    issue_service: IssueResolutionServiceDep,
    scope_all: Annotated[bool, Query()] = False,
    issue_status: Annotated[ResolutionStatus | None, Query(alias="status")] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 15,
) -> ApiResponse[PaginatedIssuesPayload]:
    payload = await issue_service.list_issues(
        actor=actor,
        scope_all=scope_all,
        status=issue_status,
        category=category,
        page=page,
        page_size=page_size,
    )
    return ok(payload, version=settings.app_version)


@router.get(
    "/escalations",
    response_model=ApiResponse[PaginatedEscalationsPayload],
    summary="List persistent human escalation records",
)
async def list_escalations(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    issue_service: IssueResolutionServiceDep,
    scope_all: Annotated[bool, Query()] = False,
    esc_status: Annotated[EscalationStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 15,
) -> ApiResponse[PaginatedEscalationsPayload]:
    payload = await issue_service.list_escalations(
        actor=actor,
        scope_all=scope_all,
        status=esc_status,
        page=page,
        page_size=page_size,
    )
    return ok(payload, version=settings.app_version)


@router.get(
    "/{issue_id}",
    response_model=ApiResponse[IssueResolutionPublic],
    summary="Inspect details of a tracked issue resolution",
)
async def get_issue(
    issue_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_READ))],
    settings: SettingsDep,
    issue_service: IssueResolutionServiceDep,
) -> ApiResponse[IssueResolutionPublic]:
    issue = await issue_service.get_issue(actor=actor, issue_id=issue_id)
    return ok(issue, version=settings.app_version)


@router.post(
    "/{issue_id}/resolve",
    response_model=ApiResponse[IssueResolutionPublic],
    summary="Customer confirmation marking an issue as RESOLVED",
)
async def resolve_issue(
    issue_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_WRITE))],
    settings: SettingsDep,
    issue_service: IssueResolutionServiceDep,
    rate_limiter: RateLimiterDep,
    payload: ResolveIssueRequest | None = None,
) -> ApiResponse[IssueResolutionPublic]:
    updated = await issue_service.confirm_resolved(
        actor=actor,
        issue_id=issue_id,
        resolution_summary=payload.resolution_summary if payload else None,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(updated, version=settings.app_version)


@router.post(
    "/{issue_id}/escalate",
    response_model=ApiResponse[EscalationPublic],
    summary="Create a persistent human escalation record for an issue",
)
async def escalate_issue(
    issue_id: str,
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.CONVERSATIONS_WRITE))],
    settings: SettingsDep,
    issue_service: IssueResolutionServiceDep,
    rate_limiter: RateLimiterDep,
    payload: EscalateIssueRequest,
) -> ApiResponse[EscalationPublic]:
    created = await issue_service.escalate_issue(
        actor=actor,
        issue_id=issue_id,
        reason=payload.reason,
        priority=payload.priority,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(created, version=settings.app_version)
