"""Queries for ``users``."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        """``email`` must already be normalized (trimmed, lower-cased)."""
        return self._session.scalars(select(User).where(User.email == email)).one_or_none()

    def add(self, user: User) -> User:
        self._session.add(user)
        self._session.flush()  # surface unique violations here, inside the service
        return user
