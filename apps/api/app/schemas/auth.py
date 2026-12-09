"""Pydantic v2 schemas for authentication, OAuth, verification, password reset, and RBAC."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.security import Permission, UserRole, get_permissions_for_role
from app.models.user import UserAccountStatus, UserRecord

_UPPER_RE = re.compile(r"[A-Z]")
_LOWER_RE = re.compile(r"[a-z]")
_DIGIT_RE = re.compile(r"[0-9]")
_SPECIAL_RE = re.compile(r"[^A-Za-z0-9\s]")


def normalize_email(value: str) -> str:
    """Normalize email addresses consistently for lookup and uniqueness."""
    return value.strip().lower()


def validate_password_strength(password: str) -> str:
    """Enforce strong password complexity rules across registration and resets."""
    if len(password) < 10 or len(password) > 128:
        raise ValueError("Password must be between 10 and 128 characters long.")
    if not _UPPER_RE.search(password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not _LOWER_RE.search(password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not _DIGIT_RE.search(password):
        raise ValueError("Password must include at least one number.")
    if not _SPECIAL_RE.search(password):
        raise ValueError("Password must include at least one special character.")
    return password


class RegisterRequest(BaseModel):
    """Payload for POST /api/v1/auth/register."""

    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=10, max_length=128)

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

    @model_validator(mode="after")
    def verify_passwords_match(self) -> RegisterRequest:
        if self.password != self.confirm_password:
            raise ValueError("Password and confirmation password do not match.")
        return self


class LoginRequest(BaseModel):
    """Payload for POST /api/v1/auth/login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_user_email(cls, value: EmailStr) -> str:
        return normalize_email(str(value))


class GoogleAuthRequest(BaseModel):
    """Payload for POST /api/v1/auth/google."""

    id_token: str = Field(min_length=20, max_length=4096)


class VerifyEmailRequest(BaseModel):
    """Payload for POST /api/v1/auth/verify-email."""

    token: str = Field(min_length=16, max_length=512)


class ResendVerificationRequest(BaseModel):
    """Payload for POST /api/v1/auth/resend-verification."""

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_user_email(cls, value: EmailStr) -> str:
        return normalize_email(str(value))


class ForgotPasswordRequest(BaseModel):
    """Payload for POST /api/v1/auth/forgot-password."""

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_user_email(cls, value: EmailStr) -> str:
        return normalize_email(str(value))


class ResetPasswordRequest(BaseModel):
    """Payload for POST /api/v1/auth/reset-password."""

    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return validate_password_strength(value)

    @model_validator(mode="after")
    def verify_passwords_match(self) -> ResetPasswordRequest:
        if self.new_password != self.confirm_password:
            raise ValueError("New password and confirmation password do not match.")
        return self


class UpdateProfileRequest(BaseModel):
    """Payload for PATCH /api/v1/auth/me (authenticated profile management)."""

    full_name: str = Field(min_length=2, max_length=100)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return cleaned


class UpdateUserRoleRequest(BaseModel):
    """Payload for SUPER_ADMIN role assignment."""

    role: UserRole


class UserPublic(BaseModel):
    """Publicly safe user representation (excludes password_hash and internal secrets)."""

    id: str
    full_name: str
    email: str
    role: UserRole
    permissions: list[Permission]
    is_email_verified: bool
    is_active: bool
    status: UserAccountStatus
    status_reason: str | None = None
    suspended_at: datetime | None = None
    has_google_linked: bool
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None

    @classmethod
    def from_record(cls, user: UserRecord) -> UserPublic:
        """Convert internal UserRecord to a sanitized public schema."""
        perms = sorted(get_permissions_for_role(user.role), key=lambda p: p.value)
        return cls(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            permissions=perms,
            is_email_verified=user.is_email_verified,
            is_active=user.is_active,
            status=user.status,
            status_reason=user.status_reason,
            suspended_at=user.suspended_at,
            has_google_linked=user.google_subject is not None,
            created_at=user.created_at,
            updated_at=user.updated_at,
            last_login_at=user.last_login_at,
        )


class AuthTokensPayload(BaseModel):
    """Access token payload returned alongside HttpOnly refresh cookie."""

    access_token: str
    token_type: str = "Bearer"  # noqa: S105
    expires_in_seconds: int
    user: UserPublic


class RegisterResponsePayload(BaseModel):
    """Response returned after successful registration."""

    message: str
    email: str
    requires_email_verification: bool = True


class ActionMessagePayload(BaseModel):
    """Generic safe confirmation payload."""

    message: str


class SessionSummary(BaseModel):
    """Sanitized session metadata for user & admin inspection (no raw tokens or hashes)."""

    id: str
    user_agent: str | None = None
    ip_address: str | None = None
    is_revoked: bool = False
    revoked_reason: str | None = None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
