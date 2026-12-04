"""``SeedCatalogProvider``: the demo catalogue, expanded deterministically.

The JSON files in ``backend/seed/`` describe product *families* (brand, name,
category, pack sizes and an illustrative base price per kg / litre / piece).
This module expands each family into one product per pack size and derives a
demo price for each fictional provider:

    pack_price = unit_price × base_quantity ÷ display_factor
                 × (1 - size_discount) × provider_factor × variation

* ``size_discount`` — 0 % for a family's smallest pack, +4 % per larger size,
  capped at 12 % (bigger packs are usually cheaper per kg).
* ``provider_factor`` — per fictional provider (``providers.json``).
* ``variation`` — 0.97 … 1.03, from a SHA-256 of the product and provider, so it
  is stable across runs and machines (no ``random``).
* Prices are rounded to whole rupees (stored as 2-dp ``Decimal``); MRP is at
  least 12 % above the base price and never below any provider's price.
* About 85 % of (product, provider) pairs get an offer (every product gets at
  least one) and about 8 % of offers are out of stock — again hash-based.

All arithmetic uses ``Decimal``. Nothing here is a real price.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Final

from app.domain.units import UnitDimension, canonical_decimal, normalize_quantity
from app.providers.base import (
    Availability,
    BrandRecord,
    CatalogueSnapshot,
    CategoryRecord,
    DataSource,
    OfferRecord,
    ProductRecord,
    ProviderRecord,
)

SEED_DIR: Final = Path(__file__).resolve().parents[2] / "seed"
# The "seed time" recorded on every offer. Fixed (not now()) so re-seeding is a no-op.
SEED_FETCHED_AT: Final = datetime(2026, 11, 24, tzinfo=UTC)

_DISPLAY_FACTOR: Final = {
    UnitDimension.MASS: Decimal(1000),
    UnitDimension.VOLUME: Decimal(1000),
    UnitDimension.COUNT: Decimal(1),
}
_SIZE_DISCOUNT_STEP: Final = Decimal("0.04")
_SIZE_DISCOUNT_CAP: Final = Decimal("0.12")
_MRP_MARKUP: Final = Decimal("1.12")
_OFFER_PRESENCE_PERCENT: Final = 85
_OUT_OF_STOCK_PERCENT: Final = 8
_RUPEE: Final = Decimal(1)
_PAISE: Final = Decimal("0.01")

_SIZE: Final = re.compile(
    r"^\s*(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>[a-z]+)\s*(?:x\s*(?P<count>\d+))?\s*$", re.I
)


class SeedDataError(ValueError):
    """The seed files are inconsistent (unknown category/brand, bad size, ...)."""


def normalize_text(value: str) -> str:
    """Lower-case, NFKC-normalised, single-spaced text used for matching."""
    return " ".join(unicodedata.normalize("NFKC", value).lower().split())


def _stable_percent(*parts: str) -> int:
    """A deterministic number in 0..99 derived from ``parts``."""
    digest = hashlib.sha256("|".join(parts).encode()).digest()
    return int.from_bytes(digest[:4], "big") % 100


def _variation(*parts: str) -> Decimal:
    """A deterministic multiplier in 0.97 .. 1.03."""
    digest = hashlib.sha256(("v|" + "|".join(parts)).encode()).digest()
    return Decimal(970 + int.from_bytes(digest[:4], "big") % 61) / Decimal(1000)


def _whole_rupees(amount: Decimal) -> Decimal:
    return max(_RUPEE, amount.quantize(_RUPEE, rounding=ROUND_HALF_UP)).quantize(_PAISE)


@dataclass(frozen=True, slots=True)
class _Size:
    quantity: Decimal
    unit: str
    pack_count: int


def _parse_size(raw: str) -> _Size:
    match = _SIZE.match(raw)
    if match is None:
        raise SeedDataError(f"invalid pack size: {raw!r}")
    return _Size(Decimal(match["qty"]), match["unit"].lower(), int(match["count"] or 1))


def _read_json(directory: Path, name: str) -> dict[str, Any]:
    with (directory / name).open(encoding="utf-8") as handle:
        data: dict[str, Any] = json.load(handle)
    return data


class SeedCatalogProvider:
    """Builds the demo :class:`CatalogueSnapshot` from ``backend/seed/*.json``."""

    code = "seed"
    data_source: DataSource = "seed"

    def __init__(self, directory: Path = SEED_DIR) -> None:
        self._directory = directory

    def load_catalogue(self) -> CatalogueSnapshot:
        categories = tuple(
            CategoryRecord(slug=c["slug"], name=c["name"], parent_slug=c["parent"])
            for c in _read_json(self._directory, "categories.json")["categories"]
        )
        brands = tuple(
            BrandRecord(
                name=b["name"],
                normalized_name=normalize_text(b["name"]),
                aliases=tuple(sorted({normalize_text(a) for a in b["aliases"]})),
            )
            for b in _read_json(self._directory, "brands.json")["brands"]
        )
        provider_rows = _read_json(self._directory, "providers.json")["providers"]
        providers = tuple(
            ProviderRecord(
                code=p["code"],
                display_name=p["display_name"],
                is_fictional=True,
                integration_status="demo",
                website_url=None,
            )
            for p in provider_rows
        )
        factors = {p["code"]: Decimal(p["price_factor"]) for p in provider_rows}
        families = _read_json(self._directory, "product_families.json")["families"]
        products = self._expand(families, categories, brands, factors)
        return CatalogueSnapshot(
            data_source=self.data_source,
            fetched_at=SEED_FETCHED_AT,
            categories=categories,
            brands=brands,
            providers=providers,
            products=products,
        )

    # ------------------------------------------------------------------ expansion
    def _expand(
        self,
        families: list[dict[str, Any]],
        categories: tuple[CategoryRecord, ...],
        brands: tuple[BrandRecord, ...],
        factors: Mapping[str, Decimal],
    ) -> tuple[ProductRecord, ...]:
        category_by_slug = {c.slug: c for c in categories}
        brand_by_name = {b.name: b for b in brands}
        products: list[ProductRecord] = []
        identities: set[tuple[object, ...]] = set()
        for family in families:
            category = category_by_slug.get(family["category"])
            if category is None or category.parent_slug is None:
                raise SeedDataError(f"unknown leaf category: {family['category']!r}")
            brand = None
            if family["brand"] is not None:
                brand = brand_by_name.get(family["brand"])
                if brand is None:
                    raise SeedDataError(f"unknown brand: {family['brand']!r}")
            parent = category_by_slug[category.parent_slug]
            sizes = sorted(
                (_parse_size(s) for s in family["sizes"]),
                key=lambda s: normalize_quantity(s.quantity, s.unit, s.pack_count).base_quantity,
            )
            for size_rank, size in enumerate(sizes):
                product = self._product(family, brand, category, parent, size, size_rank, factors)
                identity = (
                    product.brand_normalized_name,
                    product.normalized_name,
                    product.variant,
                    product.unit_dimension,
                    product.base_quantity,
                    product.pack_count,
                )
                if identity in identities:
                    raise SeedDataError(f"duplicate product: {product.name} {size}")
                identities.add(identity)
                products.append(product)
        return tuple(products)

    def _product(
        self,
        family: dict[str, Any],
        brand: BrandRecord | None,
        category: CategoryRecord,
        parent: CategoryRecord,
        size: _Size,
        size_rank: int,
        factors: Mapping[str, Decimal],
    ) -> ProductRecord:
        quantity = normalize_quantity(size.quantity, size.unit, size.pack_count)
        family_name: str = family["name"]
        # "Aashirvaad" + "Shudh Chakki Atta"; avoid "Parle Parle-G ..." duplication.
        if brand is None or normalize_text(family_name).startswith(brand.normalized_name):
            name = family_name
        else:
            name = f"{brand.name} {family_name}"
        variant: str | None = family.get("variant")
        package_label = f"{canonical_decimal(quantity.quantity)} {quantity.unit.code}" + (
            f" x {quantity.pack_count}" if quantity.pack_count > 1 else ""
        )
        key = f"{normalize_text(name)}|{variant or ''}|{package_label}"

        # Illustrative base price for this pack (see module docstring).
        display_factor = _DISPLAY_FACTOR[quantity.dimension]
        discount = min(_SIZE_DISCOUNT_CAP, _SIZE_DISCOUNT_STEP * size_rank)
        base_price = (
            Decimal(family["unit_price"])
            * quantity.base_quantity
            / display_factor
            * (Decimal(1) - discount)
        )
        offers = self._offers(key, base_price, factors)

        search_terms = [name, variant or ""]
        if brand is not None:
            search_terms += [brand.name, *brand.aliases]
        search_terms += [category.name, parent.name]
        return ProductRecord(
            name=name,
            normalized_name=normalize_text(name),
            brand_normalized_name=brand.normalized_name if brand else None,
            category_slug=category.slug,
            variant=variant,
            package_quantity=quantity.quantity,
            package_unit=quantity.unit.code,
            pack_count=quantity.pack_count,
            unit_dimension=quantity.dimension.value,
            base_quantity=quantity.base_quantity,
            search_document=normalize_text(" ".join(t for t in search_terms if t)),
            offers=offers,
        )

    @staticmethod
    def _offers(
        key: str, base_price: Decimal, factors: Mapping[str, Decimal]
    ) -> tuple[OfferRecord, ...]:
        present = [c for c in factors if _stable_percent("offer", key, c) < _OFFER_PRESENCE_PERCENT]
        if not present:  # every product is sold somewhere
            present = [min(factors, key=lambda c: _stable_percent("offer", key, c))]
        prices = {
            code: _whole_rupees(base_price * factors[code] * _variation(key, code))
            for code in present
        }
        mrp = max(
            (base_price * _MRP_MARKUP).quantize(_RUPEE, rounding=ROUND_CEILING).quantize(_PAISE),
            *prices.values(),
        )
        offers = []
        for code in factors:  # file order -> stable output order
            if code not in prices:
                continue
            availability: Availability = (
                "out_of_stock"
                if _stable_percent("stock", key, code) < _OUT_OF_STOCK_PERCENT
                else "in_stock"
            )
            offers.append(
                OfferRecord(
                    provider_code=code,
                    price=prices[code],
                    mrp=mrp,
                    currency="INR",
                    availability=availability,
                    product_url=None,
                )
            )
        return tuple(offers)
