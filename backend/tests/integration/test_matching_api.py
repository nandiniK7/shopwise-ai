"""Matching, manual selection and offer selection against the real PostgreSQL test database."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Product, ProductMatch, ProductOffer, ShoppingListItem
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


def new_list(client: TestClient, headers: H) -> str:
    return client.post(f"{API}/lists", json={"name": "Weekly"}, headers=headers).json()["id"]


def add_item(client: TestClient, headers: H, list_id: str, **body: object) -> dict:
    response = client.post(f"{API}/lists/{list_id}/items", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def match(client: TestClient, headers: H, item_id: str) -> dict:
    response = client.post(f"{API}/items/{item_id}/matches", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def atta_item(client: TestClient, headers: H) -> dict:
    list_id = new_list(client, headers)
    return add_item(
        client, headers, list_id, name="atta", brand="Aashirvaad", quantity="5", unit="kg",
        raw_text="Aashirvaad atta 5kg",
    )  # fmt: skip


# ------------------------------------------------------------------ matching
def test_match_item_returns_ranked_explained_results(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    body = match(db_client, alice, item["id"])
    assert body["status"] == "matched"
    assert body["algorithm_version"] == "rules-v1"
    assert body["contains_demo_data"] is True
    assert body["matched_at"] is not None
    best = body["exact"][0]
    assert best["product"]["name"] == "Aashirvaad Shudh Chakki Atta"
    assert best["product"]["package"]["label"] == "5 kg"
    assert best["rank"] == 1 and best["match_type"] == "exact"
    assert Decimal(best["score"]) == Decimal("1.0000")
    signals = best["reasons"]["signals"]
    assert set(signals) == {"name_similarity", "brand", "quantity", "category", "unit_dimension"}
    assert best["offers"] and all(o["data_source"] == "seed" for o in best["offers"])
    ranks = [m["rank"] for m in body["exact"] + body["alternatives"]]
    assert ranks == list(range(1, len(ranks) + 1))
    for alternative in body["alternatives"]:
        assert alternative["reasons"]["unmet_requirements"]  # says why it is not exact


def test_matching_never_changes_the_users_text(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    match(db_client, alice, item["id"])
    list_id = item["shopping_list_id"]
    saved = db_client.get(f"{API}/lists/{list_id}", headers=alice).json()["items"][0]
    for field in ("raw_text", "name", "brand", "quantity", "unit", "base_quantity"):
        assert saved[field] == item[field]


def test_rematching_replaces_rows_of_the_same_version(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    item = atta_item(db_client, alice)
    first = match(db_client, alice, item["id"])
    second = match(db_client, alice, item["id"])
    count = db_session.scalar(
        select(func.count()).select_from(ProductMatch)
        .where(ProductMatch.shopping_list_item_id == item["id"])
    )  # fmt: skip
    assert count == len(second["exact"]) + len(second["alternatives"])
    assert [m["product"]["id"] for m in first["exact"]] == [
        m["product"]["id"] for m in second["exact"]
    ]


def test_litres_never_match_kilograms(db_client: TestClient, alice: H) -> None:
    list_id = new_list(db_client, alice)
    item = add_item(db_client, alice, list_id, name="milk", quantity="1", unit="kg")
    body = match(db_client, alice, item["id"])
    assert body["status"] == "unmatched"
    assert body["unmatched_reason"] == "all_incompatible_dimension"
    for m in body["exact"] + body["alternatives"]:
        assert m["product"]["package"]["unit_dimension"] == "mass"


def test_unmatched_status_survives_a_reload(db_client: TestClient, alice: H) -> None:
    list_id = new_list(db_client, alice)
    item = add_item(db_client, alice, list_id, name="unicorn dust", quantity="1", unit="kg")
    before = db_client.get(f"{API}/items/{item['id']}/matches", headers=alice).json()
    assert before["status"] == "not_computed" and before["matched_at"] is None
    match(db_client, alice, item["id"])
    after = db_client.get(f"{API}/items/{item['id']}/matches", headers=alice).json()
    assert after["status"] == "unmatched"
    assert after["unmatched_reason"] == "no_candidates"


def test_match_whole_list_and_read_it_back(db_client: TestClient, alice: H) -> None:
    list_id = new_list(db_client, alice)
    add_item(db_client, alice, list_id, name="toor dal", quantity="1", unit="kg")
    add_item(db_client, alice, list_id, name="milk", quantity="1", unit="l")
    done = add_item(db_client, alice, list_id, name="sugar", quantity="1", unit="kg")
    db_client.patch(f"{API}/items/{done['id']}", json={"is_completed": True}, headers=alice)

    response = db_client.post(
        f"{API}/lists/{list_id}/match", json={"only_pending": True}, headers=alice
    )
    assert response.status_code == 200
    results = response.json()["results"]
    assert [r["status"] for r in results] == ["matched", "matched", "not_computed"]

    stored = db_client.get(f"{API}/lists/{list_id}/matches", headers=alice).json()
    assert [r["item_id"] for r in stored["results"]] == [r["item_id"] for r in results]
    assert stored["results"][0]["exact"][0]["id"] == results[0]["exact"][0]["id"]


def test_include_alternatives_false_stores_only_exact(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    response = db_client.post(
        f"{API}/items/{item['id']}/matches", json={"include_alternatives": False}, headers=alice
    )
    assert response.json()["alternatives"] == []
    assert response.json()["exact"]


# ------------------------------------------------------------------ selection
def test_select_offer_persists_and_shows_after_reload(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    offer = match(db_client, alice, item["id"])["exact"][0]["offers"][0]
    response = db_client.patch(
        f"{API}/items/{item['id']}", json={"selected_offer_id": offer["id"]}, headers=alice
    )
    assert response.status_code == 200, response.text
    assert response.json()["selected_offer_id"] == offer["id"]

    reloaded = db_client.get(f"{API}/lists/{item['shopping_list_id']}", headers=alice).json()
    selected = reloaded["items"][0]["selected_offer"]
    assert selected["id"] == offer["id"]
    assert selected["product_name"] == "Aashirvaad Shudh Chakki Atta"
    assert selected["provider_display_name"].endswith("(demo)")
    assert selected["price"] == offer["price"]
    assert selected["data_source"] == "seed"

    cleared = db_client.patch(
        f"{API}/items/{item['id']}", json={"selected_offer_id": None}, headers=alice
    ).json()
    assert cleared["selected_offer_id"] is None and cleared["selected_offer"] is None


def test_offer_of_an_unmatched_product_is_rejected(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    item = atta_item(db_client, alice)
    match(db_client, alice, item["id"])
    soap = db_session.scalars(
        select(ProductOffer).join(Product).where(Product.name == "Dettol Original Soap").limit(1)
    ).first()
    assert soap is not None
    response = db_client.patch(
        f"{API}/items/{item['id']}", json={"selected_offer_id": str(soap.id)}, headers=alice
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_offer_selection"


def test_editing_the_requirement_clears_matches_and_selection(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    item = atta_item(db_client, alice)
    offer = match(db_client, alice, item["id"])["exact"][0]["offers"][0]
    db_client.patch(
        f"{API}/items/{item['id']}", json={"selected_offer_id": offer["id"]}, headers=alice
    )
    edited = db_client.patch(
        f"{API}/items/{item['id']}", json={"quantity": "10", "unit": "kg"}, headers=alice
    ).json()
    assert edited["selected_offer_id"] is None
    assert edited["matched_at"] is None
    assert edited["raw_text"] == "Aashirvaad atta 5kg"  # the original line is kept
    stored = db_client.get(f"{API}/items/{item['id']}/matches", headers=alice).json()
    assert stored["status"] == "not_computed"
    assert stored["exact"] == [] and stored["alternatives"] == []

    # Marking done does not count as a requirement change.
    offer = match(db_client, alice, item["id"])["exact"][0]["offers"][0]
    db_client.patch(
        f"{API}/items/{item['id']}", json={"selected_offer_id": offer["id"]}, headers=alice
    )
    done = db_client.patch(
        f"{API}/items/{item['id']}", json={"is_completed": True}, headers=alice
    ).json()
    assert done["selected_offer_id"] == offer["id"]


def test_requirement_change_and_selection_in_one_request_is_rejected(
    db_client: TestClient, alice: H
) -> None:
    item = atta_item(db_client, alice)
    offer = match(db_client, alice, item["id"])["exact"][0]["offers"][0]
    response = db_client.patch(
        f"{API}/items/{item['id']}",
        json={"name": "rice", "selected_offer_id": offer["id"]},
        headers=alice,
    )
    assert response.status_code == 422


def test_deleting_a_product_unsets_the_selection(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    item = atta_item(db_client, alice)
    best = match(db_client, alice, item["id"])["exact"][0]
    db_client.patch(
        f"{API}/items/{item['id']}",
        json={"selected_offer_id": best["offers"][0]["id"]},
        headers=alice,
    )
    db_session.delete(db_session.get(Product, best["product"]["id"]))
    db_session.commit()
    row = db_session.get(ShoppingListItem, item["id"])
    db_session.refresh(row)
    assert row is not None and row.selected_offer_id is None  # ON DELETE SET NULL via offer
    assert db_session.scalar(
        select(func.count()).select_from(ProductMatch)
        .where(ProductMatch.product_id == best["product"]["id"])
    ) == 0  # fmt: skip
    # Restore the catalogue for later tests.
    from app.providers.seed import SeedCatalogProvider
    from app.services.catalogue_seed import CatalogueSeeder

    assert CatalogueSeeder(db_session).run(SeedCatalogProvider()).inserted["products"] == 1


# ------------------------------------------------------------------ manual selection
def test_manual_product_choice(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    pillsbury = db_client.get(
        f"{API}/products", params={"q": "pillsbury atta", "limit": 100}
    ).json()["items"]
    chosen = next(p for p in pillsbury if p["package"]["label"] == "5 kg")
    response = db_client.post(
        f"{API}/items/{item['id']}/matches/manual",
        json={"product_id": chosen["id"]},
        headers=alice,
    )
    assert response.status_code == 200, response.text
    manual = response.json()["manual"]
    assert [m["product"]["id"] for m in manual] == [chosen["id"]]
    assert manual[0]["match_type"] == "manual"
    assert manual[0]["algorithm_version"] == "manual"
    assert manual[0]["reasons"]["summary"].startswith("Chosen by you.")
    # Choosing it twice does not duplicate it.
    again = db_client.post(
        f"{API}/items/{item['id']}/matches/manual",
        json={"product_id": chosen["id"]},
        headers=alice,
    ).json()
    assert len(again["manual"]) == 1

    # Its offers can now be selected, and survive a re-run of rules-v1.
    offer_id = manual[0]["offers"][0]["id"]
    ok = db_client.patch(
        f"{API}/items/{item['id']}", json={"selected_offer_id": offer_id}, headers=alice
    )
    assert ok.status_code == 200
    match(db_client, alice, item["id"])
    reloaded = db_client.get(f"{API}/lists/{item['shopping_list_id']}", headers=alice).json()
    assert reloaded["items"][0]["selected_offer_id"] == offer_id


def test_manual_choice_of_incompatible_unit_is_refused(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    oil = db_client.get(f"{API}/products", params={"q": "sunflower oil"}).json()["items"][0]
    assert oil["package"]["unit_dimension"] == "volume"
    response = db_client.post(
        f"{API}/items/{item['id']}/matches/manual", json={"product_id": oil["id"]}, headers=alice
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "incompatible_unit_dimension"


def test_manual_choice_of_unknown_product_is_404(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    response = db_client.post(
        f"{API}/items/{item['id']}/matches/manual",
        json={"product_id": "00000000-0000-0000-0000-000000000000"},
        headers=alice,
    )
    assert response.status_code == 404


# ------------------------------------------------------------------ ownership / auth
def test_another_users_items_and_lists_are_invisible(
    db_client: TestClient, alice: H, bob: H
) -> None:
    item = atta_item(db_client, alice)
    offer = match(db_client, alice, item["id"])["exact"][0]["offers"][0]
    list_id = item["shopping_list_id"]
    product_id = db_client.get(f"{API}/products", params={"q": "atta"}).json()["items"][0]["id"]
    for method, url, body in [
        ("POST", f"{API}/items/{item['id']}/matches", None),
        ("GET", f"{API}/items/{item['id']}/matches", None),
        ("POST", f"{API}/items/{item['id']}/matches/manual", {"product_id": product_id}),
        ("POST", f"{API}/lists/{list_id}/match", None),
        ("GET", f"{API}/lists/{list_id}/matches", None),
        ("PATCH", f"{API}/items/{item['id']}", {"selected_offer_id": offer["id"]}),
    ]:
        response = db_client.request(method, url, json=body, headers=bob)
        assert response.status_code == 404, (method, url)


def test_matching_requires_sign_in(db_client: TestClient, alice: H) -> None:
    item = atta_item(db_client, alice)
    assert db_client.post(f"{API}/items/{item['id']}/matches").status_code == 401
    assert db_client.get(f"{API}/lists/{item['shopping_list_id']}/matches").status_code == 401


def test_deleting_an_item_deletes_its_matches(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    item = atta_item(db_client, alice)
    match(db_client, alice, item["id"])
    db_client.delete(f"{API}/items/{item['id']}", headers=alice)
    assert db_session.scalar(
        select(func.count()).select_from(ProductMatch)
        .where(ProductMatch.shopping_list_item_id == item["id"])
    ) == 0  # fmt: skip
