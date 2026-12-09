"""Standardized API response envelope models and builders."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from app.core.logging import request_id_ctx


class ApiErrorDetail(BaseModel):
    """Field-level or contextual validation error detail."""

    field: str | None = None
    message: str
    type: str | None = None


class ApiErrorPayload(BaseModel):
    """Standardized error payload returned inside ApiResponse."""

    code: str
    message: str
    details: list[ApiErrorDetail] | None = None


class ApiMeta(BaseModel):
    """Response metadata attached to every API envelope."""

    request_id: str = Field(default_factory=lambda: request_id_ctx.get("-"))
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    version: str = "0.1.0"


class ApiResponse[T](BaseModel):
    """Uniform response envelope shared across all ResolveAI HTTP endpoints."""

    success: bool
    data: T | None = None
    error: ApiErrorPayload | None = None
    meta: ApiMeta = Field(default_factory=ApiMeta)


def ok[T](data: T, *, version: str = "0.1.0", request_id: str | None = None) -> ApiResponse[T]:
    """Construct a successful ApiResponse envelope."""
    meta = ApiMeta(
        request_id=request_id or request_id_ctx.get("-"),
        version=version,
    )
    return ApiResponse(success=True, data=data, error=None, meta=meta)


def fail(
    code: str,
    message: str,
    *,
    details: list[ApiErrorDetail] | None = None,
    version: str = "0.1.0",
    request_id: str | None = None,
) -> ApiResponse[None]:
    """Construct an error ApiResponse envelope."""
    meta = ApiMeta(
        request_id=request_id or request_id_ctx.get("-"),
        version=version,
    )
    return ApiResponse(
        success=False,
        data=None,
        error=ApiErrorPayload(code=code, message=message, details=details),
        meta=meta,
    )
