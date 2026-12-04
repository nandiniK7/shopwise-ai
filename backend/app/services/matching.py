"""Matching use cases (docs/architecture.md §6.3, §7.4; api-specification.md §9).

Flow per item: build the requirement (brand resolved through the brand alias
table, category inferred from the name) -> retrieve up to 50 candidates with
pg_trgm / full-text -> score and classify with the pure ``rules-v1`` module ->
replace the item's stored rows for that version in the same transaction.

Ownership: items and lists are always resolved through the owner-scoped
repositories first, so another user's IDs answer 404.

The user's original text (``raw_text``) and requirement are never modified
here; matching only adds rows to ``product_matches`` and records when it ran.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, UnprocessableError
from app.core.security import utcnow
from app.domain.matching import (
    ALGORITHM_VERSION,
    MANUAL_VERSION,
    MAX_CANDIDATES,
    ItemRequirement,
    MatchEvaluation,
    MatchType,
    ProductCandidate,
    evaluate,
    rank,
)
from app.domain.money import Money, unit_price
from app.domain.units import canonical_decimal, normalize_quantity
from app.models.catalogue import Category, Product, ProductMatch, ProductOffer
from app.models.shopping_list import ShoppingList, ShoppingListItem
from app.parsing import infer_category
from app.providers.seed import normalize_text
from app.repositories.catalogue import CatalogueRepository
from app.repositories.matches import ProductMatchRepository
from app.repositories.shopping_lists import ShoppingListItemRepository, ShoppingListRepository
from app.schemas.catalogue import package_label
from app.services.lists import ITEM_NOT_FOUND, LIST_NOT_FOUND

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ItemMatches:
    """Stored matches of one item, ready to be rendered."""

    item: ShoppingListItem
    exact: list[ProductMatch]
    alternatives: list[ProductMatch]
    manual: list[ProductMatch]

    @property
    def status(self) -> str:
        if self.exact:
            return "matched"
        if self.alternatives:
            return "alternatives_only"
        if self.item.matched_at is not None:
            return "unmatched"
        return "not_computed"

    @property
    def products(self) -> list[Product]:
        return [m.product for m in (*self.exact, *self.alternatives, *self.manual)]


class MatchingService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._catalogue = CatalogueRepository(session)
        self._matches = ProductMatchRepository(session)
        self._lists = ShoppingListRepository(session)
        self._items = ShoppingListItemRepository(session)
        self._categories: dict[str, Category] | None = None
        self._brand_keys: dict[str, frozenset[str]] = {}

    # ------------------------------------------------------------------ reads
    def item_matches(self, owner_id: uuid.UUID, item_id: uuid.UUID) -> ItemMatches:
        item = self._owned_item(owner_id, item_id)
        return self._load([item])[0]

    def list_matches(self, owner_id: uuid.UUID, list_id: uuid.UUID) -> list[ItemMatches]:
        shopping_list = self._owned_list(owner_id, list_id)
        return self._load(list(self._items.for_list(shopping_list.id)))

    def offers_by_product(
        self, results: Sequence[ItemMatches]
    ) -> dict[uuid.UUID, list[ProductOffer]]:
        product_ids = list({p.id for r in results for p in r.products})
        return self._catalogue.offers_for_products(product_ids)

    # ------------------------------------------------------------------ writes
    def match_item(
        self, owner_id: uuid.UUID, item_id: uuid.UUID, *, include_alternatives: bool = True
    ) -> ItemMatches:
        item = self._owned_item(owner_id, item_id)
        self._match(item, include_alternatives)
        self._session.commit()
        return self._load([item])[0]

    def match_list(
        self,
        owner_id: uuid.UUID,
        list_id: uuid.UUID,
        *,
        include_alternatives: bool = True,
        only_pending: bool = False,
    ) -> list[ItemMatches]:
        """Match every item (optionally only not-completed ones) in ONE transaction."""
        shopping_list = self._owned_list(owner_id, list_id, for_update=True)
        items = list(self._items.for_list(shopping_list.id))
        for item in items:
            if only_pending and item.is_completed:
                continue
            self._match(item, include_alternatives)
        self._session.commit()
        logger.info("list matched", extra={"list_id": str(list_id), "items": len(items)})
        return self._load(items)

    def add_manual(
        self, owner_id: uuid.UUID, item_id: uuid.UUID, product_id: uuid.UUID
    ) -> ItemMatches:
        """The user picked a product themselves (e.g. from catalogue search).

        It is evaluated with the same rules so the "why" is still explained, but a
        product of an incompatible unit dimension is refused: litres are never
        offered for a request in kilograms.
        """
        item = self._owned_item(owner_id, item_id)
        product = self._catalogue.get_product(product_id)
        if product is None:
            raise NotFoundError("Product not found.")
        requirement = self._requirement(item)
        candidate = self._candidate(
            product,
            Decimal(str(round(self._catalogue.name_similarity(requirement.name, product), 4))),
            None,
        )
        evaluation = evaluate(requirement, candidate)
        if not evaluation.compatible:
            raise UnprocessableError(
                "incompatible_unit_dimension",
                "That product is measured in a different unit than this item "
                "(for example litres instead of kilograms).",
            )
        existing = self._matches.for_items([item.id], [MANUAL_VERSION])
        if not any(m.product_id == product.id for m in existing):
            reasons = {
                **evaluation.reasons,
                "algorithm_version": MANUAL_VERSION,
                "classification_rule": "manual_selection",
                "summary": "Chosen by you. " + evaluation.reasons["summary"],
            }
            self._session.add(
                ProductMatch(
                    shopping_list_item_id=item.id,
                    product_id=product.id,
                    match_type=MatchType.MANUAL.value,
                    score=evaluation.score,
                    rank=len(existing) + 1,
                    reasons=reasons,
                    algorithm_version=MANUAL_VERSION,
                )
            )
        self._session.commit()
        return self._load([item])[0]

    # ------------------------------------------------------------------ internals
    def _owned_item(self, owner_id: uuid.UUID, item_id: uuid.UUID) -> ShoppingListItem:
        found = self._items.get(item_id, owner_id)
        if found is None:
            raise NotFoundError(ITEM_NOT_FOUND)
        return found[0]

    def _owned_list(
        self, owner_id: uuid.UUID, list_id: uuid.UUID, *, for_update: bool = False
    ) -> ShoppingList:
        shopping_list = self._lists.get(list_id, owner_id, for_update=for_update)
        if shopping_list is None:
            raise NotFoundError(LIST_NOT_FOUND)
        return shopping_list

    def _category_map(self) -> dict[str, Category]:
        if self._categories is None:
            self._categories = {c.slug: c for c in self._catalogue.categories()}
        return self._categories

    def _brand_keys_for(self, brand: str) -> frozenset[str]:
        key = normalize_text(brand)
        if key not in self._brand_keys:
            found = self._catalogue.brand_for(key)
            self._brand_keys[key] = frozenset({found.normalized_name if found else key})
        return self._brand_keys[key]

    def _requirement(self, item: ShoppingListItem) -> ItemRequirement:
        categories = self._category_map()
        slug = infer_category(item.normalized_name)
        category = categories.get(slug) if slug else None
        parent_slug = None
        if category is not None and category.parent_id is not None:
            parent_slug = next(
                (c.slug for c in categories.values() if c.id == category.parent_id), None
            )
        quantity_label = None
        if item.requested_quantity is not None:
            quantity_label = f"{canonical_decimal(item.requested_quantity)} {item.requested_unit}"
        return ItemRequirement(
            name=item.normalized_name,
            brand=item.brand,
            brand_keys=self._brand_keys_for(item.brand) if item.brand else frozenset(),
            unit_dimension=item.unit_dimension,
            base_quantity=item.requested_base_quantity,
            quantity_label=quantity_label,
            category_slug=category.slug if category else None,
            category_parent_slug=parent_slug,
        )

    @staticmethod
    def _candidate(
        product: Product, similarity: Decimal, lowest_price: Decimal | None
    ) -> ProductCandidate:
        lowest_unit_price = None
        if lowest_price is not None:
            pack = normalize_quantity(
                product.package_quantity, product.package_unit, product.pack_count
            )
            lowest_unit_price = unit_price(Money.of(lowest_price), pack).exact_amount
        parent = product.category.parent
        return ProductCandidate(
            product_id=product.id,
            name=product.name,
            name_similarity=similarity,
            brand_name=product.brand.name if product.brand else None,
            brand_key=product.brand.normalized_name if product.brand else None,
            category_slug=product.category.slug,
            category_name=product.category.name,
            category_parent_slug=parent.slug if parent else None,
            unit_dimension=product.unit_dimension,
            base_quantity=product.base_quantity,
            package_label=package_label(product),
            lowest_unit_price=lowest_unit_price,
        )

    def _match(self, item: ShoppingListItem, include_alternatives: bool) -> None:
        requirement = self._requirement(item)
        rows = self._catalogue.candidates(requirement.name, MAX_CANDIDATES)
        candidates = [
            self._candidate(
                row.product, Decimal(str(round(row.name_similarity, 4))), row.lowest_price
            )
            for row in rows
        ]
        outcome = rank(requirement, candidates)
        kept: list[MatchEvaluation] = list(outcome.exact)
        if include_alternatives:
            kept += outcome.alternatives
        self._matches.replace(
            item.id,
            ALGORITHM_VERSION,
            [
                ProductMatch(
                    shopping_list_item_id=item.id,
                    product_id=e.candidate.product_id,
                    match_type=e.match_type.value if e.match_type else "alternative",
                    score=e.score,
                    rank=position,
                    reasons=e.reasons,
                    algorithm_version=ALGORITHM_VERSION,
                )
                for position, e in enumerate(kept, start=1)
            ],
        )
        item.matched_at = utcnow()
        item.unmatched_reason = outcome.unmatched_reason.value if outcome.unmatched_reason else None
        # A selection must stay one of the item's matches (any version).
        if item.selected_offer_id is not None and not self._matches.offer_matches_item(
            item.id, item.selected_offer_id
        ):
            item.selected_offer = None

    def _load(self, items: Sequence[ShoppingListItem]) -> list[ItemMatches]:
        stored = self._matches.for_items([i.id for i in items], [ALGORITHM_VERSION, MANUAL_VERSION])
        results = []
        for item in items:
            own = [m for m in stored if m.shopping_list_item_id == item.id]
            results.append(
                ItemMatches(
                    item=item,
                    exact=[m for m in own if m.match_type == MatchType.EXACT.value],
                    alternatives=[m for m in own if m.match_type == MatchType.ALTERNATIVE.value],
                    manual=[m for m in own if m.match_type == MatchType.MANUAL.value],
                )
            )
        return results
