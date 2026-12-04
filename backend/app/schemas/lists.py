"""Bodies for /lists, /items and /parse (docs/api-specification.md §4-6).

Money and quantities travel as decimal STRINGS ("2500.00", "1.5"): JSON numbers
become binary floats in JavaScript. Floats are rejected on input for the same
reason; ints are accepted because they are exact.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

from app.domain.money import Money, MoneyError
from app.domain.units import (
    UnitError,
    canonical_decimal,
    normalize_quantity,
    resolve_unit,
    validate_quantity,
)
from app.models.shopping_list import (
    BRAND_MAX_LENGTH,
    ITEM_NAME_MAX_LENGTH,
    LIST_NAME_MAX_LENGTH,
    RAW_TEXT_MAX_LENGTH,
    ShoppingList,
    ShoppingListItem,
)
from app.parsing.base import ParsedItem, ParseResult
from app.schemas.catalogue import SelectedOfferOut

MAX_BULK_ITEMS = 100
MAX_PARSE_TEXT = 5000


# ------------------------------------------------------------------ field types
def _collapse(value: object) -> object:
    """Trim and collapse internal whitespace ("  Basmati   rice " -> "Basmati rice")."""
    if not isinstance(value, str):
        return value
    collapsed = " ".join(value.split())
    if not collapsed:
        raise ValueError("must not be blank")
    return collapsed


def _exact_decimal(value: object, what: str) -> object:
    if value is None:
        return None
    if isinstance(value, bool | float):
        raise ValueError(f'{what} must be a decimal string such as "1.5", not a JSON number')
    if isinstance(value, str):
        try:
            return Decimal(value.strip())
        except InvalidOperation:
            raise ValueError(f"{what} must be a decimal number") from None
    return value


def _budget(value: object) -> object:
    value = _exact_decimal(value, "budget")
    if value is None:
        return None
    if not isinstance(value, Decimal | int):
        raise ValueError("budget must be a decimal string")
    try:
        money = Money.of(value)
    except MoneyError as exc:
        raise ValueError(str(exc)) from None
    if money.is_negative:
        raise ValueError("budget must be greater than or equal to 0")
    return money.amount  # always 2 decimal places


def _quantity(value: object) -> object:
    value = _exact_decimal(value, "quantity")
    if value is None:
        return None
    if not isinstance(value, Decimal | int):
        raise ValueError("quantity must be a decimal string")
    try:
        return validate_quantity(value)
    except UnitError as exc:
        raise ValueError(str(exc)) from None


def _unit(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return resolve_unit(value).code  # aliases -> canonical ("ltrs" -> "l")
    except UnitError:
        raise ValueError(
            f"unknown unit {value.strip()!r}; use one of mg, g, kg, ml, l, pc, dozen"
        ) from None


def _money_out(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _quantity_out(value: Decimal | None) -> str | None:
    return None if value is None else str(canonical_decimal(value))


ListName = Annotated[
    str, BeforeValidator(_collapse), Field(min_length=1, max_length=LIST_NAME_MAX_LENGTH)
]
ItemName = Annotated[
    str, BeforeValidator(_collapse), Field(min_length=1, max_length=ITEM_NAME_MAX_LENGTH)
]
Brand = Annotated[str, BeforeValidator(_collapse), Field(min_length=1, max_length=BRAND_MAX_LENGTH)]
BudgetIn = Annotated[Decimal | None, BeforeValidator(_budget)]
QuantityIn = Annotated[Decimal | None, BeforeValidator(_quantity)]
UnitIn = Annotated[str | None, AfterValidator(_unit)]
RawText = Annotated[str, Field(min_length=1, max_length=RAW_TEXT_MAX_LENGTH)]
MoneyOut = Annotated[Decimal | None, PlainSerializer(_money_out, return_type=str | None)]
QuantityOut = Annotated[Decimal | None, PlainSerializer(_quantity_out, return_type=str | None)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------ lists
class ListCreate(_Strict):
    name: ListName
    budget: BudgetIn = None


class ListUpdate(_Strict):
    name: ListName | None = None
    budget: BudgetIn = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("provide at least one field to update")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self


class ListOut(BaseModel):
    id: uuid.UUID
    name: str
    budget: MoneyOut
    currency: str
    item_count: int
    completed_count: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def build(cls, shopping_list: ShoppingList, item_count: int, completed_count: int) -> Self:
        return cls(
            id=shopping_list.id,
            name=shopping_list.name,
            budget=shopping_list.budget,
            currency=shopping_list.currency,
            item_count=item_count,
            completed_count=completed_count,
            created_at=shopping_list.created_at,
            updated_at=shopping_list.updated_at,
        )


class ItemOut(BaseModel):
    id: uuid.UUID
    shopping_list_id: uuid.UUID
    raw_text: str
    name: str
    brand: str | None
    quantity: QuantityOut
    unit: str | None
    unit_dimension: str | None
    base_quantity: QuantityOut
    position: int
    is_completed: bool
    source: str
    ocr_extraction_id: uuid.UUID | None
    selected_offer_id: uuid.UUID | None
    selected_offer: SelectedOfferOut | None
    matched_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def build(cls, item: ShoppingListItem) -> Self:
        return cls(
            id=item.id,
            shopping_list_id=item.shopping_list_id,
            raw_text=item.raw_text,
            name=item.normalized_name,
            brand=item.brand,
            quantity=item.requested_quantity,
            unit=item.requested_unit,
            unit_dimension=item.unit_dimension,
            base_quantity=item.requested_base_quantity,
            position=item.position,
            is_completed=item.is_completed,
            source=item.source,
            ocr_extraction_id=item.ocr_extraction_id,
            selected_offer_id=item.selected_offer_id,
            selected_offer=(
                SelectedOfferOut.build(item.selected_offer)
                if item.selected_offer is not None
                else None
            ),
            matched_at=item.matched_at,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )


class ListDetailOut(ListOut):
    items: list[ItemOut]


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


# ------------------------------------------------------------------ items
class ItemFields(_Strict):
    name: ItemName
    brand: Brand | None = None
    quantity: QuantityIn = None
    unit: UnitIn = None

    @model_validator(mode="after")
    def _quantity_and_unit_together(self) -> Self:
        _check_quantity_pair(self.quantity, self.unit)
        return self


def _check_quantity_pair(quantity: Decimal | None, unit: str | None) -> None:
    if (quantity is None) != (unit is None):
        raise ValueError("quantity and unit must be given together (or both left out)")
    if quantity is not None and unit is not None:
        try:
            normalize_quantity(quantity, unit)  # e.g. 0.0001 mg is not representable
        except UnitError as exc:
            raise ValueError(str(exc)) from None


class ItemCreate(ItemFields):
    raw_text: RawText | None = None
    position: Annotated[int, Field(ge=0)] | None = None


class BulkItem(ItemFields):
    # The original line the user confirmed: required, and stored exactly as sent.
    raw_text: RawText


class BulkCreate(_Strict):
    source: Literal["text", "ocr"]
    ocr_extraction_id: uuid.UUID | None = None
    items: Annotated[list[BulkItem], Field(min_length=1, max_length=MAX_BULK_ITEMS)]

    @model_validator(mode="after")
    def _extraction_matches_source(self) -> Self:
        if self.source == "ocr" and self.ocr_extraction_id is None:
            raise ValueError("ocr_extraction_id is required when source is 'ocr'")
        if self.source == "text" and self.ocr_extraction_id is not None:
            raise ValueError("ocr_extraction_id is only allowed when source is 'ocr'")
        return self


class BulkCreated(BaseModel):
    items: list[ItemOut]


class ItemUpdate(_Strict):
    """All fields optional. ``raw_text`` is deliberately absent: it is never editable
    (sending it is rejected, like any unknown field)."""

    name: ItemName | None = None
    brand: Brand | None = None
    quantity: QuantityIn = None
    unit: UnitIn = None
    position: Annotated[int, Field(ge=0)] | None = None
    is_completed: bool | None = None
    selected_offer_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        fields = self.model_fields_set
        if not fields:
            raise ValueError("provide at least one field to update")
        for field in ("name", "position", "is_completed"):
            if field in fields and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        if ("quantity" in fields) != ("unit" in fields):
            raise ValueError("quantity and unit must be updated together")
        if "quantity" in fields:
            _check_quantity_pair(self.quantity, self.unit)
        return self

    @property
    def changes_requirement(self) -> bool:
        """True if the item's meaning changes (which invalidates matches/selection)."""
        return bool({"name", "brand", "quantity", "unit"} & self.model_fields_set)


