"""Price comparison, provider baskets and budget (docs/architecture.md §7.2-7.5).

Pure and deterministic: no I/O. The service layer builds :class:`ItemNeed` and
:class:`OfferOption` values from the database; everything here is arithmetic on
``Decimal`` / :class:`~app.domain.money.Money` using the Sprint 1 functions
(``unit_price``, ``packs_needed``, ``surplus_base_quantity``, ``line_cost``).

Rules
-----
* Whole packs only: ``packs = ceil(required / pack)``; one pack when no quantity
  was requested.
* An offer is *valid* only if it is in stock, its pack size is known and its unit
  dimension is compatible with the request (kg vs litre is never compared).
* *Eligible* offers (for "cheapest", baskets and defaults) are valid offers of
  exact or manually chosen matches; alternatives count only when the caller opts
  in. A user's own selection is always honoured when it is valid.
* Lowest **total cost** and lowest **unit price** are reported separately: a
  bigger pack can be cheaper per kg yet cost more at checkout.
* Totals are exact sums of exact line costs; nothing is rounded until display
  (unit prices are the only values that need division).
* Prices are illustrative demo data; delivery fees and checkout conditions are not
  modelled, so every basket total is an *estimated product cost*.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Final

from app.domain.money import (
    Money,
    UnitPrice,
    line_cost,
    packs_needed,
    sum_money,
    surplus_base_quantity,
    unit_price,
)
from app.domain.units import NormalizedQuantity

NEAR_BUDGET_PERCENT: Final = Decimal("80")
FULL_PERCENT: Final = Decimal("100")
_PERCENT_QUANTUM: Final = Decimal("0.1")

ESTIMATE_NOTICE: Final = (
    "Estimated product cost only. Delivery fees and retailer checkout conditions are not "
    "included. Prices are illustrative demo data."
)


class OfferStatus(StrEnum):
    VALID = "valid"
    OUT_OF_STOCK = "out_of_stock"
    AVAILABILITY_UNKNOWN = "availability_unknown"
    INCOMPATIBLE_UNIT = "incompatible_unit"
    UNKNOWN_PACK_SIZE = "unknown_pack_size"


class ItemStatus(StrEnum):
    PRICED = "priced"  # at least one eligible valid offer (or a valid user selection)
    NO_VALID_OFFERS = "no_valid_offers"  # matched, but nothing can be bought / compared
    NOT_MATCHED = "not_matched"  # no product matched (or matching never ran)
    COMPLETED = "completed"  # already purchased: excluded from totals


class ChosenBy(StrEnum):
    USER_SELECTION = "user_selection"
    CHEAPEST = "cheapest"


class BasketStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


class BudgetStatus(StrEnum):
    NO_BUDGET = "no_budget"
    WITHIN_BUDGET = "within_budget"
    NEAR_BUDGET = "near_budget"
    OVER_BUDGET = "over_budget"
    INCOMPLETE = "incomplete"


# ------------------------------------------------------------------ inputs
@dataclass(frozen=True, slots=True)
class ItemNeed:
    item_id: uuid.UUID
    name: str
    requested: NormalizedQuantity | None  # None: no quantity given (one pack assumed)
    is_completed: bool = False
    selected_offer_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class OfferOption:
    offer_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    provider_code: str
    provider_name: str
    price: Money
    availability: str
    pack: NormalizedQuantity | None  # None: pack size unknown
    match_type: str  # exact / manual / alternative
    match_score: Decimal


# ------------------------------------------------------------------ results
@dataclass(frozen=True, slots=True)
class OptionEvaluation:
    option: OfferOption
    status: OfferStatus
    eligible: bool  # valid AND an exact/manual match (or alternatives were allowed)
    packs: int | None
    purchased_base_quantity: Decimal | None
    surplus_base_quantity: Decimal | None
    line_cost: Money | None
    unit_price: UnitPrice | None
    cost_per_required_unit: UnitPrice | None  # line cost ÷ what was asked for
    reasons: tuple[str, ...]

    @property
    def is_valid(self) -> bool:
        return self.status is OfferStatus.VALID


@dataclass(frozen=True, slots=True)
class ItemComparison:
    need: ItemNeed
    status: ItemStatus
    options: tuple[OptionEvaluation, ...]  # ranked
    cheapest: OptionEvaluation | None  # lowest line cost among eligible offers
    lowest_unit_price: OptionEvaluation | None  # lowest unit price among eligible offers
    selected: OptionEvaluation | None  # the user's selection, as evaluated now
    chosen: OptionEvaluation | None  # what the plan buys
    chosen_by: ChosenBy | None
    notes: tuple[str, ...]

    @property
    def is_active(self) -> bool:
        return self.status is not ItemStatus.COMPLETED

    @property
    def saving_available(self) -> Money | None:
        if self.chosen is None or self.cheapest is None:
            return None
        chosen, cheapest = self.chosen.line_cost, self.cheapest.line_cost
        if chosen is None or cheapest is None:  # valid offers always have a cost
            return None
        difference = chosen - cheapest
        return difference if not difference.is_negative else Money.zero()


@dataclass(frozen=True, slots=True)
class BasketLine:
    item_id: uuid.UUID
    item_name: str
    evaluation: OptionEvaluation


@dataclass(frozen=True, slots=True)
class MissingItem:
    item_id: uuid.UUID
    item_name: str
    reason: str  # not_matched / not_sold / out_of_stock / incompatible_unit / no_valid_offers


@dataclass(frozen=True, slots=True)
class Basket:
    """A set of lines; for a provider basket all lines come from one provider."""

    provider_code: str | None  # None for the mixed basket and the current plan
    provider_name: str | None
    lines: tuple[BasketLine, ...]
    missing: tuple[MissingItem, ...]
    total: Money
    item_count: int  # active items the basket had to cover

    @property
    def status(self) -> BasketStatus:
        if not self.lines and self.item_count > 0:
            return BasketStatus.UNAVAILABLE
        return BasketStatus.PARTIAL if self.missing else BasketStatus.COMPLETE

    @property
    def is_complete(self) -> bool:
        return self.status is BasketStatus.COMPLETE

    @property
    def providers(self) -> tuple[str, ...]:
        return tuple(sorted({line.evaluation.option.provider_code for line in self.lines}))

    def missing_count(self, reason: str) -> int:
        return sum(1 for m in self.missing if m.reason == reason)


@dataclass(frozen=True, slots=True)
class BudgetSummary:
    budget: Money | None
    estimated_total: Money
    is_complete: bool
    remaining: Money | None
    over_budget_amount: Money | None
    utilization_percent: Decimal | None
    status: BudgetStatus
    unresolved: tuple[MissingItem, ...]


@dataclass(frozen=True, slots=True)
class ListComparison:
    items: tuple[ItemComparison, ...]
    provider_baskets: tuple[Basket, ...]
    cheapest_complete_basket: Basket | None
    mixed_basket: Basket
    current_plan: Basket
    mixed_savings: Money | None  # cheapest complete single-provider total - mixed total
    possible_savings: Money  # Σ (chosen - cheapest) per item
    budget: BudgetSummary
    notes: tuple[str, ...] = field(default=())


# ------------------------------------------------------------------ one offer
def evaluate_option(
    need: ItemNeed, option: OfferOption, *, include_alternatives: bool = False
) -> OptionEvaluation:
    """Packs, surplus, line cost and unit prices for one offer, or why it is invalid."""
    pack = option.pack
    requested = need.requested
    if pack is None or pack.base_quantity <= 0:
        return OptionEvaluation(
            option, OfferStatus.UNKNOWN_PACK_SIZE, False, None, None, None, None, None, None,
            ("The pack size is unknown, so cost and unit price cannot be calculated.",),
        )  # fmt: skip
    if requested is not None and requested.dimension is not pack.dimension:
        return OptionEvaluation(
            option, OfferStatus.INCOMPATIBLE_UNIT, False, None, None, None, None,
            unit_price(option.price, pack), None,
            (
                f"Sold by {pack.dimension.value} but you asked by {requested.dimension.value}: "
                "not comparable.",
            ),
        )  # fmt: skip

    packs = packs_needed(requested, pack)
    cost = line_cost(option.price, packs)
    per_unit = unit_price(option.price, pack)
    purchased = pack.base_quantity * packs
    surplus = surplus_base_quantity(requested, pack, packs) if requested is not None else None
    effective = unit_price(cost, requested) if requested is not None else None

    reasons: list[str] = []
    if requested is None:
        reasons.append("No quantity on your list: one pack assumed.")
    elif packs == 1 and not surplus:
        reasons.append("One pack is exactly what you asked for.")
    else:
        reasons.append(f"{packs} pack{'s' if packs > 1 else ''} needed (packs cannot be split).")

    if option.availability == "in_stock":
        status = OfferStatus.VALID
    elif option.availability == "out_of_stock":
        status = OfferStatus.OUT_OF_STOCK
        reasons.append("Out of stock at this demo shop.")
    else:
        status = OfferStatus.AVAILABILITY_UNKNOWN
        reasons.append("Availability is unknown, so it is not counted as buyable.")

    is_alternative = option.match_type == "alternative"
    if is_alternative and status is OfferStatus.VALID:
        reasons.append(
            "Alternative product (not an exact match)"
            + ("." if include_alternatives else ": not used for the cheapest estimate.")
        )
    eligible = status is OfferStatus.VALID and (include_alternatives or not is_alternative)
    return OptionEvaluation(
        option, status, eligible, packs, purchased, surplus, cost, per_unit, effective,
        tuple(reasons),
    )  # fmt: skip


def _rank_key(e: OptionEvaluation) -> tuple[object, ...]:
    group = 0 if e.eligible else (1 if e.is_valid else 2)
    cost = e.line_cost.amount if e.line_cost is not None else Decimal("Infinity")
    per_unit = e.unit_price.exact_amount if e.unit_price is not None else Decimal("Infinity")
    return (group, cost, per_unit, e.option.provider_code, str(e.option.offer_id))


# ------------------------------------------------------------------ one item
def compare_item(
    need: ItemNeed, options: Iterable[OfferOption], *, include_alternatives: bool = False
) -> ItemComparison:
    evaluations = sorted(
        (evaluate_option(need, o, include_alternatives=include_alternatives) for o in options),
        key=_rank_key,
    )
    eligible = [e for e in evaluations if e.eligible]
    cheapest = eligible[0] if eligible else None
    lowest_unit = min(
        (e for e in eligible if e.unit_price is not None),
        key=lambda e: (e.unit_price.exact_amount, _rank_key(e)),  # type: ignore[union-attr]
        default=None,
    )
    selected = next((e for e in evaluations if e.option.offer_id == need.selected_offer_id), None)

    notes: list[str] = []
    chosen: OptionEvaluation | None
    chosen_by: ChosenBy | None
    if selected is not None and selected.is_valid:
        chosen, chosen_by = selected, ChosenBy.USER_SELECTION
    else:
        chosen, chosen_by = cheapest, (ChosenBy.CHEAPEST if cheapest else None)
        if need.selected_offer_id is not None:
            if selected is None:
                notes.append("Your selected offer is no longer available in the catalogue.")
            else:
                notes.append(
                    "Your selected offer cannot be bought right now "
                    f"({selected.status.value.replace('_', ' ')}); the estimate uses the "
                    "cheapest valid offer instead. Your selection is unchanged."
                )
    if cheapest is not None and lowest_unit is not None and lowest_unit is not cheapest:
        notes.append(
            "The lowest unit price and the lowest total cost are different offers "
            "(a bigger pack can be cheaper per unit but cost more now)."
        )

    if need.is_completed:
        status = ItemStatus.COMPLETED
    elif not evaluations:
        status = ItemStatus.NOT_MATCHED
    elif chosen is not None:
        status = ItemStatus.PRICED
    else:
        status = ItemStatus.NO_VALID_OFFERS
    return ItemComparison(
        need=need,
        status=status,
        options=tuple(evaluations),
        cheapest=cheapest,
        lowest_unit_price=lowest_unit,
        selected=selected,
        chosen=chosen,
        chosen_by=chosen_by,
        notes=tuple(notes),
    )


# ------------------------------------------------------------------ baskets
def _missing_reason(item: ItemComparison, provider_code: str | None) -> str:
    if item.status is ItemStatus.NOT_MATCHED:
        return "not_matched"
    own = [
        e for e in item.options
        if provider_code is None or e.option.provider_code == provider_code
    ]  # fmt: skip
    if not own:
        return "not_sold"
    if any(e.status is OfferStatus.INCOMPATIBLE_UNIT for e in own) and not any(
        e.status is not OfferStatus.INCOMPATIBLE_UNIT for e in own
    ):
        return "incompatible_unit"
    if any(e.status in (OfferStatus.OUT_OF_STOCK, OfferStatus.AVAILABILITY_UNKNOWN) for e in own):
        return "out_of_stock"
    return "no_valid_offers"


def _basket(
    items: Sequence[ItemComparison],
    pick: dict[uuid.UUID, OptionEvaluation | None],
    provider_code: str | None,
    provider_name: str | None,
) -> Basket:
    lines: list[BasketLine] = []
    missing: list[MissingItem] = []
    for item in items:
        chosen = pick.get(item.need.item_id)
        if chosen is None:
            missing.append(
                MissingItem(item.need.item_id, item.need.name, _missing_reason(item, provider_code))
            )
        else:
            lines.append(BasketLine(item.need.item_id, item.need.name, chosen))
    total = sum_money(line.evaluation.line_cost for line in lines if line.evaluation.line_cost)
    return Basket(provider_code, provider_name, tuple(lines), tuple(missing), total, len(items))


def provider_basket(
    items: Sequence[ItemComparison], provider_code: str, provider_name: str
) -> Basket:
    """Everything bought from one shop: its cheapest eligible offer per item."""
    pick = {
        item.need.item_id: next(
            (e for e in item.options if e.eligible and e.option.provider_code == provider_code),
            None,  # options are ranked, so the first eligible one is the cheapest
        )
        for item in items
    }
    return _basket(items, pick, provider_code, provider_name)


def mixed_basket(items: Sequence[ItemComparison]) -> Basket:
    """The cheapest eligible offer per item, from whichever shop sells it."""
    return _basket(items, {i.need.item_id: i.cheapest for i in items}, None, None)


def current_plan(items: Sequence[ItemComparison]) -> Basket:
    """What the user is set to buy: their selections, else the cheapest offer."""
    return _basket(items, {i.need.item_id: i.chosen for i in items}, None, None)


# ------------------------------------------------------------------ budget
def budget_summary(budget: Money | None, plan: Basket) -> BudgetSummary:
    """Budget state of a plan. An incomplete estimate is never "within budget"."""
    total = plan.total
    complete = plan.is_complete
    if budget is None:
        return BudgetSummary(
            None, total, complete, None, None, None, BudgetStatus.NO_BUDGET, plan.missing
        )
    remaining = budget - total
    over = Money.zero() if not remaining.is_negative else total - budget
    utilization = (
        (total.amount * FULL_PERCENT / budget.amount).quantize(
            _PERCENT_QUANTUM, rounding=ROUND_HALF_UP
        )
        if budget.amount > 0
        else None
    )
    if total.amount > budget.amount:
        status = BudgetStatus.OVER_BUDGET  # true even if incomplete: it can only grow
    elif not complete:
        status = BudgetStatus.INCOMPLETE
    elif budget.amount > 0 and total.amount * FULL_PERCENT >= budget.amount * NEAR_BUDGET_PERCENT:
        # Exact comparison: 79.999 % is displayed as 80.0 % but is still "within".
        status = BudgetStatus.NEAR_BUDGET
    else:
        status = BudgetStatus.WITHIN_BUDGET
    return BudgetSummary(
        budget, total, complete, remaining, over, utilization, status, plan.missing
    )


# ------------------------------------------------------------------ whole list
def compare_list(
    needs: Sequence[ItemNeed],
    options_by_item: dict[uuid.UUID, Sequence[OfferOption]],
    providers: Sequence[tuple[str, str]],
    budget: Money | None,
    *,
    include_alternatives: bool = False,
) -> ListComparison:
    """Item comparisons, one basket per provider, the mixed basket, the plan, budget."""
    items = tuple(
        compare_item(need, options_by_item.get(need.item_id, ()),
                     include_alternatives=include_alternatives)
        for need in needs
    )  # fmt: skip
    active = [item for item in items if item.is_active]
    baskets = tuple(provider_basket(active, code, name) for code, name in providers)
    complete = [b for b in baskets if b.is_complete and b.lines]
    best_complete = min(complete, key=lambda b: (b.total.amount, b.provider_code), default=None)
    mixed = mixed_basket(active)
    plan = current_plan(active)
    mixed_savings = None
    if best_complete is not None and mixed.is_complete:
        mixed_savings = best_complete.total - mixed.total
    possible = sum_money(i.saving_available for i in active if i.saving_available is not None)

    notes = [ESTIMATE_NOTICE]
    if best_complete is None and active:
        notes.append("No single demo shop can supply every item on this list.")
    if not mixed.is_complete and active:
        notes.append("Some items have no valid offer, so every total here is incomplete.")
    return ListComparison(
        items=items,
        provider_baskets=baskets,
        cheapest_complete_basket=best_complete,
        mixed_basket=mixed,
        current_plan=plan,
        mixed_savings=mixed_savings,
        possible_savings=possible,
        budget=budget_summary(budget, plan),
        notes=tuple(notes),
    )
