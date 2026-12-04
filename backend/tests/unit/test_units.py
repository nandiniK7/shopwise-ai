"""Tests for app.domain.units — alias resolution, dimensions, conversion, validation."""

from decimal import Decimal

import pytest

from app.domain.units import (
    MAX_BASE_QUANTITY,
    MAX_PACK_COUNT,
    MAX_QUANTITY,
    UNITS,
    IncompatibleDimensionError,
    InvalidQuantityError,
    UnitDimension,
    UnknownUnitError,
    are_compatible,
    canonical_decimal,
    convert,
    dimension_of,
    ensure_compatible,
    normalize_quantity,
    resolve_unit,
    to_base_quantity,
    validate_pack_count,
    validate_quantity,
)

D = Decimal


# ------------------------------------------------------------------ aliases
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # aliases required by the Sprint 1 brief
        ("kgs", "kg"),
        ("grams", "g"),
        ("ltr", "l"),
        ("litre", "l"),
        ("litres", "l"),
        ("pcs", "pc"),
        ("pieces", "pc"),
        # canonical codes resolve to themselves
        ("kg", "kg"),
        ("g", "g"),
        ("mg", "mg"),
        ("l", "l"),
        ("ml", "ml"),
        ("pc", "pc"),
        ("dozen", "dozen"),
        # other common spellings
        ("gm", "g"),
        ("gms", "g"),
        ("kilo", "kg"),
        ("liter", "l"),
        ("liters", "l"),
        ("millilitres", "ml"),
        ("nos", "pc"),
        ("dz", "dozen"),
    ],
)
def test_resolve_unit_aliases(raw: str, expected: str) -> None:
    assert resolve_unit(raw).code == expected


@pytest.mark.parametrize("raw", ["KG", " Kgs ", "LTR.", "Litres", "  pcs. "])
def test_resolve_unit_ignores_case_whitespace_and_trailing_dot(raw: str) -> None:
    assert resolve_unit(raw).code in UNITS


@pytest.mark.parametrize("raw", ["", " ", "kilogramz", "lb", "oz", "cup", "tsp", "k g", "5kg"])
def test_unknown_units_are_rejected_not_guessed(raw: str) -> None:
    with pytest.raises(UnknownUnitError):
        resolve_unit(raw)


@pytest.mark.parametrize("raw", [None, 1, 1.0, b"kg"])
def test_non_string_units_are_rejected(raw: object) -> None:
    with pytest.raises(UnknownUnitError):
        resolve_unit(raw)  # type: ignore[arg-type]


def test_unknown_unit_error_keeps_raw_value() -> None:
    with pytest.raises(UnknownUnitError) as info:
        resolve_unit("furlong")
    assert info.value.raw_unit == "furlong"
    assert "furlong" in str(info.value)


# ------------------------------------------------------------------ dimensions
@pytest.mark.parametrize(
    ("raw", "dimension"),
    [
        ("mg", UnitDimension.MASS),
        ("g", UnitDimension.MASS),
        ("kg", UnitDimension.MASS),
        ("ml", UnitDimension.VOLUME),
        ("l", UnitDimension.VOLUME),
        ("pc", UnitDimension.COUNT),
        ("dozen", UnitDimension.COUNT),
    ],
)
def test_dimension_of(raw: str, dimension: UnitDimension) -> None:
    assert dimension_of(raw) is dimension


def test_every_unit_factor_is_a_positive_decimal() -> None:
    for unit in UNITS.values():
        assert isinstance(unit.factor_to_base, Decimal)
        assert unit.factor_to_base > 0


def test_ensure_compatible_returns_shared_dimension() -> None:
    assert ensure_compatible(UnitDimension.MASS, UnitDimension.MASS) is UnitDimension.MASS


