"""Pure comparison, basket and budget rules (app/domain/comparison.py) — no database."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.domain.comparison import (
    BasketStatus,
    BudgetStatus,
    ChosenBy,
    ItemNeed,
    ItemStatus,
    OfferOption,
    OfferStatus,
    budget_summary,
    compare_item,
    compare_list,
    current_plan,
    evaluate_option,
)
from app.domain.money import Money
from app.domain.units import normalize_quantity

PROVIDERS = [("demomart", "DemoMart (demo)"), ("samplebazaar", "SampleBazaar (demo)")]
_ids = iter(range(1, 10_000))


def uid() -> uuid.UUID:
    return uuid.UUID(int=next(_ids))


def need(
    quantity: str | None = None,
    unit: str | None = None,
    *,
    packs: int = 1,
    name: str = "atta",
    item_id: uuid.UUID | None = None,
    **kw: object,
) -> ItemNeed:
    requested = normalize_quantity(Decimal(quantity), unit, packs) if quantity else None
    return ItemNeed(item_id or uid(), name, requested, **kw)  # type: ignore[arg-type]


def offer(
    price: str,
    quantity: str | None,
    unit: str | None,
    *,
    pack_count: int = 1,
    provider: str = "demomart",
    availability: str = "in_stock",
    match_type: str = "exact",
    product_id: uuid.UUID | None = None,
    offer_id: uuid.UUID | None = None,
) -> OfferOption:
    pack = normalize_quantity(Decimal(quantity), unit, pack_count) if quantity else None
    return OfferOption(
        offer_id=offer_id or uid(),
        product_id=product_id or uid(),
        product_name="Product",
        provider_code=provider,
        provider_name=dict(PROVIDERS).get(provider, provider),
        price=Money.of(price),
        availability=availability,
        pack=pack,
        match_type=match_type,
        match_score=Decimal("1"),
    )


# ------------------------------------------------------------------ unit prices
@pytest.mark.parametrize(
    ("price", "quantity", "unit", "pack_count", "expected", "basis"),
    [
        ("240", "5", "kg", 1, "48.00", "per_kg"),  # ₹240 / 5 kg = ₹48/kg
        ("120", "2", "l", 1, "60.00", "per_litre"),  # ₹120 / 2 l = ₹60/l
        ("60", "12", "pc", 1, "5.00", "per_piece"),  # ₹60 / 12 pc = ₹5/pc
        ("25", "500", "g", 1, "50.00", "per_kg"),  # grams -> kilograms
        ("30", "250", "ml", 1, "120.00", "per_litre"),  # millilitres -> litres
        ("230", "500", "g", 2, "230.00", "per_kg"),  # 500 g × 2 multipack
        ("100", "3", "pc", 1, "33.33", "per_piece"),  # non-terminating: rounded for display only
    ],
)
def test_unit_price(
    price: str, quantity: str, unit: str, pack_count: int, expected: str, basis: str
) -> None:
    result = evaluate_option(need(), offer(price, quantity, unit, pack_count=pack_count))
    assert result.unit_price is not None
    assert result.unit_price.rounded == Decimal(expected)
    assert result.unit_price.basis.value == basis


def test_unit_price_keeps_full_precision_until_display() -> None:
    result = evaluate_option(need(), offer("100", "3", "pc"))
    assert result.unit_price is not None
    assert result.unit_price.exact_amount != result.unit_price.rounded
    assert abs(result.unit_price.exact_amount * 3 - 100) < Decimal("1e-20")


# ------------------------------------------------------------------ packs
def test_worked_example_seven_kg_from_five_kg_packs() -> None:
    result = evaluate_option(need("7", "kg"), offer("250", "5", "kg"))
    assert result.status is OfferStatus.VALID
    assert result.packs == 2  # never 1.4 packs
    assert result.purchased_base_quantity == Decimal("10000")  # 10 kg in grams
    assert result.surplus_base_quantity == Decimal("3000")  # 3 kg
    assert result.line_cost == Money.of("500.00")
    assert result.cost_per_required_unit is not None
    assert result.cost_per_required_unit.rounded == Decimal("71.43")  # ₹500 for the 7 kg needed


@pytest.mark.parametrize(
    ("requested", "pack", "packs", "surplus"),
    [
        (("2", "l"), ("500", "ml"), 4, "0"),
        (("2", "l"), ("1.5", "l"), 2, "1000"),
        (("1", "kg"), ("250", "g"), 4, "0"),
        (("1.1", "kg"), ("250", "g"), 5, "150"),
        (("12", "pc"), ("1", "dozen"), 1, "0"),
        (("500", "g"), ("1", "kg"), 1, "500"),
    ],
)
def test_pack_rounding_and_surplus(
    requested: tuple[str, str], pack: tuple[str, str], packs: int, surplus: str
) -> None:
    result = evaluate_option(need(*requested), offer("10", *pack))
    assert result.packs == packs
    assert result.surplus_base_quantity == Decimal(surplus)


def test_no_requested_quantity_assumes_one_pack() -> None:
    result = evaluate_option(need(), offer("55", "1", "kg"))
    assert result.packs == 1 and result.surplus_base_quantity is None
    assert result.cost_per_required_unit is None
    assert "one pack assumed" in result.reasons[0]


def test_incompatible_dimensions_are_never_priced_against_the_request() -> None:
    result = evaluate_option(need("1", "kg"), offer("68", "1", "l"))
    assert result.status is OfferStatus.INCOMPATIBLE_UNIT
    assert result.eligible is False
    assert result.packs is None and result.line_cost is None
    assert "not comparable" in result.reasons[0]


def test_missing_pack_size_is_invalid() -> None:
    result = evaluate_option(need("1", "kg"), offer("50", None, None))
    assert result.status is OfferStatus.UNKNOWN_PACK_SIZE
    assert result.line_cost is None and result.unit_price is None


@pytest.mark.parametrize(("availability", "status"), [
    ("out_of_stock", OfferStatus.OUT_OF_STOCK),
    ("unknown", OfferStatus.AVAILABILITY_UNKNOWN),
])  # fmt: skip
def test_unavailable_offers_are_costed_but_not_eligible(
    availability: str, status: OfferStatus
) -> None:
    result = evaluate_option(need("1", "kg"), offer("50", "1", "kg", availability=availability))
    assert result.status is status
    assert result.eligible is False
    assert result.line_cost == Money.of("50")  # still shown for information


def test_zero_and_invalid_quantities_are_rejected_before_comparison() -> None:
    from app.domain.units import InvalidQuantityError

    with pytest.raises(InvalidQuantityError):
        normalize_quantity(Decimal("0"), "kg")
    with pytest.raises(InvalidQuantityError):
        normalize_quantity(Decimal("-1"), "kg")


def test_money_stays_exact() -> None:
    result = evaluate_option(need("3", "pc"), offer("0.10", "1", "pc"))
    assert result.line_cost == Money.of("0.30")  # 0.1 × 3 is exactly 0.30 (not 0.300…04)


# ------------------------------------------------------------------ one item
def test_lowest_unit_price_is_not_always_the_cheapest_purchase() -> None:
    small = offer("60", "1", "kg")  # ₹60/kg, need 1 kg -> ₹60
    big = offer("250", "5", "kg")  # ₹50/kg, but ₹250 at checkout
    result = compare_item(need("1", "kg"), [big, small])
    assert result.cheapest is not None and result.cheapest.option is small
    assert result.lowest_unit_price is not None and result.lowest_unit_price.option is big
    assert any("lowest unit price and the lowest total cost" in n for n in result.notes)


def test_options_are_ranked_eligible_then_valid_then_invalid_by_total_cost() -> None:
    oos = offer("10", "1", "kg", availability="out_of_stock")
    alt = offer("20", "1", "kg", match_type="alternative")
    dear = offer("70", "1", "kg")
    cheap = offer("60", "1", "kg", provider="samplebazaar")
    result = compare_item(need("1", "kg"), [oos, alt, dear, cheap])
    assert [e.option for e in result.options] == [cheap, dear, alt, oos]
    assert result.status is ItemStatus.PRICED
    assert result.chosen is result.cheapest and result.chosen_by is ChosenBy.CHEAPEST


def test_alternatives_count_only_when_allowed() -> None:
    alt = offer("20", "1", "kg", match_type="alternative")
    assert compare_item(need("1", "kg"), [alt]).status is ItemStatus.NO_VALID_OFFERS
    allowed = compare_item(need("1", "kg"), [alt], include_alternatives=True)
    assert allowed.cheapest is not None and allowed.cheapest.option is alt


def test_manual_matches_are_eligible() -> None:
    mine = offer("40", "1", "kg", match_type="manual")
    assert compare_item(need("1", "kg"), [mine]).cheapest is not None


def test_user_selection_is_kept_even_when_not_cheapest() -> None:
    cheap = offer("50", "1", "kg")
    chosen = offer("65", "1", "kg", provider="samplebazaar")
    result = compare_item(need("1", "kg", selected_offer_id=chosen.offer_id), [cheap, chosen])
    assert result.chosen is not None and result.chosen.option is chosen
    assert result.chosen_by is ChosenBy.USER_SELECTION
    assert result.saving_available == Money.of("15.00")


def test_unbuyable_selection_falls_back_without_changing_it() -> None:
    cheap = offer("50", "1", "kg")
    gone = offer("45", "1", "kg", availability="out_of_stock")
    result = compare_item(need("1", "kg", selected_offer_id=gone.offer_id), [cheap, gone])
    assert result.selected is not None and result.selected.option is gone
    assert result.chosen is not None and result.chosen.option is cheap
    assert result.chosen_by is ChosenBy.CHEAPEST
    assert any("Your selection is unchanged" in n for n in result.notes)


def test_item_statuses() -> None:
    assert compare_item(need("1", "kg"), []).status is ItemStatus.NOT_MATCHED
    oos = offer("10", "1", "kg", availability="out_of_stock")
    assert compare_item(need("1", "kg"), [oos]).status is ItemStatus.NO_VALID_OFFERS
    done = compare_item(need("1", "kg", is_completed=True), [offer("10", "1", "kg")])
    assert done.status is ItemStatus.COMPLETED


# ------------------------------------------------------------------ baskets
def scenario() -> tuple[list[ItemNeed], dict[uuid.UUID, list[OfferOption]]]:
    """atta: both shops; milk: both shops; salt: only SampleBazaar."""
    atta, milk, salt = (
        need("5", "kg", name="atta"),
        need("2", "l", name="milk"),
        need("1", "kg", name="salt"),
    )
    options = {
        atta.item_id: [offer("240", "5", "kg"), offer("250", "5", "kg", provider="samplebazaar")],
        milk.item_id: [offer("30", "500", "ml"), offer("56", "1", "l", provider="samplebazaar")],
        salt.item_id: [offer("28", "1", "kg", provider="samplebazaar")],
    }
    return [atta, milk, salt], options


def test_provider_baskets_complete_partial_and_totals() -> None:
    needs, options = scenario()
    result = compare_list(needs, options, PROVIDERS, None)
    demomart, samplebazaar = result.provider_baskets
    # DemoMart: atta 240 + milk 4 × 30 = 360; salt is not sold there.
    assert demomart.status is BasketStatus.PARTIAL
    assert demomart.total == Money.of("360.00")
    assert [(m.item_name, m.reason) for m in demomart.missing] == [("salt", "not_sold")]
    # SampleBazaar: atta 250 + milk 2 × 56 + salt 28 = 390, everything covered.
    assert samplebazaar.status is BasketStatus.COMPLETE
    assert samplebazaar.total == Money.of("390.00")
    # A partial basket is never the cheapest *complete* basket, even though it is cheaper.
    assert result.cheapest_complete_basket is samplebazaar


def test_mixed_basket_and_savings() -> None:
    needs, options = scenario()
    result = compare_list(needs, options, PROVIDERS, None)
    mixed = result.mixed_basket
    assert mixed.is_complete
    # atta 240 (DemoMart) + milk 112 (SampleBazaar, 2 × 56 beats 4 × 30 = 120) + salt 28
    assert mixed.total == Money.of("380.00")
    assert mixed.providers == ("demomart", "samplebazaar")
    assert result.mixed_savings == Money.of("10.00")  # 390 - 380
    # Sum of lines equals the total.
    assert sum(line.evaluation.line_cost.amount for line in mixed.lines) == mixed.total.amount  # type: ignore[union-attr]


def test_unresolved_items_make_every_basket_incomplete() -> None:
    needs, options = scenario()
    lost = need("1", "kg", name="unicorn dust")
    result = compare_list([*needs, lost], options, PROVIDERS, None)
    assert result.cheapest_complete_basket is None
    assert not result.mixed_basket.is_complete
    assert [(m.item_name, m.reason) for m in result.mixed_basket.missing] == [
        ("unicorn dust", "not_matched")
    ]
    assert result.mixed_savings is None
    assert any("No single demo shop" in n for n in result.notes)


def test_unavailable_basket_and_out_of_stock_reason() -> None:
    item = need("1", "kg")
    result = compare_list(
        [item],
        {item.item_id: [offer("10", "1", "kg", availability="out_of_stock")]},
        PROVIDERS,
        None,
    )
    demomart, samplebazaar = result.provider_baskets
    assert demomart.status is BasketStatus.UNAVAILABLE
    assert demomart.missing[0].reason == "out_of_stock"
    assert samplebazaar.missing[0].reason == "not_sold"


def test_incompatible_unit_reason() -> None:
    item = need("1", "kg")
    result = compare_list([item], {item.item_id: [offer("68", "1", "l")]}, PROVIDERS, None)
    assert result.provider_baskets[0].missing[0].reason == "incompatible_unit"
    assert result.provider_baskets[0].missing_count("incompatible_unit") == 1


def test_completed_items_are_excluded_from_totals() -> None:
    needs, options = scenario()
    done = ItemNeed(needs[2].item_id, "salt", needs[2].requested, is_completed=True)
    result = compare_list([needs[0], needs[1], done], options, PROVIDERS, None)
    assert result.provider_baskets[0].is_complete  # salt no longer needed
    assert result.items[2].status is ItemStatus.COMPLETED


def test_current_plan_respects_selections_and_reports_possible_savings() -> None:
    needs, options = scenario()
    pricier_atta = options[needs[0].item_id][1]  # ₹250 instead of ₹240
    needs[0] = ItemNeed(needs[0].item_id, "atta", needs[0].requested, False, pricier_atta.offer_id)
    result = compare_list(needs, options, PROVIDERS, None)
    assert result.current_plan.total == Money.of("390.00")
    assert result.possible_savings == Money.of("10.00")


# ------------------------------------------------------------------ budget
def plan_of(total: str, *, complete: bool = True):  # type: ignore[no-untyped-def]
    item = need("1", "kg")
    opts = [offer(total, "1", "kg")] if Decimal(total) > 0 or complete else []
    extra = [need("1", "kg", name="missing")] if not complete else []
    items = [compare_item(item, opts), *(compare_item(n, []) for n in extra)]
    return current_plan(items)


@pytest.mark.parametrize(
    ("budget", "total", "status", "percent"),
    [
        ("1000", "500", BudgetStatus.WITHIN_BUDGET, "50.0"),
        ("1000", "799.99", BudgetStatus.WITHIN_BUDGET, "80.0"),  # 79.999 % shown as 80.0
        ("1000", "800", BudgetStatus.NEAR_BUDGET, "80.0"),
        ("1000", "1000", BudgetStatus.NEAR_BUDGET, "100.0"),
        ("1000", "1000.01", BudgetStatus.OVER_BUDGET, "100.0"),
        ("1000", "1500", BudgetStatus.OVER_BUDGET, "150.0"),
    ],
)
def test_budget_thresholds(budget: str, total: str, status: BudgetStatus, percent: str) -> None:
    summary = budget_summary(Money.of(budget), plan_of(total))
    assert summary.status is status
    assert summary.utilization_percent == Decimal(percent)
    assert summary.remaining == Money.of(budget) - Money.of(total)


def test_budget_status_is_decided_on_exact_amounts() -> None:
    # 799.99 is 79.999 %: displayed as 80.0 %, but still within budget (exact comparison).
    assert budget_summary(Money.of("1000"), plan_of("799.99")).status is BudgetStatus.WITHIN_BUDGET
    assert budget_summary(Money.of("1000"), plan_of("800")).status is BudgetStatus.NEAR_BUDGET


def test_over_budget_amount() -> None:
    summary = budget_summary(Money.of("1000"), plan_of("1250.50"))
    assert summary.status is BudgetStatus.OVER_BUDGET
    assert summary.over_budget_amount == Money.of("250.50")
    assert summary.remaining == Money.of("-250.50")


def test_incomplete_estimate_is_never_within_budget() -> None:
    summary = budget_summary(Money.of("1000"), plan_of("100", complete=False))
    assert summary.status is BudgetStatus.INCOMPLETE
    assert summary.is_complete is False
    assert [m.item_name for m in summary.unresolved] == ["missing"]


def test_incomplete_but_already_over_is_over_budget() -> None:
    summary = budget_summary(Money.of("50"), plan_of("100", complete=False))
    assert summary.status is BudgetStatus.OVER_BUDGET


def test_no_budget_and_zero_budget() -> None:
    assert budget_summary(None, plan_of("100")).status is BudgetStatus.NO_BUDGET
    zero = budget_summary(Money.of("0"), plan_of("100"))
    assert zero.status is BudgetStatus.OVER_BUDGET and zero.utilization_percent is None
    empty = budget_summary(Money.of("0"), current_plan([]))
    assert empty.status is BudgetStatus.WITHIN_BUDGET and empty.estimated_total == Money.zero()
