# Price comparison and budget — rules and evaluation (Sprint 7)

| Field | Value |
|---|---|
| Measured | 2026-11-25, seeded demo catalogue (181 products, 470 offers, 3 fictional shops) |
| Code | pure rules: [`backend/app/domain/comparison.py`](../backend/app/domain/comparison.py) · loading: [`backend/app/services/comparison.py`](../backend/app/services/comparison.py) |
| API | [api-specification.md §10](api-specification.md#10-comparison-and-budget) |

> **Demo data.** Every price is illustrative and comes from fictional shops. Totals are
> *estimated product cost only*: delivery fees, minimum order values and other retailer
> checkout conditions are **not** modelled, and no price is live.

## 1. Calculation rules

All money is `Decimal`/`Money` (exact, 2 dp); quantities are `Decimal` base quantities
(g, ml, pieces). The Sprint 1 functions are reused unchanged: `unit_price`, `packs_needed`,
`surplus_base_quantity`, `line_cost`.

| Quantity | Rule | Example (need 7 kg, 5 kg pack at ₹250) |
|---|---|---|
| Packs needed | ⌈required ÷ pack⌉ — whole packs only; 1 when no quantity was requested | ⌈7 ÷ 5⌉ = **2** |
| Purchased | packs × pack size | **10 kg** |
| Surplus | purchased − required | **3 kg** |
| Total cost (line cost) | pack price × packs | **₹500.00** |
| Unit price | pack price ÷ pack base × 1000 (₹/kg, ₹/l) or × 1 (₹/piece) | ₹250 / 5 kg = **₹50.00/kg** |
| Cost per required unit | line cost ÷ required base × factor | ₹500 / 7 kg = **₹71.43/kg** |

* Unit prices are the only values needing division. They are computed at 34 significant
  digits and rounded (ROUND_HALF_UP, 2 dp) **only for display**. Totals are exact sums of exact
  line costs, so the sum of displayed lines always equals the displayed total.
* **Unit conversions** come from the units domain: g↔kg (×1000), ml↔l (×1000), pc↔dozen (×12).
  Mass, volume and count are never converted into each other. An offer in another dimension
  is reported as `incompatible_unit` with a reason, and is never priced against the request.
* A quantity that cannot be normalised is treated as "no quantity" (one pack). An offer whose
  pack size is unusable is `unknown_pack_size` and invalid. Neither is guessed.

## 2. Which offers count

An offer is **valid** when it is in stock, its pack size is known, and its unit dimension is
compatible. It is **eligible** for the "cheapest" estimate and the baskets when it is also an
**exact** or **manually chosen** match. Alternatives count only with
`include_alternatives=true`. Out-of-stock offers are still listed, with their cost, but are
never chosen.

Per item, offers are ranked: eligible → valid alternatives → invalid. Within each group they
are ordered by total cost, then unit price, then shop, then id, so the order is deterministic.
The API reports the **cheapest total** and the **lowest unit price** separately. Example from
the tests: needing 1 kg, a 1 kg pack at ₹60 (₹60/kg) beats a 5 kg pack at ₹250 (₹50/kg) on
total cost, even though the 5 kg pack has the lower unit price.

## 3. Baskets

| Basket | Contents |
|---|---|
| **Single-shop** (one per provider) | that shop's cheapest eligible offer per item |
| **Cheapest combination** (mixed) | the cheapest eligible offer per item from any shop |
| **Current plan** | the user's selection where valid, else the cheapest eligible offer |

Status: **complete** (every not-yet-purchased item covered), **partial** (some covered),
**unavailable** (none). Missing items are listed with a reason: `not_matched`, `not_sold`,
`out_of_stock`, `incompatible_unit` or `no_valid_offers`. They are never left out silently.
A partial basket is never reported as the cheapest complete basket, however low its subtotal.
Mixed-basket savings are `cheapest complete single-shop total − mixed total`. They are only
reported when both baskets are complete.

Purchased (completed) items are excluded from every total.

## 4. User control

The comparison is read-only. A valid user selection is always used for the plan, even when
it is not the cheapest; the UI then offers **Use cheapest offer** or **Keep current
selection**. A selection that cannot currently be bought (for example, out of stock) is
*not* changed. The estimate falls back to the cheapest offer and says so in the item's
notes. Editing an item's name, brand or quantity removes its matches and selection (Sprint 6
rule), so the next comparison recalculates from scratch.

