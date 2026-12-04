"""Pure rules-v1 scoring and classification (app/domain/matching.py) — no database."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.domain.matching import (
    ALGORITHM_VERSION,
    MAX_ALTERNATIVES,
    MAX_EXACT,
    ItemRequirement,
    MatchType,
    ProductCandidate,
    UnmatchedReason,
    evaluate,
    format_base_quantity,
    rank,
)


def candidate(**overrides: object) -> ProductCandidate:
    values: dict[str, object] = {
        "product_id": uuid.UUID(int=1),
        "name": "Aashirvaad Shudh Chakki Atta",
        "name_similarity": Decimal("1"),
        "brand_name": "Aashirvaad",
        "brand_key": "aashirvaad",
        "category_slug": "flours-grains",
        "category_name": "Flours & Grains",
        "category_parent_slug": "staples",
        "unit_dimension": "mass",
        "base_quantity": Decimal("5000"),
        "package_label": "5 kg",
        "lowest_unit_price": Decimal("47.2"),
    }
    values.update(overrides)
    return ProductCandidate(**values)  # type: ignore[arg-type]


ATTA_5KG = ItemRequirement(
    name="atta",
    brand="Aashirvaad",
    brand_keys=frozenset({"aashirvaad"}),
    unit_dimension="mass",
    base_quantity=Decimal("5000"),
    quantity_label="5 kg",
    category_slug="flours-grains",
    category_parent_slug="staples",
)


def test_perfect_candidate_is_exact_with_all_five_signals_explained() -> None:
    result = evaluate(ATTA_5KG, candidate())
    assert result.match_type is MatchType.EXACT
    assert result.score == Decimal("1.0000")
    signals = result.reasons["signals"]
    assert set(signals) == {"name_similarity", "brand", "quantity", "category", "unit_dimension"}
    assert signals["brand"]["explanation"] == "Brand matches: Aashirvaad"
    assert signals["quantity"]["explanation"] == "Pack 5 kg equals requested 5 kg"
    assert signals["category"]["explanation"] == "Category: Flours & Grains"
    assert signals["unit_dimension"] == {
        "result": "compatible",
        "explanation": "Both measured by mass",
    }
    assert result.reasons["algorithm_version"] == ALGORITHM_VERSION
    assert result.reasons["classification_rule"] == "all_stated_requirements_met"
    assert result.reasons["unmet_requirements"] == []


def test_weights_are_renormalised_over_known_signals() -> None:
    # No brand, no quantity, no category: only the name counts (0.4 / 0.4).
    item = ItemRequirement(name="atta")
    result = evaluate(item, candidate(name_similarity=Decimal("0.8")))
    assert result.score == Decimal("0.8000")
    assert set(result.reasons["signals"]) == {"name_similarity", "unit_dimension"}
    assert result.reasons["signals"]["unit_dimension"]["result"] == "unknown"


def test_weighted_score_arithmetic() -> None:
    # name 0.5*0.40 + brand 1*0.25 + qty 1*0.20 + category 1*0.15 = 0.80
    result = evaluate(ATTA_5KG, candidate(name_similarity=Decimal("0.5")))
    assert result.score == Decimal("0.8000")
    # name below 0.60 -> not exact even though the overall score is high
    assert result.match_type is MatchType.ALTERNATIVE
    assert result.reasons["unmet_requirements"] == ["name_similarity"]


def test_litres_are_never_compared_with_kilograms() -> None:
    milk = candidate(
        name="Amul Taaza Toned Milk",
        unit_dimension="volume",
        base_quantity=Decimal("1000"),
        package_label="1 l",
    )
    item = ItemRequirement(
        name="milk", unit_dimension="mass", base_quantity=Decimal("1000"), quantity_label="1 kg"
    )
    result = evaluate(item, milk)
    assert result.compatible is False
    assert result.match_type is None
    assert set(result.reasons["signals"]) == {"unit_dimension"}  # nothing else was scored
    assert result.reasons["signals"]["unit_dimension"]["result"] == "incompatible"
    outcome = rank(item, [milk])
    assert outcome.exact == () and outcome.alternatives == ()
    assert outcome.unmatched_reason is UnmatchedReason.ALL_INCOMPATIBLE_DIMENSION
    assert outcome.status == "unmatched"


@pytest.mark.parametrize(
    ("pack", "expected_score", "fragment"),
    [
        (Decimal("5000"), 1.0, "equals requested"),
        (Decimal("1000"), 0.9, "5 × 1 kg packs cover the requested 5 kg"),
        (Decimal("2000"), 0.4, "differs from requested"),  # 2 kg: 5 kg is not a multiple
        (Decimal("10000"), 0.5, "differs from requested"),  # larger pack: ratio 0.5
    ],
)
def test_quantity_signal(pack: Decimal, expected_score: float, fragment: str) -> None:
    label = format_base_quantity("mass", pack)
    result = evaluate(ATTA_5KG, candidate(base_quantity=pack, package_label=label))
    quantity = result.reasons["signals"]["quantity"]
    assert quantity["score"] == expected_score
    assert fragment in quantity["explanation"]


def test_whole_pack_multiple_can_still_be_exact() -> None:
    result = evaluate(ATTA_5KG, candidate(base_quantity=Decimal("1000"), package_label="1 kg"))
    assert result.match_type is MatchType.EXACT
    assert result.reasons["summary"] == (
        "Exact: same brand, whole packs cover it, name closely matches."
    )


def test_different_brand_is_never_exact() -> None:
    result = evaluate(
        ATTA_5KG, candidate(brand_name="Pillsbury", brand_key="pillsbury", name="Pillsbury Atta")
    )
    assert result.match_type is MatchType.ALTERNATIVE
    assert "brand" in result.reasons["unmet_requirements"]
    assert result.reasons["signals"]["brand"]["explanation"] == (
        "Different brand: Pillsbury (requested Aashirvaad)"
    )


def test_unbranded_product_for_a_branded_request() -> None:
    result = evaluate(ATTA_5KG, candidate(brand_name=None, brand_key=None))
    assert result.reasons["signals"]["brand"]["score"] == 0.0
    assert "unbranded" in result.reasons["signals"]["brand"]["explanation"]


@pytest.mark.parametrize(
    ("slug", "parent", "score"),
    [("flours-grains", "staples", 1.0), ("pulses", "staples", 0.5), ("dairy", "fresh", 0.0)],
)
def test_category_signal(slug: str, parent: str, score: float) -> None:
    result = evaluate(
        ATTA_5KG, candidate(category_slug=slug, category_parent_slug=parent, category_name=slug)
    )
    assert result.reasons["signals"]["category"]["score"] == score


def test_low_similarity_is_dropped_even_with_matching_quantity() -> None:
    # "milk" vs "mixed fruit jam": 0.40 similarity must not become an alternative
    item = ItemRequirement(
        name="milk", unit_dimension="mass", base_quantity=Decimal("500"), quantity_label="500 g"
    )
    jam = candidate(
        name="Kissan Mixed Fruit Jam",
        name_similarity=Decimal("0.4"),
        brand_name="Kissan",
        brand_key="kissan",
        base_quantity=Decimal("500"),
        package_label="500 g",
    )
    result = evaluate(item, jam)
    assert result.score >= Decimal("0.40")
    assert result.match_type is None
    outcome = rank(item, [jam])
    assert outcome.unmatched_reason is UnmatchedReason.BELOW_THRESHOLD


def test_no_candidates() -> None:
    outcome = rank(ATTA_5KG, [])
    assert outcome.unmatched_reason is UnmatchedReason.NO_CANDIDATES
    assert outcome.status == "unmatched"


def test_ranking_exact_first_then_score_then_unit_price_then_id() -> None:
    cheap = candidate(product_id=uuid.UUID(int=3), lowest_unit_price=Decimal("40"))
    dear = candidate(product_id=uuid.UUID(int=2), lowest_unit_price=Decimal("60"))
    tie_a = candidate(product_id=uuid.UUID(int=5), lowest_unit_price=Decimal("50"))
    tie_b = candidate(product_id=uuid.UUID(int=4), lowest_unit_price=Decimal("50"))
    other_brand = candidate(
        product_id=uuid.UUID(int=1), brand_name="Pillsbury", brand_key="pillsbury"
    )
    outcome = rank(ATTA_5KG, [other_brand, dear, tie_a, cheap, tie_b])
    assert [e.candidate.product_id.int for e in outcome.exact] == [3, 4, 5]  # top 3 kept
    assert [e.candidate.product_id.int for e in outcome.alternatives] == [1]
    assert outcome.status == "matched"


def test_result_sizes_are_capped() -> None:
    many_exact = [candidate(product_id=uuid.UUID(int=i)) for i in range(10)]
    assert len(rank(ATTA_5KG, many_exact).exact) == MAX_EXACT
    many_alt = [
        candidate(product_id=uuid.UUID(int=i), brand_name="X", brand_key="x") for i in range(10)
    ]
    outcome = rank(ATTA_5KG, many_alt)
    assert outcome.exact == ()
    assert len(outcome.alternatives) == MAX_ALTERNATIVES
    assert outcome.status == "alternatives_only"


def test_evaluation_is_deterministic() -> None:
    assert evaluate(ATTA_5KG, candidate()) == evaluate(ATTA_5KG, candidate())


@pytest.mark.parametrize(
    ("dimension", "base", "label"),
    [
        ("mass", Decimal("5000"), "5 kg"),
        ("mass", Decimal("500"), "500 g"),
        ("volume", Decimal("1500"), "1.5 l"),
        ("count", Decimal("12"), "12 pc"),
    ],
)
def test_format_base_quantity(dimension: str, base: Decimal, label: str) -> None:
    assert format_base_quantity(dimension, base) == label
