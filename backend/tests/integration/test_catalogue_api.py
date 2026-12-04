"""Catalogue endpoints and seeding against the real PostgreSQL test database."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Product, ProductOffer, Provider
from app.providers.seed import SeedCatalogProvider
from app.services.catalogue_seed import CatalogueSeeder

pytestmark = pytest.mark.db

API = "/api/v1"


def search(client: TestClient, **params: object) -> dict:
    response = client.get(f"{API}/products", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def first_product_id(client: TestClient, q: str) -> str:
    return search(client, q=q)["items"][0]["id"]


# ------------------------------------------------------------------ search
def test_search_is_public_and_flags_demo_data(db_client: TestClient) -> None:
    body = search(db_client, q="atta")
    assert body["contains_demo_data"] is True
    assert body["total"] >= 3
    product = body["items"][0]
    assert set(product) == {
        "id", "name", "brand", "category", "variant", "package", "data_source", "lowest_price",
    }  # fmt: skip
    assert product["data_source"] == "seed"
    assert set(product["lowest_price"]) == {"amount", "currency", "unit_price", "unit_price_basis"}


def test_misspelt_brand_finds_the_product(db_client: TestClient) -> None:
    names = [p["name"] for p in search(db_client, q="ashirvad ata")["items"][:3]]
    assert "Aashirvaad Shudh Chakki Atta" in names


def test_money_and_unit_price_are_decimal_strings(db_client: TestClient) -> None:
    for product in search(db_client, q="atta")["items"]:
        price = product["lowest_price"]
        assert isinstance(price["amount"], str) and Decimal(price["amount"]) > 0
        base = Decimal(product["package"]["base_quantity"])
        expected = (Decimal(price["amount"]) * 1000 / base).quantize(Decimal("0.01"))
        assert Decimal(price["unit_price"]) == expected
        assert price["unit_price_basis"] == "per_kg"


def test_filters_brand_category_price_and_stock(db_client: TestClient) -> None:
    amul = search(db_client, brand="Amul", limit=100)["items"]
    assert amul and all(p["brand"]["name"] == "Amul" for p in amul)

    dairy = search(db_client, category="dairy", limit=100)["items"]
    assert dairy and all(p["category"]["slug"] == "dairy" for p in dairy)
    # A parent slug includes its children.
    fresh = search(db_client, category="fresh", limit=100)
    assert fresh["total"] > len(dairy)

    cheap = search(db_client, max_price="50", limit=100)["items"]
    assert cheap and all(Decimal(p["lowest_price"]["amount"]) <= 50 for p in cheap)
    pricey = search(db_client, min_price="500", limit=100)["items"]
    assert pricey and all(Decimal(p["lowest_price"]["amount"]) >= 500 for p in pricey)

    stocked = search(db_client, in_stock="true", provider="demomart", limit=100)
    assert stocked["total"] > 0


def test_provider_filter_uses_that_providers_price(
    db_client: TestClient, db_session: Session
) -> None:
    product = search(db_client, q="Aashirvaad Shudh Chakki Atta 5 kg")["items"][0]
    rows = db_session.execute(
        select(Provider.code, ProductOffer.price)
        .join(Provider)
        .where(ProductOffer.product_id == product["id"])
    ).all()
    for code, price in rows:
        filtered = search(db_client, q="aashirvaad atta", provider=code, limit=100)["items"]
        match = next(p for p in filtered if p["id"] == product["id"])
        assert Decimal(match["lowest_price"]["amount"]) == price


def test_sorting(db_client: TestClient) -> None:
    by_price = search(db_client, sort="price_asc", limit=100)["items"]
    prices = [Decimal(p["lowest_price"]["amount"]) for p in by_price]
    assert prices == sorted(prices)

    by_name = search(db_client, sort="name", limit=100)["items"]
    assert [p["name"] for p in by_name] == sorted(p["name"] for p in by_name)

    # unit_price_asc groups by dimension and never interleaves kg with litres
    by_unit = search(db_client, sort="unit_price_asc", limit=100)["items"]
    dimensions = [p["package"]["unit_dimension"] for p in by_unit]
    assert dimensions == sorted(dimensions)
    for dim in set(dimensions):
        group = [Decimal(p["lowest_price"]["unit_price"]) for p in by_unit
                 if p["package"]["unit_dimension"] == dim]  # fmt: skip
        assert group == sorted(group)


def test_pagination(db_client: TestClient) -> None:
    first = search(db_client, sort="name", limit=5, offset=0)
    second = search(db_client, sort="name", limit=5, offset=5)
    assert first["total"] == second["total"] >= 150
    assert not {p["id"] for p in first["items"]} & {p["id"] for p in second["items"]}


@pytest.mark.parametrize(
    "params",
    [
        {"min_price": "100", "max_price": "10"},
        {"min_price": "-1"},
        {"min_price": "1.234"},
        {"q": "x" * 101},
        {"q": "   "},
        {"sort": "cheapest"},
        {"limit": 0},
        {"limit": 101},
    ],
)
def test_invalid_search_parameters(db_client: TestClient, params: dict) -> None:
    assert db_client.get(f"{API}/products", params=params).status_code == 422


def test_search_with_no_results(db_client: TestClient) -> None:
    body = search(db_client, q="zzzqqq")
    assert body["items"] == [] and body["total"] == 0
    assert body["contains_demo_data"] is False


# ------------------------------------------------------------------ detail / offers
def test_product_detail_has_offers_cheapest_first(db_client: TestClient) -> None:
    product_id = first_product_id(db_client, "amul butter")
    response = db_client.get(f"{API}/products/{product_id}")
    assert response.status_code == 200
    detail = response.json()
    offers = detail["offers"]
    assert offers
    assert [Decimal(o["price"]) for o in offers] == sorted(Decimal(o["price"]) for o in offers)
    assert detail["lowest_price"]["amount"] == offers[0]["price"]
    for offer in offers:
        assert offer["data_source"] == "seed"
        assert offer["provider"]["is_fictional"] is True
        assert offer["product_url"] is None
        assert offer["unit_price_status"] == "ok"
        assert Decimal(offer["mrp"]) >= Decimal(offer["price"])


def test_offers_endpoint_filters(db_client: TestClient) -> None:
    product_id = first_product_id(db_client, "aashirvaad atta")
    all_offers = db_client.get(f"{API}/products/{product_id}/offers").json()
    assert all_offers["contains_demo_data"] is True
    in_stock = db_client.get(
        f"{API}/products/{product_id}/offers", params={"in_stock": "true"}
    ).json()["items"]
    assert all(o["availability"] == "in_stock" for o in in_stock)
    code = all_offers["items"][0]["provider"]["code"]
    one = db_client.get(f"{API}/products/{product_id}/offers", params={"provider": code}).json()
    assert {o["provider"]["code"] for o in one["items"]} == {code}


def test_unknown_product_is_404(db_client: TestClient) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert db_client.get(f"{API}/products/{missing}").status_code == 404
    assert db_client.get(f"{API}/products/{missing}/offers").status_code == 404
    assert db_client.get(f"{API}/products/not-a-uuid").status_code == 422


# ------------------------------------------------------------------ reference data
def test_categories_are_a_two_level_tree(db_client: TestClient) -> None:
    items = db_client.get(f"{API}/categories").json()["items"]
    assert {c["slug"] for c in items} == {
        "staples", "fresh", "snacks-beverages", "home-personal-care",
    }  # fmt: skip
    staples = next(c for c in items if c["slug"] == "staples")
    assert "flours-grains" in {c["slug"] for c in staples["children"]}
    assert all(child["children"] == [] for c in items for child in c["children"])


def test_providers_are_fictional_demo_shops(db_client: TestClient) -> None:
    items = db_client.get(f"{API}/providers").json()["items"]
    assert {p["code"] for p in items} == {"demomart", "samplebazaar", "quickcartdemo"}
    for provider in items:
        assert provider["is_fictional"] is True
        assert provider["integration_status"] == "demo"
        assert provider["website_url"] is None


def test_parse_uses_brands_from_the_database(db_client: TestClient, db_session: Session) -> None:
    from tests.helpers import auth_headers

    headers = auth_headers(db_client)
    db_session.execute(
        text("UPDATE brands SET aliases = array_append(aliases, 'aashirvaadx') "
             "WHERE normalized_name = 'aashirvaad'")
    )  # fmt: skip
    db_session.commit()
    try:
        item = db_client.post(
            f"{API}/parse", json={"text": "aashirvaadx atta 5 kg"}, headers=headers
        ).json()["items"][0]
        assert item["brand"] == "Aashirvaad"  # an alias that exists only in the database
    finally:
        db_session.execute(
            text("UPDATE brands SET aliases = array_remove(aliases, 'aashirvaadx') "
                 "WHERE normalized_name = 'aashirvaad'")
        )  # fmt: skip
        db_session.commit()


# ------------------------------------------------------------------ seeding / constraints
def test_seeding_is_idempotent(db_client: TestClient, db_session: Session) -> None:
    before = db_session.scalar(select(func.max(ProductOffer.updated_at)))
    report = CatalogueSeeder(db_session).run(SeedCatalogProvider())
    assert report.changed == 0
    assert report.unchanged["products"] == db_session.scalar(select(func.count(Product.id)))
    assert db_session.scalar(select(func.max(ProductOffer.updated_at))) == before


def test_seeding_restores_an_emptied_catalogue(db_client: TestClient, db_session: Session) -> None:
    # TRUNCATE ... CASCADE also empties users' items (the fixture empties those anyway).
    db_session.execute(
        text("TRUNCATE product_offers, products, providers, brands, categories CASCADE")
    )
    db_session.commit()
    report = CatalogueSeeder(db_session).run(SeedCatalogProvider())
    snapshot = SeedCatalogProvider().load_catalogue()
    assert report.inserted["products"] == len(snapshot.products)
    assert report.inserted["offers"] == sum(len(p.offers) for p in snapshot.products)
    assert CatalogueSeeder(db_session).run(SeedCatalogProvider()).changed == 0


def test_fictional_provider_cannot_be_marked_active(db_session: Session) -> None:
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("UPDATE providers SET integration_status = 'active' WHERE code = 'demomart'")
        )
    db_session.rollback()


def test_offer_price_constraints(db_session: Session) -> None:
    offer = db_session.scalars(select(ProductOffer).limit(1)).one()
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("UPDATE product_offers SET mrp = price - 1 WHERE id = :id"), {"id": offer.id}
        )
    db_session.rollback()
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("UPDATE product_offers SET product_url = 'http://x' WHERE id = :id"),
            {"id": offer.id},
        )
    db_session.rollback()
