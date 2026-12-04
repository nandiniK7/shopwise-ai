"""The ``ProductProvider`` interface (docs/architecture.md §4.5, §9.1).

A provider supplies catalogue data: products and offers with prices. The MVP has
exactly one implementation, :class:`~app.providers.seed.SeedCatalogProvider`,
which produces clearly labelled *demo* data from versioned JSON files. Real
providers (V3) must be verified against official APIs first (§9) and would
return ``data_source = "live"`` rows through the same shapes.

Providers return plain immutable values; persisting them is the job of
``app.services.catalogue_seed`` so a provider never touches the database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal, Protocol

DataSource = Literal["seed", "live"]
Availability = Literal["in_stock", "out_of_stock", "unknown"]


@dataclass(frozen=True, slots=True)
class CategoryRecord:
    slug: str
    name: str
    parent_slug: str | None


@dataclass(frozen=True, slots=True)
class BrandRecord:
    name: str
    normalized_name: str
    aliases: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ProviderRecord:
    code: str
    display_name: str
    is_fictional: bool
    integration_status: str
    website_url: str | None


@dataclass(frozen=True, slots=True)
class OfferRecord:
    provider_code: str
    price: Decimal
    mrp: Decimal | None
    currency: str
    availability: Availability
    product_url: str | None


@dataclass(frozen=True, slots=True)
class ProductRecord:
    name: str
    normalized_name: str
    brand_normalized_name: str | None
    category_slug: str
    variant: str | None
    package_quantity: Decimal
    package_unit: str
    pack_count: int
    unit_dimension: str
    base_quantity: Decimal
    search_document: str
    offers: tuple[OfferRecord, ...]


@dataclass(frozen=True, slots=True)
class CatalogueSnapshot:
    """Everything a provider knows, ready to be upserted."""

    data_source: DataSource
    fetched_at: datetime
    categories: tuple[CategoryRecord, ...]
    brands: tuple[BrandRecord, ...]
    providers: tuple[ProviderRecord, ...]
    products: tuple[ProductRecord, ...]


class ProductProvider(Protocol):
    code: str
    data_source: DataSource

    def load_catalogue(self) -> CatalogueSnapshot: ...
