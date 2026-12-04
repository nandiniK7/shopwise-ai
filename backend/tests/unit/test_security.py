"""Tests for app.core.security: Argon2id passwords, JWT access tokens, refresh tokens."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from argon2 import PasswordHasher

from app.core import security

# 64+ bytes, so even the HS512 test below uses a key of recommended length.
SECRET = "unit-test-secret-key-that-is-long-enough-for-every-hmac-variant-0123"
OTHER_SECRET = "a-completely-different-secret-key-456789000"
ALGORITHM = "HS256"
TTL = timedelta(minutes=15)


def make_token(user_id: uuid.UUID | None = None, **kwargs: object) -> str:
    values: dict = {"secret_key": SECRET, "algorithm": ALGORITHM, "ttl": TTL}
    values.update(kwargs)
    return security.create_access_token(user_id or uuid.uuid4(), **values)


def decode(token: str, secret: str = SECRET) -> security.AccessTokenClaims:
    return security.decode_access_token(token, secret_key=secret, algorithm=ALGORITHM)


def b64url(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


# ------------------------------------------------------------------ passwords
def test_password_hash_is_argon2id_and_not_the_password() -> None:
    hashed = security.hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")
    assert "correct horse battery" not in hashed


def test_same_password_hashes_differently_each_time() -> None:
    # A random salt per hash: identical passwords are not identifiable in the DB.
    assert security.hash_password("same-password-1") != security.hash_password("same-password-1")


def test_verify_password_accepts_correct_and_rejects_wrong() -> None:
    hashed = security.hash_password("correct horse battery")
    assert security.verify_password(hashed, "correct horse battery")
    assert not security.verify_password(hashed, "correct horse batterY")
    assert not security.verify_password(hashed, "correct horse battery ")
    assert not security.verify_password(hashed, "")


def test_verify_password_returns_false_for_corrupt_hash() -> None:
    assert not security.verify_password("not-a-hash", "whatever")
    assert not security.verify_password("$argon2id$v=19$m=1,t=1,p=1$broken", "whatever")


def test_unicode_and_long_passwords_are_fully_significant() -> None:
    # Unlike bcrypt, Argon2 has no 72-byte truncation: a change at the end matters.
    password = "पासवर्ड-" + "x" * 120
    hashed = security.hash_password(password)
    assert security.verify_password(hashed, password)
    assert not security.verify_password(hashed, password[:-1] + "y")


def test_fresh_hashes_do_not_need_rehash_but_weaker_ones_do() -> None:
    assert not security.password_needs_rehash(security.hash_password("pw-1234567890"))
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("pw-1234567890")
    assert security.password_needs_rehash(weak)


def test_burn_password_verification_time_does_not_raise() -> None:
    security.burn_password_verification_time("anything at all")


# ------------------------------------------------------------------ access tokens
def test_access_token_round_trip() -> None:
    user_id = uuid.uuid4()
    now = datetime.now(UTC).replace(microsecond=0)
    claims = decode(make_token(user_id, now=now))
    assert claims.user_id == user_id
    assert claims.issued_at == now
    assert claims.expires_at == now + TTL
    assert len(claims.token_id) == 32


def test_access_token_payload_contains_only_the_specified_claims() -> None:
    payload = jwt.decode(make_token(), SECRET, algorithms=[ALGORITHM])
    assert set(payload) == {"sub", "iat", "exp", "type", "jti"}
    assert payload["type"] == "access"
    assert payload["exp"] - payload["iat"] == 15 * 60


def test_each_access_token_has_a_unique_id() -> None:
    user_id = uuid.uuid4()
    assert decode(make_token(user_id)).token_id != decode(make_token(user_id)).token_id


def test_expired_access_token_is_rejected() -> None:
    issued = datetime.now(UTC) - timedelta(minutes=16)
    with pytest.raises(security.InvalidAccessTokenError, match="ExpiredSignature"):
        decode(make_token(now=issued))


def test_access_token_signed_with_another_key_is_rejected() -> None:
    with pytest.raises(security.InvalidAccessTokenError):
        decode(make_token(secret_key=OTHER_SECRET))


def test_tampered_payload_is_rejected() -> None:
    header, _, signature = make_token().split(".")
    forged_payload = b64url(
        {
            "sub": str(uuid.uuid4()),  # someone else's id
            "iat": 1,
            "exp": 9_999_999_999,
            "type": "access",
            "jti": "x",
        }
    )
    with pytest.raises(security.InvalidAccessTokenError):
        decode(f"{header}.{forged_payload}.{signature}")


def test_tampered_signature_is_rejected() -> None:
    token = make_token()
    flipped = token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]
    with pytest.raises(security.InvalidAccessTokenError):
        decode(flipped)


def test_unsigned_alg_none_token_is_rejected() -> None:
    payload = {
        "sub": str(uuid.uuid4()),
        "iat": int(datetime.now(UTC).timestamp()),
        "exp": int((datetime.now(UTC) + TTL).timestamp()),
        "type": "access",
        "jti": "x",
    }
    token = f"{b64url({'alg': 'none', 'typ': 'JWT'})}.{b64url(payload)}."
    with pytest.raises(security.InvalidAccessTokenError):
        decode(token)


def test_token_with_a_different_hmac_algorithm_is_rejected() -> None:
    # Same key, but HS512: the server's allow-list, not the token header, decides.
    with pytest.raises(security.InvalidAccessTokenError):
        decode(make_token(algorithm="HS512"))


@pytest.mark.parametrize("missing", ["sub", "iat", "exp", "type", "jti"])
def test_token_missing_a_required_claim_is_rejected(missing: str) -> None:
    now = datetime.now(UTC)
    payload = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + TTL,
        "type": "access",
        "jti": "abc",
    }
    del payload[missing]
    with pytest.raises(security.InvalidAccessTokenError):
        decode(jwt.encode(payload, SECRET, algorithm=ALGORITHM))


@pytest.mark.parametrize(
    ("claim", "value"), [("type", "refresh"), ("sub", "not-a-uuid"), ("sub", "")]
)
def test_token_with_wrong_type_or_malformed_subject_is_rejected(claim: str, value: str) -> None:
    now = datetime.now(UTC)
    payload = {"sub": str(uuid.uuid4()), "iat": now, "exp": now + TTL, "type": "access", "jti": "a"}
    payload[claim] = value
    with pytest.raises(security.InvalidAccessTokenError):
        decode(jwt.encode(payload, SECRET, algorithm=ALGORITHM))


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer x", "...."])
def test_garbage_tokens_are_rejected(garbage: str) -> None:
    with pytest.raises(security.InvalidAccessTokenError):
        decode(garbage)


# ------------------------------------------------------------------ refresh tokens
def test_refresh_tokens_are_long_random_and_url_safe() -> None:
    tokens = {security.generate_refresh_token() for _ in range(200)}
    assert len(tokens) == 200  # no collisions
    for token in tokens:
        assert len(token) == 43  # 32 bytes -> 43 base64url characters (256 bits)
        assert re.fullmatch(r"[A-Za-z0-9_-]+", token)


def test_refresh_token_hash_is_sha256_hex() -> None:
    token = security.generate_refresh_token()
    digest = security.hash_refresh_token(token)
    assert digest == hashlib.sha256(token.encode()).hexdigest()
    assert len(digest) == 64
    assert token not in digest
    assert security.hash_refresh_token(token) == digest  # deterministic: indexable


@pytest.mark.parametrize(
    ("token", "plausible"),
    [(None, False), ("", False), ("x" * 129, False), ("x", True), ("x" * 128, True)],
)
def test_refresh_token_plausibility(token: str | None, plausible: bool) -> None:
    assert security.is_plausible_refresh_token(token) is plausible


def test_utcnow_is_timezone_aware() -> None:
    assert security.utcnow().tzinfo is UTC
