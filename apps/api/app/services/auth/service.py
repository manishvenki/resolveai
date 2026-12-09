"""Core authentication orchestrator implementing registration, login, OAuth, and resets."""

from __future__ import annotations

import uuid
from typing import Any

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.security import UserRole
from app.db.repositories.auth_repository import AuthRepository
from app.models.audit import AuditOutcome
from app.models.user import AuthSessionRecord, UserRecord, utc_now
from app.schemas.auth import (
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
    UserPublic,
    VerifyEmailRequest,
)
from app.services.audit.service import AuditService
from app.services.auth.email_service import EmailService
from app.services.auth.google_oauth import GoogleOAuthVerifier
from app.services.auth.password import PasswordService
from app.services.auth.session import SessionService
from app.services.auth.tokens import TokenService
from app.services.auth.verification import VerificationService


class AuthService:
    """Coordinates user identity, password security, verification links, OAuth, and sessions."""

    def __init__(
        self,
        *,
        settings: Settings,
        repository: AuthRepository,
        password_service: PasswordService,
        token_service: TokenService,
        verification_service: VerificationService,
        session_service: SessionService,
        email_service: EmailService,
        google_verifier: GoogleOAuthVerifier,
        audit_service: AuditService | None = None,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._passwords = password_service
        self._tokens = token_service
        self._verification = verification_service
        self._sessions = session_service
        self._email = email_service
        self._google = google_verifier
        self._audit = audit_service

    async def _record_audit(
        self,
        *,
        event_type: str,
        outcome: AuditOutcome,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        target_user_id: str | None = None,
        ip_address: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if self._audit is None:
            return
        await self._audit.record(
            event_type=event_type,
            outcome=outcome,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            target_user_id=target_user_id,
            ip_address=ip_address,
            metadata=metadata,
        )

    async def register(
        self, payload: RegisterRequest, *, ip_address: str | None = None
    ) -> RegisterResponsePayload:
        """Register a new unprivileged SUPPORT_AGENT user and send verification link."""
        existing = await self._repository.get_user_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email address already exists.")

        now = utc_now()
        user = UserRecord(
            id=str(uuid.uuid4()),
            full_name=payload.full_name,
            email=payload.email,
            password_hash=self._passwords.hash_password(payload.password),
            google_subject=None,
            role=UserRole.SUPPORT_AGENT,  # Never trust client-supplied role on registration.
            is_email_verified=False,
            is_active=True,
            status="active",
            created_at=now,
            updated_at=now,
            last_login_at=None,
        )
        created = await self._repository.create_user(user)
        raw_token = await self._verification.issue_token(
            user_id=created.id, kind="email_verification"
        )
        verification_url = self._verification.build_action_url(
            kind="email_verification", raw_token=raw_token
        )
        await self._email.send_verification_email(
            to_email=created.email,
            full_name=created.full_name,
            verification_url=verification_url,
        )
        await self._record_audit(
            event_type="auth.register",
            outcome="success",
            actor_user_id=created.id,
            actor_role=created.role.value,
            target_user_id=created.id,
            ip_address=ip_address,
            metadata={"role": created.role.value},
        )
        return RegisterResponsePayload(
            message="Registration successful. Check your email for the verification link.",
            email=created.email,
            requires_email_verification=True,
        )

    async def verify_email(
        self, payload: VerifyEmailRequest, *, ip_address: str | None = None
    ) -> str:
        """Validate single-use verification link token and activate account email."""
        record = await self._verification.consume_token(
            kind="email_verification", raw_token=payload.token
        )
        if record is None:
            await self._record_audit(
                event_type="auth.email_verified",
                outcome="failure",
                ip_address=ip_address,
                metadata={"reason": "invalid_or_expired_token"},
            )
            raise UnauthorizedError(
                "Verification link is invalid or has expired.",
                code="INVALID_VERIFICATION_TOKEN",
            )

        user = await self._repository.get_user_by_id(record.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Unable to verify account.")

        if not user.is_email_verified:
            await self._repository.update_user_fields(user.id, {"is_email_verified": True})

        await self._record_audit(
            event_type="auth.email_verified",
            outcome="success",
            actor_user_id=user.id,
            actor_role=user.role.value,
            target_user_id=user.id,
            ip_address=ip_address,
        )
        return "Email address verified successfully. You may now sign in."

    async def resend_verification(self, payload: ResendVerificationRequest) -> str:
        """Resend verification link without leaking whether the email exists."""
        generic_message = (
            "If an unverified account exists for that email, a new verification link has been sent."
        )
        user = await self._repository.get_user_by_email(payload.email)
        if user is None or not user.is_active or user.is_email_verified:
            return generic_message

        raw_token = await self._verification.issue_token(
            user_id=user.id, kind="email_verification"
        )
        verification_url = self._verification.build_action_url(
            kind="email_verification", raw_token=raw_token
        )
        await self._email.send_verification_email(
            to_email=user.email,
            full_name=user.full_name,
            verification_url=verification_url,
        )
        return generic_message

    async def login(
        self,
        *,
        payload: LoginRequest,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[AuthTokensPayload, str]:
        """Authenticate with email/password, enforce verification & active state, issue tokens."""
        user = await self._repository.get_user_by_email(payload.email)
        if user is None:
            self._passwords.verify_dummy(payload.password)
            await self._record_audit(
                event_type="auth.login.failure",
                outcome="failure",
                ip_address=ip_address,
                metadata={"reason": "invalid_credentials"},
            )
            raise UnauthorizedError("Invalid email or password.")

        if not self._passwords.verify_password(payload.password, user.password_hash):
            await self._record_audit(
                event_type="auth.login.failure",
                outcome="failure",
                actor_user_id=user.id,
                actor_role=user.role.value,
                target_user_id=user.id,
                ip_address=ip_address,
                metadata={"reason": "invalid_credentials"},
            )
            raise UnauthorizedError("Invalid email or password.")

        if not user.is_active:
            await self._record_audit(
                event_type="auth.login.failure",
                outcome="denied",
                actor_user_id=user.id,
                actor_role=user.role.value,
                target_user_id=user.id,
                ip_address=ip_address,
                metadata={"reason": "account_disabled", "status": user.status},
            )
            raise ForbiddenError("Your account has been disabled.", code="ACCOUNT_DISABLED")

        if not user.is_email_verified:
            await self._record_audit(
                event_type="auth.login.failure",
                outcome="denied",
                actor_user_id=user.id,
                actor_role=user.role.value,
                target_user_id=user.id,
                ip_address=ip_address,
                metadata={"reason": "email_not_verified"},
            )
            raise ForbiddenError(
                "Please verify your email address before signing in.",
                code="EMAIL_NOT_VERIFIED",
            )

        updates: dict[str, object] = {"last_login_at": utc_now()}
        if user.password_hash and self._passwords.needs_rehash(user.password_hash):
            updates["password_hash"] = self._passwords.hash_password(payload.password)

        updated_user = await self._repository.update_user_fields(user.id, updates) or user
        bundle = await self._issue_auth_bundle(
            user=updated_user, user_agent=user_agent, ip_address=ip_address
        )
        await self._record_audit(
            event_type="auth.login.success",
            outcome="success",
            actor_user_id=updated_user.id,
            actor_role=updated_user.role.value,
            target_user_id=updated_user.id,
            ip_address=ip_address,
            metadata={"method": "password"},
        )
        return bundle

    async def authenticate_google(
        self,
        *,
        payload: GoogleAuthRequest,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[AuthTokensPayload, str]:
        """Verify Google ID token, enforce safe account linking, and issue ResolveAI session."""
        try:
            identity = await self._google.verify_id_token(payload.id_token)
        except UnauthorizedError:
            await self._record_audit(
                event_type="auth.google.failure",
                outcome="failure",
                ip_address=ip_address,
                metadata={"reason": "token_verification_failed"},
            )
            raise

        now = utc_now()

        user = await self._repository.get_user_by_google_subject(identity.subject)
        if user is not None:
            if not user.is_active:
                await self._record_audit(
                    event_type="auth.google.failure",
                    outcome="denied",
                    actor_user_id=user.id,
                    actor_role=user.role.value,
                    target_user_id=user.id,
                    ip_address=ip_address,
                    metadata={"reason": "account_disabled"},
                )
                raise ForbiddenError("Your account has been disabled.", code="ACCOUNT_DISABLED")
            updated = (
                await self._repository.update_user_fields(user.id, {"last_login_at": now}) or user
            )
            bundle = await self._issue_auth_bundle(
                user=updated, user_agent=user_agent, ip_address=ip_address
            )
            await self._record_audit(
                event_type="auth.google.success",
                outcome="success",
                actor_user_id=updated.id,
                actor_role=updated.role.value,
                target_user_id=updated.id,
                ip_address=ip_address,
                metadata={"action": "sign_in"},
            )
            return bundle

        existing_by_email = await self._repository.get_user_by_email(identity.email)
        if existing_by_email is not None:
            if not existing_by_email.is_active:
                await self._record_audit(
                    event_type="auth.google.failure",
                    outcome="denied",
                    actor_user_id=existing_by_email.id,
                    actor_role=existing_by_email.role.value,
                    target_user_id=existing_by_email.id,
                    ip_address=ip_address,
                    metadata={"reason": "account_disabled"},
                )
                raise ForbiddenError("Your account has been disabled.", code="ACCOUNT_DISABLED")
            if (
                existing_by_email.google_subject is not None
                and existing_by_email.google_subject != identity.subject
            ):
                raise ConflictError(
                    "This email is already linked to a different Google identity.",
                    code="GOOGLE_LINK_CONFLICT",
                )
            if not existing_by_email.is_email_verified:
                await self._record_audit(
                    event_type="auth.google.failure",
                    outcome="denied",
                    target_user_id=existing_by_email.id,
                    ip_address=ip_address,
                    metadata={"reason": "unsafe_account_link"},
                )
                raise ForbiddenError(
                    "An unverified account exists for this email. Verify your email first "
                    "before linking Google Sign-In.",
                    code="UNSAFE_ACCOUNT_LINK",
                )
            linked = (
                await self._repository.update_user_fields(
                    existing_by_email.id,
                    {"google_subject": identity.subject, "last_login_at": now},
                )
                or existing_by_email
            )
            bundle = await self._issue_auth_bundle(
                user=linked, user_agent=user_agent, ip_address=ip_address
            )
            await self._record_audit(
                event_type="auth.google.success",
                outcome="success",
                actor_user_id=linked.id,
                actor_role=linked.role.value,
                target_user_id=linked.id,
                ip_address=ip_address,
                metadata={"action": "linked_existing_verified"},
            )
            return bundle

        new_user = UserRecord(
            id=str(uuid.uuid4()),
            full_name=identity.full_name,
            email=identity.email,
            password_hash=None,
            google_subject=identity.subject,
            role=UserRole.SUPPORT_AGENT,
            is_email_verified=True,
            is_active=True,
            status="active",
            created_at=now,
            updated_at=now,
            last_login_at=now,
        )
        created = await self._repository.create_user(new_user)
        bundle = await self._issue_auth_bundle(
            user=created, user_agent=user_agent, ip_address=ip_address
        )
        await self._record_audit(
            event_type="auth.google.success",
            outcome="success",
            actor_user_id=created.id,
            actor_role=created.role.value,
            target_user_id=created.id,
            ip_address=ip_address,
            metadata={"action": "created_account"},
        )
        return bundle

    async def refresh(
        self,
        *,
        raw_refresh_token: str,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[AuthTokensPayload, str]:
        """Rotate refresh session and mint a fresh short-lived access JWT."""
        try:
            new_raw_refresh, new_session = await self._sessions.rotate_session(
                raw_refresh_token=raw_refresh_token,
                user_agent=user_agent,
                ip_address=ip_address,
            )
        except UnauthorizedError as exc:
            if exc.code == "TOKEN_REUSE_DETECTED":
                await self._record_audit(
                    event_type="auth.refresh.reuse_detected",
                    outcome="denied",
                    ip_address=ip_address,
                    metadata={"code": exc.code},
                )
            raise

        user = await self._repository.get_user_by_id(new_session.user_id)
        if user is None or not user.is_active:
            await self._sessions.revoke_all_for_user(
                new_session.user_id, reason="inactive_user_refresh"
            )
            raise UnauthorizedError("Account is unavailable.")

        access_token, expires_in = self._tokens.create_access_token(user)
        return (
            AuthTokensPayload(
                access_token=access_token,
                expires_in_seconds=expires_in,
                user=UserPublic.from_record(user),
            ),
            new_raw_refresh,
        )

    async def logout(
        self, raw_refresh_token: str | None, *, ip_address: str | None = None
    ) -> None:
        """Revoke the current refresh session if present."""
        if raw_refresh_token:
            revoked = await self._sessions.revoke_by_token(raw_refresh_token, reason="user_logout")
            if revoked:
                await self._record_audit(
                    event_type="auth.logout",
                    outcome="success",
                    ip_address=ip_address,
                )

    async def logout_all(
        self, user_id: str, *, actor_role: str | None = None, ip_address: str | None = None
    ) -> int:
        """Revoke all active sessions for the authenticated user."""
        count = await self._sessions.revoke_all_for_user(user_id, reason="user_logout_all")
        await self._record_audit(
            event_type="auth.logout_all",
            outcome="success",
            actor_user_id=user_id,
            actor_role=actor_role,
            target_user_id=user_id,
            ip_address=ip_address,
            metadata={"revoked_count": count},
        )
        return count

    async def forgot_password(
        self, payload: ForgotPasswordRequest, *, ip_address: str | None = None
    ) -> str:
        """Send a single-use password reset link without leaking account existence."""
        generic_message = (
            "If an active account matches that email, a password reset link has been sent."
        )
        user = await self._repository.get_user_by_email(payload.email)
        if user is None or not user.is_active or not user.is_email_verified:
            return generic_message

        raw_token = await self._verification.issue_token(
            user_id=user.id, kind="password_reset"
        )
        reset_url = self._verification.build_action_url(
            kind="password_reset", raw_token=raw_token
        )
        await self._email.send_password_reset_email(
            to_email=user.email,
            full_name=user.full_name,
            reset_url=reset_url,
        )
        await self._record_audit(
            event_type="auth.password_reset.requested",
            outcome="success",
            actor_user_id=user.id,
            actor_role=user.role.value,
            target_user_id=user.id,
            ip_address=ip_address,
        )
        return generic_message

    async def reset_password(
        self, payload: ResetPasswordRequest, *, ip_address: str | None = None
    ) -> str:
        """Validate single-use reset token, update Argon2id password, and revoke all sessions."""
        record = await self._verification.consume_token(
            kind="password_reset", raw_token=payload.token
        )
        if record is None:
            await self._record_audit(
                event_type="auth.password_reset.completed",
                outcome="failure",
                ip_address=ip_address,
                metadata={"reason": "invalid_or_expired_token"},
            )
            raise UnauthorizedError(
                "Password reset link is invalid or has expired.",
                code="INVALID_RESET_TOKEN",
            )

        user = await self._repository.get_user_by_id(record.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Unable to reset password for this account.")

        new_hash = self._passwords.hash_password(payload.new_password)
        await self._repository.update_user_fields(user.id, {"password_hash": new_hash})
        revoked_count = await self._sessions.revoke_all_for_user(
            user.id, reason="password_reset"
        )
        await self._record_audit(
            event_type="auth.password_reset.completed",
            outcome="success",
            actor_user_id=user.id,
            actor_role=user.role.value,
            target_user_id=user.id,
            ip_address=ip_address,
            metadata={"revoked_sessions": revoked_count},
        )
        return "Password updated successfully. Please sign in with your new password."

    async def update_profile(
        self,
        *,
        user_id: str,
        payload: UpdateProfileRequest,
        ip_address: str | None = None,
    ) -> UserPublic:
        """Update authenticated user's profile fields (never role or verification flags)."""
        updated = await self._repository.update_user_fields(
            user_id, {"full_name": payload.full_name}
        )
        if updated is None:
            raise NotFoundError("User account not found.")
        await self._record_audit(
            event_type="auth.profile.updated",
            outcome="success",
            actor_user_id=updated.id,
            actor_role=updated.role.value,
            target_user_id=updated.id,
            ip_address=ip_address,
            metadata={"updated_fields": ["full_name"]},
        )
        return UserPublic.from_record(updated)

    async def list_user_sessions(self, user_id: str) -> list[SessionSummary]:
        """List active non-revoked sessions for the authenticated user."""
        sessions: list[AuthSessionRecord] = await self._repository.list_active_sessions(
            user_id, utc_now()
        )
        return [
            SessionSummary(
                id=s.id,
                user_agent=s.user_agent,
                ip_address=s.ip_address,
                is_revoked=s.is_revoked,
                revoked_reason=s.revoked_reason,
                created_at=s.created_at,
                last_used_at=s.last_used_at,
                expires_at=s.expires_at,
            )
            for s in sessions
        ]

    async def revoke_own_session(
        self,
        *,
        user: UserRecord,
        session_id: str,
        ip_address: str | None = None,
    ) -> str:
        """Revoke an individual active session owned by the authenticated user."""
        revoked = await self._repository.revoke_session_by_id(
            session_id,
            reason="user_session_revoked",
            expected_user_id=user.id,
        )
        if revoked is None:
            raise NotFoundError("Active session not found.")
        await self._record_audit(
            event_type="auth.session.revoked",
            outcome="success",
            actor_user_id=user.id,
            actor_role=user.role.value,
            target_user_id=user.id,
            ip_address=ip_address,
            metadata={"session_id": session_id},
        )
        return "Session revoked successfully."

    async def admin_list_users(self) -> list[UserPublic]:
        """Legacy helper preserved for Stage 2 /auth/admin/users route compatibility."""
        users = await self._repository.list_users(limit=100)
        return [UserPublic.from_record(u) for u in users]

    async def admin_update_user_role(self, *, user_id: str, role: UserRole) -> UserPublic:
        """Legacy helper preserved for Stage 2 /auth/admin/users/{id}/role compatibility."""
        updated = await self._repository.update_user_fields(user_id, {"role": role.value})
        if updated is None:
            raise NotFoundError("User account not found.")
        return UserPublic.from_record(updated)

    async def _issue_auth_bundle(
        self,
        *,
        user: UserRecord,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[AuthTokensPayload, str]:
        access_token, expires_in = self._tokens.create_access_token(user)
        raw_refresh, _ = await self._sessions.create_session(
            user_id=user.id,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return (
            AuthTokensPayload(
                access_token=access_token,
                expires_in_seconds=expires_in,
                user=UserPublic.from_record(user),
            ),
            raw_refresh,
        )
