"""FastAPI dependency providers accessing application-scoped services."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings
from app.db.mongodb import MongoDatabaseManager
from app.services.ai.registry import AIProviderRegistry
from app.services.realtime.ws_manager import WebSocketConnectionManager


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


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbManagerDep = Annotated[MongoDatabaseManager, Depends(get_db_manager)]
AiRegistryDep = Annotated[AIProviderRegistry, Depends(get_ai_registry)]
WsManagerDep = Annotated[WebSocketConnectionManager, Depends(get_ws_manager)]
