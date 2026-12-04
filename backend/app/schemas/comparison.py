"""Bodies for comparison and budget (docs/api-specification.md §10).

Money, quantities and unit prices are decimal STRINGS ("500.00"). Quantities are
also given as human labels ("10 kg"). Every response says whether it contains
demo prices and repeats that totals exclude delivery and checkout fees.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict

from app.domain.comparison import (
    ESTIMATE_NOTICE,
    Basket,
    BudgetSummary,
    ItemComparison,
    ListComparison,
    OptionEvaluation,
)
from app.domain.matching import format_base_quantity
from app.domain.money import Money, UnitPrice
from app.domain.units import NormalizedQuantity, canonical_decimal
from app.models.catalogue import ProductOffer
from app.models.shopping_list import ShoppingListItem
from app.schemas.catalogue import package_label
from app.schemas.lists import BudgetIn

UnitPriceBasis = Literal["per_kg", "per_litre", "per_piece"]
OfferStatusOut = Literal[
    "valid", "out_of_stock", "availability_unknown", "incompatible_unit", "unknown_pack_size"
]
ItemStatusOut = Literal["priced", "no_valid_offers", "not_matched", "completed"]
BasketStatusOut = Literal["complete", "partial", "unavailable"]
BudgetStatusOut = Literal["no_budget", "within_budget", "near_budget", "over_budget", "incomplete"]
MissingReason = Literal[
    "not_matched", "not_sold", "out_of_stock", "incompatible_unit", "no_valid_offers"
]


def _money(value: Money | None) -> str | None:
    return None if value is None else f"{value.amount:.2f}"


def _price(value: UnitPrice | None) -> str | None:
    return None if value is None else f"{value.rounded:.2f}"


def _basis(value: UnitPrice | None) -> UnitPriceBasis | None:
    return None if value is None else value.basis.value  # type: ignore[return-value]


def _quantity_label(dimension: str, base: Decimal | None) -> str | None:
    return None if base is None else format_base_quantity(dimension, base)


# ------------------------------------------------------------------ pieces
class RequestedOut(BaseModel):
    quantity: str
    unit: str
    unit_dimension: str
    base_quantity: str
    label: str

    @classmethod
    def build(cls, item: ShoppingListItem, requested: NormalizedQuantity | None) -> Self | None:
        if requested is None:
            return None
        return cls(
            quantity=str(canonical_decimal(requested.quantity)),
            unit=requested.unit.code,
            unit_dimension=requested.dimension.value,
            base_quantity=str(canonical_decimal(requested.base_quantity)),
            label=f"{canonical_decimal(requested.quantity)} {requested.unit.code}",
        )


class ProviderRefOut(BaseModel):
    code: str
    display_name: str


class OptionOut(BaseModel):
    offer_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    package_label: str | None
    provider: ProviderRefOut
    match_type: Literal["exact", "alternative", "manual"]
    status: OfferStatusOut
    eligible: bool
    availability: str
    price: str
    currency: str
    unit_price: str | None
    unit_price_basis: UnitPriceBasis | None
    packs: int | None
    purchased_quantity: str | None
    surplus_quantity: str | None
    line_cost: str | None
    cost_per_required_unit: str | None
    is_cheapest: bool
    is_lowest_unit_price: bool
    is_selected: bool
    is_chosen: bool
    reasons: list[str]
    data_source: str

    @classmethod
    def build(
        cls, e: OptionEvaluation, item: ItemComparison, offers: dict[uuid.UUID, ProductOffer]
    ) -> Self:
        option = e.option
        offer = offers[option.offer_id]
        dimension = option.pack.dimension.value if option.pack else offer.product.unit_dimension
        return cls(
            offer_id=option.offer_id,
            product_id=option.product_id,
            product_name=option.product_name,
            package_label=package_label(offer.product) if option.pack else None,
            provider=ProviderRefOut(code=option.provider_code, display_name=option.provider_name),
            match_type=option.match_type,  # type: ignore[arg-type]
            status=e.status.value,  # type: ignore[arg-type]
            eligible=e.eligible,
            availability=option.availability,
            price=f"{option.price.amount:.2f}",
            currency=option.price.currency,
            unit_price=_price(e.unit_price),
            unit_price_basis=_basis(e.unit_price),
            packs=e.packs,
            purchased_quantity=_quantity_label(dimension, e.purchased_base_quantity),
            surplus_quantity=_quantity_label(dimension, e.surplus_base_quantity),
            line_cost=_money(e.line_cost),
            cost_per_required_unit=_price(e.cost_per_required_unit),
            is_cheapest=item.cheapest is e,
            is_lowest_unit_price=item.lowest_unit_price is e,
            is_selected=item.selected is e,
            is_chosen=item.chosen is e,
            reasons=list(e.reasons),
            data_source=offer.data_source,
        )


class ItemComparisonOut(BaseModel):
    item_id: uuid.UUID
    name: str
    brand: str | None
    raw_text: str
    requested: RequestedOut | None
    status: ItemStatusOut
    options: list[OptionOut]
    cheapest_offer_id: uuid.UUID | None
    lowest_unit_price_offer_id: uuid.UUID | None
    selected_offer_id: uuid.UUID | None
    chosen_offer_id: uuid.UUID | None
    chosen_by: Literal["user_selection", "cheapest"] | None
    chosen_line_cost: str | None
    saving_available: str | None
    notes: list[str]
    contains_demo_prices: bool

    @classmethod
    def build(
        cls,
        item: ShoppingListItem,
        comparison: ItemComparison,
        offers: dict[uuid.UUID, ProductOffer],
    ) -> Self:
        def offer_id(e: OptionEvaluation | None) -> uuid.UUID | None:
            return e.option.offer_id if e is not None else None

        options = [OptionOut.build(e, comparison, offers) for e in comparison.options]
        return cls(
            item_id=item.id,
            name=item.normalized_name,
            brand=item.brand,
            raw_text=item.raw_text,
            requested=RequestedOut.build(item, comparison.need.requested),
            status=comparison.status.value,  # type: ignore[arg-type]
            options=options,
            cheapest_offer_id=offer_id(comparison.cheapest),
            lowest_unit_price_offer_id=offer_id(comparison.lowest_unit_price),
            selected_offer_id=item.selected_offer_id,
            chosen_offer_id=offer_id(comparison.chosen),
            chosen_by=comparison.chosen_by.value if comparison.chosen_by else None,  # type: ignore[arg-type]
            chosen_line_cost=_money(comparison.chosen.line_cost) if comparison.chosen else None,
            saving_available=_money(comparison.saving_available),
            notes=list(comparison.notes),
            contains_demo_prices=any(o.data_source == "seed" for o in options),
        )


class BasketLineOut(BaseModel):
    item_id: uuid.UUID
    item_name: str
    offer_id: uuid.UUID
    product_name: str
    package_label: str | None
    provider: ProviderRefOut
    packs: int | None
    line_cost: str | None
    unit_price: str | None
    unit_price_basis: UnitPriceBasis | None
    surplus_quantity: str | None
    data_source: str


class MissingItemOut(BaseModel):
    item_id: uuid.UUID
    item_name: str
    reason: MissingReason


class BasketOut(BaseModel):
    provider: ProviderRefOut | None  # None: mixed basket / current plan
    providers: list[str]
    status: BasketStatusOut
    total: str
    item_count: int
    available_count: int
    unavailable_count: int  # not sold here, or out of stock
    incompatible_count: int
    not_matched_count: int
    missing: list[MissingItemOut]
    lines: list[BasketLineOut]

    @classmethod
    def build(cls, basket: Basket, offers: dict[uuid.UUID, ProductOffer]) -> Self:
        lines = []
        for line in basket.lines:
            e = line.evaluation
            offer = offers[e.option.offer_id]
            dimension = e.option.pack.dimension.value if e.option.pack else "count"
            lines.append(
                BasketLineOut(
                    item_id=line.item_id,
                    item_name=line.item_name,
                    offer_id=e.option.offer_id,
                    product_name=e.option.product_name,
                    package_label=package_label(offer.product) if e.option.pack else None,
                    provider=ProviderRefOut(
                        code=e.option.provider_code, display_name=e.option.provider_name
                    ),
                    packs=e.packs,
                    line_cost=_money(e.line_cost),
                    unit_price=_price(e.unit_price),
                    unit_price_basis=_basis(e.unit_price),
                    surplus_quantity=_quantity_label(dimension, e.surplus_base_quantity),
                    data_source=offer.data_source,
                )
            )
        provider = (
            ProviderRefOut(code=basket.provider_code, display_name=basket.provider_name or "")
            if basket.provider_code
            else None
        )
        return cls(
            provider=provider,
            providers=list(basket.providers),
            status=basket.status.value,  # type: ignore[arg-type]
            total=f"{basket.total.amount:.2f}",
            item_count=basket.item_count,
            available_count=len(basket.lines),
            unavailable_count=basket.missing_count("not_sold")
            + basket.missing_count("out_of_stock")
            + basket.missing_count("no_valid_offers"),
            incompatible_count=basket.missing_count("incompatible_unit"),
            not_matched_count=basket.missing_count("not_matched"),
            missing=[
                MissingItemOut(item_id=m.item_id, item_name=m.item_name, reason=m.reason)  # type: ignore[arg-type]
                for m in basket.missing
            ],
            lines=lines,
        )


class BudgetOut(BaseModel):
    list_id: uuid.UUID
    currency: str
    budget: str | None
    estimated_total: str
    is_complete: bool
    remaining: str | None
    over_budget_amount: str | None
    utilization_percent: str | None
    status: BudgetStatusOut
    unresolved: list[MissingItemOut]
    savings_vs_best_complete_basket: str | None
    contains_demo_prices: bool
    notice: str

    @classmethod
    def build(
        cls,
        list_id: uuid.UUID,
        summary: BudgetSummary,
        comparison: ListComparison,
        offers: dict[uuid.UUID, ProductOffer],
    ) -> Self:
        best = comparison.cheapest_complete_basket
        savings = None
        if best is not None and summary.is_complete:
            savings = _money(best.total - summary.estimated_total)
        return cls(
            list_id=list_id,
            currency="INR",
            budget=_money(summary.budget),
            estimated_total=f"{summary.estimated_total.amount:.2f}",
            is_complete=summary.is_complete,
            remaining=_money(summary.remaining),
            over_budget_amount=_money(summary.over_budget_amount),
            utilization_percent=(
                None
                if summary.utilization_percent is None
                else f"{summary.utilization_percent:.1f}"
            ),
            status=summary.status.value,  # type: ignore[arg-type]
            unresolved=[
                MissingItemOut(item_id=m.item_id, item_name=m.item_name, reason=m.reason)  # type: ignore[arg-type]
                for m in summary.unresolved
            ],
            savings_vs_best_complete_basket=savings,
            contains_demo_prices=any(
                offers[line.evaluation.option.offer_id].data_source == "seed"
                for line in comparison.current_plan.lines
            ),
            notice=ESTIMATE_NOTICE,
        )


class ListComparisonOut(BaseModel):
    list_id: uuid.UUID
    currency: str
    include_alternatives: bool
    contains_demo_prices: bool
    notice: str
    notes: list[str]
    items_compared: int  # active (not purchased) items
    unresolved_count: int
    items: list[ItemComparisonOut]
    provider_baskets: list[BasketOut]
    cheapest_complete_provider: str | None
    mixed_basket: BasketOut
    mixed_savings: str | None
    current_plan: BasketOut
    possible_savings: str
    budget: BudgetOut

    @classmethod
    def build(
        cls,
        list_id: uuid.UUID,
        items: Sequence[ShoppingListItem],
        comparison: ListComparison,
        offers: dict[uuid.UUID, ProductOffer],
        include_alternatives: bool,
    ) -> Self:
        rows = [
            ItemComparisonOut.build(item, result, offers)
            for item, result in zip(items, comparison.items, strict=True)
        ]
        best = comparison.cheapest_complete_basket
        return cls(
            list_id=list_id,
            currency="INR",
            include_alternatives=include_alternatives,
            contains_demo_prices=any(r.contains_demo_prices for r in rows),
            notice=ESTIMATE_NOTICE,
            notes=list(comparison.notes),
            items_compared=sum(1 for i in comparison.items if i.is_active),
            unresolved_count=len(comparison.mixed_basket.missing),
            items=rows,
            provider_baskets=[BasketOut.build(b, offers) for b in comparison.provider_baskets],
            cheapest_complete_provider=best.provider_code if best else None,
            mixed_basket=BasketOut.build(comparison.mixed_basket, offers),
            mixed_savings=_money(comparison.mixed_savings),
            current_plan=BasketOut.build(comparison.current_plan, offers),
            possible_savings=f"{comparison.possible_savings.amount:.2f}",
            budget=BudgetOut.build(list_id, comparison.budget, comparison, offers),
        )


class BudgetUpdate(BaseModel):
    """``PUT /lists/{id}/budget``: ``{"budget": "2500"}``; ``null`` removes it."""

    model_config = ConfigDict(extra="forbid")
    budget: BudgetIn
