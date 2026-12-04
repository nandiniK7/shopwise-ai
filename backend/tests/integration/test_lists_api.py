"""Shopping lists, items and /parse against the real PostgreSQL test database."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ShoppingList, ShoppingListItem, User
from tests.helpers import auth_headers

pytestmark = pytest.mark.db

H = dict[str, str]


@pytest.fixture
def alice(db_client: TestClient) -> H:
    return auth_headers(db_client)


@pytest.fixture
def bob(db_client: TestClient) -> H:
    return auth_headers(db_client)


def create_list(client: TestClient, headers: H, **body: object) -> dict:
    response = client.post("/api/v1/lists", json={"name": "Weekly", **body}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def add_item(client: TestClient, headers: H, list_id: str, **body: object) -> dict:
    response = client.post(
        f"/api/v1/lists/{list_id}/items", json={"name": "atta", **body}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def get_list(client: TestClient, headers: H, list_id: str) -> dict:
    response = client.get(f"/api/v1/lists/{list_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def names(detail: dict) -> list[str]:
    return [item["name"] for item in detail["items"]]


# ------------------------------------------------------------------ lists
def test_create_list_returns_the_spec_shape(db_client: TestClient, alice: H) -> None:
    body = create_list(db_client, alice, name="  Weekly   groceries ", budget="2500")
    assert set(body) == {
        "id", "name", "budget", "currency", "item_count", "completed_count",
        "created_at", "updated_at",
    }  # fmt: skip
    assert body["name"] == "Weekly groceries"
    assert body["budget"] == "2500.00"  # money is a 2-dp string, never a float
    assert body["currency"] == "INR"
    assert (body["item_count"], body["completed_count"]) == (0, 0)


def test_budget_is_stored_as_exact_numeric(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    create_list(db_client, alice, budget="1874.05")
    assert db_session.scalars(select(ShoppingList.budget)).one() == Decimal("1874.05")


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"name": ""}, "name"),
        ({"name": "   "}, "name"),
        ({"name": "x" * 101}, "name"),
        ({"name": "ok", "budget": "-1"}, "budget"),
        ({"name": "ok", "budget": "1.005"}, "budget"),
        ({"name": "ok", "budget": 10.5}, "budget"),
        ({"name": "ok", "budget": "10000000000.00"}, "budget"),
        ({"name": "ok", "currency": "USD"}, "currency"),
    ],
)
def test_create_list_validation(db_client: TestClient, alice: H, body: dict, field: str) -> None:
    response = db_client.post("/api/v1/lists", json=body, headers=alice)
    assert response.status_code == 422
    assert field in {d["field"] for d in response.json()["error"]["details"]}


def test_lists_require_authentication(db_client: TestClient) -> None:
    assert db_client.get("/api/v1/lists").status_code == 401
    assert db_client.post("/api/v1/lists", json={"name": "x"}).status_code == 401


def test_list_pagination_is_newest_first_with_totals(db_client: TestClient, alice: H) -> None:
    created = [create_list(db_client, alice, name=f"List {n}")["id"] for n in range(5)]
    first = db_client.get("/api/v1/lists?limit=2", headers=alice).json()
    second = db_client.get("/api/v1/lists?limit=2&offset=2", headers=alice).json()
    last = db_client.get("/api/v1/lists?limit=2&offset=4", headers=alice).json()

    assert (first["total"], first["limit"], first["offset"]) == (5, 2, 0)
    seen = [lst["id"] for page in (first, second, last) for lst in page["items"]]
    assert seen == list(reversed(created))  # most recently updated first, no gaps/dupes
    assert db_client.get("/api/v1/lists?offset=10", headers=alice).json()["items"] == []


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=abc"])
def test_pagination_bounds(db_client: TestClient, alice: H, query: str) -> None:
    assert db_client.get(f"/api/v1/lists?{query}", headers=alice).status_code == 422


def test_list_counts_include_completed_items(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    add_item(db_client, alice, lst["id"])
    item = add_item(db_client, alice, lst["id"], name="salt")
    db_client.patch(f"/api/v1/items/{item['id']}", json={"is_completed": True}, headers=alice)

    listed = db_client.get("/api/v1/lists", headers=alice).json()["items"][0]
    assert (listed["item_count"], listed["completed_count"]) == (2, 1)


def test_adding_an_item_moves_the_list_to_the_top(db_client: TestClient, alice: H) -> None:
    older = create_list(db_client, alice, name="Older")
    create_list(db_client, alice, name="Newer")
    add_item(db_client, alice, older["id"])
    assert db_client.get("/api/v1/lists", headers=alice).json()["items"][0]["name"] == "Older"


def test_patch_list_renames_and_sets_or_clears_budget(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice, budget="100.00")
    url = f"/api/v1/lists/{lst['id']}"

    renamed = db_client.patch(url, json={"name": "Diwali"}, headers=alice).json()
    assert (renamed["name"], renamed["budget"]) == ("Diwali", "100.00")  # budget untouched

    changed = db_client.patch(url, json={"budget": "2500.5"}, headers=alice).json()
    assert changed["budget"] == "2500.50"

    cleared = db_client.patch(url, json={"budget": None}, headers=alice).json()
    assert cleared["budget"] is None
    assert cleared["name"] == "Diwali"


@pytest.mark.parametrize("body", [{}, {"name": None}, {"name": ""}, {"items": []}])
def test_patch_list_rejects_empty_or_invalid_bodies(
    db_client: TestClient, alice: H, body: dict
) -> None:
    lst = create_list(db_client, alice)
    assert (
        db_client.patch(f"/api/v1/lists/{lst['id']}", json=body, headers=alice).status_code == 422
    )


def test_malformed_ids_are_422(db_client: TestClient, alice: H) -> None:
    assert db_client.get("/api/v1/lists/not-a-uuid", headers=alice).status_code == 422


def test_unknown_ids_are_404(db_client: TestClient, alice: H) -> None:
    missing = uuid.uuid4()
    assert db_client.get(f"/api/v1/lists/{missing}", headers=alice).status_code == 404
    assert db_client.delete(f"/api/v1/items/{missing}", headers=alice).status_code == 404


# ------------------------------------------------------------------ delete + cascade
def test_deleting_a_list_deletes_its_items_in_the_database(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    lst = create_list(db_client, alice)
    keep = create_list(db_client, alice, name="Keep")
    for name in ("atta", "salt", "milk"):
        add_item(db_client, alice, lst["id"], name=name)
    add_item(db_client, alice, keep["id"])

    assert db_client.delete(f"/api/v1/lists/{lst['id']}", headers=alice).status_code == 204

    count = select(func.count()).select_from(ShoppingListItem)
    remaining = db_session.scalar(
        count.where(ShoppingListItem.shopping_list_id == uuid.UUID(lst["id"]))
    )
    assert remaining == 0  # cascaded by PostgreSQL (ON DELETE CASCADE)
    assert db_session.scalar(count) == 1  # the other list's item is untouched
    assert db_client.get(f"/api/v1/lists/{lst['id']}", headers=alice).status_code == 404
    assert db_client.delete(f"/api/v1/lists/{lst['id']}", headers=alice).status_code == 404


def test_deleting_a_user_deletes_their_lists_and_items(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    lst = create_list(db_client, alice)
    add_item(db_client, alice, lst["id"])
    db_session.execute(text("DELETE FROM users"))
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(ShoppingList)) == 0
    assert db_session.scalar(select(func.count()).select_from(ShoppingListItem)) == 0


# ------------------------------------------------------------------ items
def test_add_item_normalizes_and_computes_base_quantity(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    item = add_item(
        db_client, alice, lst["id"],
        name="  Basmati   RICE ", brand=" India  Gate ", quantity="1.50", unit="KGs",
    )  # fmt: skip
    assert item["name"] == "basmati rice"  # normalized_name: lower-case, collapsed
    assert item["brand"] == "India Gate"  # brand kept as typed (trimmed)
    assert (item["quantity"], item["unit"]) == ("1.5", "kg")  # canonical
    assert (item["unit_dimension"], item["base_quantity"]) == ("mass", "1500")
    assert item["raw_text"] == "India Gate Basmati RICE 1.5 kg"  # composed default
    assert (item["source"], item["is_completed"], item["position"]) == ("manual", False, 0)
    assert item["ocr_extraction_id"] is None and item["selected_offer_id"] is None


def test_item_without_quantity_has_all_quantity_fields_null(
    db_client: TestClient, alice: H
) -> None:
    item = add_item(db_client, alice, create_list(db_client, alice)["id"], name="salt")
    assert [item[k] for k in ("quantity", "unit", "unit_dimension", "base_quantity")] == [
        None,
        None,
        None,
        None,
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "x", "quantity": "2"},  # quantity without unit
        {"name": "x", "unit": "kg"},  # unit without quantity
        {"name": "x", "quantity": "2", "unit": "lbs"},  # unknown unit
        {"name": "x", "quantity": "0", "unit": "kg"},
        {"name": "x", "quantity": "1.0001", "unit": "kg"},  # > 3 dp
        {"name": "x", "quantity": 1.5, "unit": "kg"},  # float
        {"name": "x", "quantity": "0.5", "unit": "mg"},  # base too small for NUMERIC(14,3)
        {"name": ""},
        {"name": "x" * 201},
        {"name": "x", "brand": "y" * 101},
        {"name": "x", "raw_text": "r" * 501},
        {"name": "x", "position": -1},
        {"name": "x", "is_completed": True},  # not accepted on create
    ],
)
def test_add_item_validation(db_client: TestClient, alice: H, body: dict) -> None:
    lst = create_list(db_client, alice)
    response = db_client.post(f"/api/v1/lists/{lst['id']}/items", json=body, headers=alice)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "validation_error"


def test_database_rejects_half_a_quantity(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    lst = create_list(db_client, alice)
    db_session.add(
        ShoppingListItem(
            shopping_list_id=uuid.UUID(lst["id"]), raw_text="x", normalized_name="x",
            requested_quantity=Decimal(2), position=0,
        )
    )  # fmt: skip
    with pytest.raises(IntegrityError, match="quantity_all_or_nothing"):
        db_session.commit()


def test_items_are_appended_or_inserted_at_a_position(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    for name in ("a", "b", "c"):
        add_item(db_client, alice, lst["id"], name=name)
    add_item(db_client, alice, lst["id"], name="first", position=0)
    add_item(db_client, alice, lst["id"], name="far", position=99)  # clamped to the end

    detail = get_list(db_client, alice, lst["id"])
    assert names(detail) == ["first", "a", "b", "c", "far"]
    assert [item["position"] for item in detail["items"]] == [0, 1, 2, 3, 4]


def test_patch_item_partial_update_and_raw_text_never_changes(
    db_client: TestClient, alice: H
) -> None:
    lst = create_list(db_client, alice)
    item = add_item(
        db_client, alice, lst["id"], name="atta", brand="Aashirvaad",
        quantity="5", unit="kg", raw_text="Aashirvad ata 5kg",
    )  # fmt: skip
    url = f"/api/v1/items/{item['id']}"

    updated = db_client.patch(url, json={"quantity": "10", "unit": "kg"}, headers=alice).json()
    assert (updated["quantity"], updated["base_quantity"]) == ("10", "10000")
    assert updated["brand"] == "Aashirvaad"  # untouched fields stay

    updated = db_client.patch(
        url, json={"brand": None, "name": "Chakki Atta"}, headers=alice
    ).json()
    assert (updated["brand"], updated["name"]) == (None, "chakki atta")

    updated = db_client.patch(url, json={"quantity": None, "unit": None}, headers=alice).json()
    assert updated["quantity"] is None and updated["base_quantity"] is None

    assert updated["raw_text"] == "Aashirvad ata 5kg"  # the original line, forever
    rejected = db_client.patch(url, json={"raw_text": "edited"}, headers=alice)
    assert rejected.status_code == 422
    assert get_list(db_client, alice, lst["id"])["items"][0]["raw_text"] == "Aashirvad ata 5kg"


def test_mark_purchased_and_unpurchased(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    item = add_item(db_client, alice, lst["id"])
    url = f"/api/v1/items/{item['id']}"
    assert db_client.patch(url, json={"is_completed": True}, headers=alice).json()["is_completed"]
    assert not db_client.patch(url, json={"is_completed": False}, headers=alice).json()[
        "is_completed"
    ]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"quantity": "2"},  # unit missing
        {"unit": "kg"},
        {"quantity": "2", "unit": None},
        {"name": None},
        {"is_completed": None},
        {"position": None},
        {"raw_text": "x"},
        {"source": "ocr"},
    ],
)
def test_patch_item_validation(db_client: TestClient, alice: H, body: dict) -> None:
    item = add_item(db_client, alice, create_list(db_client, alice)["id"])
    assert (
        db_client.patch(f"/api/v1/items/{item['id']}", json=body, headers=alice).status_code == 422
    )


def test_selecting_an_unknown_offer_is_rejected(db_client: TestClient, alice: H) -> None:
    item = add_item(db_client, alice, create_list(db_client, alice)["id"])
    url = f"/api/v1/items/{item['id']}"
    response = db_client.patch(url, json={"selected_offer_id": str(uuid.uuid4())}, headers=alice)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_offer_selection"
    assert db_client.patch(url, json={"selected_offer_id": None}, headers=alice).status_code == 200


def test_reorder_moves_an_item_and_keeps_positions_dense(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    ids = [add_item(db_client, alice, lst["id"], name=n)["id"] for n in ("a", "b", "c", "d")]

    db_client.patch(f"/api/v1/items/{ids[3]}", json={"position": 0}, headers=alice)
    assert names(get_list(db_client, alice, lst["id"])) == ["d", "a", "b", "c"]

    db_client.patch(f"/api/v1/items/{ids[3]}", json={"position": 2}, headers=alice)
    detail = get_list(db_client, alice, lst["id"])
    assert names(detail) == ["a", "b", "d", "c"]
    assert [i["position"] for i in detail["items"]] == [0, 1, 2, 3]


def test_delete_item_closes_the_gap(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    ids = [add_item(db_client, alice, lst["id"], name=n)["id"] for n in ("a", "b", "c")]
    assert db_client.delete(f"/api/v1/items/{ids[1]}", headers=alice).status_code == 204
    detail = get_list(db_client, alice, lst["id"])
    assert names(detail) == ["a", "c"]
    assert [i["position"] for i in detail["items"]] == [0, 1]
    assert db_client.delete(f"/api/v1/items/{ids[1]}", headers=alice).status_code == 404


# ------------------------------------------------------------------ bulk
def test_bulk_saves_confirmed_items_in_order_with_their_raw_text(
    db_client: TestClient, alice: H
) -> None:
    lst = create_list(db_client, alice)
    add_item(db_client, alice, lst["id"], name="existing")
    body = {
        "source": "text",
        "items": [
            {"raw_text": "Aashirvad ata 5kg", "name": "atta", "brand": "Aashirvaad",
             "quantity": "5", "unit": "kg"},
            {"raw_text": "tata salt", "name": "salt", "brand": "Tata"},
        ],
    }  # fmt: skip
    response = db_client.post(f"/api/v1/lists/{lst['id']}/items/bulk", json=body, headers=alice)
    assert response.status_code == 201
    saved = response.json()["items"]
    assert [(i["raw_text"], i["source"], i["position"]) for i in saved] == [
        ("Aashirvad ata 5kg", "text", 1),
        ("tata salt", "text", 2),
    ]
    assert names(get_list(db_client, alice, lst["id"])) == ["existing", "atta", "salt"]


def test_bulk_is_all_or_nothing(db_client: TestClient, alice: H, db_session: Session) -> None:
    lst = create_list(db_client, alice)
    body = {
        "source": "text",
        "items": [
            {"raw_text": "atta 5kg", "name": "atta", "quantity": "5", "unit": "kg"},
            {"raw_text": "milk 2", "name": "milk", "quantity": "2"},  # invalid: no unit
        ],
    }
    response = db_client.post(f"/api/v1/lists/{lst['id']}/items/bulk", json=body, headers=alice)
    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(ShoppingListItem)) == 0


@pytest.mark.parametrize(
    "body",
    [
        {"source": "text", "items": []},
        {"source": "text", "items": [{"name": "salt"}]},  # raw_text required
        {"source": "text", "items": [{"raw_text": "s", "name": "salt"}] * 101},
        {"source": "manual", "items": [{"raw_text": "s", "name": "salt"}]},
        {"source": "ocr", "items": [{"raw_text": "s", "name": "salt"}]},  # id required
        {"source": "text", "ocr_extraction_id": str(uuid.uuid4()),
         "items": [{"raw_text": "s", "name": "salt"}]},
    ],
)  # fmt: skip
def test_bulk_validation(db_client: TestClient, alice: H, body: dict) -> None:
    lst = create_list(db_client, alice)
    url = f"/api/v1/lists/{lst['id']}/items/bulk"
    assert db_client.post(url, json=body, headers=alice).status_code == 422


def test_bulk_with_an_unknown_ocr_extraction_is_404(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    body = {
        "source": "ocr",
        "ocr_extraction_id": str(uuid.uuid4()),
        "items": [{"raw_text": "s", "name": "salt"}],
    }
    url = f"/api/v1/lists/{lst['id']}/items/bulk"
    assert db_client.post(url, json=body, headers=alice).status_code == 404


# ------------------------------------------------------------------ ownership matrix
def test_another_user_gets_404_on_every_list_and_item_endpoint(
    db_client: TestClient, alice: H, bob: H, db_session: Session
) -> None:
    lst = create_list(db_client, alice, budget="500.00")
    item = add_item(db_client, alice, lst["id"], quantity="1", unit="kg")
    list_url, item_url = f"/api/v1/lists/{lst['id']}", f"/api/v1/items/{item['id']}"
    bulk = {"source": "text", "items": [{"raw_text": "x", "name": "x"}]}

    attempts = [
        ("GET", list_url, None),
        ("PATCH", list_url, {"name": "hijacked"}),
        ("DELETE", list_url, None),
        ("POST", f"{list_url}/items", {"name": "injected"}),
        ("POST", f"{list_url}/items/bulk", bulk),
        ("PATCH", item_url, {"is_completed": True}),
        ("PATCH", item_url, {"position": 0}),
        ("DELETE", item_url, None),
    ]
    for method, url, body in attempts:
        response = db_client.request(method, url, json=body, headers=bob)
        assert response.status_code == 404, f"{method} {url} -> {response.status_code}"
        assert response.json()["error"]["code"] == "not_found"
        # Identical to a non-existent id: nothing reveals that the resource exists.
        assert response.json()["error"]["message"] in {
            "Shopping list not found.",
            "Item not found.",
        }

    assert db_client.get("/api/v1/lists", headers=bob).json() == {
        "items": [], "total": 0, "limit": 20, "offset": 0,
    }  # fmt: skip
    # Alice's data is completely unchanged.
    detail = get_list(db_client, alice, lst["id"])
    assert (detail["name"], detail["budget"], names(detail)) == ("Weekly", "500.00", ["atta"])
    assert detail["items"][0]["is_completed"] is False
    assert db_session.scalar(select(func.count()).select_from(User)) == 2


# ------------------------------------------------------------------ parse
def test_parse_returns_suggestions_and_saves_nothing(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    response = db_client.post(
        "/api/v1/parse",
        json={"text": "Aashirvaad atta 5kg, Tata salt 1kg\nmilk 2\n----"},
        headers=alice,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["parser_version"] == "rules-v1"
    atta, salt, milk = body["items"]
    assert atta == {
        "raw_text": "Aashirvaad atta 5kg", "name": "atta", "brand": "Aashirvaad",
        "quantity": "5", "unit": "kg", "unit_dimension": "mass", "base_quantity": "5000",
        "category_hint": "flours-grains", "confidence": "high", "warnings": [],
    }  # fmt: skip
    assert salt["brand"] == "Tata"
    assert milk["quantity"] is None
    assert milk["warnings"] == [
        {"code": "missing_unit", "message": "Found '2' but no unit. Please choose a unit."}
    ]
    assert body["discarded_lines"] == [{"raw_text": "----", "reason": "no_item_name"}]
    assert db_session.scalar(select(func.count()).select_from(ShoppingListItem)) == 0


@pytest.mark.parametrize("text_value", ["", "   ", "x" * 5001])
def test_parse_validation(db_client: TestClient, alice: H, text_value: str) -> None:
    response = db_client.post("/api/v1/parse", json={"text": text_value}, headers=alice)
    assert response.status_code == 422


def test_parse_requires_authentication(db_client: TestClient) -> None:
    assert db_client.post("/api/v1/parse", json={"text": "salt"}).status_code == 401


def test_parse_then_bulk_round_trip(db_client: TestClient, alice: H) -> None:
    lst = create_list(db_client, alice)
    parsed = db_client.post(
        "/api/v1/parse", json={"text": "2 x 500 g sugar\n½ kg dal"}, headers=alice
    ).json()["items"]
    confirmed = [
        {k: p[k] for k in ("raw_text", "name", "brand", "quantity", "unit")} for p in parsed
    ]
    response = db_client.post(
        f"/api/v1/lists/{lst['id']}/items/bulk",
        json={"source": "text", "items": confirmed},
        headers=alice,
    )
    assert response.status_code == 201
    saved = response.json()["items"]
    assert [(i["name"], i["quantity"], i["unit"], i["raw_text"]) for i in saved] == [
        ("sugar", "1000", "g", "2 x 500 g sugar"),
        ("dal", "0.5", "kg", "½ kg dal"),
    ]
