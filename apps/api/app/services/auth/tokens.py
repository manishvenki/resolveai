"""JWT access and refresh token minting and strict verification."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import InvalidTokenError
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError
from app.core.security import UserRole, hash_opaque_token
from app.models.user import UserRecord


class AccessTokenClaims(BaseModel):
    """Validated claims extracted from a ResolveAI access JWT."""

    sub: str
    email: str
    role: UserRole
    jti: str
    iss: str
    aud: str
    exp: int
    iat: int


class RefreshTokenClaims(BaseModel):
    """Validated claims extracted from a ResolveAI refresh JWT."""

    sub: str
    family_id: str
    jti: str
    iss: str
    aud: str
    exp: int
    iat: int


class TokenService:
    """Issues and verifies short-lived access JWTs and rotating refresh JWTs."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _access_secret(self) -> str:
        if self._settings.auth_access_token_secret is None:
            raise ServiceUnavailableError("Authentication access token secret is not configured.")
        return self._settings.auth_access_token_secret.get_secret_value()

    def _refresh_secret(self) -> str:
        if self._settings.auth_refresh_token_secret is None:
            raise ServiceUnavailableError("Authentication refresh token secret is not configured.")
        return self._settings.auth_refresh_token_secret.get_secret_value()

    def create_access_token(self, user: UserRecord) -> tuple[str, int]:
        """Mint a short-lived signed access JWT and return (token, expires_in_seconds)."""
        now = datetime.now(UTC)
        ttl_seconds = self._settings.auth_access_token_expire_minutes * 60
        exp = now + timedelta(seconds=ttl_seconds)
        payload: dict[str, Any] = {
            "sub": user.id,
            "email": user.email,
            "role": UserRole(user.role).value,
            "token_type": "access",
            "jti": str(uuid.uuid4()),
            "iss": self._settings.auth_issuer,
            "aud": self._settings.auth_audience,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
        }
        encoded = jwt.encode(
            payload,
            self._access_secret(),
            algorithm=self._settings.auth_token_algorithm,
        )
        return encoded, ttl_seconds

    def decode_access_token(self, token: str) -> AccessTokenClaims:
        """Validate signature, issuer, audience, algorithm, and claims of an access JWT."""
        try:
            decoded = jwt.decode(
                token,
                self._access_secret(),
                algorithms=[self._settings.auth_token_algorithm],
                issuer=self._settings.auth_issuer,
                audience=self._settings.auth_audience,
                options={"require": ["exp", "iat", "sub", "iss", "aud", "token_type", "jti"]},
            )
        except InvalidTokenError as exc:
            raise UnauthorizedError("Invalid or expired access token.") from exc

        if decoded.get("token_type") != "access":
            raise UnauthorizedError("Invalid token type.")

        try:
            return AccessTokenClaims.model_validate(decoded)
        except Exception as exc:
            raise UnauthorizedError("Malformed access token claims.") from exc

    def create_refresh_token(
        self,
        *,
        user_id: str,
        family_id: str,
        expires_at: datetime,
    ) -> tuple[str, str]:
        """Mint a signed refresh JWT and return (raw_token, sha256_token_hash)."""
        now = datetime.now(UTC)
        payload: dict[str, Any] = {
            "sub": user_id,
            "family_id": family_id,
            "token_type": "refresh",
            "jti": str(uuid.uuid4()),
            "iss": self._settings.auth_issuer,
            "aud": self._settings.auth_audience,
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        raw_token = jwt.encode(
            payload,
            self._refresh_secret(),
            algorithm=self._settings.auth_token_algorithm,
        )
        return raw_token, hash_opaque_token(raw_token)

    def decode_refresh_token(self, token: str) -> RefreshTokenClaims:
        """Validate signature, issuer, audience, algorithm, and claims of a refresh JWT."""
        try:
            decoded = jwt.decode(
                token,
                self._refresh_secret(),
                algorithms=[self._settings.auth_token_algorithm],
                issuer=self._settings.auth_issuer,
                audience=self._settings.auth_audience,
                options={
                    "require": ["exp", "iat", "sub", "iss", "aud", "token_type", "jti", "family_id"]
                },
            )
        except InvalidTokenError as exc:
            raise UnauthorizedError("Invalid or expired refresh session.") from exc

        if decoded.get("token_type") != "refresh":
            raise UnauthorizedError("Invalid refresh token type.")

        try:
            return RefreshTokenClaims.model_validate(decoded)
        except Exception as exc:
            raise UnauthorizedError("Malformed refresh token claims.") from exc
