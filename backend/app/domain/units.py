"""Units of measure: alias resolution, dimensions and base-quantity conversion.

Every quantity in ShopWise is normalized to a *base quantity* in its dimension's
base unit, so pack sizes can be compared fairly (docs/architecture.md §7.1):

=========  ==========  =========================
Dimension  Base unit   Canonical units (factor)
=========  ==========  =========================
mass       gram        mg (0.001), g (1), kg (1000)
volume     millilitre  ml (1), l (1000)
count      piece       pc (1), dozen (12)
=========  ==========  =========================

Rules enforced here:

* Quantities are ``Decimal`` (or ``int``); ``float`` is rejected because binary
  floating point cannot represent values like 0.1 exactly.
* Unknown units raise :class:`UnknownUnitError` — they are never guessed.
* Conversion only happens *within* a dimension. Mass and volume are never
  compared: that would require a density we do not have.
"""

from __future__ import annotations

import decimal
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

# Limits mirror the database columns (docs/database-design.md):
#   user-facing quantity -> NUMERIC(12,3); base quantity -> NUMERIC(14,3)
QUANTITY_DECIMAL_PLACES: Final = 3
MAX_QUANTITY: Final = Decimal("999999999.999")
MAX_BASE_QUANTITY: Final = Decimal("99999999999.999")
MAX_PACK_COUNT: Final = 1000

# Precision for intermediate arithmetic. Inputs have at most 15 significant digits
# and factors at most 4, so 34 digits can never round; the Inexact trap proves it.
_EXACT_CONTEXT: Final = decimal.Context(prec=34, traps=[decimal.Inexact, decimal.InvalidOperation])


class UnitDimension(StrEnum):
    """What a unit measures. Values are stored in the database as-is."""

    MASS = "mass"
    VOLUME = "volume"
    COUNT = "count"


@dataclass(frozen=True, slots=True)
class Unit:
    """A canonical unit and its exact conversion factor to the dimension's base unit."""

    code: str
    dimension: UnitDimension
    factor_to_base: Decimal


# ------------------------------------------------------------------ errors
class UnitError(ValueError):
    """Base class for all unit/quantity validation errors."""


class UnknownUnitError(UnitError):
    def __init__(self, raw_unit: object) -> None:
        super().__init__(f"unknown unit: {raw_unit!r}")
        self.raw_unit = raw_unit


class IncompatibleDimensionError(UnitError):
    def __init__(self, left: UnitDimension, right: UnitDimension) -> None:
        super().__init__(f"cannot compare or convert {left.value} with {right.value}")
        self.left = left
        self.right = right


class InvalidQuantityError(UnitError):
    """Quantity is the wrong type, non-finite, non-positive, too precise or too large."""


# ------------------------------------------------------------------ unit table
UNITS: Final[MappingProxyType[str, Unit]] = MappingProxyType(
    {
        "mg": Unit("mg", UnitDimension.MASS, Decimal("0.001")),
        "g": Unit("g", UnitDimension.MASS, Decimal("1")),
        "kg": Unit("kg", UnitDimension.MASS, Decimal("1000")),
        "ml": Unit("ml", UnitDimension.VOLUME, Decimal("1")),
        "l": Unit("l", UnitDimension.VOLUME, Decimal("1000")),
        "pc": Unit("pc", UnitDimension.COUNT, Decimal("1")),
        "dozen": Unit("dozen", UnitDimension.COUNT, Decimal("12")),
    }
)

BASE_UNIT_CODES: Final[MappingProxyType[UnitDimension, str]] = MappingProxyType(
    {UnitDimension.MASS: "g", UnitDimension.VOLUME: "ml", UnitDimension.COUNT: "pc"}
)

_ALIASES: Final[MappingProxyType[str, str]] = MappingProxyType(
    {
        # mass
        "milligram": "mg", "milligrams": "mg", "mgs": "mg",
        "gm": "g", "gms": "g", "gr": "g", "gram": "g", "grams": "g", "gramme": "g", "grammes": "g",
        "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg",
        # volume
        "millilitre": "ml", "millilitres": "ml", "milliliter": "ml", "milliliters": "ml",
        "mls": "ml",
        "ltr": "l", "ltrs": "l", "lt": "l", "litre": "l", "litres": "l", "liter": "l",
        "liters": "l",
        # count
        "pcs": "pc", "piece": "pc", "pieces": "pc", "nos": "pc", "no": "pc",
        "unit": "pc", "units": "pc", "pack": "pc", "packs": "pc",
        "packet": "pc", "packets": "pc", "pkt": "pc", "pkts": "pc",
        "dz": "dozen", "dozens": "dozen",
    }
)  # fmt: skip


def unit_spellings() -> frozenset[str]:
    """Every accepted spelling (canonical codes and aliases), lower-case.

    Used by the text parser to recognise units in free text; ``resolve_unit``
    remains the only way to turn a spelling into a ``Unit``.
    """
    return frozenset(UNITS) | frozenset(_ALIASES)


def resolve_unit(raw_unit: str) -> Unit:
    """Resolve a user-typed unit (any case, aliases, trailing dot) to a canonical Unit.

    >>> resolve_unit(" KGs ").code
    'kg'
    """
    if not isinstance(raw_unit, str):
        raise UnknownUnitError(raw_unit)
    key = raw_unit.strip().lower().removesuffix(".").strip()
    code = key if key in UNITS else _ALIASES.get(key)
    if code is None:
        raise UnknownUnitError(raw_unit)
    return UNITS[code]


def dimension_of(raw_unit: str) -> UnitDimension:
    """Return the dimension a unit measures (raises UnknownUnitError)."""
    return resolve_unit(raw_unit).dimension


