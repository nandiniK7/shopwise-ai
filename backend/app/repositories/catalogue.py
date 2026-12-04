"""Catalogue queries: product search, detail, offers, reference data, candidates.

Catalogue data is public demo data (not user-scoped). Fuzzy text matching uses
pg_trgm's ``%>`` operator (``word_similarity`` above a threshold), which the
GIN trigram index on ``products.search_document`` serves, OR-ed with a
full-text match on the generated ``search_vector`` (GIN index too).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, and_, any_, case, func, literal, or_, select, text
from sqlalchemy.orm import Session

from app.models.catalogue import Brand, Category, Product, ProductOffer, Provider

SortOrder = Literal["relevance", "price_asc", "unit_price_asc", "name"]

# word_similarity thresholds (pg_trgm default is 0.6).
SEARCH_SIMILARITY_THRESHOLD = "0.5"
CANDIDATE_SIMILARITY_THRESHOLD = "0.4"

_DISPLAY_FACTOR = case(
    (Product.unit_dimension == "count", literal(Decimal(1))), else_=literal(Decimal(1000))
)


@dataclass(frozen=True, slots=True)
class ProductFilters:
    q: str | None = None
    brands: Sequence[str] = ()
    category: str | None = None
    providers: Sequence[str] = ()
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    in_stock: bool | None = None
    sort: SortOrder | None = None
    limit: int = 20
    offset: int = 0


@dataclass(frozen=True, slots=True)
class ProductRow:
    product: Product
    lowest_price: Decimal | None
    relevance: float | None = None


@dataclass(frozen=True, slots=True)
class CandidateRow:
    product: Product
    name_similarity: float
    lowest_price: Decimal | None


@dataclass
class OfferFilters:
    providers: Sequence[str] = field(default_factory=tuple)
    in_stock: bool | None = None


class CatalogueRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------ helpers
    def _set_threshold(self, value: str) -> None:
        # Transaction-local (third argument true): never leaks to other requests.
        self._session.execute(
            text("SELECT set_config('pg_trgm.word_similarity_threshold', :v, true)"), {"v": value}
        )

    @staticmethod
    def _lowest_offer(providers: Sequence[str], in_stock: bool | None) -> Any:
        statement = select(
            ProductOffer.product_id.label("product_id"),
            func.min(ProductOffer.price).label("lowest_price"),
        )
        if providers:
            statement = statement.join(Provider, Provider.id == ProductOffer.provider_id).where(
                Provider.code.in_(providers)
            )
        if in_stock is True:
            statement = statement.where(ProductOffer.availability == "in_stock")
        elif in_stock is False:
            statement = statement.where(ProductOffer.availability != "in_stock")
        return statement.group_by(ProductOffer.product_id).subquery("lowest")

    # ------------------------------------------------------------------ search
    def search(self, f: ProductFilters) -> tuple[list[ProductRow], int]:
        lowest = self._lowest_offer(f.providers, f.in_stock)
        offer_filtered = bool(f.providers) or f.in_stock is not None
        relevance = None
        conditions: list[Any] = []
        if f.q:
            self._set_threshold(SEARCH_SIMILARITY_THRESHOLD)
            tsquery = func.plainto_tsquery(text("'simple'::regconfig"), f.q)
            conditions.append(
                or_(Product.search_document.op("%>")(f.q), Product.search_vector.op("@@")(tsquery))
            )
            relevance = func.greatest(
                func.word_similarity(f.q, Product.search_document),
                func.word_similarity(f.q, Product.normalized_name),
            ) + func.ts_rank(Product.search_vector, tsquery)
        if f.brands:
            brand_ids = select(Brand.id).where(
                or_(
                    Brand.normalized_name.in_([b.lower() for b in f.brands]),
                    Brand.name.in_(list(f.brands)),
                )
            )
            conditions.append(Product.brand_id.in_(brand_ids))
        if f.category:
            category_ids = select(Category.id).where(
                or_(
                    Category.slug == f.category,
                    Category.parent_id.in_(select(Category.id).where(Category.slug == f.category)),
                )
            )
            conditions.append(Product.category_id.in_(category_ids))
        if f.min_price is not None:
            conditions.append(lowest.c.lowest_price >= f.min_price)
        if f.max_price is not None:
            conditions.append(lowest.c.lowest_price <= f.max_price)

        price_join_inner = offer_filtered or f.min_price is not None or f.max_price is not None
        columns: list[Any] = [Product, lowest.c.lowest_price]
        if relevance is not None:
            columns.append(relevance.label("relevance"))
        statement: Select[Any] = select(*columns).join(
            lowest, lowest.c.product_id == Product.id, isouter=not price_join_inner
        )
        if conditions:
            statement = statement.where(and_(*conditions))

        sort = f.sort or ("relevance" if f.q else "name")
        if sort == "relevance" and relevance is not None:
            order: list[Any] = [relevance.desc(), Product.name, Product.base_quantity]
        elif sort == "price_asc":
            order = [lowest.c.lowest_price.asc().nulls_last(), Product.name]
        elif sort == "unit_price_asc":
            # Grouped by dimension: kg prices are never interleaved with litre prices.
            order = [
                Product.unit_dimension,
                (lowest.c.lowest_price * _DISPLAY_FACTOR / Product.base_quantity)
                .asc()
                .nulls_last(),
                Product.name,
            ]
        else:
            order = [Product.name, Product.base_quantity]
        statement = statement.order_by(*order, Product.id).limit(f.limit).offset(f.offset)

        rows = [
            ProductRow(
                product=row[0],
                lowest_price=row[1],
                relevance=float(row[2]) if relevance is not None else None,
            )
            for row in self._session.execute(statement).unique()
        ]
        count_statement = (
            select(func.count())
            .select_from(Product)
            .join(lowest, lowest.c.product_id == Product.id, isouter=not price_join_inner)
        )
        if conditions:
            count_statement = count_statement.where(and_(*conditions))
        total = int(self._session.scalar(count_statement) or 0)
        return rows, total

    # ------------------------------------------------------------------ detail
    def get_product(self, product_id: uuid.UUID) -> Product | None:
        return self._session.get(Product, product_id)

    def offers_for(
        self, product_id: uuid.UUID, filters: OfferFilters | None = None
    ) -> Sequence[ProductOffer]:
        statement = (
            select(ProductOffer)
            .join(Provider, Provider.id == ProductOffer.provider_id)
            .where(ProductOffer.product_id == product_id)
            .order_by(ProductOffer.price, Provider.code)
        )
        if filters is not None:
            if filters.providers:
                statement = statement.where(Provider.code.in_(list(filters.providers)))
            if filters.in_stock is True:
                statement = statement.where(ProductOffer.availability == "in_stock")
            elif filters.in_stock is False:
                statement = statement.where(ProductOffer.availability != "in_stock")
        return self._session.scalars(statement).all()

    def offers_for_products(
        self, product_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[ProductOffer]]:
        """Offers per product, cheapest first."""
        result: dict[uuid.UUID, list[ProductOffer]] = {pid: [] for pid in product_ids}
        if not product_ids:
            return result
        offers = self._session.scalars(
            select(ProductOffer)
            .join(Provider, Provider.id == ProductOffer.provider_id)
            .where(ProductOffer.product_id.in_(list(product_ids)))
            .order_by(ProductOffer.product_id, ProductOffer.price, Provider.code)
        ).unique()
        for offer in offers:
            result[offer.product_id].append(offer)
        return result

    def name_similarity(self, name: str, product: Product) -> float:
        value = self._session.scalar(select(func.word_similarity(name, product.normalized_name)))
        return float(value or 0)

    def get_offer(self, offer_id: uuid.UUID) -> ProductOffer | None:
        return self._session.get(ProductOffer, offer_id)

    def offers_by_ids(self, offer_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, ProductOffer]:
        if not offer_ids:
            return {}
        offers = self._session.scalars(
            select(ProductOffer).where(ProductOffer.id.in_(list(offer_ids)))
        ).all()
        return {offer.id: offer for offer in offers}

    def lowest_prices(self, product_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
        if not product_ids:
            return {}
        rows = self._session.execute(
            select(ProductOffer.product_id, func.min(ProductOffer.price))
            .where(ProductOffer.product_id.in_(list(product_ids)))
            .group_by(ProductOffer.product_id)
        )
        return {row[0]: row[1] for row in rows}

    # ------------------------------------------------------------------ reference data
    def categories(self) -> Sequence[Category]:
        return self._session.scalars(select(Category).order_by(Category.name)).all()

    def category_by_slug(self, slug: str) -> Category | None:
        return self._session.scalars(select(Category).where(Category.slug == slug)).one_or_none()

    def providers(self) -> Sequence[Provider]:
        return self._session.scalars(select(Provider).order_by(Provider.display_name)).all()

    def brands(self) -> Sequence[Brand]:
        return self._session.scalars(select(Brand).order_by(Brand.name)).all()

    def brand_for(self, text_value: str) -> Brand | None:
        """The brand whose name or alias equals ``text_value`` (normalised)."""
        key = " ".join(text_value.lower().split())
        return self._session.scalars(
            select(Brand)
            .where(or_(Brand.normalized_name == key, literal(key) == any_(Brand.aliases)))
            .order_by(Brand.normalized_name)
            .limit(1)
        ).one_or_none()

    # ------------------------------------------------------------------ matching
    def candidates(self, name: str, limit: int) -> list[CandidateRow]:
        """Up to ``limit`` products whose text resembles ``name``, most similar first."""
        self._set_threshold(CANDIDATE_SIMILARITY_THRESHOLD)
        tsquery = func.plainto_tsquery(text("'simple'::regconfig"), name)
        similarity = func.word_similarity(name, Product.normalized_name)
        lowest = self._lowest_offer((), None)
        statement = (
            select(Product, similarity.label("similarity"), lowest.c.lowest_price)
            .join(lowest, lowest.c.product_id == Product.id, isouter=True)
            .where(
                or_(Product.search_document.op("%>")(name), Product.search_vector.op("@@")(tsquery))
            )
            .order_by(similarity.desc(), Product.id)
            .limit(limit)
        )
        return [
            CandidateRow(product=row[0], name_similarity=float(row[1]), lowest_price=row[2])
            for row in self._session.execute(statement).unique()
        ]
