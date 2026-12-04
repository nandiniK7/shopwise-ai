# ShopWise AI — Product Requirements Document (PRD)

| Field | Value |
|---|---|
| Status | Draft v1.0 — awaiting review |
| Last updated | 2026-11-15 |
| Phase | Sprint 0 (planning) |
| Related docs | [architecture.md](architecture.md) · [database-design.md](database-design.md) · [api-specification.md](api-specification.md) · [development-roadmap.md](development-roadmap.md) · [technical-decisions.md](technical-decisions.md) |

---

## 1. Product summary

**ShopWise AI** is an intelligent shopping assistant. A user brings a shopping list — typed, or photographed — and ShopWise turns it into structured items, finds matching products in a catalogue, compares offers by **normalized unit price**, suggests clearly-labelled **alternatives**, and keeps the total within a **budget**. The user then opens the chosen product pages on the provider's own site to buy.

### 1.1 Vision

One interface that answers *"what should I buy, where, and for how much?"* across shopping platforms — honestly, with explainable reasoning and without pretending to have data it does not have.

### 1.2 Problem

Shoppers today must search each platform separately, compare brands and pack sizes by hand, work out value for money mentally (is 2 × 500 g at ₹130 cheaper than 1 kg at ₹240?), and juggle several lists. This is slow and error-prone.

### 1.3 Target users (MVP)

| Persona | Need |
|---|---|
| **Household planner** | Converts a weekly grocery list into a costed plan within a budget. |
| **Student on a budget** | Finds the cheapest acceptable alternative for each item. |
| **Value comparer** | Wants price per kg / litre / piece to compare pack sizes fairly. |

### 1.4 Product principles

1. **Honesty over impressiveness.** Demo data is always labelled as demo. No invented "live" prices, no fake availability, no claimed integrations that are not verified.
2. **Explainability.** Every match and every suggestion shows *why* it was chosen.
3. **User stays in control.** OCR and parsing produce *suggestions* that the user reviews and corrects before anything is saved.
4. **Correctness of numbers.** Money and unit conversions are exact (decimal arithmetic); incompatible comparisons are refused, not guessed.
5. **Incremental intelligence.** Deterministic rules first (measurable baseline), ML/LLM later behind the same interfaces.

---

## 2. Scope

### 2.1 MVP (Version 1) — in scope

| # | Capability | Notes |
|---|---|---|
| 1 | Responsive web frontend | Mobile-first; desktop supported. |
| 2 | Registration and login | Email + password; Argon2id; JWT access + rotating refresh token. |
| 3 | Shopping list management | Create, rename, delete lists; set budget. |
| 4 | Manual item entry | Single item, or free text ("Aashirvaad atta 5kg, Tata salt 1kg") parsed into items. |
| 5 | Image upload | JPEG / PNG / WebP, ≤ 5 MB. |
| 6 | OCR text extraction | Tesseract. Printed text: supported. Handwriting: **best effort only**. |
| 7 | Editable OCR results | Review screen; user corrects before saving. Original OCR text preserved. |
| 8 | Product catalogue | Our own **seeded demo catalogue** (see §6). |
| 9 | Product search | PostgreSQL full-text search + trigram fuzzy matching. |
| 10 | Product normalization | Canonical names, brands, categories, units. |
| 11 | Deterministic matching | Rule-based, versioned (`rules-v1`), explainable reasons. |
| 12 | Product comparison | Side-by-side offers with unit prices. |
| 13 | Brand and price filtering | On search and comparison. |
| 14 | Quantity normalization | kg/g/mg → g; l/ml → ml; pieces/dozen → count. |
| 15 | Budget calculation | Total, remaining, per-item cost, possible savings. |
| 16 | Alternative suggestions | Clearly separated from exact matches. |
| 17 | Saved lists | Revisit and edit previous lists; mark items purchased. |
| 18 | External product links | Open the provider's product page in a new tab. |

### 2.2 Explicitly out of scope for MVP

