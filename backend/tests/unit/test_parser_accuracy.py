"""Parser accuracy on the hand-labelled fixture set (Sprint 4 acceptance: >= 90 %
of lines get quantity AND unit right, where "right" includes correctly leaving
both empty). Run with ``-s`` to print the per-field report."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.parsing import RuleBasedParser

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "parser_labelled_lines.json"
QUANTITY_UNIT_TARGET = 0.90


def evaluate() -> dict[str, object]:
    lines = json.loads(FIXTURE.read_text(encoding="utf-8"))["lines"]
    parser = RuleBasedParser()
    hits = {"quantity_unit": 0, "name": 0, "brand": 0}
    misses: list[str] = []
    invented = 0
    for row in lines:
        result = parser.parse(row["text"])
        item = result.items[0] if len(result.items) == 1 else None
        quantity = str(item.quantity) if item and item.quantity is not None else None
        unit = item.unit if item else None
        if (quantity, unit) == (row["quantity"], row["unit"]):
            hits["quantity_unit"] += 1
        else:
            misses.append(
                f"{row['text']!r}: expected {row['quantity']} {row['unit']}, got {quantity} {unit}"
            )
        if row["quantity"] is None and quantity is not None:
            invented += 1  # a value the line does not contain
        hits["name"] += bool(item and item.name == row["name"])
        hits["brand"] += bool(item and item.brand == row["brand"])
    total = len(lines)
    return {
        "lines": total,
        **{f"{field}_accuracy": count / total for field, count in hits.items()},
        "invented_quantities": invented,
        "quantity_unit_misses": misses,
    }


def test_fixture_has_at_least_100_labelled_lines() -> None:
    assert len(json.loads(FIXTURE.read_text(encoding="utf-8"))["lines"]) >= 100


def test_quantity_and_unit_accuracy_meets_target(capsys: pytest.CaptureFixture[str]) -> None:
    report = evaluate()
    with capsys.disabled():
        print(
            f"\n[parser rules-v1] lines={report['lines']} "
            f"quantity+unit={report['quantity_unit_accuracy']:.1%} "
            f"name={report['name_accuracy']:.1%} brand={report['brand_accuracy']:.1%} "
            f"invented={report['invented_quantities']}"
        )
        for miss in report["quantity_unit_misses"]:  # type: ignore[attr-defined]
            print(f"  miss: {miss}")
    assert report["quantity_unit_accuracy"] >= QUANTITY_UNIT_TARGET


def test_parser_never_invents_a_quantity_on_the_fixture_set() -> None:
    assert evaluate()["invented_quantities"] == 0
