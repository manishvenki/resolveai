"""Backend-enforced administrative user, role, session, audit log, and overview routes."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.dependencies import (
    AdminServiceDep,
    AuditServiceDep,
    RateLimiterDep,
    SettingsDep,
    require_permissions,
)
from app.core.responses import ApiResponse, ok
from app.core.security import Permission, UserRole, get_role_permission_matrix
from app.models.audit import AuditOutcome
from app.models.user import UserAccountStatus, UserRecord
from app.schemas.admin import (
    AdminCreateUserRequest,
    AdminOverviewPayload,
    AdminUpdateStatusRequest,
    AdminUpdateUserRequest,
    AdminUserDetailPayload,
    PaginatedAuditLogsPayload,
    PaginatedUsersPayload,
    SystemRbacPayload,
)
from app.schemas.auth import (
    ActionMessagePayload,
    SessionSummary,
    UpdateUserRoleRequest,
    UserPublic,
)

router = APIRouter(prefix="/admin", tags=["Administration"])


def _ip(request: Request, rate_limiter: RateLimiterDep) -> str:
    return rate_limiter.client_ip(request)


@router.get(
    "/overview",
    response_model=ApiResponse[AdminOverviewPayload],
    summary="Aggregated user counts and recent permitted security events",
)
async def admin_overview(
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.USERS_READ))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
) -> ApiResponse[AdminOverviewPayload]:
    payload = await admin_service.get_overview(actor=actor)
    return ok(payload, version=settings.app_version)


@router.get(
    "/users",
    response_model=ApiResponse[PaginatedUsersPayload],
    summary="Paginated, searchable, and filterable user directory",
)
async def list_users(
    request: Request,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.USERS_READ))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
    search: Annotated[str | None, Query(max_length=120)] = None,
    role: Annotated[UserRole | None, Query()] = None,
    user_status: Annotated[UserAccountStatus | None, Query(alias="status")] = None,
    is_email_verified: Annotated[bool | None, Query()] = None,
    sort_order: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 15,
) -> ApiResponse[PaginatedUsersPayload]:
    result = await admin_service.list_users(
        actor=actor,
        search=search,
        role=role,
        status=user_status,
        is_email_verified=is_email_verified,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(result, version=settings.app_version)


@router.post(
    "/users",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[UserPublic],
    summary="Create a new user account via administrator authority",
)
async def create_user(
    request: Request,
    payload: AdminCreateUserRequest,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.USERS_CREATE))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[UserPublic]:
    await rate_limiter.enforce(
        scope="admin:create_user",
        request=request,
        identifier=actor.id,
        max_requests=settings.rate_limit_login_max_requests,
    )
    created = await admin_service.create_user(
        actor=actor,
        payload=payload,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(created, version=settings.app_version)


@router.get(
    "/users/{user_id}",
    response_model=ApiResponse[AdminUserDetailPayload],
    summary="Retrieve detailed user metadata and session summaries",
)
async def get_user_detail(
    request: Request,
    user_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.USERS_READ))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[AdminUserDetailPayload]:
    detail = await admin_service.get_user_detail(
        actor=actor,
        target_user_id=user_id,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(detail, version=settings.app_version)


@router.patch(
    "/users/{user_id}",
    response_model=ApiResponse[UserPublic],
    summary="Update permitted user profile fields",
)
async def update_user(
    request: Request,
    user_id: str,
    payload: AdminUpdateUserRequest,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.USERS_UPDATE))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[UserPublic]:
    updated = await admin_service.update_user(
        actor=actor,
        target_user_id=user_id,
        payload=payload,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(updated, version=settings.app_version)


@router.patch(
    "/users/{user_id}/role",
    response_model=ApiResponse[UserPublic],
    summary="Assign or update a user's platform role",
)
async def update_user_role(
    request: Request,
    user_id: str,
    payload: UpdateUserRoleRequest,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.ROLES_ASSIGN))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[UserPublic]:
    await rate_limiter.enforce(
        scope="admin:assign_role",
        request=request,
        identifier=actor.id,
        max_requests=settings.rate_limit_login_max_requests,
    )
    updated = await admin_service.update_user_role(
        actor=actor,
        target_user_id=user_id,
        new_role=payload.role,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(updated, version=settings.app_version)


@router.patch(
    "/users/{user_id}/status",
    response_model=ApiResponse[UserPublic],
    summary="Activate, suspend, or deactivate a user account",
)
async def update_user_status(
    request: Request,
    user_id: str,
    payload: AdminUpdateStatusRequest,
    actor: Annotated[
        UserRecord,
        Depends(require_permissions(Permission.USERS_SUSPEND, Permission.USERS_ACTIVATE)),
    ],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[UserPublic]:
    await rate_limiter.enforce(
        scope="admin:update_status",
        request=request,
        identifier=actor.id,
        max_requests=settings.rate_limit_login_max_requests,
    )
    updated = await admin_service.update_user_status(
        actor=actor,
        target_user_id=user_id,
        payload=payload,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(updated, version=settings.app_version)


@router.get(
    "/users/{user_id}/sessions",
    response_model=ApiResponse[list[SessionSummary]],
    summary="Inspect session metadata for a user",
)
async def list_user_sessions(
    request: Request,
    user_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.SESSIONS_READ))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
    include_revoked: bool = Query(default=True),
) -> ApiResponse[list[SessionSummary]]:
    sessions = await admin_service.list_user_sessions(
        actor=actor,
        target_user_id=user_id,
        include_revoked=include_revoked,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(sessions, version=settings.app_version)


@router.post(
    "/users/{user_id}/sessions/{session_id}/revoke",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Revoke a specific session belonging to a user",
)
async def revoke_user_session(
    request: Request,
    user_id: str,
    session_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.SESSIONS_REVOKE))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    message = await admin_service.revoke_user_session(
        actor=actor,
        target_user_id=user_id,
        session_id=session_id,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(ActionMessagePayload(message=message), version=settings.app_version)


@router.post(
    "/users/{user_id}/sessions/revoke-all",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Revoke all active sessions for a user",
)
async def revoke_all_user_sessions(
    request: Request,
    user_id: str,
    actor: Annotated[UserRecord, Depends(require_permissions(Permission.SESSIONS_REVOKE))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    count = await admin_service.revoke_all_user_sessions(
        actor=actor,
        target_user_id=user_id,
        ip_address=_ip(request, rate_limiter),
    )
    return ok(
        ActionMessagePayload(message=f"Revoked {count} active session(s)."),
        version=settings.app_version,
    )


@router.get(
    "/audit-logs",
    response_model=ApiResponse[PaginatedAuditLogsPayload],
    summary="Query paginated security audit trail (SUPER_ADMIN only)",
)
async def query_audit_logs(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.AUDIT_READ))],
    settings: SettingsDep,
    audit_service: AuditServiceDep,
    event_type: Annotated[str | None, Query(max_length=100)] = None,
    outcome: Annotated[AuditOutcome | None, Query()] = None,
    actor_user_id: Annotated[str | None, Query(max_length=64)] = None,
    target_user_id: Annotated[str | None, Query(max_length=64)] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedAuditLogsPayload]:
    result = await audit_service.query_logs(
        event_type=event_type,
        outcome=outcome,
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        search=search,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return ok(result, version=settings.app_version)


@router.get(
    "/system",
    response_model=ApiResponse[SystemRbacPayload],
    summary="Inspect centralized RBAC role-permission matrix",
)
async def get_system_rbac_info(
    _actor: Annotated[UserRecord, Depends(require_permissions(Permission.SYSTEM_READ))],
    settings: SettingsDep,
) -> ApiResponse[SystemRbacPayload]:
    payload = SystemRbacPayload(
        api_version=settings.app_version,
        environment=settings.app_env,
        roles=[r.value for r in UserRole],
        permissions=[p.value for p in Permission],
        role_permission_matrix=get_role_permission_matrix(),
    )
    return ok(payload, version=settings.app_version)
