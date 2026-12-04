"""The demo catalogue expansion (app/providers/seed.py) — no database."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.units import normalize_quantity
from app.providers.seed import SeedCatalogProvider, normalize_text


@pytest.fixture(scope="module")
def snapshot():  # type: ignore[no-untyped-def]
    return SeedCatalogProvider().load_catalogue()


def test_catalogue_size_is_in_the_planned_range(snapshot) -> None:  # type: ignore[no-untyped-def]
    assert 150 <= len(snapshot.products) <= 300
    assert len(snapshot.providers) == 3


def test_everything_is_labelled_demo(snapshot) -> None:  # type: ignore[no-untyped-def]
    assert snapshot.data_source == "seed"
    for provider in snapshot.providers:
        assert provider.is_fictional is True
        assert provider.integration_status == "demo"
        assert provider.website_url is None
        assert "demo" in provider.display_name.lower()
    for product in snapshot.products:
        for offer in product.offers:
            assert offer.product_url is None


def test_expansion_is_deterministic() -> None:
    assert SeedCatalogProvider().load_catalogue() == SeedCatalogProvider().load_catalogue()


def test_prices_are_whole_rupee_decimals_and_mrp_is_never_below_price(snapshot) -> None:  # type: ignore[no-untyped-def]
    for product in snapshot.products:
        assert product.offers, f"{product.name} has no offer"
        for offer in product.offers:
            assert isinstance(offer.price, Decimal)
            assert offer.price == offer.price.to_integral_value()
            assert offer.price.as_tuple().exponent == -2  # stored as 2 dp
            assert offer.price >= 1
            assert offer.mrp is not None and offer.mrp >= offer.price
            assert offer.availability in {"in_stock", "out_of_stock"}


def test_quantities_are_normalized_consistently(snapshot) -> None:  # type: ignore[no-untyped-def]
    for p in snapshot.products:
        q = normalize_quantity(p.package_quantity, p.package_unit, p.pack_count)
        assert (q.base_quantity, q.dimension.value) == (p.base_quantity, p.unit_dimension)


def test_product_identities_are_unique(snapshot) -> None:  # type: ignore[no-untyped-def]
    identities = [
        (p.brand_normalized_name, p.normalized_name, p.variant, p.unit_dimension,
         p.base_quantity, p.pack_count)
        for p in snapshot.products
    ]  # fmt: skip
    assert len(set(identities)) == len(identities)


def test_brand_aliases_are_searchable(snapshot) -> None:  # type: ignore[no-untyped-def]
    atta = next(p for p in snapshot.products if p.name == "Aashirvaad Shudh Chakki Atta")
    assert "ashirvad" in atta.search_document  # the common misspelling finds it
    assert "flours & grains" in atta.search_document


def test_brand_is_not_repeated_in_the_name(snapshot) -> None:  # type: ignore[no-untyped-def]
    names = {p.name for p in snapshot.products}
    assert "Parle-G Glucose Biscuits" in names
    assert not any(n.lower().startswith("parle parle") for n in names)


def test_bigger_packs_are_cheaper_per_kg_on_average(snapshot) -> None:  # type: ignore[no-untyped-def]
    atta = sorted(
        (p for p in snapshot.products if p.name == "Aashirvaad Shudh Chakki Atta"),
        key=lambda p: p.base_quantity,
    )
    per_kg = [min(o.price for o in p.offers) * 1000 / p.base_quantity for p in atta]
    assert per_kg[-1] < per_kg[0]


def test_normalize_text() -> None:
    assert normalize_text("  Nescafé   CLASSIC ") == "nescafé classic"
