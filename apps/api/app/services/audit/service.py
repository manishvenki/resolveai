"""Append-only security audit service with automatic secret/PII scrubbing."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.core.logging import request_id_ctx
from app.db.repositories.audit_repository import AuditRepository
from app.db.repositories.auth_repository import compute_total_pages
from app.models.audit import AuditEventRecord, AuditOutcome
from app.models.user import utc_now
from app.schemas.admin import AuditEventPublic, PaginatedAuditLogsPayload

_SENSITIVE_METADATA_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "new_password",
        "confirm_password",
        "token",
        "access_token",
        "refresh_token",
        "refresh_token_hash",
        "id_token",
        "secret",
        "smtp_password",
        "authorization",
        "cookie",
        "csrf_token",
    }
)


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Strip any sensitive keys before writing metadata to the audit store."""
    if not metadata:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in metadata.items():
        lowered = key.strip().lower()
        if lowered in _SENSITIVE_METADATA_KEYS or "secret" in lowered or "password" in lowered:
            continue
        if isinstance(value, dict):
            cleaned[key] = sanitize_metadata(value)
        elif isinstance(value, str):
            cleaned[key] = value[:256]
        else:
            cleaned[key] = value
    return cleaned


class AuditService:
    """Records and queries sanitized security-sensitive events."""

    def __init__(self, repository: AuditRepository) -> None:
        self._repository = repository

    async def record(
        self,
        *,
        event_type: str,
        outcome: AuditOutcome,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        target_user_id: str | None = None,
        ip_address: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEventRecord:
        """Persist an immutable audit event with current correlation ID."""
        event = AuditEventRecord(
            id=str(uuid.uuid4()),
            event_type=event_type,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            target_user_id=target_user_id,
            outcome=outcome,
            request_id=request_id_ctx.get("-"),
            ip_address=ip_address[:64] if ip_address else None,
            metadata=sanitize_metadata(metadata),
            created_at=utc_now(),
        )
        return await self._repository.append_event(event)

    async def query_logs(
        self,
        *,
        event_type: str | None = None,
        outcome: AuditOutcome | None = None,
        actor_user_id: str | None = None,
        target_user_id: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedAuditLogsPayload:
        """Query paginated security audit events."""
        records, total = await self._repository.query_events(
            event_type=event_type,
            outcome=outcome,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            search=search,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        return PaginatedAuditLogsPayload(
            items=[AuditEventPublic.from_record(rec) for rec in records],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=compute_total_pages(total, page_size),
        )
