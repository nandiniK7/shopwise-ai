"""Tests for app.domain.money — exact arithmetic, unit prices, packs needed."""

from decimal import Decimal

import pytest

from app.domain.money import (
    MAX_MONEY,
    CurrencyMismatchError,
    InvalidAmountError,
    Money,
    UnitPriceBasis,
    line_cost,
    packs_needed,
    round_for_display,
    sum_money,
    surplus_base_quantity,
    unit_price,
)
from app.domain.units import IncompatibleDimensionError, UnitDimension, normalize_quantity

D = Decimal


def qty(quantity: Decimal | int | str, unit: str, pack_count: int = 1):
    return normalize_quantity(D(quantity), unit, pack_count)


# ------------------------------------------------------------------ Money construction
def test_money_is_stored_with_two_decimal_places() -> None:
    assert Money(D("230")).amount == D("230.00")
    assert str(Money(D("230")).amount) == "230.00"
    assert Money(D("230")) == Money(D("230.00"))
    assert Money(D("230")).currency == "INR"


def test_money_of_accepts_strings_and_ints() -> None:
    assert Money.of("230.50") == Money(D("230.50"))
    assert Money.of(" 99 ") == Money(D("99.00"))
    assert Money.of(5) == Money(D("5.00"))


@pytest.mark.parametrize("bad", [230.0, 0.1, True, None, [1]])
def test_float_and_other_types_are_rejected(bad: object) -> None:
    with pytest.raises(InvalidAmountError, match="must be Decimal, int or str"):
        Money.of(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", ["abc", "", "1,000", "₹10"])
def test_unparseable_strings_are_rejected(bad: str) -> None:
    with pytest.raises(InvalidAmountError, match="not a valid amount"):
        Money.of(bad)


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), "-Infinity"])
def test_non_finite_amounts_are_rejected(bad: Decimal | str) -> None:
    with pytest.raises(InvalidAmountError, match="finite"):
        Money.of(bad)


def test_more_than_two_decimal_places_is_rejected_not_rounded() -> None:
    with pytest.raises(InvalidAmountError, match="decimal places"):
        Money(D("10.005"))


def test_insignificant_trailing_zeros_are_accepted() -> None:
    assert Money(D("10.500")) == Money(D("10.50"))


def test_amount_limits() -> None:
    assert Money(MAX_MONEY).amount == MAX_MONEY
    assert Money(-MAX_MONEY).amount == -MAX_MONEY
    with pytest.raises(InvalidAmountError, match="exceed"):
        Money(MAX_MONEY + D("0.01"))


@pytest.mark.parametrize("bad", ["inr", "RUPEE", "IN", "", 356])
def test_invalid_currency_codes(bad: object) -> None:
    with pytest.raises(InvalidAmountError, match="currency"):
        Money(D("1"), bad)  # type: ignore[arg-type]


def test_money_is_immutable() -> None:
    price = Money(D("10"))
    with pytest.raises(AttributeError):
        price.amount = D("1")  # type: ignore[misc]


def test_zero_and_str() -> None:
    assert Money.zero().amount == D("0.00")
    assert Money.zero("USD").currency == "USD"
    assert str(Money.of("1874")) == "1874.00 INR"


# ------------------------------------------------------------------ arithmetic
def test_addition_is_exact() -> None:
    # The classic float bug: 0.1 + 0.2 == 0.30000000000000004
    assert Money.of("0.10") + Money.of("0.20") == Money.of("0.30")


def test_subtraction_can_go_negative_for_overspend() -> None:
    remaining = Money.of("2500") - Money.of("2626.50")
    assert remaining == Money.of("-126.50")
    assert remaining.is_negative


def test_require_non_negative() -> None:
    assert Money.of("0").require_non_negative() == Money.zero()
    with pytest.raises(InvalidAmountError, match="negative"):
        Money.of("-1").require_non_negative()


def test_currency_mismatch_is_refused() -> None:
    with pytest.raises(CurrencyMismatchError):
        Money.of("1") + Money.of("1", "USD")
    with pytest.raises(CurrencyMismatchError):
        Money.of("1") - Money.of("1", "USD")
    with pytest.raises(CurrencyMismatchError):
        _ = Money.of("1") < Money.of("2", "USD")


