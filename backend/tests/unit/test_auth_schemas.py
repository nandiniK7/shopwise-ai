"""Tests for request validation in app.schemas.auth (api-specification.md §3.1-3.2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.auth import LoginRequest, RegisterRequest

VALID_PASSWORD = "correct horse battery"


def register(**overrides: object) -> RegisterRequest:
    values: dict[str, object] = {"email": "asha@example.com", "password": VALID_PASSWORD}
    values.update(overrides)
    return RegisterRequest(**values)


def test_email_is_trimmed_and_lower_cased() -> None:
    assert register(email="  Asha.Rao@Example.COM ").email == "asha.rao@example.com"


@pytest.mark.parametrize(
    "email", ["", "not-an-email", "a@", "@example.com", "a b@example.com", "a@b@c.com"]
)
def test_invalid_emails_are_rejected(email: str) -> None:
    with pytest.raises(ValidationError, match="email"):
        register(email=email)


def test_non_ascii_email_is_rejected() -> None:
    with pytest.raises(ValidationError, match="ASCII"):
        register(email="ásha@example.com")


def test_overlong_email_is_rejected() -> None:
    with pytest.raises(ValidationError):
        register(email="a" * 310 + "@example.com")


@pytest.mark.parametrize(("length", "ok"), [(9, False), (10, True), (128, True), (129, False)])
def test_password_length_bounds(length: int, ok: bool) -> None:
    if ok:
        assert len(register(password="p" * length).password) == length
    else:
        with pytest.raises(ValidationError, match="password"):
            register(password="p" * length)


def test_password_is_never_trimmed_or_altered() -> None:
    assert register(password="  Spaces Matter  ").password == "  Spaces Matter  "


def test_display_name_is_optional_and_trimmed() -> None:
    assert register().display_name is None
    assert register(display_name=None).display_name is None
    assert register(display_name="  Asha  ").display_name == "Asha"


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_invalid_display_names_are_rejected(name: str) -> None:
    with pytest.raises(ValidationError, match="display_name"):
        register(display_name=name)


def test_unknown_fields_are_rejected() -> None:
    # Prevents mass assignment, e.g. a client trying to set is_active.
    with pytest.raises(ValidationError, match="is_active"):
        register(is_active=False)


def test_login_normalizes_email_but_does_not_require_a_valid_address() -> None:
    request = LoginRequest(email="  ASHA@Example.com ", password="x")
    assert request.email == "asha@example.com"
    assert LoginRequest(email="not-an-email", password="x").email == "not-an-email"


@pytest.mark.parametrize(
    "values",
    [
        {"email": "", "password": "x"},
        {"email": "a@b.c", "password": ""},
        {"email": "a@b.c", "password": "p" * 129},
        {"email": "a" * 321, "password": "x"},
    ],
)
def test_login_rejects_empty_or_oversized_fields(values: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        LoginRequest(**values)
