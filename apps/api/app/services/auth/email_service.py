"""SMTP email delivery service for verification and password-reset links."""

from __future__ import annotations

import logging
from email.message import EmailMessage
from html import escape
from typing import Protocol

import aiosmtplib
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)


class OutboundEmail(BaseModel):
    """Captured email metadata used in isolated test/dev mode without logging secrets."""

    to_email: str
    subject: str
    action_url: str
    kind: str


class EmailService(Protocol):
    """Provider-independent transactional auth email delivery contract."""

    async def send_verification_email(
        self, *, to_email: str, full_name: str, verification_url: str
    ) -> None: ...

    async def send_password_reset_email(
        self, *, to_email: str, full_name: str, reset_url: str
    ) -> None: ...


class SMTPEmailService:
    """Async SMTP client with safe development fallback when SMTP is unconfigured."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.dev_outbox: list[OutboundEmail] = []

    async def send_verification_email(
        self, *, to_email: str, full_name: str, verification_url: str
    ) -> None:
        subject = "Verify your ResolveAI email address"
        safe_name = escape(full_name)
        safe_url = escape(verification_url)
        expiry = self._settings.email_verification_token_expire_minutes

        text_body = (
            f"Hello {full_name},\n\n"
            "Please verify your ResolveAI email address by opening this link:\n"
            f"{verification_url}\n\n"
            f"This single-use link expires in {expiry} minutes.\n"
            "If you did not register for ResolveAI, you can safely ignore this message.\n"
        )
        html_body = (
            f"<p>Hello {safe_name},</p>"
            "<p>Please verify your ResolveAI email address using the button below:</p>"
            f'<p><a href="{safe_url}">Verify Email Address</a></p>'
            f"<p>This single-use link expires in {expiry} minutes.</p>"
            "<p>If you did not create this account, you can safely ignore this message.</p>"
        )
        await self._deliver(
            to_email=to_email,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            action_url=verification_url,
            kind="email_verification",
        )

    async def send_password_reset_email(
        self, *, to_email: str, full_name: str, reset_url: str
    ) -> None:
        subject = "Reset your ResolveAI password"
        safe_name = escape(full_name)
        safe_url = escape(reset_url)
        expiry = self._settings.password_reset_token_expire_minutes

        text_body = (
            f"Hello {full_name},\n\n"
            "A password reset was requested for your ResolveAI account. Open this link:\n"
            f"{reset_url}\n\n"
            f"This single-use link expires in {expiry} minutes.\n"
            "If you did not request a reset, you can safely ignore this email.\n"
        )
        html_body = (
            f"<p>Hello {safe_name},</p>"
            "<p>A password reset was requested for your ResolveAI account.</p>"
            f'<p><a href="{safe_url}">Reset Password</a></p>'
            f"<p>This single-use link expires in {expiry} minutes.</p>"
            "<p>If you did not request a reset, you can safely ignore this email.</p>"
        )
        await self._deliver(
            to_email=to_email,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            action_url=reset_url,
            kind="password_reset",
        )

    async def _deliver(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        action_url: str,
        kind: str,
    ) -> None:
        if not self._settings.is_smtp_configured:
            if self._settings.app_env in {"development", "test"}:
                # Never log raw token URLs to stdout; retain only in process dev_outbox for tests.
                self.dev_outbox.append(
                    OutboundEmail(
                        to_email=to_email,
                        subject=subject,
                        action_url=action_url,
                        kind=kind,
                    )
                )
                logger.info(
                    "SMTP not configured; captured auth email in dev outbox",
                    extra={"extra_fields": {"kind": kind}},
                )
                return
            raise ServiceUnavailableError("Transactional email service is not configured.")

        assert self._settings.smtp_host is not None
        assert self._settings.smtp_from_email is not None

        message = EmailMessage()
        message["From"] = f"{self._settings.smtp_from_name} <{self._settings.smtp_from_email}>"
        message["To"] = to_email
        message["Subject"] = subject
        message.set_content(text_body)
        message.add_alternative(html_body, subtype="html")

        password = (
            self._settings.smtp_password.get_secret_value()
            if self._settings.smtp_password is not None
            else None
        )
        use_implicit_tls = self._settings.smtp_port == 465
        start_tls = self._settings.smtp_use_tls and not use_implicit_tls

        try:
            await aiosmtplib.send(
                message,
                hostname=self._settings.smtp_host,
                port=self._settings.smtp_port,
                username=self._settings.smtp_username,
                password=password,
                use_tls=use_implicit_tls,
                start_tls=start_tls,
                timeout=15,
            )
            logger.info(
                "Sent transactional auth email",
                extra={"extra_fields": {"kind": kind}},
            )
        except Exception as exc:
            logger.error(
                "Failed to deliver transactional auth email",
                extra={"extra_fields": {"kind": kind, "error_type": type(exc).__name__}},
            )
            raise ServiceUnavailableError(
                "Unable to deliver email at this time. Please try again shortly."
            ) from exc
