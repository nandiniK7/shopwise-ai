"""/api/v1/lists, /api/v1/items and /api/v1/parse (docs/api-specification.md §4-6).

Every route requires a signed-in user; ownership is enforced in the service and
repository layers (another user's IDs answer 404).
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models.shopping_list import ShoppingList
from app.parsing import ShoppingTextParser
from app.schemas.lists import (
    BulkCreate,
    BulkCreated,
    ItemCreate,
    ItemOut,
    ItemUpdate,
    ListCreate,
    ListDetailOut,
    ListOut,
    ListUpdate,
    Page,
    ParseRequest,
    ParseResponse,
)
from app.services.catalogue import CatalogueService
from app.services.lists import ListService

router = APIRouter(tags=["lists"])

Limit = Annotated[int, Query(ge=1, le=100, description="Page size (1-100).")]
Offset = Annotated[int, Query(ge=0, description="Items to skip.")]


def get_list_service(db: DbSession) -> ListService:
    return ListService(db)


Service = Annotated[ListService, Depends(get_list_service)]


def get_parser(db: DbSession) -> ShoppingTextParser:
    # Recognises the brands in the catalogue (and their aliases); falls back to
    # the built-in lexicon when the catalogue has not been seeded.
    return CatalogueService(db).parser()


Parser = Annotated[ShoppingTextParser, Depends(get_parser)]


def _list_out(service: ListService, shopping_list: ShoppingList) -> ListOut:
    return ListOut.build(shopping_list, *service.counts(shopping_list))


# ------------------------------------------------------------------ lists
@router.post("/lists", status_code=status.HTTP_201_CREATED, response_model=ListOut)
def create_list(body: ListCreate, user: CurrentUser, service: Service) -> ListOut:
    return ListOut.build(service.create_list(user.id, body), 0, 0)


@router.get("/lists", response_model=Page[ListOut])
def list_lists(
    user: CurrentUser, service: Service, limit: Limit = 20, offset: Offset = 0
) -> Page[ListOut]:
    rows, total = service.page(user.id, limit=limit, offset=offset)
    return Page[ListOut](
        items=[ListOut.build(lst, items, done) for lst, items, done in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/lists/{list_id}", response_model=ListDetailOut)
def get_list(list_id: uuid.UUID, user: CurrentUser, service: Service) -> ListDetailOut:
    shopping_list = service.get_list(user.id, list_id)
    items = service.items_of(shopping_list)
    completed = sum(item.is_completed for item in items)
    return ListDetailOut(
        **ListOut.build(shopping_list, len(items), completed).model_dump(),
        items=[ItemOut.build(item) for item in items],
    )


@router.patch("/lists/{list_id}", response_model=ListOut)
def update_list(
    list_id: uuid.UUID, body: ListUpdate, user: CurrentUser, service: Service
) -> ListOut:
    return _list_out(service, service.update_list(user.id, list_id, body))


@router.delete("/lists/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_list(list_id: uuid.UUID, user: CurrentUser, service: Service) -> Response:
    service.delete_list(user.id, list_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ items
@router.post("/lists/{list_id}/items", status_code=status.HTTP_201_CREATED, response_model=ItemOut)
def add_item(list_id: uuid.UUID, body: ItemCreate, user: CurrentUser, service: Service) -> ItemOut:
    return ItemOut.build(service.add_item(user.id, list_id, body))


@router.post(
    "/lists/{list_id}/items/bulk",
    status_code=status.HTTP_201_CREATED,
    response_model=BulkCreated,
    summary="Save confirmed suggestions (all or nothing)",
)
def add_items_bulk(
    list_id: uuid.UUID, body: BulkCreate, user: CurrentUser, service: Service
) -> BulkCreated:
    items = service.add_confirmed_items(user.id, list_id, body)
    return BulkCreated(items=[ItemOut.build(item) for item in items])


@router.patch("/items/{item_id}", response_model=ItemOut)
def update_item(
    item_id: uuid.UUID, body: ItemUpdate, user: CurrentUser, service: Service
) -> ItemOut:
    return ItemOut.build(service.update_item(user.id, item_id, body))


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: uuid.UUID, user: CurrentUser, service: Service) -> Response:
    service.delete_item(user.id, item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ parse
@router.post(
    "/parse",
    response_model=ParseResponse,
    tags=["parsing"],
    summary="Turn free text into item suggestions (nothing is saved)",
)
def parse_text(body: ParseRequest, _user: CurrentUser, parser: Parser) -> ParseResponse:
    # Requires sign-in (abuse control) but touches no data: suggestions are only
    # saved after the user reviews them, via POST /lists/{id}/items/bulk.
    return ParseResponse.build(parser.parse(body.text))
