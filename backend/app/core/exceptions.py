"""Application error types and the HTTP error envelope.

Services raise ``AppError`` subclasses without knowing about HTTP; the handlers
registered here translate them into the single error envelope defined in
docs/api-specification.md §2.5::

    {"error": {"code": "...", "message": "...", "details": [...], "request_id": "..."}}
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for expected, client-visible errors."""

    status_code: int = 400
    code: str = "bad_request"
    message: str = "The request could not be processed."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message or self.message)
        self.message = message or self.message
        self.details = details or []
        self.headers = headers or {}


class UnauthenticatedError(AppError):
    """Missing, malformed, tampered or expired access token."""

    status_code = 401
    code = "unauthenticated"
    message = "Authentication is required."

    def __init__(self, message: str | None = None) -> None:
        # RFC 6750: a 401 for a bearer-protected resource names the scheme.
        super().__init__(message, headers={"WWW-Authenticate": "Bearer"})


class InvalidCredentialsError(AppError):
    """Wrong email or password. One message for both, so emails cannot be probed."""

    status_code = 401
    code = "invalid_credentials"
    message = "Invalid email or password."


class InvalidRefreshTokenError(AppError):
    """Refresh token missing, unknown, expired, revoked or reused."""

    status_code = 401
    code = "invalid_refresh_token"
    message = "The session has expired. Please log in again."


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"
    message = "You are not allowed to perform this action."


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"
    message = "Too many requests. Please try again later."

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(headers={"Retry-After": str(retry_after_seconds)})


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    message = "The requested resource was not found."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    message = "The request conflicts with the current state of the resource."


class UnprocessableError(AppError):
    """A well-formed request that breaks a business rule (422 with a specific code)."""

    status_code = 422

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"
    message = "The upload is too large."


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    code = "unsupported_media_type"
    message = "Upload a JPEG, PNG or WebP image."


class UnprocessableImageError(AppError):
    status_code = 422
    code = "unprocessable_image"
    message = "The image could not be processed."


class OcrTimeoutError(AppError):
    status_code = 504
    code = "ocr_timeout"
    message = "Reading the image took too long. Try a smaller or clearer photo."


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "service_unavailable"
    message = "A required service is temporarily unavailable."


# Status codes Starlette may raise itself (unknown route, wrong method, ...).
_HTTP_STATUS_CODES: dict[int, str] = {
    400: "bad_request",
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    413: "payload_too_large",
    415: "unsupported_media_type",
    429: "rate_limited",
    504: "ocr_timeout",
}


def error_body(code: str, message: str, details: list[dict[str, Any]] | None = None) -> dict:
    """Build the standard error envelope, stamped with the current request ID."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or [],
            "request_id": request_id_var.get(),
        }
    }


def _field_path(location: tuple[Any, ...]) -> str:
    # Pydantic locations look like ("body", "budget") or ("query", "limit").
    # "body" is implied for JSON payloads, so drop it for readability.
    parts = [str(part) for part in location]
    if parts and parts[0] == "body":
        parts = parts[1:]
    return ".".join(parts) or "body"


def app_error_response(exc: AppError) -> JSONResponse:
    """Render an ``AppError`` as the standard envelope (usable directly by routes
    that must add something to the error response, e.g. clearing a cookie)."""
    return JSONResponse(
        error_body(exc.code, exc.message, exc.details), exc.status_code, headers=exc.headers
    )


async def _handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    return app_error_response(exc)


async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [{"field": _field_path(err["loc"]), "issue": err["msg"]} for err in exc.errors()]
    # Note: input values are intentionally not echoed back (they may be passwords).
    return JSONResponse(error_body("validation_error", "Request validation failed.", details), 422)


async def _handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_STATUS_CODES.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else "HTTP error."
    return JSONResponse(error_body(code, message), exc.status_code, headers=exc.headers)


async def _handle_database_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
    # Connection-level failures (DB down, network) -> 503, not a generic 500.
    # Logged without the exception text, which can contain the connection URL.
    logger.error("database unavailable", extra={"error_type": type(exc).__name__})
    return JSONResponse(
        error_body("service_unavailable", "The database is temporarily unavailable."), 503
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach all error handlers to the application.

    Unexpected exceptions (bugs) are not handled here: RequestContextMiddleware
    catches them so the 500 response still carries the request ID.
    """
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(OperationalError, _handle_database_unavailable)
