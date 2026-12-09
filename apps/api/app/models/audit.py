"""Append-only security audit event persistence model."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.user import utc_now

AuditOutcome = Literal["success", "failure", "denied"]


class AuditEventRecord(BaseModel):
    """Sanitized append-only security audit event stored in MongoDB."""

    id: str
    event_type: str
    actor_user_id: str | None = None
    actor_role: str | None = None
    target_user_id: str | None = None
    outcome: AuditOutcome
    request_id: str = "-"
    ip_address: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
