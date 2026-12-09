"""Typed application exceptions and global FastAPI exception handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_ctx
from app.core.responses import ApiErrorDetail, fail

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base application error mapped to a deterministic HTTP response."""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: list[ApiErrorDetail] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


class NotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(
            code="NOT_FOUND",
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ValidationAppError(AppError):
    """Raised on domain-level validation errors."""

    def __init__(
        self,
        message: str = "Request validation failed.",
        details: list[ApiErrorDetail] | None = None,
    ) -> None:
        super().__init__(
            code="VALIDATION_ERROR",
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            details=details,
        )


class ServiceUnavailableError(AppError):
    """Raised when a required downstream dependency is unavailable."""

    def __init__(self, message: str = "Service is temporarily unavailable.") -> None:
        super().__init__(
            code="SERVICE_UNAVAILABLE",
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class UnauthorizedError(AppError):
    """Raised when authentication credentials are missing, invalid, or expired."""

    def __init__(
        self,
        message: str = "Authentication credentials are invalid or expired.",
        code: str = "UNAUTHORIZED",
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class ForbiddenError(AppError):
    """Raised when an authenticated principal lacks required permissions or verification."""

    def __init__(
        self,
        message: str = "You do not have permission to perform this action.",
        code: str = "FORBIDDEN",
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
        )


class ConflictError(AppError):
    """Raised when a resource state conflicts with an existing record."""

    def __init__(
        self,
        message: str = "The request conflicts with an existing resource.",
        code: str = "CONFLICT",
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_409_CONFLICT,
        )


class RateLimitError(AppError):
    """Raised when a client exceeds the configured request rate limit."""

    def __init__(
        self,
        message: str = "Too many authentication requests. Please retry shortly.",
    ) -> None:
        super().__init__(
            code="RATE_LIMITED",
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


class ModuleNotImplementedError(AppError):
    """Raised for Stage 2/3 module boundaries reserved in Stage 1."""

    def __init__(self, module_name: str, target_stage: str) -> None:
        super().__init__(
            code="MODULE_NOT_IMPLEMENTED",
            message=f"Module '{module_name}' is reserved for {target_stage}.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )


def _envelope_response(
    *,
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[ApiErrorDetail] | None = None,
) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None) or request_id_ctx.get("-")
    version = getattr(request.app.state, "app_version", "0.1.0")
    body = fail(
        code=code,
        message=message,
        details=details,
        version=version,
        request_id=req_id,
    ).model_dump(mode="json")
    return JSONResponse(status_code=status_code, content=body)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers returning uniform ApiResponse payloads."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        logger.warning(
            "Application error handled",
            extra={
                "extra_fields": {
                    "error_code": exc.code,
                    "status_code": exc.status_code,
                    "path": request.url.path,
                }
            },
        )
        return _envelope_response(
            request=request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details: list[ApiErrorDetail] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []))
            details.append(
                ApiErrorDetail(
                    field=loc or None,
                    message=str(err.get("msg", "Invalid input")),
                    type=str(err.get("type", "value_error")),
                )
            )
        return _envelope_response(
            request=request,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="VALIDATION_ERROR",
            message="Request payload or query parameters failed validation.",
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code_map: dict[int, str] = {
            status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
            status.HTTP_403_FORBIDDEN: "FORBIDDEN",
            status.HTTP_404_NOT_FOUND: "NOT_FOUND",
            status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
            status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
        }
        code = code_map.get(exc.status_code, "HTTP_ERROR")
        detail_msg = exc.detail if isinstance(exc.detail, str) else "HTTP request failed."
        return _envelope_response(
            request=request,
            status_code=exc.status_code,
            code=code,
            message=detail_msg,
        )

    @app.exception_handler(PyMongoError)
    async def handle_pymongo_error(request: Request, exc: PyMongoError) -> JSONResponse:
        logger.error(
            "Database operation failed",
            extra={
                "extra_fields": {
                    "error_type": type(exc).__name__,
                    "path": request.url.path,
                    "method": request.method,
                }
            },
        )
        return _envelope_response(
            request=request,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="SERVICE_UNAVAILABLE",
            message="Database service is temporarily unavailable.",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled server exception",
            extra={"extra_fields": {"path": request.url.path, "method": request.method}},
        )
        debug_mode: bool = bool(getattr(request.app.state, "debug", False))
        message = str(exc) if debug_mode else "An unexpected internal error occurred."
        return _envelope_response(
            request=request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            message=message,
        )


def safe_error_detail(message: str, **kwargs: Any) -> ApiErrorDetail:
    """Helper for constructing structured error details."""
    return ApiErrorDetail(message=message, field=kwargs.get("field"), type=kwargs.get("type"))