@pytest.mark.parametrize(
    ("left", "right"),
    [
        (UnitDimension.MASS, UnitDimension.VOLUME),
        (UnitDimension.VOLUME, UnitDimension.MASS),
        (UnitDimension.MASS, UnitDimension.COUNT),
        (UnitDimension.VOLUME, UnitDimension.COUNT),
    ],
)
def test_mass_volume_and_count_are_never_compatible(
    left: UnitDimension, right: UnitDimension
) -> None:
    with pytest.raises(IncompatibleDimensionError) as info:
        ensure_compatible(left, right)
    assert info.value.left is left
    assert info.value.right is right


def test_are_compatible() -> None:
    assert are_compatible("kg", "grams")
    assert are_compatible("ltr", "ml")
    assert are_compatible("dozen", "pcs")
    assert not are_compatible("kg", "l")
    assert not are_compatible("ml", "pc")
    with pytest.raises(UnknownUnitError):
        are_compatible("kg", "bushel")


# ------------------------------------------------------------------ base quantity
@pytest.mark.parametrize(
    ("quantity", "unit", "pack_count", "expected"),
    [
        (D("1.5"), "kg", 1, D("1500")),
        (D("5"), "kg", 1, D("5000")),
        (500, "g", 2, D("1000")),  # 2 × 500 g multipack
        (D("250"), "mg", 1, D("0.25")),
        (D("1"), "mg", 1, D("0.001")),
        (D("2"), "litres", 1, D("2000")),
        (D("0.5"), "l", 1, D("500")),
        (D("200"), "ml", 6, D("1200")),
        (12, "pcs", 1, D("12")),
        (1, "dozen", 1, D("12")),
        (D("0.5"), "dozen", 1, D("6")),
        (D("0.001"), "kg", 1, D("1")),
    ],
)
def test_to_base_quantity(
    quantity: Decimal | int, unit: str, pack_count: int, expected: Decimal
) -> None:
    result = to_base_quantity(quantity, unit, pack_count)
    assert result == expected
    assert isinstance(result, Decimal)


def test_base_quantity_is_fixed_point_not_scientific() -> None:
    # Decimal.normalize() alone would render 1500 as "1.5E+3".
    assert str(to_base_quantity(D("1.500"), "kg")) == "1500"
    assert str(to_base_quantity(D("0.250"), "kg")) == "250"


def test_base_quantity_is_exact_for_classic_float_trap() -> None:
    # 0.1 + 0.2 kg must be exactly 300 g (float arithmetic gives 300.00000000000006).
    assert to_base_quantity(D("0.1"), "kg") + to_base_quantity(D("0.2"), "kg") == D("300")


def test_very_large_quantity_within_limits() -> None:
    assert to_base_quantity(MAX_QUANTITY, "g") == MAX_QUANTITY


def test_base_quantity_overflow_is_rejected() -> None:
    with pytest.raises(InvalidQuantityError, match="base quantity"):
        to_base_quantity(MAX_QUANTITY, "kg")  # ~1e12 g > NUMERIC(14,3)
    assert MAX_BASE_QUANTITY > MAX_QUANTITY


def test_quantity_too_small_for_base_unit_is_rejected() -> None:
    with pytest.raises(InvalidQuantityError, match="too small"):
        to_base_quantity(D("0.5"), "mg")  # 0.0005 g needs 4 decimal places


# ------------------------------------------------------------------ validation
@pytest.mark.parametrize("bad", [D("0"), 0, D("-1"), -5, D("-0.001"), D("-0")])
def test_zero_and_negative_quantities_are_rejected(bad: Decimal | int) -> None:
    with pytest.raises(InvalidQuantityError, match="greater than zero"):
        validate_quantity(bad)


@pytest.mark.parametrize("bad", [1.5, 0.1, True, False, "5", None])
def test_float_bool_and_other_types_are_rejected(bad: object) -> None:
    with pytest.raises(InvalidQuantityError, match="must be Decimal or int"):
        validate_quantity(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D("-Infinity"), D("sNaN")])
def test_non_finite_quantities_are_rejected(bad: Decimal) -> None:
    with pytest.raises(InvalidQuantityError, match="finite"):
        validate_quantity(bad)


