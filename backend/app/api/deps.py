"""FastAPI dependencies shared by routers: settings, services, the current user,
rate limiting and the Origin check for cookie-authenticated endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.client_ip import resolve_client_ip
from app.core.config import Settings
from app.core.exceptions import ForbiddenError, RateLimitedError, UnauthenticatedError
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.models.user import User
from app.services.auth import AuthService
from app.services.catalogue import CatalogueService
from app.services.ocr import OcrLimits, OcrService

RATE_LIMIT_WINDOW_SECONDS = 60


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbSession = Annotated[Session, Depends(get_db)]


def get_auth_service(db: DbSession, settings: SettingsDep) -> AuthService:
    return AuthService(db, settings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]

# auto_error=False: we raise our own 401 so it uses the standard error envelope.
_bearer_scheme = HTTPBearer(auto_error=False, description="Access token from /auth/login")


def get_current_user(
    service: AuthServiceDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> User:
    """Require a valid ``Authorization: Bearer <access token>`` header."""
    if credentials is None:
        raise UnauthenticatedError()
    return service.authenticate(credentials.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


def client_ip(request: Request) -> str:
    """The client address, honouring ``X-Forwarded-For`` only from trusted proxies
    (``TRUSTED_PROXY_IPS``; see app/core/client_ip.py). Run uvicorn with
    ``--no-proxy-headers`` so it does not rewrite the peer address first."""
    return resolve_client_ip(
        request.client.host if request.client else None,
        request.headers.get("x-forwarded-for"),
        request.app.state.trusted_proxies,
    )


def rate_limit(scope: str, limit_setting: str) -> Callable[[Request], None]:
    """Build a dependency allowing ``settings.<limit_setting>`` requests per minute
    per client IP for every endpoint sharing ``scope``."""

    def dependency(request: Request) -> None:
        settings: Settings = request.app.state.settings
        limiter: RateLimiter = request.app.state.rate_limiter
        retry_after = limiter.hit(
            f"{scope}:{client_ip(request)}",
            limit=getattr(settings, limit_setting),
            window_seconds=RATE_LIMIT_WINDOW_SECONDS,
        )
        if retry_after is not None:
            raise RateLimitedError(retry_after)

    return dependency


auth_rate_limit = rate_limit("auth", "rate_limit_auth_per_minute")
# Every /api/v1 endpoint (api-specification.md §2.6: "everything else 120/min").
api_rate_limit = rate_limit("api", "rate_limit_default_per_minute")


def require_allowed_origin(request: Request, settings: SettingsDep) -> None:
    """CSRF defence for cookie-authenticated endpoints (ADR-009).

    Browsers attach the refresh cookie automatically, so a malicious site could
    try to trigger /auth/refresh or /auth/logout. Browsers always send ``Origin``
    on cross-site POSTs and cannot forge it; requiring an allow-listed origin
    (on top of ``SameSite=Strict``) rejects those requests. A missing header is
    rejected too: browsers include it on every POST.
    """
    origin = request.headers.get("origin")
    if origin is None or origin not in settings.cors_allowed_origins:
        raise ForbiddenError("Request origin is not allowed.")


def ocr_upload_rate_limit(request: Request, user: CurrentUser) -> None:
    """OCR is expensive: limited per client IP *and* per user (ADR-020)."""
    settings: Settings = request.app.state.settings
    limiter: RateLimiter = request.app.state.rate_limiter
    limit = settings.rate_limit_ocr_per_minute
    for key in (f"ocr-ip:{client_ip(request)}", f"ocr-user:{user.id}"):
        retry_after = limiter.hit(key, limit=limit, window_seconds=RATE_LIMIT_WINDOW_SECONDS)
        if retry_after is not None:
            raise RateLimitedError(retry_after)


def get_ocr_service(request: Request, db: DbSession, settings: SettingsDep) -> OcrService:
    return OcrService(
        db,
        request.app.state.ocr_engine,
        request.app.state.ocr_slots,
        OcrLimits(
            max_pixels=settings.ocr_max_image_pixels,
            timeout_seconds=settings.ocr_timeout_seconds,
            queue_wait_seconds=settings.ocr_queue_wait_seconds,
        ),
        parser=CatalogueService(db).parser(),
    )


OcrServiceDep = Annotated[OcrService, Depends(get_ocr_service)]
