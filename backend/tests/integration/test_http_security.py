"""Sprint 8 HTTP hardening (docs/security-review.md): headers, body limits, docs, CORS,
hostile input. Uses the real application on the PostgreSQL test database."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.main import create_app
from tests.helpers import ALLOWED_ORIGIN, auth_headers, make_settings

pytestmark = pytest.mark.db

API = "/api/v1"
PROD_SECRET = "x" * 48


def production_settings(database_url: str, **overrides: object):  # type: ignore[no-untyped-def]
    values: dict[str, object] = {
        "app_env": "production",
        "database_url": database_url,
        "jwt_secret_key": PROD_SECRET,
        "refresh_cookie_secure": True,
        "cors_allowed_origins": "https://shopwise.example",
    }
    values.update(overrides)
    return make_settings(**values)


@pytest.fixture
def prod_client(migrated_database_url: str) -> Iterator[TestClient]:
    app = create_app(production_settings(migrated_database_url))
    with TestClient(app) as client:
        yield client
    app.state.engine.dispose()


# ------------------------------------------------------------------ headers
@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/health", 200),
        ("GET", "/products?q=atta", 200),
        ("GET", "/auth/me", 401),
        ("GET", "/no-such-route", 404),
        ("POST", "/lists", 401),
    ],
)
def test_security_headers_on_every_api_response(
    db_client: TestClient, method: str, path: str, status: int
) -> None:
    response = db_client.request(method, f"{API}{path}")
    assert response.status_code == status
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-security-policy"] == (
        "default-src 'none'; frame-ancestors 'none'"
    )
    assert "x-request-id" in response.headers
    # HSTS only in production (it would pin plain-http localhost otherwise).
    assert "strict-transport-security" not in response.headers


def test_production_adds_hsts_and_hides_api_docs(prod_client: TestClient) -> None:
    response = prod_client.get(f"{API}/health")
    assert response.headers["strict-transport-security"].startswith("max-age=63072000")
    assert prod_client.get(f"{API}/docs").status_code == 404
    assert prod_client.get(f"{API}/openapi.json").status_code == 404


def test_docs_can_be_enabled_explicitly_in_production(migrated_database_url: str) -> None:
    app = create_app(production_settings(migrated_database_url, api_docs_enabled=True))
    with TestClient(app) as client:
        assert client.get(f"{API}/openapi.json").status_code == 200
        docs = client.get(f"{API}/docs")
        assert docs.status_code == 200
        # Swagger UI loads its assets from a CDN, so the deny-all CSP is not applied.
        assert "content-security-policy" not in docs.headers
    app.state.engine.dispose()


def test_docs_are_available_in_development(db_client: TestClient) -> None:
    assert db_client.get(f"{API}/openapi.json").status_code == 200


# ------------------------------------------------------------------ body limits
def test_declared_oversized_json_body_is_rejected_before_parsing(db_client: TestClient) -> None:
    headers = auth_headers(db_client)
    body = b'{"name": "' + b"x" * (1024 * 1024) + b'"}'
    response = db_client.post(
        f"{API}/lists", content=body, headers={**headers, "Content-Type": "application/json"}
    )
    assert response.status_code == 413
    error = response.json()["error"]
    assert error["code"] == "payload_too_large"
    assert error["request_id"] == response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_streamed_body_without_length_is_cut_off(db_client: TestClient) -> None:
    headers = auth_headers(db_client)

    def chunks() -> Iterator[bytes]:
        yield b'{"name": "'
        for _ in range(40):
            yield b"y" * 32 * 1024  # 1.25 MiB in total, no Content-Length
        yield b'"}'

    response = db_client.post(
        f"{API}/lists", content=chunks(), headers={**headers, "Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_normal_bodies_still_work(db_client: TestClient) -> None:
    headers = auth_headers(db_client)
    response = db_client.post(f"{API}/lists", json={"name": "Weekly"}, headers=headers)
    assert response.status_code == 201


def test_invalid_content_length_is_400(db_client: TestClient) -> None:
    response = db_client.post(
        f"{API}/auth/login",
        content=b"{}",
        headers={"Content-Type": "application/json", "Content-Length": "abc"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_ocr_route_has_its_own_larger_limit(db_client: TestClient) -> None:
    headers = auth_headers(db_client)
    # 2 MB is over the JSON limit but under the 5 MB image limit: it reaches the
    # OCR upload validation (which rejects it as not an image), not the 1 MiB cap.
    garbage = b"\x00" * (2 * 1024 * 1024)
    response = db_client.post(
        f"{API}/ocr/extractions",
        files={"file": ("list.png", garbage, "image/png")},
        headers=headers,
    )
    assert response.status_code in (415, 422)
    # Above the image limit plus framing: rejected by the middleware or the route.
    huge = b"\x00" * (6 * 1024 * 1024)
    response = db_client.post(
        f"{API}/ocr/extractions",
        files={"file": ("list.png", huge, "image/png")},
        headers=headers,
    )
    assert response.status_code == 413


# ------------------------------------------------------------------ CORS
def test_cors_preflight_allows_budget_put_from_the_allowed_origin(db_client: TestClient) -> None:
    response = db_client.options(
        f"{API}/lists/00000000-0000-0000-0000-000000000000/budget",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "PUT" in response.headers["access-control-allow-methods"]


def test_cors_ignores_unknown_origins(db_client: TestClient) -> None:
    response = db_client.get(f"{API}/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


# ------------------------------------------------------------------ hostile input
def test_sql_metacharacters_are_plain_data(
    db_client: TestClient, migrated_database_url: str
) -> None:
    payload = "'; DROP TABLE products; --"
    response = db_client.get(f"{API}/products", params={"q": payload})
    assert response.status_code == 200
    headers = auth_headers(db_client)
    created = db_client.post(f"{API}/lists", json={"name": payload}, headers=headers)
    assert created.status_code == 201
    assert created.json()["name"] == payload
    from sqlalchemy import create_engine

    engine = create_engine(migrated_database_url)
    try:
        assert "products" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_markup_is_returned_as_json_data_not_html(db_client: TestClient) -> None:
    headers = auth_headers(db_client)
    name = '<script>alert("x")</script><img src=x onerror=alert(1)>'
    response = db_client.post(f"{API}/lists", json={"name": name}, headers=headers)
    assert response.status_code == 201
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["name"] == name  # stored verbatim; React escapes on render


@pytest.mark.parametrize(
    "body",
    [b"{not json", b"[]", b'{"name": null}', b"\xff\xfe\x00", b'{"name": "a", "x": 1}'],
)
def test_malformed_bodies_get_the_standard_error_envelope(
    db_client: TestClient, body: bytes
) -> None:
    headers = auth_headers(db_client)
    response = db_client.post(
        f"{API}/lists", content=body, headers={**headers, "Content-Type": "application/json"}
    )
    # Bytes that are not UTF-8 fail before JSON parsing (400); the rest are 422s.
    assert response.status_code in (400, 422)
    error = response.json()["error"]
    assert error["code"] in ("validation_error", "bad_request")
    assert set(error) == {"code", "message", "details", "request_id"}
    assert "Traceback" not in response.text


def test_unexpected_server_errors_do_not_leak_details(migrated_database_url: str) -> None:
    app = create_app(production_settings(migrated_database_url))

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail: password=hunter2")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom")
    app.state.engine.dispose()
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text and "RuntimeError" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"