def test_more_than_three_decimal_places_is_rejected_not_rounded() -> None:
    with pytest.raises(InvalidQuantityError, match="decimal places"):
        validate_quantity(D("1.2345"))


def test_trailing_zeros_beyond_three_places_are_allowed() -> None:
    assert validate_quantity(D("1.50000")) == D("1.5")


def test_quantity_above_maximum_is_rejected() -> None:
    assert validate_quantity(MAX_QUANTITY) == MAX_QUANTITY
    with pytest.raises(InvalidQuantityError, match="exceed"):
        validate_quantity(MAX_QUANTITY + D("0.001"))
    with pytest.raises(InvalidQuantityError, match="exceed"):
        validate_quantity(D("1E+30"))


def test_int_quantities_are_accepted() -> None:
    assert validate_quantity(3) == D("3")


@pytest.mark.parametrize("good", [1, 2, MAX_PACK_COUNT])
def test_valid_pack_counts(good: int) -> None:
    assert validate_pack_count(good) == good


@pytest.mark.parametrize("bad", [0, -1, MAX_PACK_COUNT + 1])
def test_pack_count_out_of_range(bad: int) -> None:
    with pytest.raises(InvalidQuantityError, match="between"):
        validate_pack_count(bad)


@pytest.mark.parametrize("bad", [True, 2.0, D("2"), "2"])
def test_pack_count_must_be_int(bad: object) -> None:
    with pytest.raises(InvalidQuantityError, match="must be an int"):
        validate_pack_count(bad)  # type: ignore[arg-type]


# ------------------------------------------------------------------ convert
@pytest.mark.parametrize(
    ("quantity", "source", "target", "expected"),
    [
        (D("1"), "kg", "g", D("1000")),
        (D("1500"), "g", "kg", D("1.5")),
        (D("1"), "kg", "mg", D("1000000")),
        (D("1"), "mg", "kg", D("0.000001")),
        (D("750"), "ml", "l", D("0.75")),
        (D("2"), "l", "ml", D("2000")),
        (D("24"), "pc", "dozen", D("2")),
        (D("1"), "dozen", "pcs", D("12")),
        (D("5"), "kg", "kgs", D("5")),
    ],
)
def test_convert_within_dimension(
    quantity: Decimal, source: str, target: str, expected: Decimal
) -> None:
    assert convert(quantity, source, target) == expected


@pytest.mark.parametrize(
    ("source", "target"), [("kg", "ml"), ("l", "g"), ("pc", "kg"), ("ml", "dozen")]
)
def test_convert_across_dimensions_is_refused(source: str, target: str) -> None:
    with pytest.raises(IncompatibleDimensionError):
        convert(D("1"), source, target)


def test_convert_validates_quantity_and_units() -> None:
    with pytest.raises(InvalidQuantityError):
        convert(D("-1"), "kg", "g")
    with pytest.raises(UnknownUnitError):
        convert(D("1"), "kg", "stone")


# ------------------------------------------------------------------ normalize_quantity
def test_normalize_quantity_returns_all_forms() -> None:
    q = normalize_quantity(D("500"), "gms", pack_count=2)
    assert q.quantity == D("500")
    assert q.unit.code == "g"
    assert q.pack_count == 2
    assert q.base_quantity == D("1000")
    assert q.dimension is UnitDimension.MASS


def test_normalize_quantity_is_immutable() -> None:
    q = normalize_quantity(1, "l")
    with pytest.raises(AttributeError):
        q.quantity = D("2")  # type: ignore[misc]


@pytest.mark.parametrize(
    ("value", "expected"),
    [(D("1500.000"), "1500"), (D("0.250"), "0.25"), (D("12"), "12"), (D("0.001"), "0.001")],
)
def test_canonical_decimal(value: Decimal, expected: str) -> None:
    assert str(canonical_decimal(value)) == expected


@pytest.mark.parametrize("alias", ["packet", "Packets", "pkt", "PKTS"])
def test_packet_aliases_are_counts(alias: str) -> None:
    assert resolve_unit(alias).code == "pc"
