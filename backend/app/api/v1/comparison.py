"""Comparison and budget endpoints (docs/api-specification.md §10).

* ``GET /items/{id}/comparison``  every offer for one item: packs, surplus, costs, ranking
* ``GET /lists/{id}/comparison``  items + provider baskets + cheapest mix + plan + budget
* ``GET /lists/{id}/budget``      budget state of the current plan
* ``PUT /lists/{id}/budget``      set (or, with null, remove) the budget

All require sign-in; another user's IDs answer 404. Comparisons are read-only:
they never change a user's selected offers.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.comparison import (
    BudgetOut,
    BudgetUpdate,
    ItemComparisonOut,
    ListComparisonOut,
)
from app.services.comparison import ComparisonService

router = APIRouter(tags=["comparison"])


def get_comparison_service(db: DbSession) -> ComparisonService:
    return ComparisonService(db)


Service = Annotated[ComparisonService, Depends(get_comparison_service)]
IncludeAlternatives = Annotated[
    bool,
    Query(
        description="Also use alternative (non-exact) matches for the cheapest estimate. "
        "A user's own selection is always used when it is valid."
    ),
]


@router.get("/items/{item_id}/comparison", response_model=ItemComparisonOut)
def compare_item(
    item_id: uuid.UUID,
    user: CurrentUser,
    service: Service,
    include_alternatives: IncludeAlternatives = False,
) -> ItemComparisonOut:
    result = service.compare_item(user.id, item_id, include_alternatives=include_alternatives)
    return ItemComparisonOut.build(result.item, result.comparison, result.offers)


@router.get("/lists/{list_id}/comparison", response_model=ListComparisonOut)
def compare_list(
    list_id: uuid.UUID,
    user: CurrentUser,
    service: Service,
    include_alternatives: IncludeAlternatives = False,
) -> ListComparisonOut:
    result = service.compare_list(user.id, list_id, include_alternatives=include_alternatives)
    return ListComparisonOut.build(
        list_id, result.items, result.comparison, result.offers, include_alternatives
    )


@router.get("/lists/{list_id}/budget", response_model=BudgetOut)
def get_budget(list_id: uuid.UUID, user: CurrentUser, service: Service) -> BudgetOut:
    result = service.budget(user.id, list_id)
    return BudgetOut.build(list_id, result.comparison.budget, result.comparison, result.offers)


@router.put("/lists/{list_id}/budget", response_model=BudgetOut)
def set_budget(
    list_id: uuid.UUID, body: BudgetUpdate, user: CurrentUser, service: Service
) -> BudgetOut:
    result = service.set_budget(user.id, list_id, body.budget)
    return BudgetOut.build(list_id, result.comparison.budget, result.comparison, result.offers)