- LLM-based parsing or matching, embeddings, vector search.
- Any live third-party provider integration (all offers are seeded demo data).
- Automatic cart filling or checkout on any platform.
- Price history, price-drop alerts, notifications.
- Agentic workflows, microservices, message queues, background job systems.
- Native mobile apps, social login, multi-currency conversion.
- Storing uploaded images (processed in memory only — see NFR-SEC-08).

### 2.3 Future versions (designed for, not built)

| Version | Capabilities | Architectural hook already in MVP |
|---|---|---|
| **V2 — Semantic understanding** | LLM-assisted parsing, embeddings, `pgvector` semantic matching, personalized recommendations, better alternatives | `ShoppingTextParser` interface; `algorithm_version` on matches; Postgres (pgvector is an extension of the same DB) |
| **V3 — Live providers** | Verified official integrations, price history, price tracking, price-drop notifications, provider availability | `ProductProvider` interface; `providers` table; `data_source` column; offers designed to be append-friendly for `offer_price_history` |
| **V4 — Optimization & agents** | Budget-constrained basket optimization, intelligent substitutions, agentic shopping assistant | Comparison service already exposes per-item option sets; matches store scored candidates |

---

## 3. User journey

```mermaid
flowchart LR
    A[Create list] --> B{Input method}
    B -->|Type items| C[Rule-based parser]
    B -->|Upload image| D[OCR - Tesseract]
    D --> E[Raw text preserved]
    E --> C
    C --> F[Review and correct parsed items]
    F --> G[Save items to list]
    G --> H[Match items to catalogue]
    H --> I[Compare offers by unit price]
    I --> J[Pick offers / alternatives]
    J --> K[Budget summary]
    K --> L[Open provider product page]
```

### 3.1 Illustrative parse (not a guarantee)

Input: `Aashirvaad atta 5kg, Tata salt 1kg, Amul milk 2 litres`

```json
{
  "items": [
    { "raw_text": "Aashirvaad atta 5kg", "name": "atta",  "brand": "Aashirvaad", "quantity": 5, "unit": "kg", "unit_dimension": "mass",   "base_quantity": 5000 },
    { "raw_text": "Tata salt 1kg",       "name": "salt",  "brand": "Tata",       "quantity": 1, "unit": "kg", "unit_dimension": "mass",   "base_quantity": 1000 },
    { "raw_text": "Amul milk 2 litres",  "name": "milk",  "brand": "Amul",       "quantity": 2, "unit": "l",  "unit_dimension": "volume", "base_quantity": 2000 }
  ]
}
```

Real inputs are messy (`"atta 5"`, `"salt"`, `"milk 2"`, OCR typos). The parser returns **partial results with a confidence/warnings list** rather than guessing; the user fills in the gaps.

---

## 4. Functional requirements

Priority: **M** = must (MVP), **S** = should (MVP if time), **C** = could (later).

### 4.1 Accounts and authentication (FR-AUTH)

| ID | Requirement | Pri |
|---|---|---|
| FR-AUTH-01 | A visitor can register with email + password (min 10 chars, max 128). Emails are stored lower-cased and must be unique. | M |
| FR-AUTH-02 | A user can log in and receive a short-lived access token (15 min) and a refresh token in an `HttpOnly` cookie (7 days). | M |
| FR-AUTH-03 | The client can obtain a new access token via the refresh endpoint; refresh tokens rotate on every use. Reuse of a rotated token revokes the whole token family. | M |
| FR-AUTH-04 | Logout revokes the current refresh token and clears the cookie. | M |
| FR-AUTH-05 | A logged-in user can fetch their own profile (`/auth/me`). | M |
| FR-AUTH-06 | Login errors never reveal whether the email exists. | M |
| FR-AUTH-07 | Password reset by email. | C |

### 4.2 Shopping lists (FR-LIST)

| ID | Requirement | Pri |
|---|---|---|
| FR-LIST-01 | A user can create a list with a name (1–100 chars) and an optional budget (≥ 0, INR). | M |
| FR-LIST-02 | A user can view all of **their own** lists, newest-updated first, paginated. | M |
| FR-LIST-03 | A user can rename a list, change or clear its budget, and delete it (deleting removes its items and matches). | M |
| FR-LIST-04 | A user can never read, modify, or infer the existence of another user's lists (responses are `404`, not `403`). | M |

