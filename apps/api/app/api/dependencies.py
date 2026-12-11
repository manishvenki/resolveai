"""FastAPI dependency providers accessing application-scoped services and RBAC guards."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import Permission, UserRole, get_permissions_for_role
from app.db.mongodb import MongoDatabaseManager
from app.db.repositories.audit_repository import AuditRepository
from app.db.repositories.auth_repository import AuthRepository
from app.db.repositories.workspace_repository import WorkspaceRepository
from app.models.user import UserRecord
from app.services.ai.providers import PiperTTSProvider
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
from app.services.workspace.custom_models_service import CustomVoiceModelService
from app.services.workspace.settings_service import WorkspaceSettingsService
from app.services.workspace.speech_and_ai_service import SpeechAndAIService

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


def get_auth_repository(request: Request) -> AuthRepository:
    """Return the active AuthRepository (MongoDB Atlas or isolated test repository)."""
    repo: AuthRepository = request.app.state.auth_repository
    return repo


def get_audit_repository(request: Request) -> AuditRepository:
    """Return the active AuditRepository (MongoDB Atlas or isolated test repository)."""
    repo: AuditRepository = request.app.state.audit_repository
    return repo


def get_workspace_repository(request: Request) -> WorkspaceRepository:
    """Return the active WorkspaceRepository (MongoDB Atlas or isolated test repository)."""
    repo: WorkspaceRepository = request.app.state.workspace_repository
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


def get_custom_voice_model_service(request: Request) -> CustomVoiceModelService:
    """Construct CustomVoiceModelService backed by WorkspaceRepository and PiperTTSProvider."""
    return CustomVoiceModelService(
        settings=get_app_settings(request),
        repository=get_workspace_repository(request),
        tts_provider=cast(PiperTTSProvider, get_ai_registry(request).tts),
    )


def get_workspace_settings_service(request: Request) -> WorkspaceSettingsService:
    """Construct WorkspaceSettingsService for per-user preferences and provider metadata."""
    return WorkspaceSettingsService(
        settings=get_app_settings(request),
        repository=get_workspace_repository(request),
        ai_registry=get_ai_registry(request),
        custom_model_service=get_custom_voice_model_service(request),
    )


def get_speech_and_ai_service(request: Request) -> SpeechAndAIService:
    """Construct SpeechAndAIService orchestrating TTS, STT, Translation, and English Q&A."""
    return SpeechAndAIService(
        settings=get_app_settings(request),
        ai_registry=get_ai_registry(request),
        settings_service=get_workspace_settings_service(request),
        custom_models_service=get_custom_voice_model_service(request),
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
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
AuditServiceDep = Annotated[AuditService, Depends(get_audit_service)]
SessionServiceDep = Annotated[SessionService, Depends(get_session_service)]
RateLimiterDep = Annotated[RateLimiterService, Depends(get_rate_limiter)]
CustomVoiceModelServiceDep = Annotated[
    CustomVoiceModelService, Depends(get_custom_voice_model_service)
]
WorkspaceSettingsServiceDep = Annotated[
    WorkspaceSettingsService, Depends(get_workspace_settings_service)
]
SpeechAndAIServiceDep = Annotated[SpeechAndAIService, Depends(get_speech_and_ai_service)]
CurrentUserDep = Annotated[UserRecord, Depends(get_current_user)]
