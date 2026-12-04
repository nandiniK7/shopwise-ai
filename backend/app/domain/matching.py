"""Matching algorithm ``rules-v1`` (docs/architecture.md §7.4, ADR-014).

Pure, deterministic and explainable: no I/O, no randomness, no LLM. The service
layer retrieves candidates (with the pg_trgm ``word_similarity`` already
computed by PostgreSQL) and calls :func:`evaluate` / :func:`rank` here.

Signals (each 0-1, or ``None`` when it cannot be evaluated):

==================  ======  ==================================================
name_similarity     0.40    ``word_similarity(item_name, product name)``
brand               0.25    1 same brand (aliases count), 0 otherwise; None if no brand asked
quantity            0.20    1 equal; 0.9 whole-pack multiple; else min/max; None if unknown
category            0.15    1 same; 0.5 same parent; 0 different; None if not inferred
unit_dimension      gate    incompatible -> candidate discarded (never kg vs litre)
==================  ======  ==================================================

overall = Σ wᵢ·sᵢ / Σ wᵢ over the non-null signals (an item without a brand is not
penalised for lacking one).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any, Final

ALGORITHM_VERSION: Final = "rules-v1"
MANUAL_VERSION: Final = "manual"

WEIGHTS: Final = {
    "name_similarity": Decimal("0.40"),
    "brand": Decimal("0.25"),
    "quantity": Decimal("0.20"),
    "category": Decimal("0.15"),
}
EXACT_MIN_NAME: Final = Decimal("0.60")
EXACT_MIN_QUANTITY: Final = Decimal("0.9")
EXACT_MIN_SCORE: Final = Decimal("0.75")
ALTERNATIVE_MIN_SCORE: Final = Decimal("0.40")
# Tuning added in Sprint 6 (evaluation set): without it, a product sharing only a
# couple of trigrams ("milk" ~ "mixed fruit jam", 0.40) could become an
# "alternative" on quantity alone. An alternative must at least resemble the name.
ALTERNATIVE_MIN_NAME: Final = Decimal("0.50")
WHOLE_PACK_SCORE: Final = Decimal("0.9")
SAME_PARENT_SCORE: Final = Decimal("0.5")
MAX_EXACT: Final = 3
MAX_ALTERNATIVES: Final = 5
MAX_CANDIDATES: Final = 50

_SCORE_QUANTUM: Final = Decimal("0.0001")

_BASE_UNIT_LABEL: Final = {"mass": ("g", "kg"), "volume": ("ml", "l"), "count": ("pc", "pc")}
_DIMENSION_WORD: Final = {"mass": "mass", "volume": "volume", "count": "count (pieces)"}


class MatchType(StrEnum):
    EXACT = "exact"
    ALTERNATIVE = "alternative"
    MANUAL = "manual"


class UnmatchedReason(StrEnum):
    NO_CANDIDATES = "no_candidates"
    ALL_INCOMPATIBLE_DIMENSION = "all_incompatible_dimension"
    BELOW_THRESHOLD = "below_threshold"


@dataclass(frozen=True, slots=True)
class ItemRequirement:
    """What the user asked for, normalised.

    ``brand_keys`` are the normalised names that count as the requested brand
    (the brand's own name plus its aliases), resolved by the service.
    """

    name: str
    brand: str | None = None
    brand_keys: frozenset[str] = frozenset()
    unit_dimension: str | None = None
    base_quantity: Decimal | None = None
    quantity_label: str | None = None
    category_slug: str | None = None
    category_parent_slug: str | None = None


@dataclass(frozen=True, slots=True)
class ProductCandidate:
    product_id: uuid.UUID
    name: str
    name_similarity: Decimal
    brand_name: str | None
    brand_key: str | None
    category_slug: str
    category_name: str
    category_parent_slug: str | None
    unit_dimension: str
    base_quantity: Decimal
    package_label: str
    lowest_unit_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class MatchEvaluation:
    candidate: ProductCandidate
    compatible: bool
    score: Decimal
    match_type: MatchType | None  # None = dropped
    reasons: dict[str, Any] = field(hash=False)


@dataclass(frozen=True, slots=True)
class MatchOutcome:
    exact: tuple[MatchEvaluation, ...]
    alternatives: tuple[MatchEvaluation, ...]
    unmatched_reason: UnmatchedReason | None

    @property
    def status(self) -> str:
        if self.exact:
            return "matched"
        if self.alternatives:
            return "alternatives_only"
        return "unmatched"


# ------------------------------------------------------------------ helpers
def _q(value: Decimal) -> Decimal:
    return value.quantize(_SCORE_QUANTUM, rounding=ROUND_HALF_UP)


def _f(value: Decimal) -> float:
    """JSON-friendly rounded score (reasons are explanations, not money)."""
    return float(_q(value))


def format_base_quantity(dimension: str, base: Decimal) -> str:
    """Human label for a base quantity: 5000 g -> '5 kg', 750 ml -> '750 ml'."""
    small, large = _BASE_UNIT_LABEL[dimension]
    if dimension != "count" and base >= 1000:
        value = base / 1000
        unit = large
    else:
        value, unit = base, small
    text = format(value.normalize(), "f")
    return f"{text} {unit}"


# ------------------------------------------------------------------ signals
def _name_signal(item: ItemRequirement, c: ProductCandidate) -> dict[str, Any]:
    score = min(Decimal(1), max(Decimal(0), c.name_similarity))
    return {
        "score": _f(score),
        "weight": float(WEIGHTS["name_similarity"]),
        "explanation": f"Name '{item.name}' is {_f(score):.2f} similar to '{c.name.lower()}'",
    }


def _brand_signal(item: ItemRequirement, c: ProductCandidate) -> dict[str, Any] | None:
    if not item.brand:
        return None
    if c.brand_key is not None and c.brand_key in item.brand_keys:
        return {"score": 1.0, "weight": 0.25, "explanation": f"Brand matches: {c.brand_name}"}
    other = c.brand_name or "unbranded"
    return {
        "score": 0.0,
        "weight": 0.25,
        "explanation": f"Different brand: {other} (requested {item.brand})",
    }


def _quantity_signal(item: ItemRequirement, c: ProductCandidate) -> dict[str, Any] | None:
    if item.base_quantity is None or item.unit_dimension != c.unit_dimension:
        return None
    requested = item.base_quantity
    pack = c.base_quantity
    requested_label = item.quantity_label or format_base_quantity(c.unit_dimension, requested)
    if pack == requested:
        score = Decimal(1)
        text = f"Pack {c.package_label} equals requested {requested_label}"
    elif requested > pack and requested % pack == 0:
        score = WHOLE_PACK_SCORE
        packs = int(requested / pack)
        text = f"{packs} × {c.package_label} packs cover the requested {requested_label}"
    else:
        score = min(requested, pack) / max(requested, pack)
        text = f"Pack {c.package_label} differs from requested {requested_label}"
    return {"score": _f(score), "weight": 0.2, "explanation": text}


def _category_signal(item: ItemRequirement, c: ProductCandidate) -> dict[str, Any] | None:
    if item.category_slug is None:
        return None
    if c.category_slug == item.category_slug:
        score, text = Decimal(1), f"Category: {c.category_name}"
    elif (
        item.category_parent_slug is not None
        and c.category_parent_slug == item.category_parent_slug
    ):
        score, text = SAME_PARENT_SCORE, f"Related category: {c.category_name}"
    else:
        score, text = Decimal(0), f"Different category: {c.category_name}"
    return {"score": float(score), "weight": 0.15, "explanation": text}


def _dimension_gate(item: ItemRequirement, c: ProductCandidate) -> dict[str, Any]:
    if item.unit_dimension is None:
        return {"result": "unknown", "explanation": "No quantity requested"}
    if item.unit_dimension == c.unit_dimension:
        word = _DIMENSION_WORD[c.unit_dimension]
        return {"result": "compatible", "explanation": f"Both measured by {word}"}
    return {
        "result": "incompatible",
        "explanation": (
            f"Requested {_DIMENSION_WORD[item.unit_dimension]} but product is sold by "
            f"{_DIMENSION_WORD[c.unit_dimension]}; never compared"
        ),
    }


# ------------------------------------------------------------------ evaluation
def evaluate(item: ItemRequirement, candidate: ProductCandidate) -> MatchEvaluation:
    """Score and classify one candidate. Incompatible dimensions are never scored."""
    gate = _dimension_gate(item, candidate)
    if gate["result"] == "incompatible":
        reasons = {
            "algorithm_version": ALGORITHM_VERSION,
            "signals": {"unit_dimension": gate},
            "classification_rule": "incompatible_dimension",
            "summary": "Discarded: different unit of measure.",
        }
        return MatchEvaluation(candidate, False, Decimal(0), None, reasons)

    signals: dict[str, dict[str, Any] | None] = {
        "name_similarity": _name_signal(item, candidate),
        "brand": _brand_signal(item, candidate),
        "quantity": _quantity_signal(item, candidate),
        "category": _category_signal(item, candidate),
    }
    known = {k: v for k, v in signals.items() if v is not None}
    total_weight = sum((WEIGHTS[k] for k in known), Decimal(0))
    weighted = sum((WEIGHTS[k] * Decimal(str(v["score"])) for k, v in known.items()), Decimal(0))
    score = _q(weighted / total_weight)

    unmet: list[str] = []
    name_score = Decimal(str(known["name_similarity"]["score"]))
    if name_score < EXACT_MIN_NAME:
        unmet.append("name_similarity")
    if "brand" in known and known["brand"]["score"] != 1.0:
        unmet.append("brand")
    if item.base_quantity is not None and (
        "quantity" not in known or Decimal(str(known["quantity"]["score"])) < EXACT_MIN_QUANTITY
    ):
        unmet.append("quantity")
    if score < EXACT_MIN_SCORE:
        unmet.append("overall_score")

    if not unmet:
        match_type: MatchType | None = MatchType.EXACT
        rule = "all_stated_requirements_met"
    elif score >= ALTERNATIVE_MIN_SCORE and name_score >= ALTERNATIVE_MIN_NAME:
        match_type = MatchType.ALTERNATIVE
        rule = "score_at_least_alternative_threshold"
    else:
        match_type = None
        rule = "below_threshold"

    reasons: dict[str, Any] = {
        "algorithm_version": ALGORITHM_VERSION,
        "signals": {**{k: v for k, v in signals.items() if v is not None}, "unit_dimension": gate},
        "classification_rule": rule,
        "unmet_requirements": unmet,
        "summary": _summary(match_type, known, unmet),
    }
    return MatchEvaluation(candidate, True, score, match_type, reasons)


def _summary(
    match_type: MatchType | None, known: dict[str, dict[str, Any]], unmet: list[str]
) -> str:
    if match_type is MatchType.EXACT:
        parts = []
        if "brand" in known:
            parts.append("same brand")
        if "quantity" in known:
            parts.append(
                "same pack size" if known["quantity"]["score"] == 1.0 else "whole packs cover it"
            )
        parts.append("name closely matches")
        return "Exact: " + ", ".join(parts) + "."
    labels = {
        "name_similarity": "name is only loosely similar",
        "brand": "different brand",
        "quantity": "different pack size",
        "overall_score": "overall score below 0.75",
    }
    detail = ", ".join(labels[u] for u in unmet) or "partial match"
    prefix = "Alternative" if match_type is MatchType.ALTERNATIVE else "Not a match"
    return f"{prefix}: {detail}."


def _sort_key(e: MatchEvaluation) -> tuple[Any, ...]:
    price = e.candidate.lowest_unit_price
    return (
        -e.score,
        price is None,
        price if price is not None else Decimal(0),
        str(e.candidate.product_id),
    )


def rank(item: ItemRequirement, candidates: Iterable[ProductCandidate]) -> MatchOutcome:
    """Evaluate all candidates; keep the top 3 exact and top 5 alternatives."""
    evaluations: Sequence[MatchEvaluation] = [evaluate(item, c) for c in candidates]
    if not evaluations:
        return MatchOutcome((), (), UnmatchedReason.NO_CANDIDATES)
    compatible = [e for e in evaluations if e.compatible]
    if not compatible:
        return MatchOutcome((), (), UnmatchedReason.ALL_INCOMPATIBLE_DIMENSION)
    exact = sorted((e for e in compatible if e.match_type is MatchType.EXACT), key=_sort_key)
    alternatives = sorted(
        (e for e in compatible if e.match_type is MatchType.ALTERNATIVE), key=_sort_key
    )
    outcome_exact = tuple(exact[:MAX_EXACT])
    outcome_alternatives = tuple(alternatives[:MAX_ALTERNATIVES])
    reason = None
    if not outcome_exact and not outcome_alternatives:
        # Say *why*: if the most name-similar candidate was ruled out by its unit
        # ("milk 1 kg" when all milk is sold by the litre), that is the reason.
        best = max(evaluations, key=lambda e: e.candidate.name_similarity)
        reason = (
            UnmatchedReason.BELOW_THRESHOLD
            if best.compatible
            else UnmatchedReason.ALL_INCOMPATIBLE_DIMENSION
        )
    return MatchOutcome(outcome_exact, outcome_alternatives, reason)
