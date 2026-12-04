"""Request and response bodies for /api/v1/auth (docs/api-specification.md §3)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, EmailStr, Field

from app.models.user import DISPLAY_NAME_MAX_LENGTH, EMAIL_MAX_LENGTH

PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128  # bounds the hashing work an attacker can request


def normalize_email(value: object) -> object:
    """Trim and lower-case, so one mailbox maps to exactly one account."""
    return value.strip().lower() if isinstance(value, str) else value


def _require_ascii(value: str) -> str:
    # Python's and PostgreSQL's lower() can disagree on non-ASCII letters, which
    # would break the database's `email = lower(email)` check. ASCII-only keeps
    # the two in agreement; internationalized addresses are out of MVP scope.
    if not value.isascii():
        raise ValueError("email must contain only ASCII characters")
    return value


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


# Passwords are never trimmed or altered: every character is significant.
NewPassword = Annotated[str, Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)]

DisplayName = Annotated[
    str, BeforeValidator(_strip), Field(min_length=1, max_length=DISPLAY_NAME_MAX_LENGTH)
]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[EmailStr, BeforeValidator(normalize_email), AfterValidator(_require_ascii)]
    password: NewPassword
    display_name: DisplayName | None = None


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Not validated as an email: a malformed address simply fails to log in,
    # exactly like an unknown one (no extra signal for an attacker).
    email: Annotated[
        str, BeforeValidator(normalize_email), Field(min_length=1, max_length=EMAIL_MAX_LENGTH)
    ]
    password: Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str | None


class UserResponse(UserSummary):
    created_at: datetime


class TokenResponse(BaseModel):
    """Login/refresh body. The refresh token is never here: it travels only in
    the HttpOnly cookie, out of reach of JavaScript."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - OAuth 2 token type name
    expires_in: int = Field(description="Access-token lifetime in seconds.")
    user: UserSummary
