"""The parser contract (docs/architecture.md §4.5).

Any parser (today ``RuleBasedParser``; an LLM-assisted one in V2) turns free text
into *suggestions*. Suggestions are never saved by the parser: the user reviews
and corrects them first (POST /lists/{id}/items/bulk).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Protocol


class WarningCode(StrEnum):
    MISSING_QUANTITY = "missing_quantity"
    MISSING_UNIT = "missing_unit"
    UNKNOWN_UNIT = "unknown_unit"
    INVALID_QUANTITY = "invalid_quantity"
    MULTIPLE_QUANTITIES = "multiple_quantities"
    LOW_OCR_CONFIDENCE = "low_ocr_confidence"
    AMBIGUOUS_BRAND = "ambiguous_brand"
    POSSIBLE_NOISE = "possible_noise"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class DiscardReason(StrEnum):
    NO_ITEM_NAME = "no_item_name"
    HEADING = "heading"
    TOO_LONG = "too_long"
    TOO_MANY_ITEMS = "too_many_items"


@dataclass(frozen=True, slots=True)
class ParseWarning:
    code: WarningCode
    message: str


@dataclass(frozen=True, slots=True)
class ParsedItem:
    """One suggestion. Every unknown field is ``None``; nothing is guessed."""

    raw_text: str
    name: str
    brand: str | None
    quantity: Decimal | None
    unit: str | None  # canonical code
    unit_dimension: str | None
    base_quantity: Decimal | None
    category_hint: str | None
    confidence: Confidence
    warnings: tuple[ParseWarning, ...] = ()


@dataclass(frozen=True, slots=True)
class DiscardedLine:
    raw_text: str
    reason: DiscardReason


@dataclass(frozen=True, slots=True)
class ParseResult:
    parser_version: str
    items: list[ParsedItem] = field(default_factory=list)
    discarded_lines: list[DiscardedLine] = field(default_factory=list)


class ShoppingTextParser(Protocol):
    version: str

    def parse(self, text: str) -> ParseResult: ...