def test_arithmetic_with_non_money_is_a_type_error() -> None:
    with pytest.raises(TypeError):
        Money.of("1") + D("1")  # type: ignore[operator]


def test_times_multiplies_by_whole_numbers() -> None:
    assert Money.of("68").times(2) == Money.of("136")
    assert Money.of("19.99").times(3) == Money.of("59.97")
    assert Money.of("5").times(0) == Money.zero()


@pytest.mark.parametrize("bad", [1.5, D("2"), True, "2"])
def test_times_rejects_non_int_multipliers(bad: object) -> None:
    with pytest.raises(InvalidAmountError, match="int"):
        Money.of("1").times(bad)  # type: ignore[arg-type]


def test_times_rejects_negative_multiplier() -> None:
    with pytest.raises(InvalidAmountError, match="negative"):
        Money.of("1").times(-1)


def test_times_overflow_is_rejected() -> None:
    with pytest.raises(InvalidAmountError, match="exceed"):
        Money(MAX_MONEY).times(2)


def test_ordering() -> None:
    assert Money.of("1") < Money.of("2")
    assert Money.of("2") >= Money.of("2.00")
    assert max(Money.of("5"), Money.of("50"), Money.of("0.5")) == Money.of("50")


def test_sum_money() -> None:
    lines = [Money.of("136.00"), Money.of("265.00"), Money.of("0.01")]
    assert sum_money(lines) == Money.of("401.01")
    assert sum_money([]) == Money.zero()
    assert sum_money([], "USD") == Money.zero("USD")
    with pytest.raises(CurrencyMismatchError):
        sum_money([Money.of("1"), Money.of("1", "USD")])


def test_many_small_amounts_sum_exactly() -> None:
    assert sum_money([Money.of("0.01")] * 10_000) == Money.of("100.00")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (D("0.005"), D("0.01")),  # half-up (banker's rounding would give 0.00)
        (D("0.015"), D("0.02")),
        (D("0.025"), D("0.03")),  # half-even would give 0.02
        (D("2.344999"), D("2.34")),
        (D("-0.005"), D("-0.01")),
    ],
)
def test_display_rounding_is_half_up(value: Decimal, expected: Decimal) -> None:
    assert round_for_display(value) == expected


# ------------------------------------------------------------------ unit price
def test_unit_price_brief_example_two_by_500g() -> None:
    # Brief: ₹230 for 2 × 500 g = 1000 g -> exactly ₹230/kg.
    up = unit_price(Money.of("230"), qty("500", "g", pack_count=2))
    assert up.exact_amount == D("230")
    assert up.rounded == D("230.00")
    assert up.basis is UnitPriceBasis.PER_KG
    assert up.dimension is UnitDimension.MASS
    assert up.currency == "INR"


@pytest.mark.parametrize(
    ("price", "pack", "expected", "basis"),
    [
        ("240", qty("1", "kg"), D("240"), UnitPriceBasis.PER_KG),
        ("1050", qty("5", "kg"), D("210"), UnitPriceBasis.PER_KG),
        ("45", qty("200", "g"), D("225"), UnitPriceBasis.PER_KG),
        ("68", qty("1", "l"), D("68"), UnitPriceBasis.PER_LITRE),
        ("35", qty("500", "ml"), D("70"), UnitPriceBasis.PER_LITRE),
        ("84", qty("1", "dozen"), D("7"), UnitPriceBasis.PER_PIECE),
        ("60", qty("6", "pcs"), D("10"), UnitPriceBasis.PER_PIECE),
        ("0", qty("1", "kg"), D("0"), UnitPriceBasis.PER_KG),
    ],
)
def test_unit_prices(price: str, pack, expected: Decimal, basis: UnitPriceBasis) -> None:
    up = unit_price(Money.of(price), pack)
    assert up.exact_amount == expected
    assert up.basis is basis


def test_non_terminating_unit_price_rounds_only_for_display() -> None:
    up = unit_price(Money.of("100"), qty("3", "pc"))
    assert up.exact_amount.as_tuple().exponent < -20  # kept at high precision
    assert up.rounded == D("33.33")


