"""Response bodies for the catalogue and matching (docs/api-specification.md §8-9).

Money, quantities and unit prices are decimal STRINGS. Every price carries
``data_source`` so clients can label demo data ("seed") as such.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field

from app.domain.money import Money, unit_price
from app.domain.units import canonical_decimal, normalize_quantity
from app.models.catalogue import Category, Product, ProductMatch, ProductOffer, Provider

UnitPriceBasis = Literal["per_kg", "per_litre", "per_piece"]


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def _qty(value: Decimal) -> str:
    return str(canonical_decimal(value))


def unit_price_of(product: Product, price: Decimal, currency: str = "INR") -> tuple[str, str]:
    """(unit price rounded to paise, basis) for one pack of ``product`` at ``price``."""
    pack = normalize_quantity(product.package_quantity, product.package_unit, product.pack_count)
    result = unit_price(Money.of(price, currency), pack)
    return _money(result.rounded), result.basis.value


def package_label(product: Product) -> str:
    label = f"{_qty(product.package_quantity)} {product.package_unit}"
    return f"{label} × {product.pack_count}" if product.pack_count > 1 else label


class BrandRef(BaseModel):
    id: uuid.UUID
    name: str


class CategoryRef(BaseModel):
    id: uuid.UUID
    name: str
    slug: str


class PackageOut(BaseModel):
    quantity: str
    unit: str
    pack_count: int
    unit_dimension: str
    base_quantity: str
    label: str


class PriceOut(BaseModel):
    amount: str
    currency: str
    unit_price: str
    unit_price_basis: UnitPriceBasis


class ProductOut(BaseModel):
    id: uuid.UUID
    name: str
    brand: BrandRef | None
    category: CategoryRef
    variant: str | None
    package: PackageOut
    data_source: str
    lowest_price: PriceOut | None

    @classmethod
    def build(cls, product: Product, lowest_price: Decimal | None) -> Self:
        price = None
        if lowest_price is not None:
            amount, basis = unit_price_of(product, lowest_price)
            price = PriceOut(
                amount=_money(lowest_price),
                currency="INR",
                unit_price=amount,
                unit_price_basis=basis,  # type: ignore[arg-type]
            )
        return cls(
            id=product.id,
            name=product.name,
            brand=BrandRef(id=product.brand.id, name=product.brand.name) if product.brand else None,
            category=CategoryRef(
                id=product.category.id, name=product.category.name, slug=product.category.slug
            ),
            variant=product.variant,
            package=PackageOut(
                quantity=_qty(product.package_quantity),
                unit=product.package_unit,
                pack_count=product.pack_count,
                unit_dimension=product.unit_dimension,
                base_quantity=_qty(product.base_quantity),
                label=package_label(product),
            ),
            data_source=product.data_source,
            lowest_price=price,
        )


class ProviderRef(BaseModel):
    id: uuid.UUID
    code: str
    display_name: str
    is_fictional: bool


class OfferOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    provider: ProviderRef
    price: str
    mrp: str | None
    currency: str
    unit_price: str | None
    unit_price_basis: UnitPriceBasis | None
    unit_price_status: Literal["ok", "unknown_quantity"]
    availability: str
    product_url: str | None
    data_source: str
    fetched_at: datetime

    @classmethod
    def build(cls, offer: ProductOffer, product: Product) -> Self:
        amount, basis = unit_price_of(product, offer.price, offer.currency)
        return cls(
            id=offer.id,
            product_id=offer.product_id,
            provider=ProviderRef(
                id=offer.provider.id,
                code=offer.provider.code,
                display_name=offer.provider.display_name,
                is_fictional=offer.provider.is_fictional,
            ),
            price=_money(offer.price),
            mrp=_money(offer.mrp) if offer.mrp is not None else None,
            currency=offer.currency,
            unit_price=amount,
            unit_price_basis=basis,  # type: ignore[arg-type]
            unit_price_status="ok",
            availability=offer.availability,
            product_url=offer.product_url,
            data_source=offer.data_source,
            fetched_at=offer.fetched_at,
        )


class ProductPage(BaseModel):
    items: list[ProductOut]
    total: int
    limit: int
    offset: int
    contains_demo_data: bool = Field(
        description="True when any returned price is illustrative demo data (data_source=seed)."
    )


class ProductDetailOut(ProductOut):
    description: str | None
    offers: list[OfferOut]


class OffersOut(BaseModel):
    items: list[OfferOut]
    contains_demo_data: bool


class CategoryNode(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    children: list[CategoryNode]

    @classmethod
    def tree(cls, categories: Sequence[Category]) -> list[CategoryNode]:
        nodes = {c.id: cls(id=c.id, name=c.name, slug=c.slug, children=[]) for c in categories}
        roots: list[CategoryNode] = []
        for c in categories:
            if c.parent_id is not None and c.parent_id in nodes:
                nodes[c.parent_id].children.append(nodes[c.id])
            else:
                roots.append(nodes[c.id])
        return roots


class CategoriesOut(BaseModel):
    items: list[CategoryNode]


class ProviderOut(BaseModel):
    id: uuid.UUID
    code: str
    display_name: str
    integration_status: str
    is_fictional: bool
    website_url: str | None

    @classmethod
    def build(cls, provider: Provider) -> Self:
        return cls(
            id=provider.id,
            code=provider.code,
            display_name=provider.display_name,
            integration_status=provider.integration_status,
            is_fictional=provider.is_fictional,
            website_url=provider.website_url,
        )


class ProvidersOut(BaseModel):
    items: list[ProviderOut]


# ------------------------------------------------------------------ matching
class MatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_alternatives: bool = True


class ListMatchRequest(MatchRequest):
    only_pending: bool = False


class ManualMatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: uuid.UUID


class ProductMatchOut(BaseModel):
    id: uuid.UUID
    match_type: Literal["exact", "alternative", "manual"]
    score: str
    rank: int
    algorithm_version: str
    product: ProductOut
    offers: list[OfferOut]
    reasons: dict[str, Any]
    created_at: datetime

    @classmethod
    def build(
        cls, match: ProductMatch, lowest_price: Decimal | None, offers: Sequence[ProductOffer]
    ) -> Self:
        return cls(
            id=match.id,
            match_type=match.match_type,  # type: ignore[arg-type]
            score=f"{match.score:.4f}",
            rank=match.rank,
            algorithm_version=match.algorithm_version,
            product=ProductOut.build(match.product, lowest_price),
            offers=[OfferOut.build(o, match.product) for o in offers],
            reasons=match.reasons,
            created_at=match.created_at,
        )


MatchStatus = Literal["matched", "alternatives_only", "unmatched", "not_computed"]
UnmatchedReasonOut = Literal["no_candidates", "all_incompatible_dimension", "below_threshold"]


class ItemMatchesOut(BaseModel):
    item_id: uuid.UUID
    algorithm_version: str
    status: MatchStatus
    matched_at: datetime | None
    exact: list[ProductMatchOut]
    alternatives: list[ProductMatchOut]
    manual: list[ProductMatchOut]
    unmatched_reason: UnmatchedReasonOut | None
    contains_demo_data: bool


class ListMatchesOut(BaseModel):
    list_id: uuid.UUID
    algorithm_version: str
    results: list[ItemMatchesOut]
    contains_demo_data: bool


class SelectedOfferOut(BaseModel):
    """What the item's chosen offer is, so a reload shows the selection."""

    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    package_label: str
    provider_code: str
    provider_display_name: str
    price: str
    currency: str
    unit_price: str
    unit_price_basis: UnitPriceBasis
    availability: str
    data_source: str

    @classmethod
    def build(cls, offer: ProductOffer) -> Self:
        product = offer.product
        amount, basis = unit_price_of(product, offer.price, offer.currency)
        return cls(
            id=offer.id,
            product_id=product.id,
            product_name=product.name,
            package_label=package_label(product),
            provider_code=offer.provider.code,
            provider_display_name=offer.provider.display_name,
            price=_money(offer.price),
            currency=offer.currency,
            unit_price=amount,
            unit_price_basis=basis,  # type: ignore[arg-type]
            availability=offer.availability,
            data_source=offer.data_source,
        )
