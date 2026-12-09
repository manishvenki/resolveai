"""Tests for environment configuration validation and security invariants."""

from __future__ import annotations

import pytest
from app.core.config import Settings
from pydantic import ValidationError


def test_cors_origins_parses_comma_separated_values() -> None:
    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        cors_origins="http://localhost:5173, https://resolveai.vercel.app",
    )
    assert settings.cors_origins == [
        "http://localhost:5173",
        "https://resolveai.vercel.app",
    ]


def test_cors_wildcard_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(_env_file=None, auth_enabled=False, cors_origins=["*"])


def test_production_rejects_debug_mode() -> None:
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        Settings(
            _env_file=None,
            auth_enabled=False,
            app_env="production",
            debug=True,
            cors_origins=["https://resolveai.vercel.app"],
        )


def test_secret_values_are_masked_in_repr() -> None:
    settings = Settings(_env_file=None, auth_enabled=False, gemini_api_key="super-secret-value")
    assert "super-secret-value" not in repr(settings)
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "super-secret-value"
