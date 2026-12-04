"""Matching endpoints (docs/api-specification.md §9).

* ``POST /items/{id}/matches``         compute + store ``rules-v1`` matches for one item
* ``GET  /items/{id}/matches``         read stored matches (``not_computed`` if never run)
* ``POST /items/{id}/matches/manual``  the user picked a product from the catalogue
* ``POST /lists/{id}/match``           match every item of a list (one transaction)
* ``GET  /lists/{id}/matches``         stored matches for every item of a list

All require sign-in; another user's IDs answer 404.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Body, Depends

from app.api.deps import CurrentUser, DbSession
from app.domain.matching import ALGORITHM_VERSION
from app.models.catalogue import ProductMatch, ProductOffer
from app.schemas.catalogue import (
    ItemMatchesOut,
    ListMatchesOut,
    ListMatchRequest,
    ManualMatchRequest,
    MatchRequest,
    ProductMatchOut,
)
from app.services.matching import ItemMatches, MatchingService

router = APIRouter(tags=["matching"])


def get_matching_service(db: DbSession) -> MatchingService:
    return MatchingService(db)


Service = Annotated[MatchingService, Depends(get_matching_service)]


def _matches_out(
    matches: Sequence[ProductMatch], offers: dict[uuid.UUID, list[ProductOffer]]
) -> list[ProductMatchOut]:
    out = []
    for match in matches:
        product_offers = offers.get(match.product_id, [])
        lowest = min((o.price for o in product_offers), default=None)
        out.append(ProductMatchOut.build(match, lowest, product_offers))
    return out


def _item_out(result: ItemMatches, offers: dict[uuid.UUID, list[ProductOffer]]) -> ItemMatchesOut:
    reason = result.item.unmatched_reason if result.status == "unmatched" else None
    return ItemMatchesOut(
        item_id=result.item.id,
        algorithm_version=ALGORITHM_VERSION,
        status=result.status,  # type: ignore[arg-type]
        matched_at=result.item.matched_at,
        exact=_matches_out(result.exact, offers),
        alternatives=_matches_out(result.alternatives, offers),
        manual=_matches_out(result.manual, offers),
        unmatched_reason=reason,  # type: ignore[arg-type]
        contains_demo_data=any(p.data_source == "seed" for p in result.products),
    )


def _list_out(
    list_id: uuid.UUID, service: MatchingService, results: list[ItemMatches]
) -> ListMatchesOut:
    offers = service.offers_by_product(results)
    items = [_item_out(r, offers) for r in results]
    return ListMatchesOut(
        list_id=list_id,
        algorithm_version=ALGORITHM_VERSION,
        results=items,
        contains_demo_data=any(i.contains_demo_data for i in items),
    )


@router.post("/items/{item_id}/matches", response_model=ItemMatchesOut)
def match_item(
    item_id: uuid.UUID,
    user: CurrentUser,
    service: Service,
    body: Annotated[MatchRequest | None, Body()] = None,
) -> ItemMatchesOut:
    options = body or MatchRequest()
    result = service.match_item(user.id, item_id, include_alternatives=options.include_alternatives)
    return _item_out(result, service.offers_by_product([result]))


@router.get("/items/{item_id}/matches", response_model=ItemMatchesOut)
def get_item_matches(item_id: uuid.UUID, user: CurrentUser, service: Service) -> ItemMatchesOut:
    result = service.item_matches(user.id, item_id)
    return _item_out(result, service.offers_by_product([result]))


@router.post("/items/{item_id}/matches/manual", response_model=ItemMatchesOut)
def add_manual_match(
    item_id: uuid.UUID, body: ManualMatchRequest, user: CurrentUser, service: Service
) -> ItemMatchesOut:
    result = service.add_manual(user.id, item_id, body.product_id)
    return _item_out(result, service.offers_by_product([result]))


@router.post("/lists/{list_id}/match", response_model=ListMatchesOut)
def match_list(
    list_id: uuid.UUID,
    user: CurrentUser,
    service: Service,
    body: Annotated[ListMatchRequest | None, Body()] = None,
) -> ListMatchesOut:
    options = body or ListMatchRequest()
    results = service.match_list(
        user.id,
        list_id,
        include_alternatives=options.include_alternatives,
        only_pending=options.only_pending,
    )
    return _list_out(list_id, service, results)


@router.get("/lists/{list_id}/matches", response_model=ListMatchesOut)
def get_list_matches(list_id: uuid.UUID, user: CurrentUser, service: Service) -> ListMatchesOut:
    return _list_out(list_id, service, service.list_matches(user.id, list_id))
