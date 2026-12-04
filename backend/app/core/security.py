"""Security primitives: password hashing, access tokens, refresh tokens (ADR-008).

Pure functions with no database or HTTP knowledge, so each can be unit-tested
in isolation.

* **Passwords** are hashed with Argon2id (memory-hard, salted, parameters stored
  in the encoded hash). Passwords are low-entropy, so the hash must be slow.
* **Access tokens** are short-lived JWTs signed with HS256. They are stateless:
  the server verifies the signature and expiry without a database lookup.
* **Refresh tokens** are 256-bit random opaque strings. Only their SHA-256 hash
  is stored. They are high-entropy, so a fast hash is safe and allows an
  indexed lookup (see docs/database-design.md §4.2).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ACCESS_TOKEN_TYPE = "access"  # noqa: S105 - a claim value, not a secret
REFRESH_TOKEN_BYTES = 32  # 256 bits of randomness
# token_urlsafe(32) yields 43 characters; anything far longer is not ours.
MAX_REFRESH_TOKEN_LENGTH = 128
_REQUIRED_CLAIMS = ["sub", "iat", "exp", "type", "jti"]

# argon2-cffi defaults follow RFC 9106's recommended low-memory profile
# (Argon2id, t=3, m=64 MiB, p=4). One hasher is shared: it is thread-safe.
_password_hasher = PasswordHasher()


def utcnow() -> datetime:
    """Current time as an aware UTC datetime (the only clock the auth code uses)."""
    return datetime.now(UTC)


# ------------------------------------------------------------------ passwords
def hash_password(password: str) -> str:
    """Return an Argon2id encoded hash (includes a random salt and the parameters)."""
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Check ``password`` against ``password_hash``. Never raises for bad input."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with weaker parameters than the current ones."""
    return _password_hasher.check_needs_rehash(password_hash)


@cache
def _dummy_password_hash() -> str:
    return _password_hasher.hash(secrets.token_urlsafe(16))


def burn_password_verification_time(password: str) -> None:
    """Spend the same work as a real verification, for unknown accounts.

    Without this, "unknown email" would answer in microseconds while "wrong
    password" takes ~50 ms, letting an attacker discover registered emails by
    timing the login endpoint.
    """
    verify_password(_dummy_password_hash(), password)


# ------------------------------------------------------------------ access tokens
class InvalidAccessTokenError(Exception):
    """The token is malformed, tampered with, expired or of the wrong type."""


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    token_id: str
    issued_at: datetime
    expires_at: datetime


def create_access_token(
    user_id: uuid.UUID,
    *,
    secret_key: str,
    algorithm: str,
    ttl: timedelta,
    now: datetime | None = None,
) -> str:
    """Sign a JWT carrying only the user id; no personal data goes into the token
    (JWT payloads are base64, readable by anyone who holds the token)."""
    issued_at = now or utcnow()
    payload = {
        "sub": str(user_id),
        "iat": issued_at,
        "exp": issued_at + ttl,
        "type": ACCESS_TOKEN_TYPE,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(token: str, *, secret_key: str, algorithm: str) -> AccessTokenClaims:
    """Verify signature, expiry and token type; raise ``InvalidAccessTokenError``.

    ``algorithms`` is an explicit allow-list: the ``alg`` header inside the token
    is attacker-controlled and must never choose how it is verified.
    """
    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[algorithm],
            options={"require": _REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError as exc:
        raise InvalidAccessTokenError(type(exc).__name__) from None

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise InvalidAccessTokenError("wrong token type")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError:
        raise InvalidAccessTokenError("malformed subject") from None
    return AccessTokenClaims(
        user_id=user_id,
        token_id=str(payload["jti"]),
        issued_at=datetime.fromtimestamp(payload["iat"], UTC),
        expires_at=datetime.fromtimestamp(payload["exp"], UTC),
    )


# ------------------------------------------------------------------ refresh tokens
def generate_refresh_token() -> str:
    """A new opaque refresh token from the OS CSPRNG (``secrets``, never ``random``)."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    """SHA-256 hex digest: what the database stores instead of the token itself."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_plausible_refresh_token(token: str | None) -> bool:
    """Cheap sanity check before touching the database."""
    return token is not None and 0 < len(token) <= MAX_REFRESH_TOKEN_LENGTH