def test_unit_price_rejects_negative_price() -> None:
    with pytest.raises(InvalidAmountError, match="negative"):
        unit_price(Money.of("-1"), qty("1", "kg"))


def test_unit_prices_are_only_comparable_on_the_same_basis() -> None:
    per_kg = unit_price(Money.of("240"), qty("1", "kg"))
    per_kg_other = unit_price(Money.of("230"), qty("500", "g", 2))
    per_litre = unit_price(Money.of("68"), qty("1", "l"))
    per_kg_usd = unit_price(Money.of("3", "USD"), qty("1", "kg"))
    assert per_kg.is_comparable_with(per_kg_other)
    assert not per_kg.is_comparable_with(per_litre)
    assert not per_kg.is_comparable_with(per_kg_usd)


# ------------------------------------------------------------------ packs needed
@pytest.mark.parametrize(
    ("requested", "pack", "expected"),
    [
        (qty("2", "l"), qty("1", "l"), 2),
        (qty("2", "l"), qty("500", "ml"), 4),
        (qty("2", "l"), qty("1.5", "l"), 2),  # 1 l surplus
        (qty("1", "kg"), qty("5", "kg"), 1),  # pack bigger than needed
        (qty("5", "kg"), qty("5", "kg"), 1),  # exact
        (qty("1000.001", "g"), qty("1", "kg"), 2),  # a hair over -> one more pack
        (qty("1", "dozen"), qty("6", "pcs"), 2),
        (qty("0.001", "kg"), qty("1", "g"), 1),
        (qty("999999999", "g"), qty("1", "g"), 999999999),  # very large, still exact
    ],
)
def test_packs_needed(requested, pack, expected: int) -> None:
    assert packs_needed(requested, pack) == expected


def test_packs_needed_without_requested_quantity_is_one() -> None:
    assert packs_needed(None, qty("1", "kg")) == 1


def test_packs_needed_refuses_mass_vs_volume() -> None:
    with pytest.raises(IncompatibleDimensionError):
        packs_needed(qty("1", "kg"), qty("1", "l"))


def test_surplus_base_quantity() -> None:
    assert surplus_base_quantity(qty("2", "l"), qty("1.5", "l"), 2) == D("1000")
    assert surplus_base_quantity(qty("2", "l"), qty("1", "l"), 2) == D("0")
    assert surplus_base_quantity(None, qty("1", "l"), 1) == D("0")
    with pytest.raises(IncompatibleDimensionError):
        surplus_base_quantity(qty("1", "kg"), qty("1", "l"), 1)


# ------------------------------------------------------------------ line cost
def test_line_cost() -> None:
    assert line_cost(Money.of("68"), 2) == Money.of("136")
    assert line_cost(Money.of("0"), 3) == Money.zero()


@pytest.mark.parametrize("bad", [0, -1, True, 1.0])
def test_line_cost_requires_positive_int_packs(bad: object) -> None:
    with pytest.raises(InvalidAmountError, match="packs"):
        line_cost(Money.of("1"), bad)  # type: ignore[arg-type]


def test_line_cost_rejects_negative_price() -> None:
    with pytest.raises(InvalidAmountError, match="negative"):
        line_cost(Money.of("-5"), 1)


def test_end_to_end_cheapest_option_example() -> None:
    """Architecture §7.2 worked example: compare three atta offers for a 5 kg need."""
    need = qty("5", "kg")
    offers = {
        "A 1 kg @240": (Money.of("240"), qty("1", "kg")),
        "B 2x500 g @230": (Money.of("230"), qty("500", "g", 2)),
        "C 5 kg @1050": (Money.of("1050"), qty("5", "kg")),
    }
    costs = {
        name: line_cost(price, packs_needed(need, pack)) for name, (price, pack) in offers.items()
    }
    assert costs == {
        "A 1 kg @240": Money.of("1200"),
        "B 2x500 g @230": Money.of("1150"),
        "C 5 kg @1050": Money.of("1050"),
    }
    assert min(costs, key=costs.__getitem__) == "C 5 kg @1050"
