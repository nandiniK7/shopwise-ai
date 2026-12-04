"""Expired refresh-token cleanup against real PostgreSQL."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_refresh_token
from app.maintenance import purge_expired_refresh_tokens
from app.models import RefreshToken, User

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


def add_token(session: Session, user: User, *, expires_at: datetime, revoked: bool) -> uuid.UUID:
    token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_refresh_token(uuid.uuid4().hex),
        family_id=uuid.uuid4(),
        expires_at=expires_at,
        revoked_at=NOW if revoked else None,
    )
    session.add(token)
    return token.id


def test_purge_deletes_only_tokens_expired_before_the_grace_cutoff(db_session: Session) -> None:
    user = User(email="purge@example.com", password_hash="x")
    db_session.add(user)
    db_session.flush()
    old = add_token(db_session, user, expires_at=NOW - timedelta(days=3), revoked=False)
    old_revoked = add_token(db_session, user, expires_at=NOW - timedelta(days=2), revoked=True)
    in_grace = add_token(db_session, user, expires_at=NOW - timedelta(hours=1), revoked=False)
    live_revoked = add_token(db_session, user, expires_at=NOW + timedelta(days=5), revoked=True)
    live = add_token(db_session, user, expires_at=NOW + timedelta(days=7), revoked=False)
    db_session.commit()

    grace = timedelta(days=1)
    assert purge_expired_refresh_tokens(db_session, now=NOW, grace=grace, dry_run=True) == 2
    assert purge_expired_refresh_tokens(db_session, now=NOW, grace=grace) == 2

    remaining = set(db_session.scalars(select(RefreshToken.id)))
    # Revoked-but-unexpired rows survive: they are what detects token reuse.
    assert remaining == {in_grace, live_revoked, live}
    assert {old, old_revoked}.isdisjoint(remaining)
    # Idempotent: a second run has nothing left to delete.
    assert purge_expired_refresh_tokens(db_session, now=NOW, grace=grace) == 0
