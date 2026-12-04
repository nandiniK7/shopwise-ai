"""Exact money arithmetic, unit prices and packs-needed calculations.

Design rules (ADR-006, docs/architecture.md §7.2-7.3):

* Amounts are ``Decimal`` with at most 2 decimal places (paise). ``float`` is
  rejected everywhere: ``0.1 + 0.2 != 0.3`` in binary floating point.
* Addition, subtraction and multiplication by whole pack counts are exact.
* Division (unit prices) is computed at high precision and rounded *only* when
  presented, with an explicit rounding mode (ROUND_HALF_UP to 0.01).
* Mixed currencies are refused, never converted.
"""

from __future__ import annotations

import decimal
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from functools import total_ordering
from typing import Final

from app.domain.units import (
    NormalizedQuantity,
    UnitDimension,
    canonical_decimal,
    ensure_compatible,
)

DEFAULT_CURRENCY: Final = "INR"
MONEY_DECIMAL_PLACES: Final = 2
MONEY_QUANTUM: Final = Decimal("0.01")
# Mirrors NUMERIC(12,2) in the database.
MAX_MONEY: Final = Decimal("9999999999.99")
DISPLAY_ROUNDING: Final = ROUND_HALF_UP

_EXACT_CONTEXT: Final = decimal.Context(prec=34, traps=[decimal.Inexact, decimal.InvalidOperation])
# Unit prices need division, which may not terminate (₹100 / 3 pieces). 34 digits
# of precision keeps the error far below one paisa before display rounding.
_DIVISION_CONTEXT: Final = decimal.Context(prec=34, traps=[decimal.InvalidOperation])
_CURRENCY_CODE = re.compile(r"^[A-Z]{3}$")


# ------------------------------------------------------------------ errors
class MoneyError(ValueError):
    """Base class for money validation and arithmetic errors."""


class InvalidAmountError(MoneyError):
    """Amount has the wrong type, is non-finite, too precise or out of range."""


class CurrencyMismatchError(MoneyError):
    def __init__(self, left: str, right: str) -> None:
        super().__init__(f"cannot combine {left} with {right}")


# ------------------------------------------------------------------ Money
def _to_decimal(amount: Decimal | int | str) -> Decimal:
    if isinstance(amount, bool) or not isinstance(amount, Decimal | int | str):
        raise InvalidAmountError(f"amount must be Decimal, int or str, not {type(amount).__name__}")
    try:
        value = Decimal(amount.strip() if isinstance(amount, str) else amount)
    except decimal.InvalidOperation as exc:
        raise InvalidAmountError(f"not a valid amount: {amount!r}") from exc
    if not value.is_finite():
        raise InvalidAmountError("amount must be a finite number")
    return value


@total_ordering
@dataclass(frozen=True, slots=True)
class Money:
    """An exact amount of a single currency, e.g. ``Money(Decimal("230.00"))``.

    Negative amounts are allowed (a negative *remaining budget* means overspend);
    use :meth:`require_non_negative` where a negative value is invalid (prices).
    """

    amount: Decimal
    currency: str = DEFAULT_CURRENCY

    def __post_init__(self) -> None:
        value = _to_decimal(self.amount)
        # Reject rather than round: silently changing a price is a bug.
        # ("10.500" is fine — the extra zero is insignificant; "10.005" is not.)
        if value != value.quantize(MONEY_QUANTUM, rounding=decimal.ROUND_DOWN):
            raise InvalidAmountError(
                f"amount may have at most {MONEY_DECIMAL_PLACES} decimal places"
            )
        if abs(value) > MAX_MONEY:
            raise InvalidAmountError(f"amount must not exceed {MAX_MONEY}")
        if not isinstance(self.currency, str) or not _CURRENCY_CODE.fullmatch(self.currency):
            raise InvalidAmountError("currency must be a 3-letter upper-case ISO 4217 code")
        # Store with exactly 2 decimal places so equal amounts look identical.
        object.__setattr__(self, "amount", value.quantize(MONEY_QUANTUM, context=_EXACT_CONTEXT))

    # -- construction
    @classmethod
    def of(cls, amount: Decimal | int | str, currency: str = DEFAULT_CURRENCY) -> Money:
        """Convenience constructor: ``Money.of("230")`` == ``Money(Decimal("230.00"))``."""
        return cls(_to_decimal(amount), currency)

    @classmethod
    def zero(cls, currency: str = DEFAULT_CURRENCY) -> Money:
        return cls(Decimal("0.00"), currency)

    # -- arithmetic (all exact)
    def _check_currency(self, other: Money) -> None:
        if not isinstance(other, Money):
            raise TypeError(f"expected Money, got {type(other).__name__}")
        if other.currency != self.currency:
            raise CurrencyMismatchError(self.currency, other.currency)

    def __add__(self, other: Money) -> Money:
        self._check_currency(other)
        return Money(_EXACT_CONTEXT.add(self.amount, other.amount), self.currency)

    def __sub__(self, other: Money) -> Money:
        self._check_currency(other)
        return Money(_EXACT_CONTEXT.subtract(self.amount, other.amount), self.currency)

    def times(self, count: int) -> Money:
        """Multiply by a whole number (e.g. packs). Fractional multipliers are refused."""
        if isinstance(count, bool) or not isinstance(count, int):
            raise InvalidAmountError("multiplier must be an int")
        if count < 0:
            raise InvalidAmountError("multiplier must not be negative")
        return Money(_EXACT_CONTEXT.multiply(self.amount, count), self.currency)

    def __lt__(self, other: Money) -> bool:
        self._check_currency(other)
        return self.amount < other.amount

    # -- predicates
    @property
    def is_negative(self) -> bool:
        return self.amount < 0

    def require_non_negative(self) -> Money:
        if self.is_negative:
            raise InvalidAmountError("amount must not be negative")
        return self

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"


