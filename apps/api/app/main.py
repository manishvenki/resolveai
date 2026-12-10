"""FastAPI application factory, lifespan hooks, and HTTP middleware."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint

from app.api.v1.endpoints.health import HealthPayload, health_check
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.core.responses import ApiResponse
from app.db.mongodb import MongoDatabaseManager
from app.db.repositories.audit_repository import (
    AuditRepository,
    InMemoryAuditRepository,
    MongoAuditRepository,
)
from app.db.repositories.auth_repository import (
    AuthRepository,
    InMemoryAuthRepository,
    MongoAuthRepository,
)
from app.db.repositories.conversation_repository import (
    ConversationRepository,
    InMemoryConversationRepository,
    MongoConversationRepository,
)
from app.db.repositories.knowledge_repository import (
    InMemoryKnowledgeRepository,
    KnowledgeRepository,
    MongoKnowledgeRepository,
)
from app.db.repositories.operations_repository import (
    InMemoryOperationsRepository,
    MongoOperationsRepository,
    OperationsRepository,
)
from app.services.ai.registry import AIProviderRegistry
from app.services.auth.email_service import EmailService, SMTPEmailService
from app.services.auth.google_oauth import GoogleIdentityVerifier, GoogleOAuthVerifier
from app.services.auth.password import PasswordService
from app.services.auth.tokens import TokenService
from app.services.realtime.ws_manager import WebSocketConnectionManager

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup initialization and clean shutdown of infrastructure resources."""
    settings: Settings = app.state.settings
    db_manager: MongoDatabaseManager = app.state.db_manager

    app.state.started_at = time.monotonic()
    logger.info(
        "Starting ResolveAI API",
        extra={
            "extra_fields": {
                "environment": settings.app_env,
                "version": settings.app_version,
                "api_prefix": settings.api_v1_prefix,
            }
        },
    )

    await db_manager.connect()
    if db_manager.is_connected:
        if not getattr(app.state, "auth_repository_override", False):
            mongo_repo = MongoAuthRepository(db_manager.database)
            app.state.auth_repository = mongo_repo
            if db_manager.is_ready:
                await mongo_repo.ensure_indexes()
                logger.info("Initialized MongoAuthRepository and verified authentication indexes")
            else:
                logger.warning(
                    "MongoAuthRepository bound without index initialization "
                    "because startup ping failed"
                )

        if not getattr(app.state, "audit_repository_override", False):
            mongo_audit = MongoAuditRepository(db_manager.database)
            app.state.audit_repository = mongo_audit
            if db_manager.is_ready:
                await mongo_audit.ensure_indexes()
                logger.info("Initialized MongoAuditRepository and verified audit indexes")

        if not getattr(app.state, "knowledge_repository_override", False):
            mongo_knowledge = MongoKnowledgeRepository(db_manager.database)
            app.state.knowledge_repository = mongo_knowledge
            if db_manager.is_ready:
                await mongo_knowledge.ensure_indexes()
                logger.info("Initialized MongoKnowledgeRepository and verified knowledge indexes")

        if not getattr(app.state, "conversation_repository_override", False):
            mongo_conv = MongoConversationRepository(db_manager.database)
            app.state.conversation_repository = mongo_conv
            if db_manager.is_ready:
                await mongo_conv.ensure_indexes()
                logger.info(
                    "Initialized MongoConversationRepository and verified conversation indexes"
                )

        if not getattr(app.state, "operations_repository_override", False):
            mongo_ops = MongoOperationsRepository(db_manager.database)
            app.state.operations_repository = mongo_ops
            if db_manager.is_ready:
                await mongo_ops.ensure_indexes()
                logger.info(
                    "Initialized MongoOperationsRepository and verified support operations indexes"
                )

    try:
        yield
    finally:
        await db_manager.disconnect()
        logger.info("ResolveAI API shutdown complete")


def create_app(
    settings: Settings | None = None,
    *,
    auth_repository: AuthRepository | None = None,
    audit_repository: AuditRepository | None = None,
    knowledge_repository: KnowledgeRepository | None = None,
    conversation_repository: ConversationRepository | None = None,
    operations_repository: OperationsRepository | None = None,
    ai_registry: AIProviderRegistry | None = None,
    email_service: EmailService | None = None,
    google_verifier: GoogleOAuthVerifier | None = None,
) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description="ResolveAI — Intelligent Voice Support & Autonomous Issue Resolution API",
        docs_url="/docs" if resolved_settings.app_env != "production" else None,
        redoc_url="/redoc" if resolved_settings.app_env != "production" else None,
        openapi_url=(
            f"{resolved_settings.api_v1_prefix}/openapi.json"
            if resolved_settings.app_env != "production"
            else None
        ),
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.app_version = resolved_settings.app_version
    app.state.debug = resolved_settings.debug
    app.state.started_at = time.monotonic()
    app.state.db_manager = MongoDatabaseManager(resolved_settings)
    app.state.ai_registry = ai_registry or AIProviderRegistry(resolved_settings)
    app.state.ws_manager = WebSocketConnectionManager()

    app.state.auth_repository_override = auth_repository is not None
    app.state.auth_repository = auth_repository or InMemoryAuthRepository()
    app.state.audit_repository_override = audit_repository is not None
    app.state.audit_repository = audit_repository or InMemoryAuditRepository()
    app.state.knowledge_repository_override = knowledge_repository is not None
    app.state.knowledge_repository = knowledge_repository or InMemoryKnowledgeRepository()
    app.state.conversation_repository_override = conversation_repository is not None
    app.state.conversation_repository = conversation_repository or InMemoryConversationRepository()
    app.state.operations_repository_override = operations_repository is not None
    app.state.operations_repository = operations_repository or InMemoryOperationsRepository()
    app.state.password_service = PasswordService(resolved_settings)
    app.state.token_service = TokenService(resolved_settings)
    app.state.email_service = email_service or SMTPEmailService(resolved_settings)
    app.state.google_verifier = google_verifier or GoogleIdentityVerifier(resolved_settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        raw_req_id = request.headers.get("X-Request-ID")
        request_id = raw_req_id.strip() if raw_req_id and raw_req_id.strip() else str(uuid.uuid4())
        request.state.request_id = request_id
        token = request_id_ctx.set(request_id)
        start = time.perf_counter()

        try:
            response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        logger.info(
            "HTTP request completed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "request_id": request_id,
                }
            },
        )
        return response

    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=resolved_settings.api_v1_prefix)

    @app.get(
        "/health",
        response_model=ApiResponse[HealthPayload],
        tags=["Health"],
        summary="Root health probe for container and PaaS orchestration",
    )
    async def root_health_probe(request: Request) -> ApiResponse[HealthPayload]:
        return await health_check(
            request=request,
            settings=request.app.state.settings,
            db_manager=request.app.state.db_manager,
            ai_registry=request.app.state.ai_registry,
        )

    return app


app = create_app()
