"""Environment-driven application configuration with strict validation."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnvironment = Literal["development", "staging", "production", "test"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Validated backend configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="ResolveAI API", min_length=1, max_length=100)
    app_env: AppEnvironment = Field(default="development")
    app_version: str = Field(default="0.1.0", min_length=1, max_length=32)
    api_v1_prefix: str = Field(default="/api/v1")
    host: str = Field(default="0.0.0.0")  # noqa: S104
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: LogLevel = Field(default="INFO")
    debug: bool = Field(default=False)

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # MongoDB Atlas (PyMongo Async)
    mongodb_uri: SecretStr | None = Field(default=None)
    mongodb_database: str = Field(default="resolveai_dev", min_length=1, max_length=64)
    mongodb_connect_timeout_ms: int = Field(default=5000, ge=500, le=60000)
    mongodb_server_selection_timeout_ms: int = Field(default=5000, ge=500, le=60000)
    mongodb_required_on_startup: bool = Field(default=False)

    # Backend-only AI Provider Configuration (Stage 2+ execution)
    gemini_api_key: SecretStr | None = Field(default=None)
    gemini_model: str = Field(default="gemini-2.5-flash")
    groq_api_key: SecretStr | None = Field(default=None)
    groq_whisper_model: str = Field(default="whisper-large-v3-turbo")
    piper_voice_model_path: str = Field(default="./models/en_US-lessac-medium.onnx")

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure API prefix starts with a single leading slash and has no trailing slash."""
        cleaned = "/" + value.strip("/")
        if cleaned == "/":
            raise ValueError("api_v1_prefix must not be root '/'")
        return cleaned

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Normalize log level strings to uppercase."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Parse CORS origins from JSON array or comma-separated string."""
        if value is None:
            return []
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON must be a list of origin strings")
                origins = [str(item).strip() for item in parsed if str(item).strip()]
            else:
                origins = [item.strip() for item in raw.split(",") if item.strip()]
        elif isinstance(value, list):
            origins = [str(item).strip() for item in value if str(item).strip()]
        else:
            raise ValueError("CORS_ORIGINS must be a list or comma-separated string")

        for origin in origins:
            if origin == "*":
                raise ValueError(
                    "Wildcard '*' is disallowed in CORS_ORIGINS; specify explicit origins."
                )
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(f"Invalid CORS origin '{origin}': must use http:// or https://")
        return origins

    @field_validator("mongodb_uri", "gemini_api_key", "groq_api_key", mode="before")
    @classmethod
    def blank_secret_to_none(cls, value: object) -> object:
        """Treat empty strings in env files as unset secrets."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_production_constraints(self) -> Settings:
        """Enforce stricter invariants when running in production."""
        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false when APP_ENV=production")
            if not self.cors_origins:
                raise ValueError("CORS_ORIGINS must define at least one origin in production")
        return self

    @property
    def is_mongodb_configured(self) -> bool:
        """Return True if a non-empty MongoDB URI is configured."""
        return self.mongodb_uri is not None and bool(self.mongodb_uri.get_secret_value().strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated application settings."""
    return Settings()
