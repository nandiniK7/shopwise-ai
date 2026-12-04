"""Comparison, provider baskets and budget against the real PostgreSQL test database.

Expected numbers are recomputed here from the seeded offers (never hard-coded),
so the tests check the arithmetic and rules, not a snapshot of demo prices.
"""

from __future__ import annotations

import math
import uuid
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.models import Product, ProductMatch, ProductOffer
from tests.helpers import auth_headers

pytestmark = pytest.mark.db

API = "/api/v1"
H = dict[str, str]


@pytest.fixture
def alice(db_client: TestClient) -> H:
    return auth_headers(db_client)


@pytest.fixture
def bob(db_client: TestClient) -> H:
    return auth_headers(db_client)


def new_list(client: TestClient, headers: H, **body: object) -> str:
    response = client.post(f"{API}/lists", json={"name": "Weekly", **body}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def add(client: TestClient, headers: H, list_id: str, **body: object) -> dict:
    response = client.post(f"{API}/lists/{list_id}/items", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def match_list(client: TestClient, headers: H, list_id: str) -> dict:
    response = client.post(f"{API}/lists/{list_id}/match", headers=headers)
    assert response.status_code == 200
    return response.json()


def compare(client: TestClient, headers: H, list_id: str, **params: object) -> dict:
    response = client.get(f"{API}/lists/{list_id}/comparison", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def weekly_list(client: TestClient, headers: H, **list_body: object) -> str:
    list_id = new_list(client, headers, **list_body)
    add(client, headers, list_id, name="atta", brand="Aashirvaad", quantity="5", unit="kg")
    add(client, headers, list_id, name="milk", brand="Amul", quantity="2", unit="l")
    add(client, headers, list_id, name="sugar", quantity="2", unit="kg")
    add(client, headers, list_id, name="basmati rice", quantity="5", unit="kg")
    match_list(client, headers, list_id)
    return list_id


def D(value: str | None) -> Decimal:
    assert value is not None
    return Decimal(value)


# ------------------------------------------------------------------ one item
def test_item_comparison_arithmetic(db_client: TestClient, alice: H, db_session: Session) -> None:
    list_id = new_list(db_client, alice)
    item = add(db_client, alice, list_id, name="atta", brand="Aashirvaad", quantity="7", unit="kg")
    match_list(db_client, alice, list_id)

    response = db_client.get(f"{API}/items/{item['id']}/comparison", headers=alice)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "priced"
    assert body["requested"]["label"] == "7 kg"
    assert body["contains_demo_prices"] is True

    for option in body["options"]:
        offer = db_session.get(ProductOffer, uuid.UUID(option["offer_id"]))
        assert offer is not None
        product = offer.product
        assert D(option["price"]) == offer.price
        if option["status"] in ("valid", "out_of_stock"):
            packs = math.ceil(Decimal(7000) / product.base_quantity)  # whole packs only
            assert option["packs"] == packs
            assert D(option["line_cost"]) == offer.price * packs
            surplus = product.base_quantity * packs - 7000
            assert option["surplus_quantity"] is not None
            assert (surplus == 0) == option["surplus_quantity"].startswith("0 ")
            expected_unit = (offer.price * 1000 / product.base_quantity).quantize(Decimal("0.01"))
            assert D(option["unit_price"]) == expected_unit
        assert option["eligible"] == (
            option["status"] == "valid" and option["match_type"] != "alternative"
        )
        assert option["data_source"] == "seed"

    eligible = [o for o in body["options"] if o["eligible"]]
    cheapest = min(eligible, key=lambda o: (D(o["line_cost"]), D(o["unit_price"])))
    assert body["cheapest_offer_id"] == cheapest["offer_id"]
    assert cheapest["is_cheapest"] is True and cheapest["is_chosen"] is True
    assert body["chosen_by"] == "cheapest"
    lowest_unit = min(D(o["unit_price"]) for o in eligible)
    flagged = next(o for o in body["options"] if o["is_lowest_unit_price"])
    assert D(flagged["unit_price"]) == lowest_unit
    # Ranked: eligible offers first, by total cost.
    costs = [D(o["line_cost"]) for o in body["options"] if o["eligible"]]
    assert costs == sorted(costs)
    assert all(o["eligible"] for o in body["options"][: len(eligible)])


def test_out_of_stock_offers_are_shown_but_never_chosen(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    offer = db_session.scalars(
        select(ProductOffer).where(ProductOffer.availability == "out_of_stock").limit(1)
    ).first()
    assert offer is not None
    product = offer.product
    list_id = new_list(db_client, alice)
    item = add(db_client, alice, list_id, name=product.normalized_name)
    db_client.post(
        f"{API}/items/{item['id']}/matches/manual",
        json={"product_id": str(product.id)},
        headers=alice,
    )
    body = db_client.get(f"{API}/items/{item['id']}/comparison", headers=alice).json()
    row = next(o for o in body["options"] if o["offer_id"] == str(offer.id))
    assert row["status"] == "out_of_stock" and row["eligible"] is False
    assert body["chosen_offer_id"] != str(offer.id)


def test_incompatible_offer_is_reported_not_compared(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    list_id = new_list(db_client, alice)
    item = add(db_client, alice, list_id, name="milk", quantity="1", unit="kg")
    milk = db_session.scalars(
        select(Product).where(Product.name == "Amul Taaza Toned Milk").limit(1)
    ).first()
    assert milk is not None and milk.unit_dimension == "volume"
    # The matcher never stores such a row; inserted directly to prove the guard.
    db_session.add(
        ProductMatch(
            shopping_list_item_id=uuid.UUID(item["id"]), product_id=milk.id, match_type="exact",
            score=Decimal("0.5"), rank=1, reasons={}, algorithm_version="rules-v1",
        )
    )  # fmt: skip
    db_session.commit()
    body = compare(db_client, alice, list_id)
    row = body["items"][0]
    assert row["status"] == "no_valid_offers"
    assert {o["status"] for o in row["options"]} == {"incompatible_unit"}
    assert all(o["line_cost"] is None and o["packs"] is None for o in row["options"])
    assert body["mixed_basket"]["missing"][0]["reason"] == "incompatible_unit"
    assert body["mixed_basket"]["incompatible_count"] == 1


# ------------------------------------------------------------------ baskets
def test_list_comparison_baskets_and_mixed_basket(db_client: TestClient, alice: H) -> None:
    body = compare(db_client, alice, weekly_list(db_client, alice))
    assert body["contains_demo_prices"] is True
    assert "Delivery fees" in body["notice"]
    assert body["items_compared"] == 4
    assert [b["provider"]["code"] for b in body["provider_baskets"]] == sorted(
        ["demomart", "quickcartdemo", "samplebazaar"],
        key=lambda c: {"demomart": "DemoMart (demo)", "quickcartdemo": "QuickCart Demo (demo)",
                       "samplebazaar": "SampleBazaar (demo)"}[c],
    )  # fmt: skip

    items = {i["item_id"]: i for i in body["items"]}
    for basket in body["provider_baskets"]:
        code = basket["provider"]["code"]
        # Every line is that shop's cheapest eligible offer for the item.
        for line in basket["lines"]:
            assert line["provider"]["code"] == code
            own = [o for o in items[line["item_id"]]["options"]
                   if o["eligible"] and o["provider"]["code"] == code]  # fmt: skip
            assert D(line["line_cost"]) == min(D(o["line_cost"]) for o in own)
        assert D(basket["total"]) == sum((D(x["line_cost"]) for x in basket["lines"]), Decimal(0))
        assert basket["available_count"] + len(basket["missing"]) == basket["item_count"] == 4
        expected = (
            "complete" if not basket["missing"] else
            "unavailable" if not basket["lines"] else "partial"
        )  # fmt: skip
        assert basket["status"] == expected

    complete = [b for b in body["provider_baskets"] if b["status"] == "complete"]
    mixed = body["mixed_basket"]
    assert mixed["provider"] is None
    for line in mixed["lines"]:  # the cheapest eligible offer per item, any shop
        assert line["offer_id"] == items[line["item_id"]]["cheapest_offer_id"]
    assert D(mixed["total"]) == sum((D(x["line_cost"]) for x in mixed["lines"]), Decimal(0))
    if complete:
        best = min(complete, key=lambda b: D(b["total"]))
        assert body["cheapest_complete_provider"] == best["provider"]["code"]
        assert D(mixed["total"]) <= D(best["total"])
        assert D(body["mixed_savings"]) == D(best["total"]) - D(mixed["total"])
    else:
        assert body["cheapest_complete_provider"] is None


def test_partial_baskets_are_never_the_cheapest_complete_basket(
    db_client: TestClient, alice: H
) -> None:
    list_id = weekly_list(db_client, alice)
    add(db_client, alice, list_id, name="unicorn dust", quantity="1", unit="kg")
    match_list(db_client, alice, list_id)
    body = compare(db_client, alice, list_id)
    assert body["cheapest_complete_provider"] is None
    assert body["mixed_savings"] is None
    assert body["unresolved_count"] == 1
    assert body["mixed_basket"]["status"] == "partial"
    assert body["mixed_basket"]["missing"][0] == {
        "item_id": body["items"][-1]["item_id"], "item_name": "unicorn dust",
        "reason": "not_matched",
    }  # fmt: skip
    for basket in body["provider_baskets"]:
        assert basket["status"] != "complete"
        assert basket["not_matched_count"] == 1
    assert body["budget"]["is_complete"] is False


def test_alternatives_only_when_asked(db_client: TestClient, alice: H) -> None:
    list_id = new_list(db_client, alice)
    # The parser-free path: "ata" (a typo) only reaches *alternative* matches.
    add(db_client, alice, list_id, name="ata", brand="Aashirvaad", quantity="5", unit="kg")
    statuses = match_list(db_client, alice, list_id)["results"]
    assert statuses[0]["status"] == "alternatives_only"
    strict = compare(db_client, alice, list_id)["items"][0]
    assert strict["status"] == "no_valid_offers" and strict["chosen_offer_id"] is None
    relaxed = compare(db_client, alice, list_id, include_alternatives="true")
    assert relaxed["include_alternatives"] is True
    assert relaxed["items"][0]["status"] == "priced"


def test_completed_items_are_left_out(db_client: TestClient, alice: H) -> None:
    list_id = weekly_list(db_client, alice)
    first = compare(db_client, alice, list_id)
    done_id = first["items"][0]["item_id"]
    db_client.patch(f"{API}/items/{done_id}", json={"is_completed": True}, headers=alice)
    after = compare(db_client, alice, list_id)
    assert after["items"][0]["status"] == "completed"
    assert after["items_compared"] == 3
    assert all(line["item_id"] != done_id for line in after["current_plan"]["lines"])


# ------------------------------------------------------------------ selections
def test_user_selection_is_respected_and_never_overwritten(db_client: TestClient, alice: H) -> None:
    list_id = weekly_list(db_client, alice)
    before = compare(db_client, alice, list_id)
    row = next(i for i in before["items"] if i["name"] == "atta")
    pricier = next(o for o in reversed(row["options"]) if o["eligible"] and not o["is_cheapest"])
    response = db_client.patch(
        f"{API}/items/{row['item_id']}", json={"selected_offer_id": pricier["offer_id"]},
        headers=alice,
    )  # fmt: skip
    assert response.status_code == 200

    after = compare(db_client, alice, list_id)
    atta = next(i for i in after["items"] if i["name"] == "atta")
    assert atta["chosen_offer_id"] == pricier["offer_id"]
    assert atta["chosen_by"] == "user_selection"
    assert atta["cheapest_offer_id"] == row["cheapest_offer_id"]  # still reported
    saving = D(pricier["line_cost"]) - D(row["options"][0]["line_cost"])
    assert D(atta["saving_available"]) == saving
    assert D(after["possible_savings"]) == saving
    assert D(after["current_plan"]["total"]) == D(before["current_plan"]["total"]) + saving
    # The mixed basket still recommends the cheapest; the selection is untouched.
    assert D(after["mixed_basket"]["total"]) == D(before["mixed_basket"]["total"])
    detail = db_client.get(f"{API}/lists/{list_id}", headers=alice).json()
    saved = next(i for i in detail["items"] if i["id"] == atta["item_id"])
    assert saved["selected_offer_id"] == pricier["offer_id"]


def test_editing_an_item_recalculates(db_client: TestClient, alice: H) -> None:
    list_id = weekly_list(db_client, alice, budget="100000")
    before = compare(db_client, alice, list_id)
    assert before["budget"]["status"] == "within_budget"
    sugar = next(i for i in before["items"] if i["name"] == "sugar")
    db_client.patch(
        f"{API}/items/{sugar['item_id']}", json={"quantity": "10", "unit": "kg"}, headers=alice
    )
    after = compare(db_client, alice, list_id)
    sugar_after = next(i for i in after["items"] if i["name"] == "sugar")
    assert sugar_after["status"] == "not_matched"  # stale matches were removed
    assert after["budget"]["status"] == "incomplete"
    match_list(db_client, alice, list_id)
    rematched = next(i for i in compare(db_client, alice, list_id)["items"] if i["name"] == "sugar")
    assert rematched["requested"]["label"] == "10 kg"
    assert rematched["status"] == "priced"
    chosen = next(o for o in rematched["options"] if o["is_chosen"])
    assert chosen["purchased_quantity"] in {"10 kg", "15 kg", "20 kg"}  # whole packs ≥ 10 kg


# ------------------------------------------------------------------ budget
def test_budget_set_read_update_and_states(db_client: TestClient, alice: H) -> None:
    list_id = weekly_list(db_client, alice)
    url = f"{API}/lists/{list_id}/budget"
    none = db_client.get(url, headers=alice).json()
    assert none["status"] == "no_budget" and none["budget"] is None
    total = D(none["estimated_total"])
    assert none["is_complete"] is True and total > 0
    assert none["contains_demo_prices"] is True and "Delivery fees" in none["notice"]

    roomy = db_client.put(url, json={"budget": str(total * 10)}, headers=alice).json()
    assert roomy["status"] == "within_budget"
    assert D(roomy["remaining"]) == total * 10 - total
    assert roomy["utilization_percent"] == "10.0"
    assert D(roomy["over_budget_amount"]) == 0

    near = db_client.put(url, json={"budget": str(total)}, headers=alice).json()
    assert near["status"] == "near_budget" and near["utilization_percent"] == "100.0"

    tight = db_client.put(url, json={"budget": "1"}, headers=alice).json()
    assert tight["status"] == "over_budget"
    assert D(tight["over_budget_amount"]) == total - 1
    assert D(tight["remaining"]) == 1 - total

    # Persisted: the list and GET agree.
    assert db_client.get(url, headers=alice).json()["budget"] == "1.00"
    assert db_client.get(f"{API}/lists/{list_id}", headers=alice).json()["budget"] == "1.00"

    cleared = db_client.put(url, json={"budget": None}, headers=alice).json()
    assert cleared["status"] == "no_budget" and cleared["budget"] is None


@pytest.mark.parametrize(
    "body", [{"budget": "-5"}, {"budget": "abc"}, {"budget": 10.5}, {"budget": "1.234"}, {}]
)
def test_budget_validation(db_client: TestClient, alice: H, body: dict) -> None:
    list_id = new_list(db_client, alice)
    response = db_client.put(f"{API}/lists/{list_id}/budget", json=body, headers=alice)
    assert response.status_code == 422


def test_incomplete_estimate_is_not_within_budget(db_client: TestClient, alice: H) -> None:
    list_id = new_list(db_client, alice, budget="100000")
    add(db_client, alice, list_id, name="sugar", quantity="1", unit="kg")
    add(db_client, alice, list_id, name="unicorn dust", quantity="1", unit="kg")
    match_list(db_client, alice, list_id)
    budget = db_client.get(f"{API}/lists/{list_id}/budget", headers=alice).json()
    assert budget["status"] == "incomplete"
    assert [u["item_name"] for u in budget["unresolved"]] == ["unicorn dust"]
    assert budget["savings_vs_best_complete_basket"] is None


def test_unmatched_list_and_empty_list(db_client: TestClient, alice: H) -> None:
    empty = new_list(db_client, alice, budget="100")
    body = compare(db_client, alice, empty)
    assert body["items"] == [] and body["budget"]["status"] == "within_budget"
    assert body["budget"]["estimated_total"] == "0.00"

    unmatched = new_list(db_client, alice)
    add(db_client, alice, unmatched, name="milk", quantity="1", unit="l")  # never matched
    body = compare(db_client, alice, unmatched)
    assert body["items"][0]["status"] == "not_matched"
    assert all(b["status"] == "unavailable" for b in body["provider_baskets"])


# ------------------------------------------------------------------ access
def test_ownership_and_authentication(db_client: TestClient, alice: H, bob: H) -> None:
    list_id = weekly_list(db_client, alice)
    item_id = compare(db_client, alice, list_id)["items"][0]["item_id"]
    for method, url, body in [
        ("GET", f"{API}/lists/{list_id}/comparison", None),
        ("GET", f"{API}/items/{item_id}/comparison", None),
        ("GET", f"{API}/lists/{list_id}/budget", None),
        ("PUT", f"{API}/lists/{list_id}/budget", {"budget": "10"}),
    ]:
        assert db_client.request(method, url, json=body, headers=bob).status_code == 404
        assert db_client.request(method, url, json=body).status_code == 401
    # Bob's attempt changed nothing.
    assert db_client.get(f"{API}/lists/{list_id}", headers=alice).json()["budget"] is None


def test_query_count_does_not_grow_with_list_length(
    db_client: TestClient, db_app: FastAPI, alice: H
) -> None:
    def queries_for(list_id: str) -> int:
        statements: list[str] = []

        def record(*args: object) -> None:
            statements.append(str(args[2]))

        engine = db_app.state.engine
        event.listen(engine, "before_cursor_execute", record)
        try:
            compare(db_client, alice, list_id)
        finally:
            event.remove(engine, "before_cursor_execute", record)
        return len(statements)

    small = new_list(db_client, alice)
    add(db_client, alice, small, name="sugar", quantity="1", unit="kg")
    match_list(db_client, alice, small)
    large = new_list(db_client, alice)
    for name in ("sugar", "toor dal", "milk", "eggs", "tea", "onion", "potato", "garlic"):
        add(db_client, alice, large, name=name)
    match_list(db_client, alice, large)
    assert queries_for(small) == queries_for(large) <= 12
