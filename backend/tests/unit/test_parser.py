"""Table-driven tests for RuleBasedParser (rules-v1)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.parsing import PARSER_VERSION, RuleBasedParser
from app.parsing.base import Confidence, DiscardReason, ParsedItem, WarningCode

parser = RuleBasedParser()


def one(text: str) -> ParsedItem:
    result = parser.parse(text)
    assert len(result.items) == 1, result
    return result.items[0]


def codes(item: ParsedItem) -> list[str]:
    return [w.code.value for w in item.warnings]


# (text, name, brand, quantity, unit, base_quantity)
CASES = [
    ("Aashirvaad atta 5kg", "atta", "Aashirvaad", "5", "kg", "5000"),
    ("Tata salt 1 kg", "salt", "Tata", "1", "kg", "1000"),
    ("milk 2 litres", "milk", None, "2", "l", "2000"),
    ("rice 10 kg", "rice", None, "10", "kg", "10000"),
    ("2 x 500 g sugar", "sugar", None, "1000", "g", "1000"),
    ("2x500g sugar", "sugar", None, "1000", "g", "1000"),
    ("500 g x 2 sugar", "sugar", None, "1000", "g", "1000"),
    ("500ml oil", "oil", None, "500", "ml", "500"),
    ("½ kg dal", "dal", None, "0.5", "kg", "500"),
    ("1½ kg dal", "dal", None, "1.5", "kg", "1500"),
    ("1/2 kg dal", "dal", None, "0.5", "kg", "500"),
    ("1 1/2 kg dal", "dal", None, "1.5", "kg", "1500"),
    ("1,5 kg sugar", "sugar", None, "1.5", "kg", "1500"),
    ("sugar 1,000 g", "sugar", None, "1000", "g", "1000"),
    ("milk .5 l", "milk", None, "0.5", "l", "500"),
    ("half kg paneer", "paneer", None, "0.5", "kg", "500"),
    ("1 dozen eggs", "eggs", None, "1", "dozen", "12"),
    ("dozen bananas", "bananas", None, "1", "dozen", "12"),
    ("12 eggs", "eggs", None, "12", "pc", "12"),
    ("eggs 12", "eggs", None, "12", "pc", "12"),
    ("bread x2", "bread", None, "2", "pc", "2"),
    ("biscuits 4 packets", "biscuits", None, "4", "pc", "4"),
    ("1 kg of sugar", "sugar", None, "1", "kg", "1000"),
    ("MILK 2 LTR", "milk", None, "2", "l", "2000"),
    ("Rice: 5 Kg", "rice", None, "5", "kg", "5000"),
    ("- Amul butter 100g", "butter", "Amul", "100", "g", "100"),
    ("3) curd 1 kg", "curd", None, "1", "kg", "1000"),
    ("Tata Sampann toor dal 1 kg", "toor dal", "Tata Sampann", "1", "kg", "1000"),
    ("ashirvad atta 10 kg", "atta", "Aashirvaad", "10", "kg", "10000"),
]


@pytest.mark.parametrize(("text", "name", "brand", "quantity", "unit", "base"), CASES)
def test_extracts_fields(
    text: str, name: str, brand: str | None, quantity: str, unit: str, base: str
) -> None:
    item = one(text)
    assert (item.name, item.brand, item.unit) == (name, brand, unit)
    assert item.quantity == Decimal(quantity)
    assert item.base_quantity == Decimal(base)
    assert item.raw_text == text  # original line preserved exactly
    assert item.confidence is Confidence.HIGH
    assert item.warnings == ()


def test_unit_dimension_comes_from_the_domain_unit_table() -> None:
    assert one("milk 2 l").unit_dimension == "volume"
    assert one("rice 5 kg").unit_dimension == "mass"
    assert one("eggs 12").unit_dimension == "count"


def test_quantities_are_canonical_decimals() -> None:
    # No float artefacts, no trailing zeros, no exponent notation.
    assert str(one("dal 1.500 kg").quantity) == "1.5"
    assert str(one("sugar 1000 g").base_quantity) == "1000"


def test_splits_on_commas_newlines_semicolons_and_bullets() -> None:
    result = parser.parse("atta, salt, milk\nrice 5 kg; dal 1 kg • sugar")
    assert [i.name for i in result.items] == ["atta", "salt", "milk", "rice", "dal", "sugar"]


def test_decimal_comma_is_not_an_item_separator() -> None:
    assert [i.name for i in parser.parse("sugar 1,5 kg, salt").items] == ["sugar", "salt"]


# ------------------------------------------------------------------ never invents
@pytest.mark.parametrize("text", ["salt", "atta", "coriander leaves", "bread"])
def test_missing_quantity_stays_null_with_a_warning(text: str) -> None:
    item = one(text)
    assert item.quantity is item.unit is item.base_quantity is None
    assert codes(item) == ["missing_quantity"]
    assert item.confidence is Confidence.MEDIUM


def test_number_without_unit_is_not_guessed() -> None:
    item = one("milk 2")
    assert item.quantity is None and item.unit is None
    assert codes(item) == ["missing_unit"]
    assert item.warnings[0].message == "Found '2' but no unit. Please choose a unit."
    assert item.confidence is Confidence.LOW


@pytest.mark.parametrize("text", ["2 lbs chicken", "olive oil 1 bottle", "rice 3 cups"])
def test_unsupported_units_are_flagged_not_converted(text: str) -> None:
    item = one(text)
    assert item.quantity is None and item.unit is None
    assert codes(item) == ["unknown_unit"]
    assert item.confidence is Confidence.LOW


def test_unknown_glued_unit_is_flagged() -> None:
    item = one("rice 5kgz")
    assert codes(item) == ["unknown_unit"]
    assert item.name == "rice"


def test_brand_is_never_guessed_when_two_are_mentioned() -> None:
    item = one("Amul or Mother Dairy milk 1 l")
    assert item.brand is None
    assert "ambiguous_brand" in codes(item)


def test_unknown_brand_is_left_in_the_name() -> None:
    item = one("Sunrise atta 5 kg")
    assert item.brand is None
    assert item.name == "sunrise atta"


@pytest.mark.parametrize(
    ("text", "warning"),
    [("dal 1/3 kg", "invalid_quantity"), ("salt 0.0001 kg", "invalid_quantity")],
)
def test_unrepresentable_quantities_are_rejected_with_a_warning(text: str, warning: str) -> None:
    item = one(text)
    assert item.quantity is None
    assert codes(item) == [warning]


def test_multiple_amounts_are_flagged_and_kept_out_of_the_name() -> None:
    item = one("rice 1 kg 500 g")
    assert item.name == "rice"
    assert "multiple_quantities" in codes(item)
    assert item.confidence is Confidence.LOW


def test_brand_only_line_keeps_the_brand_and_asks_for_a_product() -> None:
    item = one("Amul 500 ml")
    assert item.brand == "Amul"
    assert item.name == "amul"
    assert "possible_noise" in codes(item)


# ------------------------------------------------------------------ discarded lines
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("----", DiscardReason.NO_ITEM_NAME),
        ("123", DiscardReason.NO_ITEM_NAME),
        ("5 kg", DiscardReason.NO_ITEM_NAME),
        ("Groceries:", DiscardReason.HEADING),
        ("x" * 501, DiscardReason.TOO_LONG),
    ],
)
def test_noise_lines_are_discarded_with_a_reason(text: str, reason: DiscardReason) -> None:
    result = parser.parse(text)
    assert result.items == []
    assert [d.reason for d in result.discarded_lines] == [reason]


def test_blank_lines_are_ignored_silently() -> None:
    result = parser.parse("\n\n  \nsalt\n\n")
    assert [i.name for i in result.items] == ["salt"]
    assert result.discarded_lines == []


def test_at_most_100_items_are_returned() -> None:
    result = parser.parse("\n".join(f"item{n} 1 kg" for n in range(105)))
    assert len(result.items) == 100
    assert [d.reason for d in result.discarded_lines] == [DiscardReason.TOO_MANY_ITEMS] * 5


# ------------------------------------------------------------------ metadata
def test_reports_its_version() -> None:
    assert parser.parse("salt").parser_version == PARSER_VERSION == "rules-v1"


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("Aashirvaad atta 5kg", "flours-grains"),
        ("toor dal 1 kg", "pulses"),
        ("mustard oil 1 l", "edible-oils"),
        ("potato chips", "snacks"),
        ("hair oil 200 ml", "personal-care"),
        ("floor cleaner 1 l", "household"),
        ("unobtainium 2 kg", None),
    ],
)
def test_category_hint(text: str, hint: str | None) -> None:
    assert one(text).category_hint == hint


def test_long_names_are_truncated_to_the_column_size() -> None:
    item = one("very " * 60 + "long rice 1 kg")
    assert len(item.name) <= 200
    assert WarningCode.POSSIBLE_NOISE in {w.code for w in item.warnings}