# ------------------------------------------------------------------ parse
class ParseRequest(_Strict):
    text: Annotated[str, Field(min_length=1, max_length=MAX_PARSE_TEXT)]

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be blank")
        return value


class ParseWarningOut(BaseModel):
    code: str
    message: str


class ParsedItemOut(BaseModel):
    raw_text: str
    name: str
    brand: str | None
    quantity: QuantityOut
    unit: str | None
    unit_dimension: str | None
    base_quantity: QuantityOut
    category_hint: str | None
    confidence: str
    warnings: list[ParseWarningOut]

    @classmethod
    def build(cls, item: ParsedItem) -> Self:
        return cls(
            raw_text=item.raw_text,
            name=item.name,
            brand=item.brand,
            quantity=item.quantity,
            unit=item.unit,
            unit_dimension=item.unit_dimension,
            base_quantity=item.base_quantity,
            category_hint=item.category_hint,
            confidence=item.confidence.value,
            warnings=[ParseWarningOut(code=w.code.value, message=w.message) for w in item.warnings],
        )


class DiscardedLineOut(BaseModel):
    raw_text: str
    reason: str


class ParseResponse(BaseModel):
    parser_version: str
    items: list[ParsedItemOut]
    discarded_lines: list[DiscardedLineOut]

    @classmethod
    def build(cls, result: ParseResult) -> Self:
        return cls(
            parser_version=result.parser_version,
            items=[ParsedItemOut.build(item) for item in result.items],
            discarded_lines=[
                DiscardedLineOut(raw_text=d.raw_text, reason=d.reason.value)
                for d in result.discarded_lines
            ],
        )


def requirement_text(data: Any) -> str:
    """Default raw_text for a manually added item: "Aashirvaad atta 5 kg"."""
    parts = [data.brand, data.name]
    if data.quantity is not None:
        parts.append(f"{canonical_decimal(data.quantity)} {data.unit}")
    return " ".join(part for part in parts if part)[:RAW_TEXT_MAX_LENGTH]
