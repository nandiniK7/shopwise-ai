"""HTTP foundation tests that need no database: health when the DB is down,
error envelope, request IDs, crash handling and log hygiene."""

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.exceptions import NotFoundError
from app.main import create_app
from tests.fakes import FakeOcrEngine
from tests.helpers import UNREACHABLE_DB_PASSWORD, make_settings


@pytest.fixture
def app() -> FastAPI:
    application = create_app(make_settings(), ocr_engine=FakeOcrEngine(available=False))

    # Throwaway routes that exercise error paths.
    @application.get("/_test/crash")
    def crash() -> None:
        raise RuntimeError("secret detail postgresql+psycopg://u:leaky@h/db")

    @application.get("/_test/not-found")
    def not_found() -> None:
        raise NotFoundError()

    @application.get("/_test/db-down")
    def db_down() -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    @application.get("/_test/validated")
    def validated(limit: int) -> dict:
        return {"limit": limit}

    return application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def assert_envelope(body: dict, code: str) -> None:
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str)
    assert isinstance(body["error"]["details"], list)
    assert body["error"]["request_id"]


# ------------------------------------------------------------------ health (DB down)
def test_health_returns_503_when_database_is_unavailable(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "database": "unavailable",
        "ocr_engine": "unavailable",
        "version": "0.1.0",
    }


def test_health_failure_logs_do_not_leak_credentials(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = TestClient(create_app(make_settings()))  # logging bound to captured stdout
    client.get("/api/v1/health")
    output = capsys.readouterr().out
    assert UNREACHABLE_DB_PASSWORD not in output
    lines = [json.loads(line) for line in output.splitlines() if line.strip()]
    messages = {line["message"] for line in lines}
    assert "database health check failed" in messages
    assert "request completed" in messages
    completed = next(line for line in lines if line["message"] == "request completed")
    assert completed["status"] == 503
    assert completed["path"] == "/api/v1/health"
    assert completed["request_id"]


def test_missing_ocr_engine_is_reported_but_does_not_take_the_app_down() -> None:
    # Database up is simulated by a healthy engine-less app: only OCR is missing.
    app = create_app(make_settings(), ocr_engine=FakeOcrEngine(available=False))
    assert TestClient(app).get("/api/v1/health").json()["ocr_engine"] == "unavailable"


def test_available_ocr_engine_is_reported_ok() -> None:
    app = create_app(make_settings(), ocr_engine=FakeOcrEngine(available=True))
    assert TestClient(app).get("/api/v1/health").json()["ocr_engine"] == "ok"


def test_app_starts_without_tesseract_installed() -> None:
    # The real engine, pointed at a binary that does not exist.
    app = create_app(make_settings(tesseract_cmd="Z:/nowhere/tesseract.exe"))
    assert app.state.ocr_engine.is_available() is False
    assert TestClient(app).get("/api/v1/health").json()["ocr_engine"] == "unavailable"


# ------------------------------------------------------------------ request IDs
def test_every_response_has_a_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert len(response.headers["x-request-id"]) == 32


def test_safe_incoming_request_id_is_propagated(client: TestClient) -> None:
    response = client.get("/_test/not-found", headers={"X-Request-ID": "trace-abc.123"})
    assert response.headers["x-request-id"] == "trace-abc.123"
    assert response.json()["error"]["request_id"] == "trace-abc.123"


@pytest.mark.parametrize("unsafe", ["a" * 65, "bad id with spaces", "x\ny", "<script>"])
def test_unsafe_incoming_request_id_is_replaced(client: TestClient, unsafe: str) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": unsafe})
    assert response.headers["x-request-id"] != unsafe


# ------------------------------------------------------------------ error envelope
def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert_envelope(response.json(), "not_found")


def test_wrong_method_uses_error_envelope(client: TestClient) -> None:
    response = client.post("/api/v1/health")
    assert response.status_code == 405
    assert_envelope(response.json(), "method_not_allowed")


def test_app_error_maps_to_status_and_code(client: TestClient) -> None:
    response = client.get("/_test/not-found")
    assert response.status_code == 404
    assert_envelope(response.json(), "not_found")


def test_validation_error_lists_fields(client: TestClient) -> None:
    response = client.get("/_test/validated", params={"limit": "abc"})
    assert response.status_code == 422
    body = response.json()
    assert_envelope(body, "validation_error")
    assert body["error"]["details"][0]["field"] == "query.limit"
    assert "abc" not in json.dumps(body)  # input values are not echoed


def test_database_connection_errors_become_503(client: TestClient) -> None:
    response = client.get("/_test/db-down")
    assert response.status_code == 503
    assert_envelope(response.json(), "service_unavailable")


def test_unhandled_exception_returns_generic_500_with_request_id(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    response = client.get("/_test/crash")
    assert response.status_code == 500
    body = response.json()
    assert_envelope(body, "internal_error")
    assert "secret detail" not in response.text  # no internals leak to the client
    assert response.headers["x-request-id"] == body["error"]["request_id"]


def test_openapi_schema_is_served_under_api_prefix(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_cors_allows_only_configured_origins(client: TestClient) -> None:
    allowed = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    denied = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in denied.headers
