"""Core security primitives: RBAC roles, permissions, token hashing, and CSRF checks."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from enum import StrEnum
from urllib.parse import urlparse

from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import ForbiddenError


class UserRole(StrEnum):
    """Backend-enforced platform roles."""

    SUPER_ADMIN = "SUPER_ADMIN"
    SUPERVISOR = "SUPERVISOR"
    SUPPORT_AGENT = "SUPPORT_AGENT"


class Permission(StrEnum):
    """Granular authorization permissions mapped centrally to roles."""

    # Self-service profile & own sessions
    PROFILE_READ = "profile:read"
    PROFILE_WRITE = "profile:write"

    # Support operations & Voice AI
    CONVERSATIONS_READ = "conversations:read"
    CONVERSATIONS_WRITE = "conversations:write"
    CALLS_READ = "calls:read"
    CALLS_WRITE = "calls:write"
    CALLS_MONITOR = "calls:monitor"
    TICKETS_READ = "tickets:read"
    TICKETS_CREATE = "tickets:create"
    TICKETS_WRITE = "tickets:write"
    TICKETS_UPDATE = "tickets:update"
    TICKETS_ASSIGN = "tickets:assign"
    TICKETS_REASSIGN = "tickets:reassign"
    TICKETS_CLOSE = "tickets:close"
    TICKETS_REOPEN = "tickets:reopen"
    TICKETS_INTERNAL_NOTE = "tickets:internal_note"
    TICKETS_PRIORITY = "tickets:priority"
    CUSTOMERS_READ = "customers:read"
    KNOWLEDGE_READ = "knowledge:read"
    KNOWLEDGE_WRITE = "knowledge:write"
    ESCALATIONS_READ = "escalations:read"
    ESCALATIONS_ASSIGN = "escalations:assign"
    ESCALATIONS_UPDATE = "escalations:update"
    ESCALATIONS_MANAGE = "escalations:manage"
    AGENTS_READ = "agents:read"
    AGENTS_PRESENCE = "agents:presence"
    AGENTS_MANAGE = "agents:manage"
    NOTIFICATIONS_READ = "notifications:read"
    NOTIFICATIONS_MANAGE = "notifications:manage"
    ANALYTICS_READ = "analytics:read"
    AI_ASSIST = "ai:assist"

    # Administration & user lifecycle
    USERS_READ = "users:read"
    USERS_CREATE = "users:create"
    USERS_UPDATE = "users:update"
    USERS_SUSPEND = "users:suspend"
    USERS_ACTIVATE = "users:activate"
    USERS_MANAGE = "users:manage"
    ROLES_ASSIGN = "roles:assign"

    # Session & audit administration
    SESSIONS_READ = "sessions:read"
    SESSIONS_REVOKE = "sessions:revoke"
    AUDIT_READ = "audit:read"

    # System administration
    SYSTEM_READ = "system:read"
    SYSTEM_CONFIGURE = "system:configure"
    SYSTEM_ADMIN = "system:admin"


_AGENT_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.PROFILE_READ,
        Permission.PROFILE_WRITE,
        Permission.CONVERSATIONS_READ,
        Permission.CONVERSATIONS_WRITE,
        Permission.CALLS_READ,
        Permission.CALLS_WRITE,
        Permission.TICKETS_READ,
        Permission.TICKETS_CREATE,
        Permission.TICKETS_WRITE,
        Permission.TICKETS_UPDATE,
        Permission.TICKETS_CLOSE,
        Permission.TICKETS_REOPEN,
        Permission.TICKETS_INTERNAL_NOTE,
        Permission.TICKETS_PRIORITY,
        Permission.AGENTS_PRESENCE,
        Permission.NOTIFICATIONS_READ,
        Permission.NOTIFICATIONS_MANAGE,
        Permission.AI_ASSIST,
        Permission.CUSTOMERS_READ,
        Permission.KNOWLEDGE_READ,
    }
)

_SUPERVISOR_PERMISSIONS: frozenset[Permission] = _AGENT_PERMISSIONS | frozenset(
    {
        Permission.CALLS_MONITOR,
        Permission.TICKETS_ASSIGN,
        Permission.TICKETS_REASSIGN,
        Permission.KNOWLEDGE_WRITE,
        Permission.ESCALATIONS_READ,
        Permission.ESCALATIONS_ASSIGN,
        Permission.ESCALATIONS_UPDATE,
        Permission.ESCALATIONS_MANAGE,
        Permission.AGENTS_READ,
        Permission.AGENTS_MANAGE,
        Permission.ANALYTICS_READ,
        Permission.USERS_READ,
        Permission.SESSIONS_READ,
        Permission.SYSTEM_READ,
    }
)

_SUPER_ADMIN_PERMISSIONS: frozenset[Permission] = _SUPERVISOR_PERMISSIONS | frozenset(
    {
        Permission.USERS_CREATE,
        Permission.USERS_UPDATE,
        Permission.USERS_SUSPEND,
        Permission.USERS_ACTIVATE,
        Permission.USERS_MANAGE,
        Permission.ROLES_ASSIGN,
        Permission.SESSIONS_REVOKE,
        Permission.AUDIT_READ,
        Permission.SYSTEM_CONFIGURE,
        Permission.SYSTEM_ADMIN,
    }
)

ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.SUPPORT_AGENT: _AGENT_PERMISSIONS,
    UserRole.SUPERVISOR: _SUPERVISOR_PERMISSIONS,
    UserRole.SUPER_ADMIN: _SUPER_ADMIN_PERMISSIONS,
}


def get_permissions_for_role(role: UserRole | str) -> frozenset[Permission]:
    """Return the permission set granted to a role (unknown roles denied by default)."""
    try:
        resolved = role if isinstance(role, UserRole) else UserRole(role)
    except ValueError:
        return frozenset()
    return ROLE_PERMISSIONS.get(resolved, frozenset())


def get_role_permission_matrix() -> dict[str, list[str]]:
    """Return a sorted serializable mapping of every role to its granted permissions."""
    return {
        role.value: sorted(perm.value for perm in perms) for role, perms in ROLE_PERMISSIONS.items()
    }


def generate_urlsafe_token(num_bytes: int = 32) -> str:
    """Generate a cryptographically secure random URL-safe token."""
    return secrets.token_urlsafe(num_bytes)


def hash_opaque_token(raw_token: str) -> str:
    """Hash an opaque verification, reset, or refresh token with SHA-256."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_compare(left: str, right: str) -> bool:
    """Compare two strings using constant-time equality."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def _extract_origin(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value.strip())
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def validate_csrf_for_cookie_request(request: Request, settings: Settings) -> None:
    """Enforce origin allowlist and double-submit CSRF token validation on cookie requests."""
    allowed_origins = {origin.rstrip("/").lower() for origin in settings.cors_origins}
    origin_header = request.headers.get("Origin")
    referer_header = request.headers.get("Referer")

    if origin_header:
        origin = _extract_origin(origin_header)
        if origin is None or (allowed_origins and origin not in allowed_origins):
            raise ForbiddenError(
                "Cross-origin cookie request rejected.", code="CSRF_ORIGIN_INVALID"
            )
    elif referer_header:
        referer_origin = _extract_origin(referer_header)
        if referer_origin is None or (allowed_origins and referer_origin not in allowed_origins):
            raise ForbiddenError("Cross-origin referer rejected.", code="CSRF_ORIGIN_INVALID")

    refresh_cookie = request.cookies.get(settings.auth_cookie_name)
    if refresh_cookie:
        csrf_cookie = request.cookies.get(settings.auth_csrf_cookie_name)
        csrf_header = request.headers.get("X-CSRF-Token")
        if (
            not csrf_cookie
            or not csrf_header
            or not constant_time_compare(csrf_cookie, csrf_header)
        ):
            raise ForbiddenError(
                "Missing or invalid CSRF verification token.",
                code="CSRF_TOKEN_INVALID",
            )
