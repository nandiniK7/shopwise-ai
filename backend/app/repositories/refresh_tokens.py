"""Queries for ``refresh_tokens``."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_hash_for_update(self, token_hash: str) -> RefreshToken | None:
        """Look up a token and lock its row until the transaction ends.

        The lock serialises concurrent refreshes of the same token: the second
        request waits, then sees ``revoked_at`` set by the first, instead of both
        rotating the same token and forking the family.
        """
        statement = (
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        )
        return self._session.scalars(statement).one_or_none()

    def add(self, token: RefreshToken) -> RefreshToken:
        self._session.add(token)
        self._session.flush()
        return token

    def revoke_family(self, family_id: uuid.UUID, *, now: datetime) -> int:
        """Revoke every still-active token in a family; return how many changed."""
        result = self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(synchronize_session="fetch")
        )
        return result.rowcount  # type: ignore[attr-defined]  # CursorResult

    def delete_expired_before(self, cutoff: datetime) -> int:
        """Delete tokens whose ``expires_at`` is before ``cutoff``; return the count.

        Only *expired* rows are removed. Revoked-but-unexpired rows are kept on
        purpose: they are what lets a replayed token be recognised as reuse.
        """
        result = self._session.execute(
            delete(RefreshToken)
            .where(RefreshToken.expires_at < cutoff)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount  # type: ignore[attr-defined]  # CursorResult