### 4.3 Shopping list items (FR-ITEM)

| ID | Requirement | Pri |
|---|---|---|
| FR-ITEM-01 | A user can add an item with name, optional brand, quantity and unit. | M |
| FR-ITEM-02 | A user can paste free text; the system parses it into item suggestions, which the user confirms before saving. | M |
| FR-ITEM-03 | A user can edit any item field, delete an item, and reorder items. | M (reorder: S) |
| FR-ITEM-04 | A user can mark an item purchased / not purchased. | M |
| FR-ITEM-05 | Each item keeps its original `raw_text` (typed or OCR line) unchanged even after edits. | M |
| FR-ITEM-06 | Units are validated against the supported unit table; unknown units are rejected with a helpful message. | M |

### 4.4 OCR (FR-OCR)

| ID | Requirement | Pri |
|---|---|---|
| FR-OCR-01 | A user can upload one image (JPEG/PNG/WebP, ≤ 5 MB, ≤ 25 MP). | M |
| FR-OCR-02 | The system preprocesses the image (grayscale, contrast, scaling, binarization) and runs Tesseract. | M |
| FR-OCR-03 | The response contains the **original raw OCR text**, a per-line breakdown, mean confidence, and parsed item suggestions with warnings. | M |
| FR-OCR-04 | Every extraction is recorded (`ocr_extractions`) with raw text, parsed output, engine/version and parser version — for debugging and later accuracy evaluation. The image itself is **not** stored. | M |
| FR-OCR-05 | The user reviews suggestions in an editable form (edit, delete, add rows) and confirms; only confirmed items are saved. Saved items link back to their extraction. | M |
| FR-OCR-06 | The UI states plainly that handwriting recognition is unreliable and that results must be checked. | M |
| FR-OCR-07 | A user can view their own past extractions. | S |

### 4.5 Catalogue and search (FR-CAT)

| ID | Requirement | Pri |
|---|---|---|
| FR-CAT-01 | The catalogue stores products with name, brand, category, variant, pack quantity, unit, and normalized base quantity. | M |
| FR-CAT-02 | Users can search products by text with typo tolerance (e.g. "ashirvad ata" finds "Aashirvaad Atta"). | M |
| FR-CAT-03 | Search supports filters: brand, category, min/max price, provider, in-stock only. | M |
| FR-CAT-04 | Product detail shows all offers with provider, price, MRP, availability, link, unit price and **data-source label**. | M |
| FR-CAT-05 | The catalogue is loaded from version-controlled seed files by an idempotent seed command. | M |

### 4.6 Matching (FR-MATCH)

| ID | Requirement | Pri |
|---|---|---|
| FR-MATCH-01 | For an item, the system returns ranked candidate products, each labelled **`exact`** or **`alternative`**. | M |
| FR-MATCH-02 | Each candidate includes an overall score (0–1) and **explainable reasons** covering: name similarity, brand, category, unit dimension, and quantity — each with its own score, weight and human-readable explanation. | M |
| FR-MATCH-03 | Products whose unit dimension is incompatible with the item's (e.g. item in litres, product in kg) are never returned as matches. | M |
| FR-MATCH-04 | A whole list can be matched in one request. | M |
| FR-MATCH-05 | Each stored match records the `algorithm_version` that produced it. | M |
| FR-MATCH-06 | If nothing reaches the alternative threshold, the item is reported as **unmatched** with a reason (never a forced bad match). | M |

### 4.7 Comparison and budget (FR-CMP)