def sum_money(amounts: Iterable[Money], currency: str = DEFAULT_CURRENCY) -> Money:
    """Exact total of ``amounts``; an empty iterable sums to zero in ``currency``."""
    total = Money.zero(currency)
    for amount in amounts:
        total = total + amount
    return total


def round_for_display(amount: Decimal) -> Decimal:
    """Round a full-precision amount to paise using the explicit display rule."""
    return amount.quantize(MONEY_QUANTUM, rounding=DISPLAY_ROUNDING)


# ------------------------------------------------------------------ unit price
class UnitPriceBasis(StrEnum):
    PER_KG = "per_kg"
    PER_LITRE = "per_litre"
    PER_PIECE = "per_piece"


# Base units are g / ml / piece; display per kg / litre / piece.
_BASIS_BY_DIMENSION: Final = {
    UnitDimension.MASS: (UnitPriceBasis.PER_KG, Decimal(1000)),
    UnitDimension.VOLUME: (UnitPriceBasis.PER_LITRE, Decimal(1000)),
    UnitDimension.COUNT: (UnitPriceBasis.PER_PIECE, Decimal(1)),
}


@dataclass(frozen=True, slots=True)
class UnitPrice:
    """Price per standard unit. ``exact_amount`` is unrounded; use ``rounded`` to show."""

    exact_amount: Decimal
    currency: str
    basis: UnitPriceBasis
    dimension: UnitDimension

    @property
    def rounded(self) -> Decimal:
        return round_for_display(self.exact_amount)

    def is_comparable_with(self, other: UnitPrice) -> bool:
        """Unit prices may only be ranked against the same basis and currency."""
        return self.basis is other.basis and self.currency == other.currency


def unit_price(price: Money, pack: NormalizedQuantity) -> UnitPrice:
    """Price per kg / litre / piece for one pack.

    >>> from app.domain.units import normalize_quantity
    >>> up = unit_price(Money.of("230"), normalize_quantity(500, "g", pack_count=2))
    >>> (up.rounded, up.basis.value)
    (Decimal('230.00'), 'per_kg')
    """
    price.require_non_negative()
    basis, display_factor = _BASIS_BY_DIMENSION[pack.dimension]
    # Multiply before dividing so exact cases stay exact (230 × 1000 / 1000).
    exact = _DIVISION_CONTEXT.divide(
        _EXACT_CONTEXT.multiply(price.amount, display_factor), pack.base_quantity
    )
    return UnitPrice(canonical_decimal(exact), price.currency, basis, pack.dimension)


# ------------------------------------------------------------------ packs
def packs_needed(requested: NormalizedQuantity | None, pack: NormalizedQuantity) -> int:
    """Whole packs required to cover ``requested``: ⌈requested ÷ pack⌉.

    * No requested quantity -> 1 pack.
    * Dimensions must match (raises IncompatibleDimensionError for kg vs litre).
    * Uses exact ``divmod`` on Decimals, so exact multiples never round up wrongly.

    >>> from app.domain.units import normalize_quantity
    >>> packs_needed(normalize_quantity(2, "l"), normalize_quantity(500, "ml"))
    4
    """
    if requested is None:
        return 1
    ensure_compatible(requested.dimension, pack.dimension)
    whole, remainder = divmod(requested.base_quantity, pack.base_quantity)
    return int(whole) + (1 if remainder else 0)


def surplus_base_quantity(
    requested: NormalizedQuantity | None, pack: NormalizedQuantity, packs: int
) -> Decimal:
    """Base quantity bought beyond what was requested (shown so users can judge)."""
    if requested is None:
        return Decimal(0)
    ensure_compatible(requested.dimension, pack.dimension)
    bought = _EXACT_CONTEXT.multiply(pack.base_quantity, packs)
    return canonical_decimal(max(Decimal(0), bought - requested.base_quantity))


def line_cost(price: Money, packs: int) -> Money:
    """Total cost of buying ``packs`` packs at ``price`` each."""
    if isinstance(packs, bool) or not isinstance(packs, int) or packs < 1:
        raise InvalidAmountError("packs must be a positive int")
    return price.require_non_negative().times(packs)
