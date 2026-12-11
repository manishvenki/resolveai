"""Environment-driven application configuration with strict validation."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnvironment = Literal["development", "staging", "production", "test"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
SameSitePolicy = Literal["lax", "strict", "none"]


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

    # Authentication & JWT
    auth_enabled: bool = Field(default=True)
    auth_access_token_secret: SecretStr | None = Field(default=None)
    auth_refresh_token_secret: SecretStr | None = Field(default=None)
    auth_access_token_expire_minutes: int = Field(default=15, ge=1, le=120)
    auth_refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    auth_token_algorithm: Literal["HS256"] = Field(default="HS256")
    auth_issuer: str = Field(default="resolveai-api", min_length=1, max_length=128)
    auth_audience: str = Field(default="resolveai-client", min_length=1, max_length=128)

    # Password Hashing (Argon2id)
    argon2_memory_cost: int = Field(default=65536, ge=1024, le=1048576)
    argon2_time_cost: int = Field(default=3, ge=1, le=20)
    argon2_parallelism: int = Field(default=4, ge=1, le=16)

    # Google OAuth (Google Identity Services)
    google_client_id: str | None = Field(default=None)

    # SMTP Email Delivery (Verification & Password Reset Links Only)
    smtp_host: str | None = Field(default=None)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = Field(default=None)
    smtp_password: SecretStr | None = Field(default=None)
    smtp_from_email: str | None = Field(default=None)
    smtp_from_name: str = Field(default="ResolveAI", min_length=1, max_length=100)
    smtp_use_tls: bool = Field(default=True)
    frontend_base_url: str = Field(default="http://localhost:5173")

    # Email Token Security
    email_verification_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    password_reset_token_expire_minutes: int = Field(default=30, ge=1, le=1440)

    # Session & CSRF Cookie Security
    auth_cookie_name: str = Field(default="resolveai_refresh", min_length=1, max_length=64)
    auth_cookie_secure: bool = Field(default=False)
    auth_cookie_http_only: bool = Field(default=True)
    auth_cookie_same_site: SameSitePolicy = Field(default="lax")
    auth_csrf_cookie_name: str = Field(default="resolveai_csrf", min_length=1, max_length=64)

    # Rate Limiting
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_login_max_requests: int = Field(default=10, ge=1, le=500)
    rate_limit_sensitive_max_requests: int = Field(default=5, ge=1, le=500)

    # Backend-only AI Provider & Voice Configuration
    gemini_api_key: SecretStr | None = Field(default=None)
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    groq_api_key: SecretStr | None = Field(default=None)
    groq_whisper_model: str = Field(default="whisper-large-v3-turbo")
    piper_executable_path: str | None = Field(default=None)
    piper_voice_model_path: str = Field(default="./models/en_US-lessac-medium.onnx")
    piper_models_dir: str = Field(default="./models")
    custom_models_dir: str = Field(default="./custom_models")
    custom_model_max_size_mb: int = Field(default=150, ge=5, le=500)
    voice_max_audio_size_mb: int = Field(default=10, ge=1, le=25)
    voice_max_duration_seconds: int = Field(default=120, ge=5, le=600)
    voice_supported_languages: list[str] = Field(
        default_factory=lambda: ["en", "hi", "ta", "kn", "ml", "te"]
    )
    voice_rate_limit_max_requests: int = Field(default=30, ge=1, le=500)
    ai_request_timeout_seconds: int = Field(default=30, ge=5, le=120)
    ai_max_conversation_history: int = Field(default=12, ge=2, le=50)

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure API prefix starts with a single leading slash and has no trailing slash."""
        cleaned = "/" + value.strip("/")
        if cleaned == "/":
            raise ValueError("api_v1_prefix must not be root '/'")
        return cleaned

    @field_validator("frontend_base_url")
    @classmethod
    def validate_frontend_base_url(cls, value: str) -> str:
        """Ensure frontend base URL uses http(s) and has no trailing slash."""
        cleaned = value.strip().rstrip("/")
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("FRONTEND_BASE_URL must start with http:// or https://")
        return cleaned

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Normalize log level strings to uppercase."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("auth_cookie_same_site", mode="before")
    @classmethod
    def normalize_same_site(cls, value: object) -> object:
        """Normalize cookie SameSite setting to lowercase."""
        if isinstance(value, str):
            return value.strip().lower()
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

    @field_validator(
        "mongodb_uri",
        "auth_access_token_secret",
        "auth_refresh_token_secret",
        "smtp_password",
        "gemini_api_key",
        "groq_api_key",
        mode="before",
    )
    @classmethod
    def blank_secret_to_none(cls, value: object) -> object:
        """Treat empty strings in env files as unset secrets."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("voice_supported_languages", mode="before")
    @classmethod
    def parse_supported_languages(cls, value: object) -> list[str]:
        """Parse supported language codes from JSON array or comma-separated string."""
        if value is None:
            return ["en", "hi", "ta", "kn", "ml", "te"]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return ["en"]
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("VOICE_SUPPORTED_LANGUAGES JSON must be a list of codes")
                return [str(item).strip().lower() for item in parsed if str(item).strip()]
            return [item.strip().lower() for item in raw.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip().lower() for item in value if str(item).strip()]
        raise ValueError("VOICE_SUPPORTED_LANGUAGES must be a list or comma-separated string")

    @field_validator(
        "google_client_id",
        "smtp_host",
        "smtp_username",
        "smtp_from_email",
        "piper_executable_path",
        mode="before",
    )
    @classmethod
    def blank_str_to_none(cls, value: object) -> object:
        """Treat empty optional string settings as None."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @model_validator(mode="after")
    def validate_security_and_environment_constraints(self) -> Settings:
        """Enforce authentication secret hygiene and production safeguards."""
        if self.auth_enabled and self.app_env != "test":
            if self.auth_access_token_secret is None or self.auth_refresh_token_secret is None:
                raise ValueError(
                    "AUTH_ACCESS_TOKEN_SECRET and AUTH_REFRESH_TOKEN_SECRET are required "
                    "when AUTH_ENABLED=true."
                )
            access_val = self.auth_access_token_secret.get_secret_value()
            refresh_val = self.auth_refresh_token_secret.get_secret_value()
            if len(access_val) < 32 or len(refresh_val) < 32:
                raise ValueError(
                    "AUTH_ACCESS_TOKEN_SECRET and AUTH_REFRESH_TOKEN_SECRET must be at least "
                    "32 characters long."
                )
            if access_val == refresh_val:
                raise ValueError(
                    "AUTH_ACCESS_TOKEN_SECRET and AUTH_REFRESH_TOKEN_SECRET must be distinct."
                )

        if self.auth_cookie_same_site == "none" and not self.auth_cookie_secure:
            raise ValueError("AUTH_COOKIE_SECURE must be true when AUTH_COOKIE_SAME_SITE=none")

        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false when APP_ENV=production")
            if not self.cors_origins:
                raise ValueError("CORS_ORIGINS must define at least one origin in production")
            if self.auth_enabled:
                if not self.auth_cookie_secure:
                    raise ValueError("AUTH_COOKIE_SECURE must be true when APP_ENV=production")
                if not self.auth_cookie_http_only:
                    raise ValueError("AUTH_COOKIE_HTTP_ONLY must be true when APP_ENV=production")
                if not self.frontend_base_url.startswith("https://"):
                    raise ValueError("FRONTEND_BASE_URL must use https:// in production")
                if not self.is_mongodb_configured:
                    raise ValueError(
                        "MONGODB_URI must be configured in production when AUTH_ENABLED=true"
                    )
        return self

    @property
    def is_mongodb_configured(self) -> bool:
        """Return True if a non-empty MongoDB URI is configured."""
        return self.mongodb_uri is not None and bool(self.mongodb_uri.get_secret_value().strip())

    @property
    def is_smtp_configured(self) -> bool:
        """Return True when SMTP delivery settings are populated."""
        return bool(self.smtp_host and self.smtp_from_email)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated application settings."""
    return Settings()
