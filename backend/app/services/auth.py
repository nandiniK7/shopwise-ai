"""Authentication use cases (docs/architecture.md §6.2, ADR-008).

The service owns the transaction: it commits on success. On an exception the
request's session is closed without a commit, which rolls everything back,
except where a commit *before* raising is deliberate (revoking a stolen token
family must persist even though the request fails).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    UnauthenticatedError,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.refresh_tokens import RefreshTokenRepository
from app.repositories.users import UserRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AuthSession:
    """Everything the API layer needs to answer a successful login or refresh."""

    user: User
    access_token: str
    access_token_expires_in: int  # seconds
    refresh_token: str  # raw value: goes into the cookie, never into the database
    refresh_token_expires_at: datetime


class AuthService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        *,
        clock: Callable[[], datetime] = security.utcnow,
    ) -> None:
        self._session = session
        self._settings = settings
        self._clock = clock
        self._users = UserRepository(session)
        self._tokens = RefreshTokenRepository(session)

    # ------------------------------------------------------------------ register
    def register(self, *, email: str, password: str, display_name: str | None) -> User:
        """Create an account. ``email`` must already be normalized."""
        if self._users.get_by_email(email) is not None:
            raise ConflictError("An account with this email already exists.")

        user = User(
            email=email,
            password_hash=security.hash_password(password),
            display_name=display_name,
        )
        try:
            self._users.add(user)
            self._session.commit()
        except IntegrityError:
            # Two simultaneous registrations for one email: the unique constraint
            # lets exactly one win; report the loser as a conflict, not a 500.
            self._session.rollback()
            if self._users.get_by_email(email) is not None:
                raise ConflictError("An account with this email already exists.") from None
            raise
        logger.info("user registered", extra={"user_id": str(user.id)})
        return user

    # ------------------------------------------------------------------ login
    def login(self, *, email: str, password: str) -> AuthSession:
        user = self._users.get_by_email(email)
        if user is None:
            # Same work and same error as a wrong password: no email enumeration.
            security.burn_password_verification_time(password)
            logger.info("login failed", extra={"reason": "invalid_credentials"})
            raise InvalidCredentialsError()
        if not security.verify_password(user.password_hash, password):
            logger.info("login failed", extra={"reason": "invalid_credentials"})
            raise InvalidCredentialsError()
        # Checked only after the password, so it reveals nothing to a guesser.
        if not user.is_active:
            logger.info("login refused", extra={"reason": "inactive", "user_id": str(user.id)})
            raise ForbiddenError("This account is disabled.")

        if security.password_needs_rehash(user.password_hash):
            # Hashing parameters were raised since this hash was made: upgrade it
            # now, while we briefly know the plaintext.
            user.password_hash = security.hash_password(password)

        auth_session, _ = self._start_session(user, family_id=uuid.uuid4())
        self._session.commit()
        logger.info("login succeeded", extra={"user_id": str(user.id)})
        return auth_session

    # ------------------------------------------------------------------ refresh
    def refresh(self, raw_token: str | None) -> AuthSession:
        """Rotate a refresh token: revoke it and issue its successor."""
        if raw_token is None or not security.is_plausible_refresh_token(raw_token):
            raise InvalidRefreshTokenError()
        now = self._clock()
        current = self._tokens.get_by_hash_for_update(security.hash_refresh_token(raw_token))
        if current is None:
            raise InvalidRefreshTokenError()

        if current.revoked_at is not None:
            # A token that was already rotated or logged out is being replayed:
            # someone holds a copy. Kill every token in the family, including the
            # legitimate holder's newest one, which forces a fresh login.
            revoked = self._tokens.revoke_family(current.family_id, now=now)
            self._session.commit()
            logger.warning(
                "refresh token reuse detected; family revoked",
                extra={
                    "user_id": str(current.user_id),
                    "family_id": str(current.family_id),
                    "revoked_count": revoked,
                },
            )
            raise InvalidRefreshTokenError()

        if current.expires_at <= now:
            raise InvalidRefreshTokenError()

        user = self._users.get(current.user_id)
        if user is None or not user.is_active:
            self._tokens.revoke_family(current.family_id, now=now)
            self._session.commit()
            raise InvalidRefreshTokenError()

        auth_session, replacement = self._start_session(user, family_id=current.family_id, now=now)
        current.revoked_at = now
        current.replaced_by_id = replacement.id
        self._session.commit()
        return auth_session

    # ------------------------------------------------------------------ logout
    def logout(self, raw_token: str | None) -> None:
        """Revoke the session's whole token family. Idempotent: unknown, expired
        or already-revoked tokens are silently accepted."""
        if raw_token is None or not security.is_plausible_refresh_token(raw_token):
            return
        current = self._tokens.get_by_hash_for_update(security.hash_refresh_token(raw_token))
        if current is None:
            return
        self._tokens.revoke_family(current.family_id, now=self._clock())
        self._session.commit()
        logger.info("logout", extra={"user_id": str(current.user_id)})

    # ------------------------------------------------------------------ access tokens
    def authenticate(self, access_token: str) -> User:
        """Resolve a bearer token to an active user, or raise 401."""
        try:
            claims = security.decode_access_token(
                access_token,
                secret_key=self._settings.jwt_secret_key.get_secret_value(),
                algorithm=self._settings.jwt_algorithm,
            )
        except security.InvalidAccessTokenError:
            raise UnauthenticatedError("The access token is invalid or has expired.") from None
        user = self._users.get(claims.user_id)
        if user is None or not user.is_active:
            # Deleted or disabled since the token was issued.
            raise UnauthenticatedError("The access token is invalid or has expired.")
        return user

    # ------------------------------------------------------------------ helpers
    def _start_session(
        self, user: User, *, family_id: uuid.UUID, now: datetime | None = None
    ) -> tuple[AuthSession, RefreshToken]:
        """Issue an access token and a new refresh token (row added, not committed)."""
        now = now or self._clock()
        access_ttl = timedelta(minutes=self._settings.access_token_ttl_minutes)
        access_token = security.create_access_token(
            user.id,
            secret_key=self._settings.jwt_secret_key.get_secret_value(),
            algorithm=self._settings.jwt_algorithm,
            ttl=access_ttl,
            now=now,
        )
        raw_refresh = security.generate_refresh_token()
        expires_at = now + timedelta(days=self._settings.refresh_token_ttl_days)
        token = self._tokens.add(
            RefreshToken(
                id=uuid.uuid4(),
                user_id=user.id,
                token_hash=security.hash_refresh_token(raw_refresh),
                family_id=family_id,
                expires_at=expires_at,
            )
        )
        return AuthSession(
            user=user,
            access_token=access_token,
            access_token_expires_in=int(access_ttl.total_seconds()),
            refresh_token=raw_refresh,
            refresh_token_expires_at=expires_at,
        ), token
