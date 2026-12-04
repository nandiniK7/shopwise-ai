# Matching evaluation — `rules-v1` (Sprint 6)

| Field | Value |
|---|---|
| Measured | 2026-11-24, on the seeded demo catalogue (181 products, 470 offers) |
| Algorithm | `rules-v1` ([architecture §7.4](architecture.md#74-matching-algorithm-rules-v1-adr-014)) |
| Labelled set | [`backend/tests/fixtures/matching_labelled_items.json`](../backend/tests/fixtures/matching_labelled_items.json): 70 lines (66 with an acceptable product, 4 with none) |
| How to reproduce | `cd backend && python -m uv run pytest tests/integration/test_matching_accuracy.py -s --no-cov` |
| Acceptance target | top-1 exact accuracy ≥ 85 % (the test fails below it) |

## Method

Each line goes through the real pipeline on PostgreSQL: `POST /parse` (brands from the
database) → items saved → `POST /lists/{id}/match`. Labels were written before measuring and
record what a shopper would accept, not what the matcher returns.

A line counts as **correct** when its rank-1 **exact** match is an accepted product, or, for
lines labelled with no acceptable product, when the matcher returns no exact match.

## Results

| Metric | Value |
|---|---|
| **Top-1 exact accuracy (all 70 lines)** | **95.7 %** (67 / 70) |
| Positive lines: rank-1 exact is acceptable | 95.5 % (63 / 66) |
| Positive lines: an acceptable product in the top 3 (exact or alternative) | 100 % (66 / 66) |
| Negative lines: no false exact match | 100 % (4 / 4) |

### The three misses

| Line | Result | Why |
|---|---|---|
| `ashirvad ata 5 kg` | Aashirvaad Atta 5 kg ranked **#1 as an alternative**, not exact | The parser removes the brand, leaving "ata"; `word_similarity('ata', …atta)` = 0.50, below the 0.60 name threshold for *exact*. The brand alias still resolved correctly. |
| `amul gold milk 500ml` | Amul *Taaza* Toned Milk 500 ml as an alternative | "gold milk" is not contiguous in "Amul Gold Full Cream Milk", so trigram word similarity is low. |
| `good day biscuits` | Parle-G (biscuits) as an alternative | The product is named "Cashew **Cookies**"; trigrams know no synonyms. |

All three are limitations of character-trigram similarity (spelling, word order, synonyms):
exactly what V2's semantic matching is meant to address and must beat on this same set.

## Tuning made in this sprint (and why)

Starting values from ADR-014 were kept, with two additions found while probing real queries
**before** the labelled set was scored:

1. **An alternative also needs name similarity ≥ 0.50.** Without it, "milk 1 kg" (all milk is
   sold by volume, so every milk product is gated out) surfaced "Kissan Mixed Fruit Jam 500 g"
   as an alternative: 0.40 trigram overlap plus a perfect quantity score cleared the 0.40
   overall threshold.
2. **Unmatched reason when the best name match was gated out by unit.** If nothing survives
   and the most name-similar candidate had an incompatible dimension, the reason is
   `all_incompatible_dimension` (not `below_threshold`), so the UI can say *why*.

No weights or thresholds were changed after scoring the labelled set.

## Known weaknesses (not fixed)

- **Same-parent category leakage:** "bread" lists *Chicken Breast Boneless* as an alternative
  (trigram 0.67, both under "Fresh & Dairy" → category score 0.5). Exact matches are correct.
- **Typos in the product word** ("ata") reach only *alternative*. Lowering the exact name
  threshold would fix this line but invite false exacts; not done without a larger set.
- **Small set, one author.** 70 lines labelled by the developer; treat the figure as a
  regression guard, not a general accuracy claim. There is no held-out subset yet (ADR-014
  suggests one); add one before tuning further.

## Search performance

Measured on the development machine (Windows 11, PostgreSQL 17 in Docker), through the full
FastAPI stack with `TestClient`, 200 searches over 10 queries after warm-up:

| Operation | p50 | p95 | max |
|---|---|---|---|
| `GET /products?q=…` | 23.3 ms | 25.8 ms | 78.7 ms |
| `POST /lists/{id}/match` (10 items) | 234 ms | 246 ms | — |

`EXPLAIN ANALYZE` of the search predicate
`search_document %> 'ashirvad ata' OR search_vector @@ plainto_tsquery('simple', 'ashirvad ata')`:

- With 181 rows the planner (correctly) chooses a **sequential scan**: 1.96 ms.
- With `enable_seqscan = off`, the same predicate runs as a **BitmapOr** of
  `ix_products_search_document_trgm` (GIN, trigram) and `ix_products_search_vector` (GIN,
  full-text): 0.21 ms. So both indexes serve the query and will be used once the
  catalogue is large enough for them to pay off; at the current size, PostgreSQL rightly ignores them.
