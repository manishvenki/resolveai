"""Google Identity Services ID token verification."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError

_GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


class GoogleIdentity(BaseModel):
    """Verified identity claims returned by Google OAuth verification."""

    subject: str
    email: str
    full_name: str
    email_verified: bool


class GoogleOAuthVerifier(Protocol):
    """Abstraction enabling isolated testing of Google ID token verification."""

    async def verify_id_token(self, raw_id_token: str) -> GoogleIdentity: ...


class GoogleIdentityVerifier:
    """Verifies Google ID tokens against Google's public certificates and Client ID."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._transport_request = google_requests.Request()

    async def verify_id_token(self, raw_id_token: str) -> GoogleIdentity:
        """Verify token signature, issuer, audience, expiry, and email verification."""
        client_id = self._settings.google_client_id
        if not client_id:
            raise ServiceUnavailableError("Google OAuth sign-in is not configured on the server.")

        try:
            claims: dict[str, Any] = await asyncio.to_thread(
                google_id_token.verify_oauth2_token,
                raw_id_token,
                self._transport_request,
                client_id,
            )
        except Exception as exc:
            raise UnauthorizedError("Google sign-in token verification failed.") from exc

        issuer = str(claims.get("iss", ""))
        if issuer not in _GOOGLE_ISSUERS:
            raise UnauthorizedError("Google token issuer is not trusted.")

        if str(claims.get("aud", "")) != client_id:
            raise UnauthorizedError("Google token audience mismatch.")

        email_verified = bool(claims.get("email_verified", False))
        email = str(claims.get("email", "")).strip().lower()
        subject = str(claims.get("sub", "")).strip()
        if not email_verified or not email or not subject:
            raise UnauthorizedError("Google account must have a verified email and subject.")

        raw_name = str(claims.get("name", "")).strip()
        full_name = raw_name if len(raw_name) >= 2 else email.split("@")[0]

        return GoogleIdentity(
            subject=subject,
            email=email,
            full_name=full_name[:100],
            email_verified=True,
        )
