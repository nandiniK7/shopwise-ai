"""End-to-end authentication against the real PostgreSQL test database (ADR-021).

Covers the Sprint 2 acceptance criteria (docs/development-roadmap.md):
* passwords and refresh tokens are never stored or logged in plaintext;
* wrong password and unknown email return identical 401 bodies;
* reusing a rotated refresh token revokes the family, including the newest token;
* expired and tampered tokens are rejected.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import RefreshToken, User
from app.repositories.users import UserRepository
from tests.helpers import (
    ALLOWED_ORIGIN,
    DEFAULT_PASSWORD,
    REFRESH_COOKIE,
    auth_headers,
    login,
    register_user,
)

pytestmark = pytest.mark.db

ORIGIN = {"Origin": ALLOWED_ORIGIN}


def refresh(client: TestClient):  # type: ignore[no-untyped-def]
    return client.post("/api/v1/auth/refresh", headers=ORIGIN)


def refresh_with(client: TestClient, token: str):  # type: ignore[no-untyped-def]
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE, token, path="/api/v1/auth")
    return refresh(client)


def cookie_value(response) -> str:  # type: ignore[no-untyped-def]
    return response.cookies[REFRESH_COOKIE]


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def tokens_in_db(session: Session) -> list[RefreshToken]:
    session.expire_all()
    return list(session.scalars(select(RefreshToken).order_by(RefreshToken.created_at)))


# ------------------------------------------------------------------ register
def test_register_creates_user_with_argon2id_hash(
    db_client: TestClient, db_session: Session
) -> None:
    response = db_client.post(
        "/api/v1/auth/register",
        json={"email": "  Asha@Example.COM ", "password": DEFAULT_PASSWORD, "display_name": "Asha"},
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "display_name", "created_at"}
    assert body["email"] == "asha@example.com"
    assert body["display_name"] == "Asha"
    assert "password" not in response.text
    assert "set-cookie" not in response.headers  # register does not log in

    user = db_session.scalars(select(User)).one()
    assert str(user.id) == body["id"]
    assert user.is_active
    assert user.password_hash.startswith("$argon2id$")
    assert DEFAULT_PASSWORD not in user.password_hash


def test_plaintext_password_is_nowhere_in_the_database_or_logs(
    # capsys first: the app's log handler must bind to the captured stdout.
    capsys: pytest.CaptureFixture[str],
    db_client: TestClient,
    db_session: Session,
) -> None:
    password = "Very-Distinctive-Pa55phrase"
    email = register_user(db_client, password=password)["email"]
    session_cookie = cookie_value(login(db_client, email, password))
    db_client.get("/api/v1/auth/me")
    refresh(db_client)

    # Every column of every row, as text: the secrets must appear nowhere.
    rows = [
        *db_session.execute(text("SELECT * FROM users")).all(),
        *db_session.execute(text("SELECT * FROM refresh_tokens")).all(),
    ]
    everything = " ".join(str(tuple(row)) for row in rows)
    assert password not in everything
    assert session_cookie not in everything

    logs = capsys.readouterr().out
    assert password not in logs
    assert session_cookie not in logs


def test_duplicate_email_is_409_regardless_of_case(db_client: TestClient) -> None:
    register_user(db_client, email="dup@example.com")
    response = db_client.post(
        "/api/v1/auth/register",
        json={"email": " DUP@example.com", "password": DEFAULT_PASSWORD},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_simultaneous_duplicate_registration_is_409_not_500(
    db_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two sign-ups racing for one email both pass the "already exists?" check;
    the unique constraint must stop the second, and the API must say 409."""
    register_user(db_client, email="race@example.com")
    original = UserRepository.get_by_email
    calls = 0

    def first_lookup_misses(self: UserRepository, email: str) -> User | None:
        nonlocal calls
        calls += 1
        return None if calls == 1 else original(self, email)

    monkeypatch.setattr(UserRepository, "get_by_email", first_lookup_misses)
    response = db_client.post(
        "/api/v1/auth/register", json={"email": "race@example.com", "password": DEFAULT_PASSWORD}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_database_rejects_non_lowercase_email(db_session: Session) -> None:
    db_session.add(User(email="Mixed@Example.com", password_hash="x"))
    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        db_session.commit()


# ------------------------------------------------------------------ login
def test_login_returns_access_token_and_secure_refresh_cookie(
    db_client: TestClient, db_session: Session
) -> None:
    user = register_user(db_client, display_name="Asha")
    response = login(db_client, user["email"])
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["user"] == {"id": user["id"], "email": user["email"], "display_name": "Asha"}
    assert "refresh_token" not in body
    assert response.headers["cache-control"] == "no-store"

    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith(f"{REFRESH_COOKIE}=")
    assert "HttpOnly" in set_cookie
    assert "SameSite=strict" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    assert "Max-Age=604800" in set_cookie

    # Only the SHA-256 of the cookie is stored.
    (token,) = tokens_in_db(db_session)
    assert token.token_hash == sha256(cookie_value(response))
    assert token.revoked_at is None
    assert timedelta(days=6, hours=23) < token.expires_at - datetime.now(UTC) <= timedelta(days=7)


def test_access_token_grants_access_to_me(db_client: TestClient) -> None:
    user = register_user(db_client)
    response = db_client.get("/api/v1/auth/me", headers=auth_headers(db_client, user["email"]))
    assert response.status_code == 200
    assert response.json() == user


def test_wrong_password_and_unknown_email_are_indistinguishable(db_client: TestClient) -> None:
    email = register_user(db_client)["email"]
    wrong_password = login(db_client, email, "wrong-password-123")
    unknown_email = login(db_client, "nobody@example.com", "wrong-password-123")

    assert wrong_password.status_code == unknown_email.status_code == 401
    first, second = wrong_password.json()["error"], unknown_email.json()["error"]
    first.pop("request_id")
    second.pop("request_id")
    assert (
        first
        == second
        == {
            "code": "invalid_credentials",
            "message": "Invalid email or password.",
            "details": [],
        }
    )
    assert "set-cookie" not in wrong_password.headers


def test_login_email_is_case_insensitive(db_client: TestClient) -> None:
    register_user(db_client, email="case@example.com")
    assert login(db_client, "  CASE@Example.com ").status_code == 200


def test_disabled_account_cannot_log_in_or_use_existing_tokens(
    db_client: TestClient, db_session: Session
) -> None:
    user = register_user(db_client)
    headers = auth_headers(db_client, user["email"])
    db_session.execute(update(User).values(is_active=False))
    db_session.commit()

    response = login(db_client, user["email"])
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert db_client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert refresh(db_client).status_code == 401  # the earlier session is cut off too


def test_disabled_account_with_wrong_password_gets_invalid_credentials(
    db_client: TestClient, db_session: Session
) -> None:
    # Account status must not be revealed to someone who does not know the password.
    email = register_user(db_client)["email"]
    db_session.execute(update(User).values(is_active=False))
    db_session.commit()
    assert login(db_client, email, "wrong-password-123").json()["error"]["code"] == (
        "invalid_credentials"
    )


def test_weak_password_hash_is_upgraded_on_login(
    db_client: TestClient, db_session: Session
) -> None:
    weak_hash = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(DEFAULT_PASSWORD)
    db_session.add(User(email="legacy@example.com", password_hash=weak_hash))
    db_session.commit()

    assert login(db_client, "legacy@example.com").status_code == 200
    db_session.expire_all()
    upgraded = db_session.scalars(select(User)).one().password_hash
    assert upgraded != weak_hash
    assert "m=65536" in upgraded


# ------------------------------------------------------------------ access tokens
def test_token_for_a_deleted_user_is_rejected(db_client: TestClient, db_session: Session) -> None:
    headers = auth_headers(db_client)
    db_session.execute(delete(User))
    db_session.commit()
    assert db_client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_validly_signed_token_for_unknown_user_is_rejected(db_client: TestClient) -> None:
    settings = db_client.app.state.settings  # type: ignore[attr-defined]
    token = create_access_token(
        uuid.uuid4(),
        secret_key=settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
        ttl=timedelta(minutes=15),
    )
    response = db_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


# ------------------------------------------------------------------ refresh rotation
def test_refresh_rotates_the_token_within_the_same_family(
    db_client: TestClient, db_session: Session
) -> None:
    email = register_user(db_client)["email"]
    first_cookie = cookie_value(login(db_client, email))

    response = refresh(db_client)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    second_cookie = cookie_value(response)
    assert second_cookie != first_cookie

    old, new = tokens_in_db(db_session)
    assert old.token_hash == sha256(first_cookie)
    assert new.token_hash == sha256(second_cookie)
    assert old.family_id == new.family_id
    assert old.revoked_at is not None
    assert old.replaced_by_id == new.id
    assert new.revoked_at is None

    access = response.json()["access_token"]
    me = db_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200


def test_reusing_a_rotated_token_revokes_the_whole_family(
    db_client: TestClient, db_session: Session
) -> None:
    email = register_user(db_client)["email"]
    stolen = cookie_value(login(db_client, email))
    newest = cookie_value(refresh(db_client))  # the legitimate user rotates

    replay = refresh_with(db_client, stolen)  # the attacker replays the old token
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_refresh_token"
    assert "Max-Age=0" in replay.headers["set-cookie"]

    # The legitimate user's newest token is now dead as well.
    assert refresh_with(db_client, newest).status_code == 401
    assert all(token.revoked_at is not None for token in tokens_in_db(db_session))


def test_reuse_revokes_only_that_family(db_client: TestClient, db_session: Session) -> None:
    email = register_user(db_client)["email"]
    laptop = cookie_value(login(db_client, email))
    phone = cookie_value(login(db_client, email))  # a second, independent session
    refresh_with(db_client, laptop)
    assert refresh_with(db_client, laptop).status_code == 401  # reuse on the laptop family

    assert refresh_with(db_client, phone).status_code == 200


def test_expired_refresh_token_is_rejected(db_client: TestClient, db_session: Session) -> None:
    email = register_user(db_client)["email"]
    cookie = cookie_value(login(db_client, email))
    db_session.execute(
        update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    db_session.commit()

    response = refresh_with(db_client, cookie)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_refresh_token"


def test_unknown_refresh_token_is_rejected(db_client: TestClient) -> None:
    assert refresh_with(db_client, "x" * 43).status_code == 401


# ------------------------------------------------------------------ logout
def test_logout_revokes_the_session_and_clears_the_cookie(
    db_client: TestClient, db_session: Session
) -> None:
    email = register_user(db_client)["email"]
    cookie = cookie_value(login(db_client, email))
    refresh_with(db_client, cookie)  # family now has two rows

    response = db_client.post("/api/v1/auth/logout", headers=ORIGIN)
    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert all(token.revoked_at is not None for token in tokens_in_db(db_session))

    # The logged-out cookie can no longer be used, and logout stays idempotent.
    assert refresh_with(db_client, cookie).status_code == 401
    assert db_client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 204


def test_logout_leaves_other_sessions_alive(db_client: TestClient) -> None:
    email = register_user(db_client)["email"]
    laptop = cookie_value(login(db_client, email))
    phone = cookie_value(login(db_client, email))

    db_client.cookies.clear()
    db_client.cookies.set(REFRESH_COOKIE, laptop, path="/api/v1/auth")
    assert db_client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 204

    assert refresh_with(db_client, phone).status_code == 200


# ------------------------------------------------------------------ data lifecycle
def test_deleting_a_user_cascades_to_refresh_tokens(
    db_client: TestClient, db_session: Session
) -> None:
    email = register_user(db_client)["email"]
    login(db_client, email)
    db_session.execute(delete(User))
    db_session.commit()
    assert tokens_in_db(db_session) == []
