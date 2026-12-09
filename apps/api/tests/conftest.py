"""Shared pytest fixtures for ResolveAI backend tests."""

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
        app_env="test",
        debug=False,
        cors_origins=["http://localhost:5173"],
        mongodb_uri=None,
        gemini_api_key=None,
        groq_api_key=None,
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    """Provide a FastAPI TestClient with lifespan startup/shutdown executed."""
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
