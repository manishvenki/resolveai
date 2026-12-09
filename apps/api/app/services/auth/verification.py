"""Single-use verification and password-reset token lifecycle service."""

from __future__ import annotations

import uuid
from datetime import timedelta
from urllib.parse import quote

from app.core.config import Settings
from app.core.security import generate_urlsafe_token, hash_opaque_token
from app.db.repositories.auth_repository import AuthRepository
from app.models.user import SecurityTokenRecord, TokenKind, utc_now


class VerificationService:
    """Issues hashed single-use action tokens and consumes them atomically."""

    def __init__(self, settings: Settings, repository: AuthRepository) -> None:
        self._settings = settings
        self._repository = repository

    async def issue_token(self, *, user_id: str, kind: TokenKind) -> str:
        """Create a cryptographically random token, store only its hash, and return raw token."""
        raw_token = generate_urlsafe_token(32)
        token_hash = hash_opaque_token(raw_token)
        ttl_minutes = (
            self._settings.email_verification_token_expire_minutes
            if kind == "email_verification"
            else self._settings.password_reset_token_expire_minutes
        )
        now = utc_now()
        record = SecurityTokenRecord(
            id=str(uuid.uuid4()),
            user_id=user_id,
            token_hash=token_hash,
            kind=kind,
            created_at=now,
            expires_at=now + timedelta(minutes=ttl_minutes),
        )
        await self._repository.create_security_token(record, invalidate_previous=True)
        return raw_token

    def build_action_url(self, *, kind: TokenKind, raw_token: str) -> str:
        """Construct frontend verification or reset link without exposing internal paths."""
        route = "/verify-email" if kind == "email_verification" else "/reset-password"
        return f"{self._settings.frontend_base_url}{route}?token={quote(raw_token, safe='')}"

    async def consume_token(self, *, kind: TokenKind, raw_token: str) -> SecurityTokenRecord | None:
        """Atomically consume an unexpired, unused token by its SHA-256 hash."""
        token_hash = hash_opaque_token(raw_token)
        return await self._repository.consume_security_token(
            kind=kind,
            token_hash=token_hash,
            now=utc_now(),
        )
