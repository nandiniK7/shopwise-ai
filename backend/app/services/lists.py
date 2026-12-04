"""Shopping-list use cases (docs/api-specification.md §4-5).

Every operation is scoped to the caller: a list or item owned by someone else
raises ``NotFoundError`` exactly as a missing one does (no ID probing).

Positions are a dense 0..n-1 sequence per list. Writes that move items take a
row lock on the list (SELECT ... FOR UPDATE), so two concurrent reorders or
additions on the same list are applied one after the other, never interleaved.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, UnprocessableError
from app.domain.units import normalize_quantity
from app.models.catalogue import ProductOffer
from app.models.shopping_list import ShoppingList, ShoppingListItem
from app.repositories.catalogue import CatalogueRepository
from app.repositories.matches import ProductMatchRepository
from app.repositories.ocr_extractions import OcrExtractionRepository
from app.repositories.shopping_lists import ShoppingListItemRepository, ShoppingListRepository
from app.schemas.lists import (
    BulkCreate,
    ItemCreate,
    ItemFields,
    ItemUpdate,
    ListCreate,
    ListUpdate,
    requirement_text,
)

logger = logging.getLogger(__name__)

LIST_NOT_FOUND = "Shopping list not found."
ITEM_NOT_FOUND = "Item not found."


def normalize_item_name(name: str) -> str:
    """normalized_name: lower-cased, whitespace-collapsed (database-design §4.4)."""
    return " ".join(name.split()).lower()


def _apply_quantity(item: ShoppingListItem, quantity: Decimal | None, unit: str | None) -> None:
    """Set all four quantity columns together (they are all-or-nothing in the DB)."""
    if quantity is None or unit is None:
        item.requested_quantity = item.requested_unit = None
        item.unit_dimension = item.requested_base_quantity = None
        return
    normalized = normalize_quantity(quantity, unit)
    item.requested_quantity = normalized.quantity
    item.requested_unit = normalized.unit.code
    item.unit_dimension = normalized.dimension.value
    item.requested_base_quantity = normalized.base_quantity


def _renumber(items: Sequence[ShoppingListItem]) -> None:
    for index, item in enumerate(items):
        if item.position != index:
            item.position = index


class ListService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._lists = ShoppingListRepository(session)
        self._items = ShoppingListItemRepository(session)

    # ------------------------------------------------------------------ lists
    def create_list(self, owner_id: uuid.UUID, data: ListCreate) -> ShoppingList:
        shopping_list = self._lists.add(
            ShoppingList(user_id=owner_id, name=data.name, budget=data.budget)
        )
        self._session.commit()
        logger.info("list created", extra={"list_id": str(shopping_list.id)})
        return shopping_list

    def page(
        self, owner_id: uuid.UUID, *, limit: int, offset: int
    ) -> tuple[list[tuple[ShoppingList, int, int]], int]:
        return self._lists.page(owner_id, limit=limit, offset=offset)

    def get_list(self, owner_id: uuid.UUID, list_id: uuid.UUID) -> ShoppingList:
        shopping_list = self._lists.get(list_id, owner_id)
        if shopping_list is None:
            raise NotFoundError(LIST_NOT_FOUND)
        return shopping_list

    def items_of(self, shopping_list: ShoppingList) -> Sequence[ShoppingListItem]:
        return self._items.for_list(shopping_list.id)

    def counts(self, shopping_list: ShoppingList) -> tuple[int, int]:
        return self._lists.counts(shopping_list.id)

    def update_list(
        self, owner_id: uuid.UUID, list_id: uuid.UUID, data: ListUpdate
    ) -> ShoppingList:
        shopping_list = self._lists.get(list_id, owner_id, for_update=True)
        if shopping_list is None:
            raise NotFoundError(LIST_NOT_FOUND)
        if "name" in data.model_fields_set and data.name is not None:
            shopping_list.name = data.name
        if "budget" in data.model_fields_set:
            shopping_list.budget = data.budget  # None clears the budget
        self._session.commit()
        return shopping_list

    def delete_list(self, owner_id: uuid.UUID, list_id: uuid.UUID) -> None:
        # Items go with it via ON DELETE CASCADE (verified at DB level in tests).
        if not self._lists.delete(list_id, owner_id):
            raise NotFoundError(LIST_NOT_FOUND)
        self._session.commit()
        logger.info("list deleted", extra={"list_id": str(list_id)})

    # ------------------------------------------------------------------ items
    def add_item(
        self, owner_id: uuid.UUID, list_id: uuid.UUID, data: ItemCreate
    ) -> ShoppingListItem:
        shopping_list = self._lock_list(owner_id, list_id)
        existing = list(self._items.for_list(shopping_list.id))
        item = self._new_item(
            shopping_list,
            data,
            raw_text=data.raw_text if data.raw_text is not None else requirement_text(data),
            source="manual",
        )
        index = len(existing) if data.position is None else min(data.position, len(existing))
        existing.insert(index, item)
        _renumber(existing)
        self._items.add_all([item])
        self._touch(shopping_list)
        self._session.commit()
        return item

    def add_confirmed_items(
        self, owner_id: uuid.UUID, list_id: uuid.UUID, data: BulkCreate
    ) -> list[ShoppingListItem]:
        """Save user-confirmed suggestions, all or nothing (one transaction)."""
        shopping_list = self._lock_list(owner_id, list_id)
        extraction = None
        if data.source == "ocr" and data.ocr_extraction_id is not None:
            # Must be the caller's own extraction (someone else's is "not found").
            extraction = OcrExtractionRepository(self._session).get(
                data.ocr_extraction_id, owner_id
            )
            if extraction is None:
                raise NotFoundError("OCR extraction not found.")
            if extraction.status != "succeeded":
                raise UnprocessableError(
                    "invalid_ocr_extraction", "Items can only be saved from a successful scan."
                )
        start = len(self._items.for_list(shopping_list.id))
        items = [
            self._new_item(shopping_list, entry, raw_text=entry.raw_text, source=data.source)
            for entry in data.items
        ]
        for offset, item in enumerate(items):
            item.position = start + offset
            if extraction is not None:
                item.ocr_extraction_id = extraction.id
        if extraction is not None and extraction.shopping_list_id is None:
            extraction.shopping_list_id = shopping_list.id  # a scan made from "My scans"
        self._items.add_all(items)
        self._touch(shopping_list)
        self._session.commit()
        logger.info(
            "items added in bulk",
            extra={"list_id": str(list_id), "count": len(items), "source": data.source},
        )
        return items

    def update_item(
        self, owner_id: uuid.UUID, item_id: uuid.UUID, data: ItemUpdate
    ) -> ShoppingListItem:
        found = self._items.get(item_id, owner_id)
        if found is None:
            raise NotFoundError(ITEM_NOT_FOUND)
        item, shopping_list = found
        fields = data.model_fields_set

        if "name" in fields and data.name is not None:
            item.normalized_name = normalize_item_name(data.name)
        if "brand" in fields:
            item.brand = data.brand
        if "quantity" in fields:
            _apply_quantity(item, data.quantity, data.unit)
        if data.changes_requirement:
            # The requirement changed: stored matches no longer describe the item,
            # so they go, and with them any chosen offer (database-design §4.11).
            ProductMatchRepository(self._session).delete_for_item(item.id)
            item.matched_at = None
            item.unmatched_reason = None
            item.selected_offer = None
        if "selected_offer_id" in fields:
            item.selected_offer = self._valid_offer(item, data.selected_offer_id)
        if "is_completed" in fields and data.is_completed is not None:
            item.is_completed = data.is_completed
        if "position" in fields and data.position is not None:
            items = [i for i in self._items.for_list(shopping_list.id) if i.id != item.id]
            items.insert(min(data.position, len(items)), item)
            _renumber(items)
        # raw_text is never touched here: it is the original line, forever.
        self._touch(shopping_list)
        self._session.commit()
        return item

    def delete_item(self, owner_id: uuid.UUID, item_id: uuid.UUID) -> None:
        found = self._items.get(item_id, owner_id)
        if found is None:
            raise NotFoundError(ITEM_NOT_FOUND)
        item, shopping_list = found
        self._items.delete(item)
        _renumber(self._items.for_list(shopping_list.id))
        self._touch(shopping_list)
        self._session.commit()

    # ------------------------------------------------------------------ helpers
    def _valid_offer(
        self, item: ShoppingListItem, offer_id: uuid.UUID | None
    ) -> ProductOffer | None:
        """The offer to select: it must sell a product among the item's matches."""
        if offer_id is None:
            return None  # clears the selection
        self._session.flush()  # matches deleted above must be gone for the check
        offer = CatalogueRepository(self._session).get_offer(offer_id)
        if offer is None or not ProductMatchRepository(self._session).offer_matches_item(
            item.id, offer_id
        ):
            raise UnprocessableError(
                "invalid_offer_selection", "That offer is not a match for this item."
            )
        return offer

    def _lock_list(self, owner_id: uuid.UUID, list_id: uuid.UUID) -> ShoppingList:
        shopping_list = self._lists.get(list_id, owner_id, for_update=True)
        if shopping_list is None:
            raise NotFoundError(LIST_NOT_FOUND)
        return shopping_list

    def _new_item(
        self, shopping_list: ShoppingList, data: ItemFields, *, raw_text: str, source: str
    ) -> ShoppingListItem:
        item = ShoppingListItem(
            id=uuid.uuid4(),
            shopping_list_id=shopping_list.id,
            raw_text=raw_text,
            normalized_name=normalize_item_name(data.name),
            brand=data.brand,
            source=source,
            is_completed=False,
            position=0,
        )
        _apply_quantity(item, data.quantity, data.unit)
        return item

    def _touch(self, shopping_list: ShoppingList) -> None:
        # Item changes count as list activity ("my lists, most recent first").
        shopping_list.updated_at = func.now()
