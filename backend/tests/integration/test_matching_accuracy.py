"""rules-v1 matching accuracy on the hand-labelled set (Sprint 6 acceptance:
top-1 exact accuracy >= 85 % on >= 60 labelled lines).

Runs the real pipeline end to end on PostgreSQL: /parse (brands from the
database) -> save items -> POST /lists/{id}/match. A line is correct when

* it has acceptable products and the rank-1 EXACT match is one of them, or
* it has none (``accept: []``) and the matcher returns no exact match.

Run with ``-s`` to print the per-line report (used for docs/matching-evaluation.md).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.helpers import auth_headers, register_user

pytestmark = pytest.mark.db

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "matching_labelled_items.json"
TOP1_EXACT_TARGET = 0.85


def _key(match: dict[str, Any]) -> str:
    product = match["product"]
    return f"{product['name']}|{product['package']['label']}"


def evaluate(client: TestClient) -> dict[str, Any]:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))["items"]
    user = register_user(client)
    headers = auth_headers(client, user["email"])
    list_id = client.post("/api/v1/lists", json={"name": "eval"}, headers=headers).json()["id"]

    parsed = client.post(
        "/api/v1/parse", json={"text": "\n".join(r["text"] for r in rows)}, headers=headers
    ).json()["items"]
    assert len(parsed) == len(rows), "every labelled line must parse to exactly one item"
    items = [{k: p[k] for k in ("raw_text", "name", "brand", "quantity", "unit")} for p in parsed]
    saved = client.post(
        f"/api/v1/lists/{list_id}/items/bulk",
        json={"source": "text", "items": items},
        headers=headers,
    )
    assert saved.status_code == 201
    results = client.post(f"/api/v1/lists/{list_id}/match", headers=headers).json()["results"]

    correct = positives = positive_correct = negatives = negative_correct = hit3 = 0
    report: list[str] = []
    for row, result in zip(rows, results, strict=True):
        accept = set(row["accept"])
        exact = [_key(m) for m in result["exact"]]
        ranked = exact + [_key(m) for m in result["alternatives"]]
        if accept:
            positives += 1
            ok = bool(exact) and exact[0] in accept
            positive_correct += ok
            hit3 += bool(accept & set(ranked[:3]))
        else:
            negatives += 1
            ok = not exact
            negative_correct += ok
        correct += ok
        top = exact[0] if exact else (f"(alt) {ranked[0]}" if ranked else "-")
        verdict = "OK  " if ok else "MISS"
        report.append(f"{verdict} {row['text']!r:40} -> {result['status']:17} {top}")
    total = len(rows)
    return {
        "total": total,
        "top1_exact_accuracy": correct / total,
        "positives": positives,
        "positive_top1": positive_correct / positives,
        "positive_hit_at_3": hit3 / positives,
        "negatives": negatives,
        "negative_correct": negative_correct / negatives,
        "report": report,
    }


def test_labelled_set_is_large_enough() -> None:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))["items"]
    assert len(rows) >= 60
    assert len({r["text"] for r in rows}) == len(rows)


def test_top1_exact_accuracy_meets_target(db_client: TestClient) -> None:
    metrics = evaluate(db_client)
    print("\n".join(metrics.pop("report")))  # shown with -s
    print(json.dumps(metrics, indent=2))
    assert metrics["top1_exact_accuracy"] >= TOP1_EXACT_TARGET
