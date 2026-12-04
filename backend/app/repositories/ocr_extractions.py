"""Queries for ``ocr_extractions``. Every read is scoped to the owner."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ocr_extraction import OcrExtraction
from app.models.shopping_list import ShoppingList


class OcrExtractionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, extraction: OcrExtraction) -> OcrExtraction:
        self._session.add(extraction)
        self._session.flush()
        return extraction

    def get(self, extraction_id: uuid.UUID, owner_id: uuid.UUID) -> OcrExtraction | None:
        return self._session.scalars(
            select(OcrExtraction).where(
                OcrExtraction.id == extraction_id, OcrExtraction.user_id == owner_id
            )
        ).one_or_none()

    def page(
        self,
        owner_id: uuid.UUID,
        *,
        limit: int,
        offset: int,
        shopping_list_id: uuid.UUID | None = None,
    ) -> tuple[list[tuple[OcrExtraction, str | None]], int]:
        """Newest first, with the linked list's name (if the list still exists)."""
        conditions = [OcrExtraction.user_id == owner_id]
        if shopping_list_id is not None:
            conditions.append(OcrExtraction.shopping_list_id == shopping_list_id)
        rows = self._session.execute(
            select(OcrExtraction, ShoppingList.name)
            .outerjoin(
                ShoppingList,
                # The owner check on the join is belt and braces: a list id stored on
                # an extraction always belongs to the same user.
                (ShoppingList.id == OcrExtraction.shopping_list_id)
                & (ShoppingList.user_id == owner_id),
            )
            .where(*conditions)
            .order_by(OcrExtraction.created_at.desc(), OcrExtraction.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        total = self._session.scalar(
            select(func.count()).select_from(OcrExtraction).where(*conditions)
        )
        return [(row[0], row[1]) for row in rows], int(total or 0)
