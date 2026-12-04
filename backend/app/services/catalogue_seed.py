"""Idempotent import of a :class:`CatalogueSnapshot` into the database.

Each record is looked up by its natural key (category slug, brand normalized
name, provider code, product identity, (product, provider) for offers), then
inserted when missing or updated only when a value actually differs. Running
the import twice therefore changes nothing the second time, and ``updated_at``
moves only for rows that really changed.

Nothing is ever deleted: rows that disappear from the seed files stay (they
may be referenced by users' selections and matches).
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalogue import Brand, Category, Product, ProductOffer, Provider
from app.providers.base import CatalogueSnapshot, ProductProvider

logger = logging.getLogger(__name__)


@dataclass
class SeedReport:
    inserted: Counter[str] = field(default_factory=Counter)
    updated: Counter[str] = field(default_factory=Counter)
    unchanged: Counter[str] = field(default_factory=Counter)

    @property
    def changed(self) -> int:
        return sum(self.inserted.values()) + sum(self.updated.values())

    def as_dict(self) -> dict[str, dict[str, int]]:
        return {
            "inserted": dict(self.inserted),
            "updated": dict(self.updated),
            "unchanged": dict(self.unchanged),
        }


def _same(current: Any, wanted: Any) -> bool:
    if isinstance(current, Decimal) and isinstance(wanted, Decimal):
        return current == wanted  # Decimal("5.000") == Decimal("5")
    if isinstance(current, list | tuple) and isinstance(wanted, list | tuple):
        return list(current) == list(wanted)
    return bool(current == wanted)


def _apply(row: Any, values: dict[str, Any]) -> bool:
    """Set attributes that differ; return True when anything changed."""
    changed = False
    for name, value in values.items():
        if not _same(getattr(row, name), value):
            setattr(row, name, value)
            changed = True
    return changed


class CatalogueSeeder:
    def __init__(self, session: Session) -> None:
        self._session = session

    def run(self, provider: ProductProvider) -> SeedReport:
        """Import the provider's snapshot and commit. Safe to run repeatedly."""
        snapshot = provider.load_catalogue()
        report = SeedReport()
        try:
            categories = self._categories(snapshot, report)
            brands = self._brands(snapshot, report)
            providers = self._providers(snapshot, report)
            self._products(snapshot, categories, brands, providers, report)
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        logger.info("catalogue seed finished", extra=report.as_dict())
        return report

    def _track(self, report: SeedReport, kind: str, row: Any, values: dict[str, Any]) -> Any:
        if row is None:
            return None
        if _apply(row, values):
            report.updated[kind] += 1
        else:
            report.unchanged[kind] += 1
        return row

    def _categories(self, snapshot: CatalogueSnapshot, report: SeedReport) -> dict[str, Category]:
        existing = {c.slug: c for c in self._session.scalars(select(Category))}
        # Parents first so children can reference them.
        ordered = sorted(snapshot.categories, key=lambda c: c.parent_slug is not None)
        for record in ordered:
            parent_id = existing[record.parent_slug].id if record.parent_slug else None
            values = {"name": record.name, "parent_id": parent_id}
            row = existing.get(record.slug)
            if row is None:
                row = Category(slug=record.slug, **values)
                self._session.add(row)
                self._session.flush()
                existing[record.slug] = row
                report.inserted["categories"] += 1
            else:
                self._track(report, "categories", row, values)
        self._session.flush()
        return existing

    def _brands(self, snapshot: CatalogueSnapshot, report: SeedReport) -> dict[str, Brand]:
        existing = {b.normalized_name: b for b in self._session.scalars(select(Brand))}
        for record in snapshot.brands:
            values = {"name": record.name, "aliases": list(record.aliases)}
            row = existing.get(record.normalized_name)
            if row is None:
                row = Brand(normalized_name=record.normalized_name, **values)
                self._session.add(row)
                existing[record.normalized_name] = row
                report.inserted["brands"] += 1
            else:
                self._track(report, "brands", row, values)
        self._session.flush()
        return existing

    def _providers(self, snapshot: CatalogueSnapshot, report: SeedReport) -> dict[str, Provider]:
        existing = {p.code: p for p in self._session.scalars(select(Provider))}
        for record in snapshot.providers:
            values = {
                "display_name": record.display_name,
                "is_fictional": record.is_fictional,
                "integration_status": record.integration_status,
                "website_url": record.website_url,
            }
            row = existing.get(record.code)
            if row is None:
                row = Provider(code=record.code, **values)
                self._session.add(row)
                existing[record.code] = row
                report.inserted["providers"] += 1
            else:
                self._track(report, "providers", row, values)
        self._session.flush()
        return existing

    def _products(
        self,
        snapshot: CatalogueSnapshot,
        categories: dict[str, Category],
        brands: dict[str, Brand],
        providers: dict[str, Provider],
        report: SeedReport,
    ) -> None:
        def identity(
            brand_id: Any, name: str, variant: str | None, dim: str, base: Decimal, packs: int
        ) -> tuple[Any, ...]:
            return (brand_id, name, variant, dim, base.normalize(), packs)

        products = {
            identity(
                p.brand_id,
                p.normalized_name,
                p.variant,
                p.unit_dimension,
                p.base_quantity,
                p.pack_count,
            ): p
            for p in self._session.scalars(select(Product))
        }
        offers = {
            (o.product_id, o.provider_id): o for o in self._session.scalars(select(ProductOffer))
        }
        for record in snapshot.products:
            brand_id = (
                brands[record.brand_normalized_name].id if record.brand_normalized_name else None
            )
            key = identity(
                brand_id,
                record.normalized_name,
                record.variant,
                record.unit_dimension,
                record.base_quantity,
                record.pack_count,
            )
            values = {
                "name": record.name,
                "category_id": categories[record.category_slug].id,
                "package_quantity": record.package_quantity,
                "package_unit": record.package_unit,
                "data_source": snapshot.data_source,
                "search_document": record.search_document,
            }
            product = products.get(key)
            if product is None:
                product = Product(
                    brand_id=brand_id,
                    normalized_name=record.normalized_name,
                    variant=record.variant,
                    unit_dimension=record.unit_dimension,
                    base_quantity=record.base_quantity,
                    pack_count=record.pack_count,
                    **values,
                )
                self._session.add(product)
                self._session.flush()
                products[key] = product
                report.inserted["products"] += 1
            else:
                self._track(report, "products", product, values)

            for offer in record.offers:
                provider_id = providers[offer.provider_code].id
                offer_values = {
                    "price": offer.price,
                    "mrp": offer.mrp,
                    "currency": offer.currency,
                    "availability": offer.availability,
                    "product_url": offer.product_url,
                    "data_source": snapshot.data_source,
                    "fetched_at": snapshot.fetched_at,
                }
                row = offers.get((product.id, provider_id))
                if row is None:
                    self._session.add(
                        ProductOffer(product_id=product.id, provider_id=provider_id, **offer_values)
                    )
                    report.inserted["offers"] += 1
                else:
                    self._track(report, "offers", row, offer_values)
        self._session.flush()
