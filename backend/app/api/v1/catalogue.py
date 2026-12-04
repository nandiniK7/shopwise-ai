"""/api/v1/products, /categories and /providers (docs/api-specification.md §8).

Public, read-only demo data: no sign-in required (a token, if sent, is ignored).
Every response that carries prices says whether they are demo data.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession
from app.core.exceptions import UnprocessableError
from app.repositories.catalogue import OfferFilters, ProductFilters, SortOrder
from app.schemas.catalogue import (
    CategoriesOut,
    CategoryNode,
    OfferOut,
    OffersOut,
    ProductDetailOut,
    ProductOut,
    ProductPage,
    ProviderOut,
    ProvidersOut,
)
from app.services.catalogue import CatalogueService

router = APIRouter(tags=["catalogue"])


def get_catalogue_service(db: DbSession) -> CatalogueService:
    return CatalogueService(db)


Service = Annotated[CatalogueService, Depends(get_catalogue_service)]
Price = Annotated[Decimal | None, Query(ge=0, max_digits=12, decimal_places=2)]


@router.get("/products", response_model=ProductPage, summary="Search the demo catalogue")
def search_products(
    service: Service,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    brand: Annotated[list[str] | None, Query(max_length=20)] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    provider: Annotated[list[str] | None, Query(max_length=10)] = None,
    min_price: Price = None,
    max_price: Price = None,
    in_stock: bool | None = None,
    sort: SortOrder | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProductPage:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise UnprocessableError("invalid_price_range", "min_price must not exceed max_price.")
    query = " ".join(q.split()).lower() if q else None
    if q is not None and not query:
        raise UnprocessableError("invalid_query", "q must not be blank.")
    if sort == "relevance" and not query:
        sort = None  # relevance needs a query; fall back to the default order
    rows, total = service.search(
        ProductFilters(
            q=query,
            brands=tuple(brand or ()),
            category=category,
            providers=tuple(provider or ()),
            min_price=min_price,
            max_price=max_price,
            in_stock=in_stock,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    )
    return ProductPage(
        items=[ProductOut.build(r.product, r.lowest_price) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
        contains_demo_data=any(r.product.data_source == "seed" for r in rows),
    )


@router.get("/products/{product_id}", response_model=ProductDetailOut)
def get_product(product_id: uuid.UUID, service: Service) -> ProductDetailOut:
    product, offers = service.product(product_id)
    lowest = min((o.price for o in offers), default=None)
    return ProductDetailOut(
        **ProductOut.build(product, lowest).model_dump(),
        description=product.description,
        offers=[OfferOut.build(o, product) for o in offers],
    )


@router.get("/products/{product_id}/offers", response_model=OffersOut)
def get_product_offers(
    product_id: uuid.UUID,
    service: Service,
    in_stock: bool | None = None,
    provider: Annotated[list[str] | None, Query(max_length=10)] = None,
) -> OffersOut:
    product, offers = service.offers(
        product_id, OfferFilters(providers=tuple(provider or ()), in_stock=in_stock)
    )
    return OffersOut(
        items=[OfferOut.build(o, product) for o in offers],
        contains_demo_data=any(o.data_source == "seed" for o in offers),
    )


@router.get("/categories", response_model=CategoriesOut)
def list_categories(service: Service) -> CategoriesOut:
    return CategoriesOut(items=CategoryNode.tree(service.categories()))


@router.get("/providers", response_model=ProvidersOut)
def list_providers(service: Service) -> ProvidersOut:
    return ProvidersOut(items=[ProviderOut.build(p) for p in service.providers()])
