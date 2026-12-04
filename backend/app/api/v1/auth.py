"""/api/v1/auth endpoints (docs/api-specification.md §3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from app.api.deps import (
    AuthServiceDep,
    CurrentUser,
    SettingsDep,
    auth_rate_limit,
    require_allowed_origin,
)
from app.core.config import Settings
from app.core.exceptions import InvalidRefreshTokenError, app_error_response
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth import AuthSession

REFRESH_COOKIE_NAME = "sw_refresh"
# The browser sends the cookie only to /api/v1/auth/*, never to other endpoints.
REFRESH_COOKIE_PATH = "/api/v1/auth"

router = APIRouter(prefix="/auth", tags=["auth"])

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)]


def _set_refresh_cookie(response: Response, auth: AuthSession, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        auth.refresh_token,
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
        path=REFRESH_COOKIE_PATH,
        secure=settings.refresh_cookie_secure,
        httponly=True,  # JavaScript (and therefore XSS) cannot read it
        samesite="strict",  # never sent on cross-site requests
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite="strict",
    )


def _token_response(response: Response, auth: AuthSession, settings: Settings) -> TokenResponse:
    _set_refresh_cookie(response, auth, settings)
    # Token responses must never be cached by browsers or proxies (RFC 6749 §5.1).
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=auth.access_token,
        expires_in=auth.access_token_expires_in,
        user=auth.user,  # type: ignore[arg-type]  # validated from attributes
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
    dependencies=[Depends(auth_rate_limit)],
    summary="Create an account (does not log in)",
)
def register(body: RegisterRequest, service: AuthServiceDep) -> User:
    return service.register(
        email=body.email, password=body.password, display_name=body.display_name
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(auth_rate_limit)],
    summary="Obtain an access token and a refresh cookie",
)
def login(
    body: LoginRequest, response: Response, service: AuthServiceDep, settings: SettingsDep
) -> TokenResponse:
    auth = service.login(email=body.email, password=body.password)
    return _token_response(response, auth, settings)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(auth_rate_limit), Depends(require_allowed_origin)],
    summary="Rotate the refresh cookie and get a new access token",
)
def refresh(
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
    refresh_token: RefreshCookie = None,
) -> TokenResponse | Response:
    try:
        auth = service.refresh(refresh_token)
    except InvalidRefreshTokenError as exc:
        # The cookie is useless now; tell the browser to drop it.
        error = app_error_response(exc)
        _clear_refresh_cookie(error, settings)
        return error
    return _token_response(response, auth, settings)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_allowed_origin)],
    summary="Revoke the current session",
)
def logout(
    service: AuthServiceDep, settings: SettingsDep, refresh_token: RefreshCookie = None
) -> Response:
    service.logout(refresh_token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response, settings)
    return response


@router.get("/me", response_model=UserResponse, summary="The authenticated user")
def me(user: CurrentUser) -> User:
    return user
