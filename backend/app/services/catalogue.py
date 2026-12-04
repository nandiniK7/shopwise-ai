"""Catalogue use cases: search, product detail, offers, categories, providers.

Read-only and public: the catalogue is demo data shared by every user.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from functools import lru_cache

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.catalogue import Category, Product, ProductOffer, Provider
from app.parsing import RuleBasedParser
from app.repositories.catalogue import (
    CatalogueRepository,
    OfferFilters,
    ProductFilters,
    ProductRow,
)

PRODUCT_NOT_FOUND = "Product not found."


class CatalogueService:
    def __init__(self, session: Session) -> None:
        self._repo = CatalogueRepository(session)

    def search(self, filters: ProductFilters) -> tuple[list[ProductRow], int]:
        return self._repo.search(filters)

    def product(self, product_id: uuid.UUID) -> tuple[Product, Sequence[ProductOffer]]:
        product = self._repo.get_product(product_id)
        if product is None:
            raise NotFoundError(PRODUCT_NOT_FOUND)
        return product, self._repo.offers_for(product.id)

    def offers(
        self, product_id: uuid.UUID, filters: OfferFilters
    ) -> tuple[Product, Sequence[ProductOffer]]:
        product = self._repo.get_product(product_id)
        if product is None:
            raise NotFoundError(PRODUCT_NOT_FOUND)
        return product, self._repo.offers_for(product.id, filters)

    def categories(self) -> Sequence[Category]:
        return self._repo.categories()

    def providers(self) -> Sequence[Provider]:
        return self._repo.providers()

    def parser(self) -> RuleBasedParser:
        """A parser that recognises the brands in the database (falls back to the
        built-in lexicon while the catalogue is not seeded)."""
        brands = tuple((brand.name, tuple(brand.aliases)) for brand in self._repo.brands())
        return _parser_for(brands)


@lru_cache(maxsize=4)
def _parser_for(brands: tuple[tuple[str, tuple[str, ...]], ...]) -> RuleBasedParser:
    # Keyed on the brand data itself, so a re-seed with new brands builds a new parser.
    if not brands:
        return RuleBasedParser()
    mapping: Mapping[str, tuple[str, ...]] = dict(brands)
    return RuleBasedParser(mapping)
