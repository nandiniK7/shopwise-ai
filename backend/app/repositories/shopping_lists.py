"""Queries for shopping lists and their items.

Ownership is enforced HERE (docs/database-design.md §6): every method that
reaches a list or an item takes ``owner_id`` and filters by it, so a row owned
by someone else is indistinguishable from a row that does not exist. Services
turn "not found" into a 404, which is what the API returns for both cases.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.shopping_list import ShoppingList, ShoppingListItem


class ShoppingListRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, shopping_list: ShoppingList) -> ShoppingList:
        self._session.add(shopping_list)
        self._session.flush()
        return shopping_list

    def get(
        self, list_id: uuid.UUID, owner_id: uuid.UUID, *, for_update: bool = False
    ) -> ShoppingList | None:
        """The list if it exists AND belongs to ``owner_id``.

        ``for_update`` locks the row until commit: item writes take this lock so
        concurrent reorders/additions on one list cannot interleave.
        """
        statement = select(ShoppingList).where(
            ShoppingList.id == list_id, ShoppingList.user_id == owner_id
        )
        if for_update:
            statement = statement.with_for_update()
        return self._session.scalars(statement).one_or_none()

    def page(
        self, owner_id: uuid.UUID, *, limit: int, offset: int
    ) -> tuple[list[tuple[ShoppingList, int, int]], int]:
        """The owner's lists, most recently updated first, with item counts."""
        counts = (
            select(
                ShoppingListItem.shopping_list_id.label("list_id"),
                func.count().label("items"),
                func.count().filter(ShoppingListItem.is_completed).label("completed"),
            )
            .group_by(ShoppingListItem.shopping_list_id)
            .subquery()
        )
        statement = (
            select(
                ShoppingList,
                func.coalesce(counts.c["items"], 0),
                func.coalesce(counts.c.completed, 0),
            )
            .outerjoin(counts, counts.c.list_id == ShoppingList.id)
            .where(ShoppingList.user_id == owner_id)
            # id as a tie-breaker keeps pages stable when timestamps are equal.
            .order_by(ShoppingList.updated_at.desc(), ShoppingList.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = [(row[0], int(row[1]), int(row[2])) for row in self._session.execute(statement)]
        total = self._session.scalar(
            select(func.count()).select_from(ShoppingList).where(ShoppingList.user_id == owner_id)
        )
        return rows, int(total or 0)

    def counts(self, list_id: uuid.UUID) -> tuple[int, int]:
        """(item_count, completed_count) for a list the caller already owns."""
        row = self._session.execute(
            select(
                func.count(ShoppingListItem.id),
                func.count(ShoppingListItem.id).filter(ShoppingListItem.is_completed),
            ).where(ShoppingListItem.shopping_list_id == list_id)
        ).one()
        return int(row[0]), int(row[1])

    def delete(self, list_id: uuid.UUID, owner_id: uuid.UUID) -> bool:
        """Delete an owned list; the database cascades to its items. True if deleted."""
        result = self._session.execute(
            delete(ShoppingList)
            .where(ShoppingList.id == list_id, ShoppingList.user_id == owner_id)
            .execution_options(synchronize_session=False)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult


class ShoppingListItemRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(
        self, item_id: uuid.UUID, owner_id: uuid.UUID, *, lock: bool = True
    ) -> tuple[ShoppingListItem, ShoppingList] | None:
        """The item and its list, if the item's list belongs to ``owner_id``.

        By default the list row is locked (FOR UPDATE OF shopping_lists) so
        position changes on the same list are serialised; read-only callers pass
        ``lock=False``.
        """
        statement = (
            select(ShoppingListItem, ShoppingList)
            .join(ShoppingList, ShoppingList.id == ShoppingListItem.shopping_list_id)
            .where(ShoppingListItem.id == item_id, ShoppingList.user_id == owner_id)
        )
        if lock:
            statement = statement.with_for_update(of=ShoppingList)
        row = self._session.execute(statement).one_or_none()
        return (row[0], row[1]) if row else None

    def for_list(self, list_id: uuid.UUID) -> Sequence[ShoppingListItem]:
        """Items of a list the caller already owns, in display order."""
        return self._session.scalars(
            select(ShoppingListItem)
            .where(ShoppingListItem.shopping_list_id == list_id)
            .order_by(ShoppingListItem.position, ShoppingListItem.created_at, ShoppingListItem.id)
        ).all()

    def add_all(self, items: Sequence[ShoppingListItem]) -> None:
        self._session.add_all(items)
        self._session.flush()

    def delete(self, item: ShoppingListItem) -> None:
        self._session.delete(item)
        self._session.flush()
