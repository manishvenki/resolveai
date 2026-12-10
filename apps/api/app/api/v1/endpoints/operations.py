"""Supervisor Operations, Presence, SLA Policies, Notifications & Analytics APIs."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.dependencies import (
    AnalyticsServiceDep,
    NotificationServiceDep,
    RateLimiterDep,
    SettingsDep,
    TicketServiceDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission
from app.models.operations import AgentPresenceRecord, SLAPolicyRecord
from app.models.user import UserRecord
from app.schemas.auth import ActionMessagePayload
from app.schemas.operations import (
    AgentWorkloadItem,
    AnalyticsOverviewPayload,
    NotificationPublic,
    PaginatedNotificationsPayload,
    ProductOverviewPayload,
    SLAPolicyUpdateRequest,
    SupervisorDashboardPayload,
    UpdatePresenceRequest,
)

router = APIRouter(prefix="/ops", tags=["Support Operations & Analytics"])


@router.get(
    "/product-overview",
    response_model=ApiResponse[ProductOverviewPayload],
    summary="Role-scoped real operational overview for authenticated home dashboard",
)
async def get_product_overview(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.PROFILE_READ))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
) -> ApiResponse[ProductOverviewPayload]:
    payload = await ticket_service.get_product_overview(actor)
    return ok(payload, version=settings.app_version)


@router.get(
    "/presence/me",
    response_model=ApiResponse[dict[str, str]],
    summary="Retrieve current support agent's availability status",
)
async def get_my_presence(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.AGENTS_PRESENCE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
) -> ApiResponse[dict[str, str]]:
    status_val = await ticket_service.get_my_presence(actor)
    return ok({"status": status_val}, version=settings.app_version)


@router.patch(
    "/presence/me",
    response_model=ApiResponse[AgentPresenceRecord],
    summary="Update current support agent's availability status",
)
async def update_my_presence(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.AGENTS_PRESENCE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    payload: UpdatePresenceRequest,
) -> ApiResponse[AgentPresenceRecord]:
    updated = await ticket_service.update_presence(actor=actor, payload=payload)
    return ok(updated, version=settings.app_version)


@router.get(
    "/agents/workload",
    response_model=ApiResponse[list[AgentWorkloadItem]],
    summary="List support-agent workload and presence metrics (SUPERVISOR / SUPER_ADMIN)",
)
async def list_agent_workloads(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.AGENTS_READ))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
) -> ApiResponse[list[AgentWorkloadItem]]:
    items = await ticket_service.list_agent_workloads()
    return ok(items, version=settings.app_version)


@router.get(
    "/supervisor/dashboard",
    response_model=ApiResponse[SupervisorDashboardPayload],
    summary="Supervisor operations overview from real ticket, escalation, SLA & presence data",
)
async def get_supervisor_dashboard(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.AGENTS_READ))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    window_days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> ApiResponse[SupervisorDashboardPayload]:
    payload = await ticket_service.get_supervisor_dashboard(window_days=window_days)
    return ok(payload, version=settings.app_version)


@router.get(
    "/sla-policy",
    response_model=ApiResponse[SLAPolicyRecord],
    summary="Inspect configured elapsed-time UTC SLA targets",
)
async def get_sla_policy(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.TICKETS_READ))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
) -> ApiResponse[SLAPolicyRecord]:
    policy = await ticket_service.get_sla_policy()
    return ok(policy, version=settings.app_version)


@router.put(
    "/sla-policy",
    response_model=ApiResponse[SLAPolicyRecord],
    summary="Configure elapsed-time UTC SLA targets (SUPERVISOR / SUPER_ADMIN)",
)
async def update_sla_policy(
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.AGENTS_MANAGE))],
    settings: SettingsDep,
    ticket_service: TicketServiceDep,
    rate_limiter: RateLimiterDep,
    payload: SLAPolicyUpdateRequest,
) -> ApiResponse[SLAPolicyRecord]:
    saved = await ticket_service.update_sla_policy(
        actor=actor,
        payload=payload,
        ip_address=rate_limiter.client_ip(request),
    )
    return ok(saved, version=settings.app_version)


@router.get(
    "/notifications",
    response_model=ApiResponse[PaginatedNotificationsPayload],
    summary="List caller's persistent in-app notifications and unread count",
)
async def list_notifications(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.NOTIFICATIONS_READ))],
    settings: SettingsDep,
    notification_service: NotificationServiceDep,
    unread_only: Annotated[bool, Query()] = False,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedNotificationsPayload]:
    payload = await notification_service.list_my_notifications(
        recipient_user_id=actor.id,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )
    return ok(payload, version=settings.app_version)


@router.post(
    "/notifications/{notification_id}/read",
    response_model=ApiResponse[NotificationPublic],
    summary="Mark a single notification belonging to caller as read",
)
async def mark_notification_read(
    notification_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.NOTIFICATIONS_MANAGE))],
    settings: SettingsDep,
    notification_service: NotificationServiceDep,
) -> ApiResponse[NotificationPublic]:
    updated = await notification_service.mark_read(
        notification_id=notification_id, recipient_user_id=actor.id
    )
    return ok(updated, version=settings.app_version)


@router.post(
    "/notifications/read-all",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Mark all caller notifications as read",
)
async def mark_all_notifications_read(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.NOTIFICATIONS_MANAGE))],
    settings: SettingsDep,
    notification_service: NotificationServiceDep,
) -> ApiResponse[ActionMessagePayload]:
    count = await notification_service.mark_all_read(recipient_user_id=actor.id)
    return ok(
        ActionMessagePayload(message=f"Marked {count} notification(s) as read."),
        version=settings.app_version,
    )


@router.get(
    "/analytics",
    response_model=ApiResponse[AnalyticsOverviewPayload],
    summary="Real server-aggregated conversation, issue, agent, SLA & AI analytics",
)
async def get_analytics_overview(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.ANALYTICS_READ))],
    settings: SettingsDep,
    analytics_service: AnalyticsServiceDep,
    window_days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> ApiResponse[AnalyticsOverviewPayload]:
    payload = await analytics_service.get_overview(window_days=window_days)
    return ok(payload, version=settings.app_version)


@router.get(
    "/analytics/export.csv",
    summary="Export sanitized CSV analytics summary (SUPERVISOR / SUPER_ADMIN)",
)
async def export_analytics_csv(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.ANALYTICS_READ))],
    analytics_service: AnalyticsServiceDep,
    window_days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> Response:
    csv_body = await analytics_service.export_summary_csv(window_days=window_days)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="resolveai-analytics.csv"',
            "Cache-Control": "no-store",
        },
    )
