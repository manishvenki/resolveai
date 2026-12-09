"""Internal persistence models for authentication, sessions, and security tokens."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.security import UserRole

TokenKind = Literal["email_verification", "password_reset"]
UserAccountStatus = Literal["active", "suspended", "deactivated"]


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class UserRecord(BaseModel):
    """Database representation of a ResolveAI user (never returned directly in API responses)."""

    id: str
    full_name: str
    email: str
    password_hash: str | None = None
    google_subject: str | None = None
    role: UserRole = UserRole.SUPPORT_AGENT
    is_email_verified: bool = False
    is_active: bool = True
    status: UserAccountStatus = "active"
    status_reason: str | None = None
    suspended_at: datetime | None = None
    status_updated_by: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    last_login_at: datetime | None = None

    @model_validator(mode="after")
    def sync_status_and_is_active(self) -> UserRecord:
        """Keep legacy is_active boolean and status lifecycle enum aligned."""
        if not self.is_active and self.status == "active":
            self.status = "suspended"
        elif self.status != "active":
            self.is_active = False
        return self


class AuthSessionRecord(BaseModel):
    """Database representation of a rotating refresh-token session."""

    id: str
    user_id: str
    family_id: str
    refresh_token_hash: str
    is_revoked: bool = False
    revoked_reason: str | None = None
    replaced_by_hash: str | None = None
    user_agent: str | None = None
    ip_address: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    last_used_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime


class SecurityTokenRecord(BaseModel):
    """Single-use hashed verification or password-reset token record."""

    id: str
    user_id: str
    token_hash: str
    kind: TokenKind
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime
    used_at: datetime | None = None
