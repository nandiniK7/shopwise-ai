"""Comparison and budget use cases (docs/architecture.md §7.2-7.5).

Loads everything a comparison needs in a fixed number of queries, independent
of the list's length (items, their matches with products, all offers of those
products with providers, providers), then hands plain values to the pure
``app.domain.comparison`` module. Nothing here writes to the database except
``set_budget``; comparisons never change a user's selection.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.domain.comparison import (
    ItemComparison,
    ItemNeed,
    ListComparison,
    OfferOption,
    compare_item,
    compare_list,
)
from app.domain.matching import ALGORITHM_VERSION, MANUAL_VERSION
from app.domain.money import Money
from app.domain.units import NormalizedQuantity, UnitError, normalize_quantity
from app.models.catalogue import Product, ProductMatch, ProductOffer
from app.models.shopping_list import ShoppingList, ShoppingListItem
from app.repositories.catalogue import CatalogueRepository
from app.repositories.matches import ProductMatchRepository
from app.repositories.shopping_lists import ShoppingListItemRepository, ShoppingListRepository
from app.schemas.lists import ListUpdate
from app.services.lists import ITEM_NOT_FOUND, LIST_NOT_FOUND, ListService

# A product matched by several routes keeps its strongest kind of match.
_MATCH_PRECEDENCE = {"manual": 0, "exact": 1, "alternative": 2}


@dataclass(frozen=True, slots=True)
class ListComparisonResult:
    shopping_list: ShoppingList
    items: Sequence[ShoppingListItem]
    comparison: ListComparison
    offers: dict[uuid.UUID, ProductOffer]  # every offer that appears, for presentation


@dataclass(frozen=True, slots=True)
class ItemComparisonResult:
    item: ShoppingListItem
    comparison: ItemComparison
    offers: dict[uuid.UUID, ProductOffer]


def requested_quantity(item: ShoppingListItem) -> NormalizedQuantity | None:
    if item.requested_quantity is None or item.requested_unit is None:
        return None
    try:
        return normalize_quantity(item.requested_quantity, item.requested_unit)
    except UnitError:
        return None  # cannot be normalised reliably: treated as "no quantity"


def pack_quantity(product: Product) -> NormalizedQuantity | None:
    try:
        return normalize_quantity(
            product.package_quantity, product.package_unit, product.pack_count
        )
    except UnitError:
        return None  # an unusable pack size makes the offer invalid, never guessed


def _need(item: ShoppingListItem) -> ItemNeed:
    return ItemNeed(
        item_id=item.id,
        name=item.normalized_name,
        requested=requested_quantity(item),
        is_completed=item.is_completed,
        selected_offer_id=item.selected_offer_id,
    )


class ComparisonService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._lists = ShoppingListRepository(session)
        self._items = ShoppingListItemRepository(session)
        self._matches = ProductMatchRepository(session)
        self._catalogue = CatalogueRepository(session)

    # ------------------------------------------------------------------ queries
    def compare_list(
        self, owner_id: uuid.UUID, list_id: uuid.UUID, *, include_alternatives: bool = False
    ) -> ListComparisonResult:
        shopping_list = self._lists.get(list_id, owner_id)
        if shopping_list is None:
            raise NotFoundError(LIST_NOT_FOUND)
        items = self._items.for_list(shopping_list.id)
        options, offers = self._options(items)
        providers = [(p.code, p.display_name) for p in self._catalogue.providers()]
        comparison = compare_list(
            [_need(item) for item in items],
            options,
            providers,
            Money.of(shopping_list.budget) if shopping_list.budget is not None else None,
            include_alternatives=include_alternatives,
        )
        return ListComparisonResult(shopping_list, items, comparison, offers)

    def compare_item(
        self, owner_id: uuid.UUID, item_id: uuid.UUID, *, include_alternatives: bool = False
    ) -> ItemComparisonResult:
        found = self._items.get(item_id, owner_id, lock=False)
        if found is None:
            raise NotFoundError(ITEM_NOT_FOUND)
        item = found[0]
        options, offers = self._options([item])
        comparison = compare_item(
            _need(item), options.get(item.id, ()), include_alternatives=include_alternatives
        )
        return ItemComparisonResult(item, comparison, offers)

    def budget(self, owner_id: uuid.UUID, list_id: uuid.UUID) -> ListComparisonResult:
        """The budget needs the full comparison (plan total, best complete basket)."""
        return self.compare_list(owner_id, list_id)

    # ------------------------------------------------------------------ commands
    def set_budget(
        self, owner_id: uuid.UUID, list_id: uuid.UUID, budget: Decimal | None
    ) -> ListComparisonResult:
        # Same validation, locking and ownership rules as PATCH /lists/{id}.
        ListService(self._session).update_list(owner_id, list_id, ListUpdate(budget=budget))
        return self.compare_list(owner_id, list_id)

    # ------------------------------------------------------------------ loading
    def _options(
        self, items: Sequence[ShoppingListItem]
    ) -> tuple[dict[uuid.UUID, list[OfferOption]], dict[uuid.UUID, ProductOffer]]:
        """Every offer of every product matched to ``items`` (3 queries in total)."""
        matches = self._matches.for_items(
            [item.id for item in items], [ALGORITHM_VERSION, MANUAL_VERSION]
        )
        best: dict[uuid.UUID, dict[uuid.UUID, ProductMatch]] = {}
        for match in matches:
            per_item = best.setdefault(match.shopping_list_item_id, {})
            current = per_item.get(match.product_id)
            if current is None or (
                _MATCH_PRECEDENCE[match.match_type] < _MATCH_PRECEDENCE[current.match_type]
            ):
                per_item[match.product_id] = match
        product_ids = list({m.product_id for per_item in best.values() for m in per_item.values()})
        offers_by_product = self._catalogue.offers_for_products(product_ids)

        options: dict[uuid.UUID, list[OfferOption]] = {}
        offers: dict[uuid.UUID, ProductOffer] = {}
        for item_id, per_item in best.items():
            item_options = options.setdefault(item_id, [])
            for product_id, match in per_item.items():
                product = match.product
                pack = pack_quantity(product)
                for offer in offers_by_product.get(product_id, []):
                    offers[offer.id] = offer
                    item_options.append(
                        OfferOption(
                            offer_id=offer.id,
                            product_id=product.id,
                            product_name=product.name,
                            provider_code=offer.provider.code,
                            provider_name=offer.provider.display_name,
                            price=Money.of(offer.price, offer.currency),
                            availability=offer.availability,
                            pack=pack,
                            match_type=match.match_type,
                            match_score=match.score,
                        )
                    )
        return options, offers
