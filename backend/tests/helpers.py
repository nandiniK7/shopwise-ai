"""Test helpers shared across test modules."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import httpx
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import Settings

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Port 1 on localhost is never a PostgreSQL server: connections are refused fast.
UNREACHABLE_DB_PASSWORD = "not-a-real-pass"
UNREACHABLE_DATABASE_URL = (
    f"postgresql+psycopg://nobody:{UNREACHABLE_DB_PASSWORD}@127.0.0.1:1/nothing"
)


def make_settings(**overrides: Any) -> Settings:
    """Settings for tests, isolated from the developer's .env file."""
    values: dict[str, Any] = {
        "app_env": "test",
        "database_url": UNREACHABLE_DATABASE_URL,
        "db_connect_timeout_seconds": 2,
        "log_level": "INFO",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


# ------------------------------------------------------------------ migrations
def alembic_config(database_url: str) -> Config:
    """Alembic config pointed at ``database_url`` (used by DB fixtures and tests)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    # ConfigParser treats '%' as interpolation; escape it in URL-encoded passwords.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    config.attributes["configure_logger"] = False  # keep pytest's logging intact
    return config


# ------------------------------------------------------------------ auth helpers
# Reused by every later sprint's ownership/authorization tests.
ALLOWED_ORIGIN = "http://localhost:3000"  # the default CORS_ALLOWED_ORIGINS entry
DEFAULT_PASSWORD = "correct horse battery"
REFRESH_COOKIE = "sw_refresh"


def register_user(
    client: TestClient,
    email: str | None = None,
    password: str = DEFAULT_PASSWORD,
    display_name: str | None = None,
) -> dict[str, Any]:
    """Register through the API and return the created user's JSON."""
    email = email or f"user-{uuid.uuid4().hex[:12]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, email: str, password: str = DEFAULT_PASSWORD) -> httpx.Response:
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def auth_headers(client: TestClient, email: str | None = None) -> dict[str, str]:
    """Register a fresh user (or reuse ``email``'s), log in, return Bearer headers."""
    if email is None:
        email = register_user(client)["email"]
    response = login(client, email)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
