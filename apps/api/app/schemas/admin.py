"""Pydantic v2 schemas for RBAC administration, user lifecycle, sessions, and audit logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import UserRole
from app.models.audit import AuditEventRecord, AuditOutcome
from app.models.user import UserAccountStatus
from app.schemas.auth import (
    SessionSummary,
    UserPublic,
    normalize_email,
    validate_password_strength,
)


class AdminCreateUserRequest(BaseModel):
    """Payload for POST /api/v1/admin/users (SUPER_ADMIN only)."""

    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role: UserRole = Field(default=UserRole.SUPPORT_AGENT)
    is_email_verified: bool = Field(default=True)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_user_email(cls, value: EmailStr) -> str:
        return normalize_email(str(value))

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return validate_password_strength(value)


class AdminUpdateUserRequest(BaseModel):
    """Payload for PATCH /api/v1/admin/users/{user_id}."""

    full_name: str = Field(min_length=2, max_length=100)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return cleaned


class AdminUpdateStatusRequest(BaseModel):
    """Payload for PATCH /api/v1/admin/users/{user_id}/status."""

    status: UserAccountStatus
    reason: str | None = Field(default=None, max_length=250)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class PaginatedUsersPayload(BaseModel):
    """Server-side paginated user directory response."""

    items: list[UserPublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class AdminUserDetailPayload(BaseModel):
    """Detailed user inspection payload including sanitized session metadata."""

    user: UserPublic
    active_session_count: int
    sessions: list[SessionSummary]


class AuditEventPublic(BaseModel):
    """Sanitized security audit event returned to authorized administrators."""

    id: str
    event_type: str
    actor_user_id: str | None = None
    actor_role: str | None = None
    target_user_id: str | None = None
    outcome: AuditOutcome
    request_id: str
    ip_address: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    @classmethod
    def from_record(cls, record: AuditEventRecord) -> AuditEventPublic:
        """Convert AuditEventRecord to public schema."""
        return cls(
            id=record.id,
            event_type=record.event_type,
            actor_user_id=record.actor_user_id,
            actor_role=record.actor_role,
            target_user_id=record.target_user_id,
            outcome=record.outcome,
            request_id=record.request_id,
            ip_address=record.ip_address,
            metadata=record.metadata,
            created_at=record.created_at,
        )


class PaginatedAuditLogsPayload(BaseModel):
    """Server-side paginated security audit log response."""

    items: list[AuditEventPublic]
    total: int
    page: int
    page_size: int
    total_pages: int


class AdminOverviewPayload(BaseModel):
    """Real MongoDB aggregation overview for authorized administration dashboards."""

    total_users: int
    active_users: int
    suspended_users: int
    deactivated_users: int
    verified_users: int
    unverified_users: int
    users_by_role: dict[str, int]
    recent_security_events: list[AuditEventPublic]
    recent_admin_activity: list[AuditEventPublic]


class SystemRbacPayload(BaseModel):
    """Authoritative backend RBAC permission matrix and runtime metadata."""

    api_version: str
    environment: str
    roles: list[str]
    permissions: list[str]
    role_permission_matrix: dict[str, list[str]]