| ID | Requirement | Pri |
|---|---|---|
| FR-CMP-01 | For every item in a list, show matching offers with price, pack size, packs needed, line cost, and **normalized unit price** (₹/kg, ₹/litre, ₹/piece). | M |
| FR-CMP-02 | Unit prices are computed with decimal arithmetic from base quantities (g, ml, count). Offers of different dimensions are never compared; if a quantity is unknown, the unit price is `null` with a stated reason. | M |
| FR-CMP-03 | Packs needed = ⌈requested base quantity ÷ product base quantity⌉ (1 if the item has no quantity). | M |
| FR-CMP-04 | Comparison supports filters: brands, providers, max price, include/exclude alternatives, in-stock only. | M |
| FR-CMP-05 | The user can select one offer per item; the selection persists on the item. | M |
| FR-CMP-06 | List summary shows: total estimated cost, budget, remaining (or overspend), per-item cost, and possible savings (selected cost − cheapest acceptable cost). | M |
| FR-CMP-07 | Purchased items are shown separately and excluded from "remaining to buy" totals. | S |
| FR-CMP-08 | Totals clearly state when they are based on **demo prices**. | M |
| FR-CMP-09 | Suggest the cheapest within-budget combination automatically. | C (V4) |

> **Sprint 7 status.** FR-CMP-01, 02, 03, 05, 06, 07 and 08 are implemented, plus single-shop basket comparison (complete / partial / unavailable), a mixed-shop *cheapest combination* with savings vs the cheapest complete single shop, and budget states (within / near ≥ 80 % / over / incomplete). FR-CMP-04 is **partial**: only include/exclude alternatives exists; in-stock is always enforced; brand, provider and max-price filters are not implemented. FR-CMP-09 (within-budget optimisation with substitutions) remains V4. Totals exclude delivery and checkout fees. See [comparison-evaluation.md](comparison-evaluation.md).

### 4.8 External checkout (FR-EXT)

| ID | Requirement | Pri |
|---|---|---|
| FR-EXT-01 | Each offer links to its `product_url`, opened in a new tab with `rel="noopener noreferrer"`. | M |
| FR-EXT-02 | For demo offers whose provider is fictional, the link is disabled or points to a clearly-labelled placeholder — never to a real product page that implies a real price. | M |
| FR-EXT-03 | The system does not modify third-party carts or perform checkout. | M |

---

## 5. Non-functional requirements

### 5.1 Security (NFR-SEC)

| ID | Requirement |
|---|---|
| NFR-SEC-01 | Passwords hashed with Argon2id; plaintext never logged or stored. |
| NFR-SEC-02 | Refresh tokens stored only as SHA-256 hashes; rotation with reuse detection. |
| NFR-SEC-03 | Every user-owned resource query is scoped by the authenticated user ID at the repository layer. |
| NFR-SEC-04 | All input validated with Pydantic (types, lengths, ranges, enums). |
| NFR-SEC-05 | All SQL via SQLAlchemy parameter binding; no string-built SQL. |
| NFR-SEC-06 | Secrets only via environment variables; `.env` never committed. |
| NFR-SEC-07 | CORS restricted to an explicit origin allow-list. |
| NFR-SEC-08 | Uploaded images validated by decoding (not by extension), size/pixel-limited, processed in memory, never persisted. |
| NFR-SEC-09 | Rate limiting on auth and OCR endpoints. |
| NFR-SEC-10 | Errors return a consistent envelope with no stack traces in production. |

### 5.2 Performance (NFR-PERF) — targets on a developer laptop with ~500 seeded products

| ID | Target |
|---|---|
| NFR-PERF-01 | Product search p95 < 300 ms. |
| NFR-PERF-02 | Matching a 20-item list p95 < 2 s. |
| NFR-PERF-03 | OCR of a 5 MB image < 10 s typical; hard timeout 30 s. |
| NFR-PERF-04 | Frontend Largest Contentful Paint < 2.5 s on simulated 4G. |

### 5.3 Reliability, quality and maintainability

| ID | Requirement |
|---|---|
| NFR-QUAL-01 | Backend unit + integration tests (pytest, real PostgreSQL); ≥ 80 % line coverage on `domain/` and `services/`. |
| NFR-QUAL-02 | Frontend component tests (Vitest + React Testing Library) and Playwright end-to-end tests for the main journey. |
| NFR-QUAL-03 | Linting/formatting enforced (Ruff; ESLint + Prettier). CI runs lint + tests on every push. |
| NFR-QUAL-04 | Schema changes only via Alembic migrations. |
| NFR-QUAL-05 | Structured (JSON) logs with request IDs; no personal data or tokens in logs. |
| NFR-QUAL-06 | All monetary and quantity arithmetic uses `Decimal`; never `float`. |

