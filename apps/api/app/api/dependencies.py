"""FastAPI dependency providers accessing application-scoped services and RBAC guards."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import Permission, UserRole, get_permissions_for_role
from app.db.mongodb import MongoDatabaseManager
from app.db.repositories.audit_repository import AuditRepository
from app.db.repositories.auth_repository import AuthRepository
from app.db.repositories.conversation_repository import ConversationRepository
from app.db.repositories.knowledge_repository import KnowledgeRepository
from app.db.repositories.operations_repository import OperationsRepository
from app.models.user import UserRecord
from app.services.admin.service import AdminService
from app.services.ai.registry import AIProviderRegistry
from app.services.audit.service import AuditService
from app.services.auth.email_service import EmailService
from app.services.auth.google_oauth import GoogleOAuthVerifier
from app.services.auth.password import PasswordService
from app.services.auth.rate_limiter import RateLimiterService
from app.services.auth.service import AuthService
from app.services.auth.session import SessionService
from app.services.auth.tokens import TokenService
from app.services.auth.verification import VerificationService
from app.services.conversations.ai_engine import AIConversationEngine
from app.services.conversations.service import ConversationService
from app.services.knowledge.rag import KnowledgeRetriever
from app.services.knowledge.service import KnowledgeService
from app.services.operations.ai_assist import AIAssistService
from app.services.operations.analytics import AnalyticsService
from app.services.operations.notifications import NotificationService
from app.services.operations.tickets import TicketService
from app.services.realtime.ws_manager import WebSocketConnectionManager
from app.services.resolution.service import IssueResolutionService
from app.services.voice.service import VoiceService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """Return the validated Settings bound to the FastAPI app instance."""
    settings: Settings = request.app.state.settings
    return settings


def get_db_manager(request: Request) -> MongoDatabaseManager:
    """Return the application-scoped MongoDatabaseManager."""
    db: MongoDatabaseManager = request.app.state.db_manager
    return db


def get_ai_registry(request: Request) -> AIProviderRegistry:
    """Return the application-scoped AIProviderRegistry."""
    registry: AIProviderRegistry = request.app.state.ai_registry
    return registry


def get_ws_manager(request: Request) -> WebSocketConnectionManager:
    """Return the application-scoped WebSocketConnectionManager."""
    manager: WebSocketConnectionManager = request.app.state.ws_manager
    return manager


def get_auth_repository(request: Request) -> AuthRepository:
    """Return the active AuthRepository (MongoDB Atlas or isolated test repository)."""
    repo: AuthRepository = request.app.state.auth_repository
    return repo


def get_audit_repository(request: Request) -> AuditRepository:
    """Return the active AuditRepository (MongoDB Atlas or isolated test repository)."""
    repo: AuditRepository = request.app.state.audit_repository
    return repo


def get_knowledge_repository(request: Request) -> KnowledgeRepository:
    """Return the active KnowledgeRepository."""
    repo: KnowledgeRepository = request.app.state.knowledge_repository
    return repo


def get_conversation_repository(request: Request) -> ConversationRepository:
    """Return the active ConversationRepository."""
    repo: ConversationRepository = request.app.state.conversation_repository
    return repo


def get_operations_repository(request: Request) -> OperationsRepository:
    """Return the active OperationsRepository."""
    repo: OperationsRepository = request.app.state.operations_repository
    return repo


def get_password_service(request: Request) -> PasswordService:
    """Return the application-scoped PasswordService."""
    service: PasswordService = request.app.state.password_service
    return service


def get_token_service(request: Request) -> TokenService:
    """Return the application-scoped TokenService."""
    service: TokenService = request.app.state.token_service
    return service


def get_email_service(request: Request) -> EmailService:
    """Return the application-scoped EmailService."""
    service: EmailService = request.app.state.email_service
    return service


def get_google_verifier(request: Request) -> GoogleOAuthVerifier:
    """Return the application-scoped GoogleOAuthVerifier."""
    verifier: GoogleOAuthVerifier = request.app.state.google_verifier
    return verifier


def get_audit_service(request: Request) -> AuditService:
    """Construct an AuditService backed by the active AuditRepository."""
    return AuditService(get_audit_repository(request))


def get_session_service(request: Request) -> SessionService:
    """Construct a SessionService backed by the active AuthRepository."""
    return SessionService(
        settings=get_app_settings(request),
        repository=get_auth_repository(request),
        token_service=get_token_service(request),
    )


def get_rate_limiter(request: Request) -> RateLimiterService:
    """Construct a RateLimiterService backed by the active AuthRepository."""
    return RateLimiterService(
        settings=get_app_settings(request),
        repository=get_auth_repository(request),
    )


def get_auth_service(request: Request) -> AuthService:
    """Construct an AuthService wired with application-scoped dependencies."""
    settings = get_app_settings(request)
    repository = get_auth_repository(request)
    token_service = get_token_service(request)
    return AuthService(
        settings=settings,
        repository=repository,
        password_service=get_password_service(request),
        token_service=token_service,
        verification_service=VerificationService(settings, repository),
        session_service=SessionService(settings, repository, token_service),
        email_service=get_email_service(request),
        google_verifier=get_google_verifier(request),
        audit_service=get_audit_service(request),
    )


def get_admin_service(request: Request) -> AdminService:
    """Construct an AdminService wired with repositories and audit logging."""
    return AdminService(
        repository=get_auth_repository(request),
        password_service=get_password_service(request),
        audit_service=get_audit_service(request),
    )


def get_voice_service(request: Request) -> VoiceService:
    """Construct VoiceService with configured settings and AIProviderRegistry."""
    return VoiceService(
        settings=get_app_settings(request),
        registry=get_ai_registry(request),
    )


def get_knowledge_service(request: Request) -> KnowledgeService:
    """Construct KnowledgeService wired with KnowledgeRepository and AuditService."""
    return KnowledgeService(
        repository=get_knowledge_repository(request),
        audit_service=get_audit_service(request),
    )


def get_notification_service(request: Request) -> NotificationService:
    """Construct NotificationService wired with OperationsRepository and WS manager."""
    return NotificationService(
        repository=get_operations_repository(request),
        ws_manager=get_ws_manager(request),
    )


def get_ticket_service(request: Request) -> TicketService:
    """Construct TicketService orchestrating tickets, SLA, presence, handoff & notifications."""
    return TicketService(
        ops_repo=get_operations_repository(request),
        conv_repo=get_conversation_repository(request),
        auth_repo=get_auth_repository(request),
        audit_service=get_audit_service(request),
        notification_service=get_notification_service(request),
        ws_manager=get_ws_manager(request),
    )


def get_issue_resolution_service(request: Request) -> IssueResolutionService:
    """Construct IssueResolutionService wired with ConversationRepository & auto-ticket hook."""
    return IssueResolutionService(
        repository=get_conversation_repository(request),
        audit_service=get_audit_service(request),
        ticket_service=get_ticket_service(request),
    )


def get_conversation_service(request: Request) -> ConversationService:
    """Construct ConversationService orchestrating RAG, AI engine, resolution, and WS."""
    settings = get_app_settings(request)
    registry = get_ai_registry(request)
    conv_repo = get_conversation_repository(request)
    ops_repo = get_operations_repository(request)
    audit = get_audit_service(request)
    notify = get_notification_service(request)
    ticket_service = get_ticket_service(request)
    return ConversationService(
        repository=conv_repo,
        retriever=KnowledgeRetriever(get_knowledge_repository(request)),
        ai_engine=AIConversationEngine(settings=settings, llm_provider=registry.llm),
        resolution_service=IssueResolutionService(
            repository=conv_repo, audit_service=audit, ticket_service=ticket_service
        ),
        voice_service=VoiceService(settings=settings, registry=registry),
        audit_service=audit,
        ws_manager=get_ws_manager(request),
        ops_repository=ops_repo,
        notification_service=notify,
    )


def get_ai_assist_service(request: Request) -> AIAssistService:
    """Construct advisory AIAssistService reusing KnowledgeRetriever & Gemini LLM."""
    return AIAssistService(
        ops_repo=get_operations_repository(request),
        conv_repo=get_conversation_repository(request),
        retriever=KnowledgeRetriever(get_knowledge_repository(request)),
        llm_provider=get_ai_registry(request).llm,
        audit_service=get_audit_service(request),
    )


def get_analytics_service(request: Request) -> AnalyticsService:
    """Construct AnalyticsService aggregating across operations, conversations & audit."""
    return AnalyticsService(
        ops_repo=get_operations_repository(request),
        conv_repo=get_conversation_repository(request),
        audit_repo=get_audit_repository(request),
    )


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> UserRecord:
    """Authenticate Bearer JWT and load the live active/verified user from storage."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError("Authentication is required to access this resource.")

    token_service = get_token_service(request)
    claims = token_service.decode_access_token(credentials.credentials)

    repository = get_auth_repository(request)
    user = await repository.get_user_by_id(claims.sub)
    if user is None:
        raise UnauthorizedError("Authenticated account no longer exists.")
    if not user.is_active:
        raise ForbiddenError("Your account has been disabled.", code="ACCOUNT_DISABLED")
    if not user.is_email_verified:
        raise ForbiddenError("Email verification is required.", code="EMAIL_NOT_VERIFIED")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., UserRecord]:
    """Dependency enforcing that the authenticated user holds one of the allowed roles."""
    allowed_set = frozenset(allowed_roles)

    async def _role_guard(
        current_user: Annotated[UserRecord, Depends(get_current_user)],
    ) -> UserRecord:
        if current_user.role not in allowed_set:
            raise ForbiddenError("You do not have the required role to perform this action.")
        return current_user

    return _role_guard  # type: ignore[return-value]