## 5. Budget

| Value | Definition |
|---|---|
| Estimated total | current plan total (exact) |
| Remaining | budget − total (negative = overspend) |
| Over-budget amount | max(0, total − budget) |
| Utilisation | total ÷ budget × 100, shown to 1 dp; `null` for a ₹0 budget |

Status, decided on **exact** amounts (79.999 % is "within", even though it displays as 80.0 %):

| Status | When |
|---|---|
| `no_budget` | no budget set |
| `over_budget` | total > budget, even if the estimate is incomplete (it can only grow) |
| `incomplete` | some items have no valid offer (shown as "at least ₹X") |
| `near_budget` | total ≥ 80 % of budget |
| `within_budget` | otherwise |

An incomplete estimate is never reported as within budget.

## 6. Measured results

**Tests (all run, none skipped):**

| Suite | Result |
|---|---|
| Domain unit tests (`tests/unit/test_comparison.py`) | 47 passed |
| API integration tests on PostgreSQL (`tests/integration/test_comparison_api.py`, `REQUIRE_DB=1`) | 19 passed |
| Full backend suite | 786 passed, 97 % coverage |
| Frontend (Vitest) | 216 passed (17 for the comparison view) |
| Playwright journey (`e2e/comparison.spec.ts`) | passed (full suite: 10 passed, 1 skipped = real-Tesseract OCR test, which needs `E2E_REAL_OCR=1`) |

The integration tests recompute every expected number from the seeded offer rows (packs, line
costs, unit prices, basket totals, savings) instead of comparing against a snapshot.

**Example:** the Sprint 7 brief's list ("Aashirvaad Atta 5 kg, Amul Milk 2 litres, Sugar
2 kg, Rice 5 kg", plus "atta 7 kg") on the seed data:

| Basket | Status | Total |
|---|---|---|
| DemoMart (demo) | partial: Aashirvaad atta out of stock | ₹723.00 for 4 of 5 items |
| QuickCart Demo (demo) | complete | ₹1,102.00 |
| SampleBazaar (demo) | complete (cheapest complete) | ₹1,056.00 |
| Cheapest combination (3 shops) | complete | ₹1,048.00, saves ₹8.00 |

"atta 7 kg" was costed as 7 × 1 kg packs (₹329.00). A 10 kg pack is only an *alternative*
match for a 7 kg request, so it is not used unless alternatives are included.

**Performance** (`GET /lists/{id}/comparison`, FastAPI `TestClient` against PostgreSQL 17 in
Docker on the development laptop, 50 requests after warm-up):

| List | SQL queries | p50 | p95 | max |
|---|---|---|---|---|
| 1 item (12 offers) | 6 | 13.4 ms | 16.4 ms | 45.4 ms |
| 20 items (166 offers) | 6 | 29.7 ms | 66.3 ms | 99.7 ms |

The query count does not grow with list length (asserted in
`test_query_count_does_not_grow_with_list_length`). Roadmap target: p95 < 2 s for 20 items.

## 7. Limitations

* **No delivery fees, minimum order values or checkout conditions.** The "cheapest
  combination" may need several checkouts and could cost more in practice.
* **Per-item optimisation only.** The mixed basket picks the cheapest offer per item
  independently. It does not search for the cheapest within-budget combination with
  substitutions (FR-CMP-09, planned for V4).
* **Filters by brand, provider and maximum price (FR-CMP-04) are not implemented.** Only
  `include_alternatives` is; in-stock is always enforced for validity.
* **No mixing of pack sizes.** Packs come from a single offer (7 kg = 7 × 1 kg, never
  5 kg + 2 × 1 kg).
* **Alternatives are excluded by default.** An item whose only matches are alternatives
  (for example a typo such as "ata") is unresolved until the user includes alternatives or
  chooses a product.
* Availability `unknown` is treated as not buyable. The seed data only uses in/out of stock.
* All prices and availability are illustrative demo data.

## 8. Reproduce

```bash
docker compose up -d db
cd backend
REQUIRE_DB=1 python -m uv run pytest tests/unit/test_comparison.py tests/integration/test_comparison_api.py
cd ../frontend
npx vitest run src/components/comparison
# with the stack running (backend: python -m uv run python -m tests.e2e_server; frontend: npm run build && npm start)
npx playwright test e2e/comparison.spec.ts
```
