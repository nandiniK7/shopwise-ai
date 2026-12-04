"""Typed application configuration loaded from environment variables.

All settings come from the process environment (or the repository-root ``.env``
file in local development). Values are validated once at start-up so that a
misconfigured deployment fails fast instead of misbehaving later.
"""

from __future__ import annotations

import ipaddress
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the repository root.
REPO_ROOT = Path(__file__).resolve().parents[3]

# Substrings that mark a value copied from .env.example rather than a real secret.
PLACEHOLDER_MARKERS: tuple[str, ...] = ("change-me", "changeme", "replace-with", "placeholder")
MIN_SECRET_LENGTH = 32


class Environment(StrEnum):
    """Deployment environment the app is running in."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


def _is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


class Settings(BaseSettings):
    """Application settings. Field names map to upper-case environment variables."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # .env also holds docker-compose variables (POSTGRES_*)
        case_sensitive=False,
        # Validation errors must never echo input values: they include secrets
        # (JWT_SECRET_KEY, DATABASE_URL) and would end up in start-up logs.
        hide_input_in_errors=True,
    )

    # ---- application
    app_env: Environment = Environment.DEVELOPMENT
    debug: bool = False  # safe default: never expose debug output unless asked
    log_level: str = "INFO"

    # ---- database
    database_url: SecretStr = Field(
        description="SQLAlchemy URL, e.g. postgresql+psycopg://user:pass@host:5432/db"
    )
    db_connect_timeout_seconds: int = Field(default=3, ge=1, le=60)
    db_pool_size: int = Field(default=5, ge=1, le=50)

    # ---- authentication (ADR-008)
    jwt_secret_key: SecretStr = SecretStr("dev-only-insecure-jwt-secret-change-me")
    # Only HS256 is supported; pinning it prevents algorithm-confusion attacks.
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_ttl_days: int = Field(default=7, ge=1, le=30)
    # The refresh cookie's Secure flag; must be true in production (HTTPS only).
    refresh_cookie_secure: bool = False

    # ---- rate limiting (requests per minute, per client IP; ADR-020)
    rate_limit_auth_per_minute: int = Field(default=10, ge=1, le=10_000)
    rate_limit_default_per_minute: int = Field(default=120, ge=1, le=100_000)

    rate_limit_ocr_per_minute: int = Field(default=5, ge=1, le=1_000)

    # ---- OCR (ADR-013). Missing Tesseract never stops the app: OCR answers 503.
    tesseract_cmd: str | None = None  # path to tesseract(.exe); default: from PATH
    ocr_languages: str = Field(default="eng", pattern=r"^[a-z_]{3,8}(\+[a-z_]{3,8})*$")
    ocr_max_upload_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    ocr_max_image_pixels: int = Field(default=25_000_000, ge=10_000, le=200_000_000)
    ocr_timeout_seconds: int = Field(default=30, ge=1, le=300)
    # Concurrent Tesseract processes (CPU-bound); extra requests wait briefly, then 503.
    ocr_max_concurrency: int = Field(default=2, ge=1, le=32)
    ocr_queue_wait_seconds: int = Field(default=10, ge=0, le=120)

    # ---- reverse proxies whose X-Forwarded-For entries are believed (IPs or
    # CIDR ranges, comma-separated). Empty = trust nobody: the TCP peer is the
    # client. See app/core/client_ip.py before adding anything here.
    trusted_proxy_ips: Annotated[list[str], NoDecode] = []

    # ---- HTTP
    cors_allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # Largest accepted request body outside the OCR upload route (which uses
    # OCR_MAX_UPLOAD_BYTES). JSON bodies here are a few KB; 1 MiB is generous.
    max_request_body_bytes: int = Field(default=1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    # Interactive docs + OpenAPI schema. Default: on, except in production.
    api_docs_enabled: bool | None = None

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"unsupported log level: {value!r}")
        return level

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: SecretStr) -> SecretStr:
        raw_url = value.get_secret_value()
        if raw_url.startswith("postgres://"):
            raw_url = "postgresql://" + raw_url.removeprefix("postgres://")
        if raw_url.startswith("postgresql://"):
            # Managed PostgreSQL services such as Neon supply the standard scheme;
            # SQLAlchemy needs the explicit psycopg 3 driver name.
            value = SecretStr("postgresql+psycopg://" + raw_url.removeprefix("postgresql://"))
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            # Only PostgreSQL via psycopg 3 is supported (ADR-003, ADR-004).
            raise ValueError("DATABASE_URL must use PostgreSQL with the psycopg driver")
        return value

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        # Environment variables are plain strings: "http://a,http://b".
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("tesseract_cmd", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        # TESSERACT_CMD= (empty, as in .env.example) means "use PATH".
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("trusted_proxy_ips", mode="before")
    @classmethod
    def _split_proxies(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("trusted_proxy_ips")
    @classmethod
    def _validate_proxies(cls, value: list[str]) -> list[str]:
        for item in value:
            try:
                network = ipaddress.ip_network(item, strict=False)
            except ValueError:
                message = f"TRUSTED_PROXY_IPS entry is not an IP or CIDR: {item!r}"
                raise ValueError(message) from None
            if network.prefixlen == 0:
                # 0.0.0.0/0 would let every client choose its own address.
                raise ValueError("TRUSTED_PROXY_IPS must not contain a catch-all range")
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def _reject_wildcard_origin(cls, value: list[str]) -> list[str]:
        if "*" in value:
            # A wildcard origin is incompatible with credentialed (cookie) requests.
            raise ValueError("CORS_ALLOWED_ORIGINS must list explicit origins, not '*'")
        return value

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> Settings:
        """Refuse to start in production with debug mode or placeholder secrets."""
        if self.app_env is not Environment.PRODUCTION:
            return self

        problems: list[str] = []
        if self.debug:
            problems.append("DEBUG must be false in production")
        jwt_secret = self.jwt_secret_key.get_secret_value()
        if _is_placeholder(jwt_secret) or len(jwt_secret) < MIN_SECRET_LENGTH:
            problems.append(
                f"JWT_SECRET_KEY must be a real secret of at least {MIN_SECRET_LENGTH} characters"
            )
        if _is_placeholder(self.database_url.get_secret_value()):
            problems.append("DATABASE_URL contains a placeholder password")
        if not self.refresh_cookie_secure:
            problems.append("REFRESH_COOKIE_SECURE must be true in production")
        if any(origin.startswith("http://") for origin in self.cors_allowed_origins):
            problems.append("CORS_ALLOWED_ORIGINS must use https:// in production")

        if problems:
            # Messages name the setting but never echo secret values.
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env is Environment.PRODUCTION

    @property
    def docs_enabled(self) -> bool:
        return not self.is_production if self.api_docs_enabled is None else self.api_docs_enabled


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings (loaded once, then cached)."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