def ensure_compatible(left: UnitDimension, right: UnitDimension) -> UnitDimension:
    """Return the shared dimension or raise IncompatibleDimensionError."""
    if left is not right:
        raise IncompatibleDimensionError(left, right)
    return left


def are_compatible(left_unit: str, right_unit: str) -> bool:
    """True if both units measure the same dimension (raises on unknown units)."""
    return resolve_unit(left_unit).dimension is resolve_unit(right_unit).dimension


# ------------------------------------------------------------------ quantities
def _decimal_places(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    assert isinstance(exponent, int)  # noqa: S101 - finite values only reach here
    return max(0, -exponent)


def canonical_decimal(value: Decimal) -> Decimal:
    """Strip insignificant trailing zeros while staying in fixed-point notation.

    ``Decimal("1500.000")`` -> ``Decimal("1500")`` (``normalize()`` alone would give
    ``1.5E+3``); ``Decimal("0.250")`` -> ``Decimal("0.25")``.
    """
    if value == value.to_integral_value():
        return value.quantize(Decimal(1))
    return value.normalize()


def validate_quantity(quantity: Decimal | int) -> Decimal:
    """Validate a user-facing quantity and return it as a Decimal.

    Accepts ``Decimal`` or ``int``. Rejects ``float`` and ``bool``, NaN/Infinity,
    zero and negatives, more than 3 decimal places, and values above MAX_QUANTITY.
    Excess precision is rejected rather than silently rounded.
    """
    if isinstance(quantity, bool) or not isinstance(quantity, Decimal | int):
        raise InvalidQuantityError(
            f"quantity must be Decimal or int, not {type(quantity).__name__}"
        )
    value = Decimal(quantity)
    if not value.is_finite():
        raise InvalidQuantityError("quantity must be a finite number")
    if value <= 0:
        raise InvalidQuantityError("quantity must be greater than zero")
    if _decimal_places(value.normalize()) > QUANTITY_DECIMAL_PLACES:
        raise InvalidQuantityError(
            f"quantity may have at most {QUANTITY_DECIMAL_PLACES} decimal places"
        )
    if value > MAX_QUANTITY:
        raise InvalidQuantityError(f"quantity must not exceed {MAX_QUANTITY}")
    return value


def validate_pack_count(pack_count: int) -> int:
    """Pack count is a whole number of packs: 1 ≤ n ≤ MAX_PACK_COUNT."""
    if isinstance(pack_count, bool) or not isinstance(pack_count, int):
        raise InvalidQuantityError("pack_count must be an int")
    if not 1 <= pack_count <= MAX_PACK_COUNT:
        raise InvalidQuantityError(f"pack_count must be between 1 and {MAX_PACK_COUNT}")
    return pack_count


def to_base_quantity(quantity: Decimal | int, raw_unit: str, pack_count: int = 1) -> Decimal:
    """Convert ``quantity`` of ``raw_unit`` (× ``pack_count``) to the base unit, exactly.

    >>> to_base_quantity(Decimal("1.5"), "kg")
    Decimal('1500')
    >>> to_base_quantity(500, "g", pack_count=2)
    Decimal('1000')
    """
    value = validate_quantity(quantity)
    unit = resolve_unit(raw_unit)
    packs = validate_pack_count(pack_count)

    base = _EXACT_CONTEXT.multiply(_EXACT_CONTEXT.multiply(value, unit.factor_to_base), packs)
    if base > MAX_BASE_QUANTITY:
        raise InvalidQuantityError(f"base quantity must not exceed {MAX_BASE_QUANTITY}")
    if _decimal_places(base.normalize()) > QUANTITY_DECIMAL_PLACES:
        # e.g. 0.5 mg = 0.0005 g cannot be stored in NUMERIC(14,3).
        raise InvalidQuantityError("quantity is too small to represent in the base unit")
    return canonical_decimal(base)


def convert(quantity: Decimal | int, from_unit: str, to_unit: str) -> Decimal:
    """Convert between two units of the same dimension.

    Raises IncompatibleDimensionError for e.g. ``kg`` → ``ml``. Results that are
    not exact within 34 significant digits raise ``decimal.Inexact`` rather than
    being silently rounded (cannot happen with the current factor table).
    """
    source = resolve_unit(from_unit)
    target = resolve_unit(to_unit)
    ensure_compatible(source.dimension, target.dimension)
    value = validate_quantity(quantity)
    base = _EXACT_CONTEXT.multiply(value, source.factor_to_base)
    result = _EXACT_CONTEXT.divide(base, target.factor_to_base)
    return canonical_decimal(result)


@dataclass(frozen=True, slots=True)
class NormalizedQuantity:
    """A validated quantity in all the forms the system needs.

    ``quantity``/``unit`` are what the user sees ("5 kg"); ``base_quantity`` is what
    comparisons use (5000 g); ``pack_count`` covers multi-packs ("500 g × 2").
    """

    quantity: Decimal
    unit: Unit
    pack_count: int
    base_quantity: Decimal

    @property
    def dimension(self) -> UnitDimension:
        return self.unit.dimension


def normalize_quantity(
    quantity: Decimal | int, raw_unit: str, pack_count: int = 1
) -> NormalizedQuantity:
    """Validate and normalize a quantity, resolving the unit alias.

    >>> q = normalize_quantity(Decimal("2"), "litres")
    >>> (q.unit.code, q.dimension.value, q.base_quantity)
    ('l', 'volume', Decimal('2000'))
    """
    base = to_base_quantity(quantity, raw_unit, pack_count)
    return NormalizedQuantity(
        quantity=validate_quantity(quantity),
        unit=resolve_unit(raw_unit),
        pack_count=pack_count,
        base_quantity=base,
    )