def require_permissions(*required_permissions: Permission) -> Callable[..., UserRecord]:
    """Dependency enforcing that the authenticated user holds all required permissions."""
    required_set = frozenset(required_permissions)

    async def _permission_guard(
        current_user: Annotated[UserRecord, Depends(get_current_user)],
    ) -> UserRecord:
        granted = get_permissions_for_role(current_user.role)
        if not required_set.issubset(granted):
            raise ForbiddenError("Insufficient permissions for this operation.")
        return current_user

    return _permission_guard  # type: ignore[return-value]


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbManagerDep = Annotated[MongoDatabaseManager, Depends(get_db_manager)]
AiRegistryDep = Annotated[AIProviderRegistry, Depends(get_ai_registry)]
WsManagerDep = Annotated[WebSocketConnectionManager, Depends(get_ws_manager)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
AdminServiceDep = Annotated[AdminService, Depends(get_admin_service)]
AuditServiceDep = Annotated[AuditService, Depends(get_audit_service)]
VoiceServiceDep = Annotated[VoiceService, Depends(get_voice_service)]
KnowledgeServiceDep = Annotated[KnowledgeService, Depends(get_knowledge_service)]
IssueResolutionServiceDep = Annotated[IssueResolutionService, Depends(get_issue_resolution_service)]
ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]
TicketServiceDep = Annotated[TicketService, Depends(get_ticket_service)]
NotificationServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
AIAssistServiceDep = Annotated[AIAssistService, Depends(get_ai_assist_service)]
AnalyticsServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]
SessionServiceDep = Annotated[SessionService, Depends(get_session_service)]
RateLimiterDep = Annotated[RateLimiterService, Depends(get_rate_limiter)]
CurrentUserDep = Annotated[UserRecord, Depends(get_current_user)]
