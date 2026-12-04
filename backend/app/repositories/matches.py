"""Stored ``product_matches`` rows.

Callers have already resolved the item through the owner-scoped
``ShoppingListItemRepository``; these methods take item IDs that are known to
belong to the caller.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.catalogue import ProductMatch, ProductOffer


class ProductMatchRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def for_items(
        self, item_ids: Sequence[uuid.UUID], versions: Sequence[str]
    ) -> Sequence[ProductMatch]:
        if not item_ids:
            return []
        return (
            self._session.scalars(
                select(ProductMatch)
                .where(
                    ProductMatch.shopping_list_item_id.in_(list(item_ids)),
                    ProductMatch.algorithm_version.in_(list(versions)),
                )
                .order_by(
                    ProductMatch.shopping_list_item_id,
                    ProductMatch.algorithm_version,
                    ProductMatch.rank,
                )
            )
            .unique()
            .all()
        )

    def replace(self, item_id: uuid.UUID, version: str, rows: Sequence[ProductMatch]) -> None:
        """Delete the item's rows for ``version`` and insert ``rows`` (same transaction)."""
        self._session.execute(
            delete(ProductMatch)
            .where(
                ProductMatch.shopping_list_item_id == item_id,
                ProductMatch.algorithm_version == version,
            )
            .execution_options(synchronize_session=False)
        )
        self._session.add_all(rows)
        self._session.flush()

    def delete_for_item(self, item_id: uuid.UUID) -> None:
        """All versions, including manual picks (the requirement changed)."""
        self._session.execute(
            delete(ProductMatch)
            .where(ProductMatch.shopping_list_item_id == item_id)
            .execution_options(synchronize_session=False)
        )

    def offer_matches_item(self, item_id: uuid.UUID, offer_id: uuid.UUID) -> bool:
        """True when the offer's product is among the item's stored matches."""
        found = self._session.scalar(
            select(ProductOffer.id)
            .join(ProductMatch, ProductMatch.product_id == ProductOffer.product_id)
            .where(ProductOffer.id == offer_id, ProductMatch.shopping_list_item_id == item_id)
            .limit(1)
        )
        return found is not None
