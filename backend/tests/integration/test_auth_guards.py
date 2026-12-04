"""Auth endpoint guards that reject a request *before* any database query:
missing/invalid/expired bearer tokens, Origin checks, validation and rate limiting.
These run without PostgreSQL (the app is built with an unreachable database)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import create_app
from tests.helpers import ALLOWED_ORIGIN, REFRESH_COOKIE, make_settings

ME = "/api/v1/auth/me"
SECRET = "guard-test-secret-key-that-is-definitely-long-enough"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(make_settings(jwt_secret_key=SECRET)))


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assert_unauthenticated(response) -> None:  # type: ignore[no-untyped-def]
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"
    assert response.headers["www-authenticate"] == "Bearer"


# ------------------------------------------------------------------ bearer tokens
def test_me_without_token_is_401(client: TestClient) -> None:
    assert_unauthenticated(client.get(ME))


@pytest.mark.parametrize(
    "header",
    ["Basic dXNlcjpwYXNz", "Bearer", "Bearer ", "Token abc", "bearer-but-not-really"],
)
def test_me_with_malformed_authorization_header_is_401(client: TestClient, header: str) -> None:
    assert_unauthenticated(client.get(ME, headers={"Authorization": header}))


def test_me_with_garbage_token_is_401(client: TestClient) -> None:
    assert_unauthenticated(client.get(ME, headers=bearer("not.a.jwt")))


def test_me_with_expired_token_is_401(client: TestClient) -> None:
    token = create_access_token(
        uuid.uuid4(),
        secret_key=SECRET,
        algorithm="HS256",
        ttl=timedelta(minutes=15),
        now=datetime.now(UTC) - timedelta(minutes=16),
    )
    assert_unauthenticated(client.get(ME, headers=bearer(token)))


def test_me_with_token_signed_by_another_key_is_401(client: TestClient) -> None:
    token = create_access_token(
        uuid.uuid4(),
        secret_key="an-attacker-chosen-secret-key-of-good-length",
        algorithm="HS256",
        ttl=timedelta(minutes=15),
    )
    assert_unauthenticated(client.get(ME, headers=bearer(token)))


# ------------------------------------------------------------------ Origin (CSRF) check
@pytest.mark.parametrize("path", ["/api/v1/auth/refresh", "/api/v1/auth/logout"])
@pytest.mark.parametrize("origin", [None, "https://evil.example", "null", "http://localhost:3001"])
def test_cookie_endpoints_reject_missing_or_foreign_origin(
    client: TestClient, path: str, origin: str | None
) -> None:
    headers = {"Origin": origin} if origin else {}
    client.cookies.set(REFRESH_COOKIE, "some-token", path="/api/v1/auth")
    response = client.post(path, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_refresh_without_cookie_is_401_and_clears_cookie(client: TestClient) -> None:
    response = client.post("/api/v1/auth/refresh", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_refresh_token"
    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith(f"{REFRESH_COOKIE}=")
    assert "Max-Age=0" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie


def test_logout_without_cookie_is_idempotent_204(client: TestClient) -> None:
    response = client.post("/api/v1/auth/logout", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 204
    assert response.content == b""
    assert "Max-Age=0" in response.headers["set-cookie"]


def test_oversized_refresh_cookie_is_rejected_without_lookup(client: TestClient) -> None:
    client.cookies.set(REFRESH_COOKIE, "x" * 500, path="/api/v1/auth")
    response = client.post("/api/v1/auth/refresh", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 401  # not 503: the database was never queried


# ------------------------------------------------------------------ validation
def test_register_validation_errors_never_echo_the_password(client: TestClient) -> None:
    secret_password = "short-pw"  # 8 chars: too short
    response = client.post(
        "/api/v1/auth/register", json={"email": "bad", "password": secret_password}
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    fields = {detail["field"] for detail in body["error"]["details"]}
    assert fields == {"email", "password"}
    assert secret_password not in response.text


def test_register_rejects_extra_fields(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "a@example.com", "password": "long-enough-pw", "is_active": False},
    )
    assert response.status_code == 422


# ------------------------------------------------------------------ rate limiting
def test_auth_endpoints_are_rate_limited_per_client() -> None:
    client = TestClient(create_app(make_settings(rate_limit_auth_per_minute=3)))
    # Invalid bodies: the limiter runs before validation and before the database.
    statuses = [client.post("/api/v1/auth/login", json={}).status_code for _ in range(3)]
    assert statuses == [422, 422, 422]

    blocked = client.post("/api/v1/auth/login", json={})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(blocked.headers["retry-after"]) <= 60

    # register and refresh share the same "auth" bucket.
    assert client.post("/api/v1/auth/register", json={}).status_code == 429
    refresh = client.post("/api/v1/auth/refresh", headers={"Origin": ALLOWED_ORIGIN})
    assert refresh.status_code == 429


def test_auth_rate_limit_does_not_apply_to_other_endpoints() -> None:
    client = TestClient(create_app(make_settings(rate_limit_auth_per_minute=1)))
    for _ in range(3):
        assert client.get(ME).status_code == 401  # never 429


def test_general_rate_limit_applies_to_every_endpoint() -> None:
    client = TestClient(create_app(make_settings(rate_limit_default_per_minute=3)))
    assert [client.get(ME).status_code for _ in range(3)] == [401, 401, 401]
    blocked = client.get(ME)
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"]
    assert client.get("/api/v1/health").status_code == 429  # same per-IP bucket


def test_spoofed_forwarded_for_does_not_escape_the_limit() -> None:
    # Default: no trusted proxies, so the header is ignored completely.
    client = TestClient(create_app(make_settings(rate_limit_auth_per_minute=2)))
    statuses = [
        client.post(
            "/api/v1/auth/login", json={}, headers={"X-Forwarded-For": f"198.51.100.{i}"}
        ).status_code
        for i in range(3)
    ]
    assert statuses == [422, 422, 429]


def test_trusted_proxy_forwarded_for_separates_clients() -> None:
    app = create_app(make_settings(rate_limit_auth_per_minute=1, trusted_proxy_ips="127.0.0.1"))
    proxy = TestClient(app, client=("127.0.0.1", 50000))  # requests arrive via the proxy

    def attempt(forwarded_for: str) -> int:
        return proxy.post(
            "/api/v1/auth/login", json={}, headers={"X-Forwarded-For": forwarded_for}
        ).status_code

    assert attempt("198.51.100.1") == 422
    assert attempt("198.51.100.1") == 429  # same real client: limited
    assert attempt("198.51.100.2") == 422  # a different client has its own bucket
    # A forged left-hand entry does not change the resolved (rightmost) client.
    assert attempt("1.2.3.4, 198.51.100.1") == 429


# ------------------------------------------------------------------ OpenAPI
def test_openapi_documents_auth_endpoints_and_bearer_scheme(client: TestClient) -> None:
    spec = client.get("/api/v1/openapi.json").json()
    for path in ("register", "login", "refresh", "logout", "me"):
        assert f"/api/v1/auth/{path}" in spec["paths"]
    assert spec["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    login_response = spec["components"]["schemas"]["TokenResponse"]["properties"]
    assert "refresh_token" not in login_response  # only ever in the cookie
