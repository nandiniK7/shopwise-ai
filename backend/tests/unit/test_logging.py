"""Tests for app.core.logging — JSON output and secret redaction."""

import json
import logging

from app.core.logging import REDACTED, JsonFormatter, redact, redact_text, request_id_var


def _format(record_msg: str, **extra: object) -> dict:
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, record_msg, None, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return json.loads(JsonFormatter().format(record))


def test_log_line_is_json_with_standard_fields() -> None:
    payload = _format("hello")
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert "timestamp" in payload
    assert payload["request_id"] is None


def test_request_id_is_included_from_context() -> None:
    token = request_id_var.set("req-123")
    try:
        assert _format("x")["request_id"] == "req-123"
    finally:
        request_id_var.reset(token)


def test_extra_fields_are_included() -> None:
    payload = _format("request completed", status=200, path="/api/v1/health")
    assert payload["status"] == 200
    assert payload["path"] == "/api/v1/health"


def test_sensitive_extra_fields_are_redacted() -> None:
    payload = _format(
        "login",
        password="hunter2",
        access_token="eyJabc",
        headers={"Authorization": "Bearer abc", "Accept": "json"},
    )
    assert payload["password"] == REDACTED
    assert payload["access_token"] == REDACTED
    assert payload["headers"] == {"Authorization": REDACTED, "Accept": "json"}


def test_credentials_in_urls_are_redacted_in_messages() -> None:
    payload = _format("connecting to postgresql+psycopg://shopwise:s3cret@localhost:5432/db")
    assert "s3cret" not in payload["message"]
    assert "postgresql+psycopg://shopwise:[REDACTED]@localhost:5432/db" in payload["message"]


def test_redact_helpers() -> None:
    assert redact_text("no secrets here") == "no secrets here"
    assert redact(["https://u:p@h/x", 3]) == [f"https://u:{REDACTED}@h/x", 3]
    assert redact({"nested": {"refresh_token": "t"}}) == {"nested": {"refresh_token": REDACTED}}


def test_exceptions_are_serialized() -> None:
    try:
        raise ValueError("boom at postgresql+psycopg://u:pw@h/db")
    except ValueError:
        import sys

        record = logging.LogRecord(
            "app.test", logging.ERROR, __file__, 1, "failed", None, sys.exc_info()
        )
    payload = json.loads(JsonFormatter().format(record))
    assert "ValueError" in payload["exception"]
    assert ":pw@" not in payload["exception"]