### 5.4 Usability and accessibility

| ID | Requirement |
|---|---|
| NFR-UX-01 | Works on 360 px-wide screens and up. |
| NFR-UX-02 | WCAG 2.1 AA: keyboard navigation, labelled form fields, sufficient contrast. |
| NFR-UX-03 | Demo-data badges and OCR-reliability warnings are visible, not hidden in tooltips. |

### 5.5 Privacy

| ID | Requirement |
|---|---|
| NFR-PRIV-01 | Collect only email and password hash (display name optional). |
| NFR-PRIV-02 | Deleting a user deletes their lists, items, matches, OCR records and tokens (cascade). |
| NFR-PRIV-03 | No third-party analytics or trackers in MVP. |

### 5.6 Cost

| ID | Requirement |
|---|---|
| NFR-COST-01 | MVP runs entirely on free and open-source tools. Any paid service requires a written cost/benefit note and explicit owner approval. |

---

## 6. Data policy: demo vs live data

This is a product-level rule, enforced in schema, API and UI.

| Aspect | Demo (seed) data — MVP | Live data — V3+ |
|---|---|---|
| Source | Hand-written seed files in the repo | A verified, officially permitted provider API |
| `data_source` value | `seed` | `live` |
| Providers | **Fictional** demo providers (e.g. "DemoMart", "SampleBazaar") | Real providers, only after ToS/licence review |
| Prices | Illustrative, approximately realistic, **not real quotes** | As returned by the provider, with `fetched_at` |
| Availability | Illustrative | As returned by the provider |
| Product links | Placeholder / disabled | Real provider URL (as permitted by ToS) |
| UI | "Demo price" badge on every price and total | "Live · updated <time>" label |

**Why fictional providers?** Showing real platform names (Amazon, Blinkit, ...) next to invented prices would imply real quotes and could mislead users. Real *product brands* (Aashirvaad, Tata, Amul) are used so matching can be exercised realistically, but their prices are always labelled demo.

---

## 7. Assumptions

| # | Assumption | Impact if wrong |
|---|---|---|
| A1 | MVP users are in India; currency is INR only. | Multi-currency needs conversion logic; schema already has `currency`. |
| A2 | Shopping lists are mostly in English (Latin script). | Hindi/regional scripts need extra Tesseract language packs and parser rules. |
| A3 | Uploaded lists are mostly printed or neatly written. | Handwriting accuracy will be low; the correction workflow absorbs this. |
| A4 | Catalogue size in MVP is hundreds, not millions, of products. | Search/matching approaches would need re-evaluation at large scale. |
| A5 | A single backend instance is sufficient for the MVP. | In-process rate limiting would need a shared store (e.g. Redis) at scale. |
| A6 | No live provider integration is available or permitted for the MVP. | See [architecture.md §9](architecture.md#9-third-party-integration-feasibility). |

## 8. Success metrics (portfolio / MVP)

- A new user can go from upload to budget summary in < 3 minutes.
- Parser extracts quantity + unit correctly on ≥ 90 % of a 100-line typed test set.
- Matching labels the correct product `exact` in top-1 for ≥ 85 % of a labelled evaluation set (baseline for V2 to beat).
- Zero cross-user data access in authorization tests.
- 100 % of displayed prices carry a data-source label.

## 9. Open questions

| # | Question | Proposed default |
|---|---|---|
| Q1 | Should alternatives be allowed across brands when the user specified a brand? | Yes, but only as `alternative`, never `exact`. |
| Q2 | Should we support Hindi OCR in MVP? | No; add `hin` language pack in a later sprint if needed. |
| Q3 | Should purchased items count toward total cost? | Show both "total" and "remaining to buy". |
