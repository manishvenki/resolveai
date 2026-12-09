"""Shared pytest fixtures for ResolveAI backend tests (100% isolated from .env)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated test configuration without external DB or API dependencies."""
    return Settings(
        _env_file=None,
        app_env="test",
        debug=False,
        cors_origins=["http://localhost:5173"],
        mongodb_uri=None,
        auth_enabled=True,
        auth_access_token_secret="test-access-secret-key-at-least-32-chars-long-001",
        auth_refresh_token_secret="test-refresh-secret-key-at-least-32-chars-long-002",
        google_client_id="test-google-client-id.apps.googleusercontent.com",
        smtp_host=None,
        smtp_from_email=None,
        gemini_api_key=None,
        groq_api_key=None,
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    """Provide a FastAPI TestClient with lifespan startup/shutdown executed."""
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
