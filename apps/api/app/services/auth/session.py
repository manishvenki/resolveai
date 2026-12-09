"""Session management, rotating refresh tokens, reuse detection, and cookie helpers."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import Response

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.security import generate_urlsafe_token, hash_opaque_token
from app.db.repositories.auth_repository import AuthRepository
from app.models.user import AuthSessionRecord, utc_now
from app.services.auth.tokens import TokenService


class SessionService:
    """Manages refresh session families, rotation, reuse revocation, and cookies."""

    def __init__(
        self,
        settings: Settings,
        repository: AuthRepository,
        token_service: TokenService,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._token_service = token_service

    async def create_session(
        self,
        *,
        user_id: str,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[str, AuthSessionRecord]:
        """Create a new session family and return (raw_refresh_token, session_record)."""
        now = utc_now()
        expires_at = now + timedelta(days=self._settings.auth_refresh_token_expire_days)
        family_id = str(uuid.uuid4())
        raw_refresh, refresh_hash = self._token_service.create_refresh_token(
            user_id=user_id,
            family_id=family_id,
            expires_at=expires_at,
        )
        session = AuthSessionRecord(
            id=str(uuid.uuid4()),
            user_id=user_id,
            family_id=family_id,
            refresh_token_hash=refresh_hash,
            user_agent=user_agent[:256] if user_agent else None,
            ip_address=ip_address[:64] if ip_address else None,
            created_at=now,
            last_used_at=now,
            expires_at=expires_at,
        )
        await self._repository.create_session(session)
        return raw_refresh, session

    async def rotate_session(
        self,
        *,
        raw_refresh_token: str,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[str, AuthSessionRecord]:
        """Validate and atomically rotate a refresh token; revoke family on replay."""
        claims = self._token_service.decode_refresh_token(raw_refresh_token)
        current_hash = hash_opaque_token(raw_refresh_token)
        now = utc_now()
        expires_at = now + timedelta(days=self._settings.auth_refresh_token_expire_days)

        new_raw_refresh, new_hash = self._token_service.create_refresh_token(
            user_id=claims.sub,
            family_id=claims.family_id,
            expires_at=expires_at,
        )
        new_session = AuthSessionRecord(
            id=str(uuid.uuid4()),
            user_id=claims.sub,
            family_id=claims.family_id,
            refresh_token_hash=new_hash,
            user_agent=user_agent[:256] if user_agent else None,
            ip_address=ip_address[:64] if ip_address else None,
            created_at=now,
            last_used_at=now,
            expires_at=expires_at,
        )

        outcome, _ = await self._repository.rotate_session(
            current_token_hash=current_hash,
            new_session=new_session,
            now=now,
        )
        if outcome == "reused":
            raise UnauthorizedError(
                "Refresh token reuse detected. Session family has been revoked.",
                code="TOKEN_REUSE_DETECTED",
            )
        if outcome != "rotated":
            raise UnauthorizedError("Refresh session is invalid or expired.")
        return new_raw_refresh, new_session

    async def revoke_by_token(self, raw_refresh_token: str, reason: str = "logout") -> bool:
        """Revoke a single session matching the given refresh token."""
        token_hash = hash_opaque_token(raw_refresh_token)
        return await self._repository.revoke_session_by_hash(token_hash, reason)

    async def revoke_all_for_user(self, user_id: str, reason: str = "logout_all") -> int:
        """Revoke all active sessions belonging to a user."""
        return await self._repository.revoke_all_user_sessions(user_id, reason)

    def set_auth_cookies(self, response: Response, raw_refresh_token: str) -> None:
        """Set HttpOnly refresh cookie and matching CSRF double-submit cookie."""
        max_age = self._settings.auth_refresh_token_expire_days * 24 * 60 * 60
        csrf_token = generate_urlsafe_token(24)

        response.set_cookie(
            key=self._settings.auth_cookie_name,
            value=raw_refresh_token,
            max_age=max_age,
            httponly=self._settings.auth_cookie_http_only,
            secure=self._settings.auth_cookie_secure,
            samesite=self._settings.auth_cookie_same_site,
            path="/",
        )
        response.set_cookie(
            key=self._settings.auth_csrf_cookie_name,
            value=csrf_token,
            max_age=max_age,
            httponly=False,
            secure=self._settings.auth_cookie_secure,
            samesite=self._settings.auth_cookie_same_site,
            path="/",
        )

    def clear_auth_cookies(self, response: Response) -> None:
        """Clear refresh and CSRF cookies cleanly."""
        response.delete_cookie(
            key=self._settings.auth_cookie_name,
            path="/",
            httponly=self._settings.auth_cookie_http_only,
            secure=self._settings.auth_cookie_secure,
            samesite=self._settings.auth_cookie_same_site,
        )
        response.delete_cookie(
            key=self._settings.auth_csrf_cookie_name,
            path="/",
            httponly=False,
            secure=self._settings.auth_cookie_secure,
            samesite=self._settings.auth_cookie_same_site,
        )
