"""Authentication, OAuth, verification, password-reset, session, and RBAC routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies import (
    AdminServiceDep,
    AuthServiceDep,
    CurrentUserDep,
    RateLimiterDep,
    SessionServiceDep,
    SettingsDep,
    require_roles,
)
from app.core.exceptions import UnauthorizedError
from app.core.responses import ApiResponse, ok
from app.core.security import UserRole, validate_csrf_for_cookie_request
from app.models.user import UserRecord
from app.schemas.auth import (
    ActionMessagePayload,
    AuthTokensPayload,
    ForgotPasswordRequest,
    GoogleAuthRequest,
    LoginRequest,
    RegisterRequest,
    RegisterResponsePayload,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SessionSummary,
    UpdateProfileRequest,
    UpdateUserRoleRequest,
    UserPublic,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_metadata(request: Request, rate_limiter: RateLimiterDep) -> tuple[str | None, str]:
    user_agent = request.headers.get("User-Agent")
    ip_address = rate_limiter.client_ip(request)
    return user_agent, ip_address


@router.get(
    "/boundary",
    response_model=ApiResponse[dict[str, object]],
    summary="Authentication module status",
)
async def auth_boundary_status(
    settings: SettingsDep,
) -> ApiResponse[dict[str, object]]:
    """Report active Stage 2/3 authentication and RBAC capabilities."""
    return ok(
        {
            "module": {
                "id": "auth",
                "name": "Authentication & Access",
                "route_prefix": f"{settings.api_v1_prefix}/auth",
                "readiness": "active",
                "description": (
                    "Argon2id credentials, Google OAuth, JWTs, audit logging, and RBAC."
                ),
            },
            "status": "active",
            "google_oauth_configured": bool(settings.google_client_id),
        },
        version=settings.app_version,
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[RegisterResponsePayload],
    summary="Register a new ResolveAI user account",
)
async def register(
    request: Request,
    payload: RegisterRequest,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[RegisterResponsePayload]:
    await rate_limiter.enforce(
        scope="auth:register",
        request=request,
        identifier=payload.email,
        max_requests=settings.rate_limit_sensitive_max_requests,
    )
    _, ip_address = _client_metadata(request, rate_limiter)
    result = await auth_service.register(payload, ip_address=ip_address)
    return ok(result, version=settings.app_version)


@router.post(
    "/verify-email",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Verify account email using a single-use verification link token",
)
async def verify_email(
    request: Request,
    payload: VerifyEmailRequest,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    await rate_limiter.enforce(
        scope="auth:verify_email",
        request=request,
        max_requests=settings.rate_limit_sensitive_max_requests,
    )
    _, ip_address = _client_metadata(request, rate_limiter)
    message = await auth_service.verify_email(payload, ip_address=ip_address)
    return ok(ActionMessagePayload(message=message), version=settings.app_version)


@router.post(
    "/resend-verification",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Resend email verification link",
)
async def resend_verification(
    request: Request,
    payload: ResendVerificationRequest,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    await rate_limiter.enforce(
        scope="auth:resend_verification",
        request=request,
        identifier=payload.email,
        max_requests=settings.rate_limit_sensitive_max_requests,
    )
    message = await auth_service.resend_verification(payload)
    return ok(ActionMessagePayload(message=message), version=settings.app_version)


@router.post(
    "/login",
    response_model=ApiResponse[AuthTokensPayload],
    summary="Authenticate with email and password",
)
async def login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    session_service: SessionServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[AuthTokensPayload]:
    await rate_limiter.enforce(
        scope="auth:login",
        request=request,
        identifier=payload.email,
        max_requests=settings.rate_limit_login_max_requests,
    )
    user_agent, ip_address = _client_metadata(request, rate_limiter)
    auth_payload, raw_refresh = await auth_service.login(
        payload=payload,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    session_service.set_auth_cookies(response, raw_refresh)
    return ok(auth_payload, version=settings.app_version)


@router.post(
    "/google",
    response_model=ApiResponse[AuthTokensPayload],
    summary="Authenticate using a Google Identity Services ID token",
)
async def google_login(
    request: Request,
    response: Response,
    payload: GoogleAuthRequest,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    session_service: SessionServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[AuthTokensPayload]:
    await rate_limiter.enforce(
        scope="auth:google",
        request=request,
        max_requests=settings.rate_limit_login_max_requests,
    )
    user_agent, ip_address = _client_metadata(request, rate_limiter)
    auth_payload, raw_refresh = await auth_service.authenticate_google(
        payload=payload,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    session_service.set_auth_cookies(response, raw_refresh)
    return ok(auth_payload, version=settings.app_version)


@router.post(
    "/refresh",
    response_model=ApiResponse[AuthTokensPayload],
    summary="Rotate HttpOnly refresh session and issue a new access JWT",
)
async def refresh_session(
    request: Request,
    response: Response,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    session_service: SessionServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[AuthTokensPayload]:
    validate_csrf_for_cookie_request(request, settings)
    raw_refresh = request.cookies.get(settings.auth_cookie_name)
    if not raw_refresh:
        raise UnauthorizedError("Refresh session cookie is missing.")

    user_agent, ip_address = _client_metadata(request, rate_limiter)
    try:
        auth_payload, new_raw_refresh = await auth_service.refresh(
            raw_refresh_token=raw_refresh,
            user_agent=user_agent,
            ip_address=ip_address,
        )
    except UnauthorizedError:
        session_service.clear_auth_cookies(response)
        raise

    session_service.set_auth_cookies(response, new_raw_refresh)
    return ok(auth_payload, version=settings.app_version)


@router.post(
    "/logout",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Revoke the current refresh session and clear auth cookies",
)
async def logout(
    request: Request,
    response: Response,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    session_service: SessionServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    validate_csrf_for_cookie_request(request, settings)
    raw_refresh = request.cookies.get(settings.auth_cookie_name)
    _, ip_address = _client_metadata(request, rate_limiter)
    await auth_service.logout(raw_refresh, ip_address=ip_address)
    session_service.clear_auth_cookies(response)
    return ok(
        ActionMessagePayload(message="Signed out successfully."),
        version=settings.app_version,
    )


@router.post(
    "/logout-all",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Revoke all active sessions for the current user",
)
async def logout_all(
    request: Request,
    response: Response,
    current_user: CurrentUserDep,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    session_service: SessionServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    if request.cookies.get(settings.auth_cookie_name):
        validate_csrf_for_cookie_request(request, settings)
    _, ip_address = _client_metadata(request, rate_limiter)
    revoked_count = await auth_service.logout_all(
        current_user.id, actor_role=current_user.role.value, ip_address=ip_address
    )
    session_service.clear_auth_cookies(response)
    return ok(
        ActionMessagePayload(message=f"Revoked {revoked_count} active session(s)."),
        version=settings.app_version,
    )


@router.post(
    "/forgot-password",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Request a single-use password reset link",
)
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    await rate_limiter.enforce(
        scope="auth:forgot_password",
        request=request,
        identifier=payload.email,
        max_requests=settings.rate_limit_sensitive_max_requests,
    )
    _, ip_address = _client_metadata(request, rate_limiter)
    message = await auth_service.forgot_password(payload, ip_address=ip_address)
    return ok(ActionMessagePayload(message=message), version=settings.app_version)


@router.post(
    "/reset-password",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Reset password with a single-use reset token and revoke all sessions",
)
async def reset_password(
    request: Request,
    response: Response,
    payload: ResetPasswordRequest,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    session_service: SessionServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    await rate_limiter.enforce(
        scope="auth:reset_password",
        request=request,
        max_requests=settings.rate_limit_sensitive_max_requests,
    )
    _, ip_address = _client_metadata(request, rate_limiter)
    message = await auth_service.reset_password(payload, ip_address=ip_address)
    session_service.clear_auth_cookies(response)
    return ok(ActionMessagePayload(message=message), version=settings.app_version)


@router.get(
    "/me",
    response_model=ApiResponse[UserPublic],
    summary="Retrieve the authenticated user profile and RBAC permissions",
)
async def get_me(
    current_user: CurrentUserDep,
    settings: SettingsDep,
) -> ApiResponse[UserPublic]:
    return ok(UserPublic.from_record(current_user), version=settings.app_version)


@router.patch(
    "/me",
    response_model=ApiResponse[UserPublic],
    summary="Update editable profile fields for the authenticated user",
)
async def update_me(
    request: Request,
    payload: UpdateProfileRequest,
    current_user: CurrentUserDep,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[UserPublic]:
    _, ip_address = _client_metadata(request, rate_limiter)
    updated = await auth_service.update_profile(
        user_id=current_user.id, payload=payload, ip_address=ip_address
    )
    return ok(updated, version=settings.app_version)


@router.get(
    "/sessions",
    response_model=ApiResponse[list[SessionSummary]],
    summary="List active refresh sessions for the authenticated user",
)
async def list_sessions(
    current_user: CurrentUserDep,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
) -> ApiResponse[list[SessionSummary]]:
    sessions = await auth_service.list_user_sessions(current_user.id)
    return ok(sessions, version=settings.app_version)


@router.post(
    "/sessions/{session_id}/revoke",
    response_model=ApiResponse[ActionMessagePayload],
    summary="Revoke an individual active session owned by the authenticated user",
)
async def revoke_own_session(
    request: Request,
    session_id: str,
    current_user: CurrentUserDep,
    settings: SettingsDep,
    auth_service: AuthServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[ActionMessagePayload]:
    _, ip_address = _client_metadata(request, rate_limiter)
    message = await auth_service.revoke_own_session(
        user=current_user, session_id=session_id, ip_address=ip_address
    )
    return ok(ActionMessagePayload(message=message), version=settings.app_version)


@router.get(
    "/admin/users",
    response_model=ApiResponse[list[UserPublic]],
    summary="List platform users (legacy Stage 2 route, SUPER_ADMIN only)",
)
async def admin_list_users(
    _admin: Annotated[UserRecord, Depends(require_roles(UserRole.SUPER_ADMIN))],
    settings: SettingsDep,
    auth_service: AuthServiceDep,
) -> ApiResponse[list[UserPublic]]:
    users = await auth_service.admin_list_users()
    return ok(users, version=settings.app_version)


@router.patch(
    "/admin/users/{user_id}/role",
    response_model=ApiResponse[UserPublic],
    summary="Assign a platform role to a user (legacy Stage 2 route, SUPER_ADMIN only)",
)
async def admin_assign_role(
    request: Request,
    user_id: str,
    payload: UpdateUserRoleRequest,
    admin: Annotated[UserRecord, Depends(require_roles(UserRole.SUPER_ADMIN))],
    settings: SettingsDep,
    admin_service: AdminServiceDep,
    rate_limiter: RateLimiterDep,
) -> ApiResponse[UserPublic]:
    _, ip_address = _client_metadata(request, rate_limiter)
    updated = await admin_service.update_user_role(
        actor=admin,
        target_user_id=user_id,
        new_role=payload.role,
        ip_address=ip_address,
    )
    return ok(updated, version=settings.app_version)
