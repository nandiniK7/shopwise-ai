# ShopWise AI — Development Roadmap

| Field | Value |
|---|---|
| Status | Draft v1.0 — awaiting review |
| Last updated | 2026-11-15 |
| Current sprint | **Sprint 0 — Planning (this document)** |
| Cadence | Suggested 1–2 weeks per sprint, part-time; adjust freely |
| Related | [product-requirements.md](product-requirements.md) · [architecture.md](architecture.md) · [technical-decisions.md](technical-decisions.md) |

---

## 1. Sprint overview

Auth moves from Sprint 6 (original plan) to **Sprint 2** — see ADR-018. OCR and shopping lists are split into separate sprints because each is a substantial learning unit.

```mermaid
flowchart LR
    S0[S0 Planning] --> S1[S1 Backend foundation<br/>+ DB + units domain]
    S1 --> S2[S2 Authentication]
    S2 --> S3[S3 Frontend foundation<br/>+ auth UI]
    S3 --> S4[S4 Shopping lists<br/>+ text parser]
    S4 --> S5[S5 OCR + review workflow]
    S4 --> S6[S6 Catalogue, search,<br/>matching]
    S5 --> S7
    S6 --> S7[S7 Comparison + budget]
    S7 --> S8[S8 Hardening, E2E,<br/>deployment, docs]
```

| Sprint | Theme | Main backend tables introduced | Key endpoints |
|---|---|---|---|
| 0 | Planning | — | — |
| 1 | Backend foundation | (Alembic baseline, `pg_trgm` extension) | `/health` |
| 2 | Authentication | `users`, `refresh_tokens` | `/auth/*` |
| 3 | Frontend foundation | — | (consumes `/auth/*`) |
| 4 | Lists + parser | `shopping_lists`, `shopping_list_items` | `/lists*`, `/items*`, `/parse` |
| 5 | OCR | `ocr_extractions` | `/ocr/extractions*` |
| 6 | Catalogue + matching | `categories`, `brands`, `providers`, `products`, `product_offers`, `product_matches` | `/products*`, `/categories`, `/providers`, `/items/{id}/matches`, `/lists/{id}/match` |
| 7 | Comparison + budget | none (`selected_offer_id` FK added in Sprint 6) | `/items/{id}/comparison`, `/lists/{id}/comparison`, `/lists/{id}/budget` (as built) |
| 8 | Hardening + release | — | — |

Sprints 5 and 6 are independent of each other and may be swapped.

> **Rule for every sprint:** small reviewable steps → each step explained → tests written alongside code → owner reviews and approves before the next step. Nothing is committed without the owner's go-ahead.

---

## 2. Development setup requirements

### 2.1 Tools to install (not installed yet)

| Tool | Needed from | Status on dev machine (2026-11-15) | Notes |
|---|---|---|---|
| Git | S0 | ✅ 2.53 | |
| Python | S1 | ✅ 3.12.10 | uv can also manage Python versions |
| **uv** | S1 | ❌ | Python package & project manager (ADR-017) |
| **Docker Desktop** | S1 | ❌ | Runs PostgreSQL 17 locally; requires WSL 2 on Windows. Free for personal/education use — verify licence terms at install. |
| Node.js | S3 | ✅ 24.x | npm 11 bundled |
| **Tesseract OCR** | S5 | ❌ | Windows build from the UB Mannheim project (linked from the official Tesseract docs); set `TESSERACT_CMD` if not on PATH |
| Bruno (or Postman) | S2 | ❌ | API exploration; Bruno stores collections as files in the repo (free, offline) |
| VS Code extensions | S1 | — | Python, Pylance, Ruff, Docker, ESLint, Prettier, Tailwind CSS IntelliSense, Playwright Test, Mermaid preview |

### 2.2 Planned dependencies (added only in the sprint that needs them)

**Backend (Python)**

| Package | Sprint | Purpose |
|---|---|---|
| fastapi, uvicorn | 1 | Web framework, ASGI server |
| pydantic-settings | 1 | Typed configuration from env vars |
| sqlalchemy (2.x), psycopg (v3, binary) | 1 | ORM + PostgreSQL driver |
| alembic | 1 | Migrations |
| pytest, httpx, pytest-cov | 1 | Tests (httpx powers FastAPI's TestClient) |
| ruff | 1 | Lint + format |
| argon2-cffi | 2 | Argon2id password hashing |
| pyjwt | 2 | Access tokens |
| python-multipart | 5 | Multipart form parsing (FastAPI requirement for uploads) |
| pillow | 5 | Image decoding, validation, preprocessing |
| pytesseract | 5 | Thin wrapper around the Tesseract binary |

**Frontend (npm)**

| Package | Sprint | Purpose |
|---|---|---|
| next, react, react-dom, typescript, tailwindcss | 3 | App foundation (via `create-next-app`) |
| shadcn/ui (CLI copies components; brings Radix primitives as needed) | 3 | Accessible UI primitives |
| @tanstack/react-query | 3 | Server-state caching |
| react-hook-form, zod, @hookform/resolvers | 3 | Forms + validation |
| openapi-typescript (dev) | 3 | Generate API types |
| vitest, @testing-library/react, @testing-library/user-event, jsdom (dev) | 3 | Component tests |
| @playwright/test (dev) | 8 (smoke test from 3) | End-to-end tests |
| eslint, prettier (dev) | 3 | Lint/format |

Exact versions are pinned at install time (`uv.lock`, `package-lock.json`). Anything not on these lists requires a short justification before being added.

---

## 3. Sprint details

Each sprint lists: **Learning objectives · Implementation objectives · Deliverables · Dependencies · Acceptance criteria · Testing · Potential challenges · Exercises · Interview preparation**.

---

### Sprint 0 — Product planning and architecture ✅ (in review)

**Learning objectives**: requirements engineering (functional vs non-functional), modular monolith vs microservices, relational modelling, REST design, ADRs, threat modelling basics.

**Implementation objectives**: none (planning only).

**Deliverables**: the six documents in `docs/`, `README.md`, `.gitignore`, `.env.example`.

**Dependencies**: none.

**Acceptance criteria**: owner has reviewed and approved the documents; open questions in PRD §9 answered or deferred.

**Testing**: consistency review across documents (table names, endpoints, sprint numbers, ADR references).

**Potential challenges**: over-planning. The docs are living documents — they will change as we learn.

**Exercises**
1. Draw the ER diagram on paper from memory; compare with `database-design.md`.
2. For three endpoints, write the error cases you'd test before reading §2.5 of the API spec.
3. Write your own one-paragraph ADR for "why PostgreSQL and not MongoDB".

**Interview preparation**: "Walk me through the architecture of a project you designed." · "Monolith vs microservices — when would you split?" · "How do you represent money in a database?"

---

### Sprint 1 — Backend foundation, PostgreSQL, units domain

**Learning objectives**
- Python project management with uv (virtual environments, lock files, reproducibility).
- How FastAPI works: ASGI, routing, dependency injection, Pydantic validation, auto-generated OpenAPI.
- Docker fundamentals: images, containers, volumes, ports, `docker compose`.
- SQLAlchemy 2.0: engine, connection pool, session, declarative models, unit of work.
- Alembic: revisions, upgrade/downgrade, autogenerate (and why to review its output).
- `Decimal` vs `float`; designing pure, testable domain functions; test-driven development.

**Implementation objectives**
1. `backend/` uv project, Ruff config, `app/main.py` app factory.
2. `core/config.py` (pydantic-settings), structured JSON logging, request-ID middleware, error envelope + exception handlers.
3. `docker-compose.yml` with PostgreSQL 17, named volume, health check; creates `shopwise` and `shopwise_test` DBs.
4. `db/` engine + session dependency; Alembic initialised; baseline migration enabling `pg_trgm`.
5. `GET /api/v1/health` (checks DB).
6. `domain/units.py` and `domain/money.py`: unit table, alias resolution, base-quantity conversion, unit price, packs needed — **pure functions with exhaustive tests**.
7. pytest setup with a real test database; GitHub Actions CI running Ruff + pytest with a PostgreSQL service.

**Deliverables**: running backend with health check; DB in Docker; first migration; domain module at ≥ 95 % coverage; CI green.

**Dependencies**: Docker Desktop, uv installed.

**Acceptance criteria**
- `docker compose up -d` → healthy DB; `alembic upgrade head` succeeds; `alembic downgrade base` succeeds.
- `GET /api/v1/health` → `200 {"status":"ok","database":"ok", ...}`; with DB stopped → `503`.
- `to_base_quantity(Decimal("1.5"), "kg") == Decimal("1500")`; `"ltr"` resolves to `l`; converting `kg` to `ml` raises `IncompatibleDimensionError`.
- Unit price of ₹230.00 for 2 × 500 g = ₹230.00/kg exactly.
- Settings refuse to load in `production` with placeholder secret.

**Testing**: unit tests for domain (parametrised tables of cases, edge cases: zero, negative, very large, 3-dp rounding), integration test for health endpoint (DB up/down).

**Potential challenges**: Docker Desktop + WSL 2 setup on Windows; port 5432 already in use; Alembic autogenerate missing server defaults/extensions; `Decimal` contexts and rounding modes.

**Exercises**
1. Add the `mg` unit and write the tests first.
2. Break the DB connection and observe what the health endpoint and logs show.
3. Write a migration by hand (no autogenerate), then downgrade it.
4. Explain why `Decimal("0.1") + Decimal("0.2") == Decimal("0.3")` but floats don't.

**Interview preparation**: dependency injection; connection pooling; what a migration is and how to roll one back safely; `float` vs `Decimal`; how you'd structure tests for a pure function.

---

### Sprint 2 — Authentication and users

**Learning objectives**
- Password hashing: salts, work factors, why Argon2id (memory-hard).
- JWT structure (header, payload, signature), what it does and does *not* protect; stateless vs stateful sessions.
- Refresh token rotation and reuse detection; cookies (`HttpOnly`, `Secure`, `SameSite`); CSRF and XSS.
- Authorization vs authentication; IDOR; why `404` for non-owned resources.
- Rate limiting algorithms (fixed window, sliding window, token bucket).

**Implementation objectives**
1. `users`, `refresh_tokens` models + migration.
2. `core/security.py`: Argon2id hash/verify, JWT encode/decode, token generation + SHA-256.
3. `AuthService`: register, login (constant-time behaviour for unknown emails), refresh (rotation + family revocation), logout.
4. `get_current_user` dependency; `/auth/register|login|refresh|logout|me`.
5. Origin check for cookie endpoints; in-process rate limiter (ADR-020).
6. Reusable test helpers: create user, authenticated client — used by every later sprint's ownership tests.
7. Bruno collection for auth endpoints.

**Deliverables**: complete auth API per [api-specification.md §3](api-specification.md#3-authentication).

**Dependencies**: Sprint 1.

**Acceptance criteria**
- Passwords never stored or logged in plaintext (verified by test inspecting DB + captured logs).
- Wrong password and unknown email return identical `401` bodies.
- Reusing a rotated refresh token revokes the family; subsequent refresh with the newest token also fails.
- Expired access token → `401`; tampered token → `401`.
- Login rate limit returns `429` with `Retry-After` on the 11th attempt within a minute.

**Testing**: unit (hashing, JWT, token hashing), integration (full flows incl. rotation/reuse/expiry using time control), negative tests for every error code.

**Potential challenges**: clock/expiry testing (inject a clock), cookie behaviour in TestClient vs browsers, `SameSite` + local dev over HTTP.

**Exercises**
1. Decode a JWT at the command line and explain each claim; then change one character and watch verification fail.
2. Draw the refresh-rotation state machine.
3. Implement a sliding-window limiter variant and compare it to fixed-window.

**Interview preparation**: "Design login for a web app." · "JWT vs session cookies." · "How do you store passwords?" · "What is CSRF and how does SameSite help?" · "What is IDOR?"

---

### Sprint 3 — Frontend foundation and API communication

**Learning objectives**
- Next.js App Router: layouts, route groups, server vs client components, `next.config` rewrites.
- React state vs server state; TanStack Query (query keys, caching, invalidation, mutations).
- Forms with React Hook Form + Zod; accessible form patterns.
- TypeScript types from OpenAPI; why generated contracts prevent drift.
- Tailwind CSS and shadcn/ui (owning component code).
- Component testing with Vitest + React Testing Library.

**Implementation objectives**
1. `create-next-app` (TypeScript, Tailwind, App Router, `src/`), ESLint + Prettier.
2. shadcn/ui init + base components (button, input, form, card, dialog, toast, badge, table).
3. Rewrites `/api/v1/*` → backend; security headers (CSP, etc.).
4. `scripts/` command to regenerate `src/types/api.generated.ts` from the running backend.
5. `lib/api` fetch wrapper: bearer header, error envelope parsing, single-flight refresh on `401`.
6. Auth context (in-memory access token, silent refresh on load), login/register pages, protected app layout, logout.
7. Shared UI: app shell, `DemoDataBadge`, money and unit formatters (`₹1,874.00`, `₹53.00 / kg`).
8. CI: lint, type-check, Vitest.

**Deliverables**: user can register, log in, see an empty "My lists" page, log out; refresh survives page reload.

**Dependencies**: Sprint 2.

**Acceptance criteria**: no token in `localStorage`/`sessionStorage`; forms show field errors from both Zod and API `422 details`; type generation produces no manual edits; Lighthouse accessibility ≥ 90 on auth pages; Playwright smoke test (register → login → logout) passes.

**Testing**: Vitest for formatters, API wrapper (mocked fetch, refresh retry), form validation; one Playwright smoke test.

**Potential challenges**: server vs client component boundaries; concurrent `401`s triggering multiple refreshes (needs single-flight); hydration warnings; cookie path/`SameSite` in dev.

**Exercises**
1. Add a "show password" toggle accessibly (ARIA).
2. Change a backend schema field, regenerate types, and watch TypeScript find every affected file.
3. Explain what happens, request by request, when the access token expires mid-session.

**Interview preparation**: React rendering & re-renders; controlled vs uncontrolled inputs; caching strategies; "How would you secure tokens in a SPA?"; SSR vs CSR.

---

### Sprint 4 — Shopping lists and rule-based text parser

**Learning objectives**
- CRUD done properly: validation, partial updates (PATCH semantics), idempotent deletes, pagination.
- Enforcing ownership at the repository layer; writing authorization tests.
- Regex-based information extraction; tokenization; lexicons; measuring parser accuracy.
- Optimistic UI updates with TanStack Query.

**Implementation objectives**
1. `shopping_lists`, `shopping_list_items` models + migration (constraints from DB doc §4.3–4.4).
2. Repositories with mandatory `owner_id`; `ListService`.
3. `/lists*`, `/lists/{id}/items`, `/items/{id}` endpoints.
4. `parsing/`: `ShoppingTextParser` protocol, `RuleBasedParser` (`rules-v1`) with brand lexicon (temporary static list until Sprint 6 provides the `brands` table) and category keyword map.
5. `/parse` and `/lists/{id}/items/bulk`.
6. Frontend: lists page, list editor (add/edit/delete/reorder/complete), "paste text" dialog with editable review table.
7. A labelled parser test set (≥ 100 lines) in `tests/fixtures/`.

**Deliverables**: complete list management; typed multi-item entry via parse → review → save.

**Dependencies**: Sprints 2, 3.

**Acceptance criteria**
- User B receives `404` for every list/item endpoint called with user A's IDs (automated test matrix).
- Parser: quantity + unit correct on ≥ 90 % of the labelled set; never invents a value (missing → `null` + warning).
- `raw_text` unchanged after any PATCH.
- Deleting a list removes its items (verified at DB level).

**Testing**: parser unit tests (table-driven), API integration tests incl. ownership matrix, component tests for list editor, Playwright: create list → paste text → confirm → see items.

**Potential challenges**: regex edge cases (`5kg`, `5 kg`, `2x500g`, `1/2 kg`, decimals with commas); reorder consistency; over-engineering the parser.

**Exercises**
1. Add support for `1/2 kg` fractions with tests.
2. Measure parser precision/recall per field and write the results in a table.
3. Find an input that breaks the parser; write the failing test first, then fix.

**Interview preparation**: REST semantics (PUT vs PATCH, idempotency); pagination strategies (offset vs cursor); "How do you prevent one user seeing another's data?"; designing a tokenizer.

---

### Sprint 5 — OCR and correction workflow

> **Status (2026-11-24): implemented.** Backend, migration `0004`, scan page, history and tests are done. Tesseract 5.4.0 has since been installed and the evaluation run: [`docs/ocr-accuracy.md`](ocr-accuracy.md) now holds measured word error rates (overall 8.9 % with the preprocessing pipeline vs 7.7 % without it — the pipeline currently hurts and should be revisited). All fixtures are synthetic; handwriting is simulated with handwriting-style fonts (see the report's limitations).

**Learning objectives**
- How OCR works (Tesseract LSTM engine, page segmentation modes, confidence).
- Image preprocessing: grayscale, contrast, scaling, thresholding — and measuring whether each step helps.
- Secure file upload handling: size limits, content sniffing vs decoding, decompression bombs, subprocess timeouts.
- Human-in-the-loop design; evaluating OCR (character/word error rate).

**Implementation objectives**
1. Install Tesseract locally; `ocr/` with `OcrEngine` protocol + `TesseractEngine` (timeout, language config).
2. Preprocessing pipeline v1 with Pillow only (ADR-013).
3. `ocr_extractions` model + migration; `OcrService`; `/ocr/extractions*` endpoints; OCR concurrency cap; rate limit.
4. Frontend `/lists/[listId]/scan`: upload with client-side checks, progress, raw text panel (collapsible), editable suggestions table with warnings highlighted, confirm → bulk create.
5. Visible reliability notice; handwriting caveat.
6. Fixture set: ~20 images (printed, screenshot, neat handwriting, messy handwriting, rotated, blurry) with expected text; accuracy script reporting per-category word error rate.

**Deliverables**: upload → review → save works end-to-end; measured accuracy report committed to `docs/` or `tests/fixtures/README`.

**Dependencies**: Sprint 4 (items + parser). Tesseract installed.

**Acceptance criteria**
- 6 MB file → `413`; renamed `.exe` as `.jpg` → `415`; 30k × 30k PNG → `422 unprocessable_image`; no file written to disk (verified).
- Raw OCR text stored unmodified and visible to the user; saved items' `raw_text` equals the OCR line.
- Missing Tesseract → `503` with a clear message, app keeps running.
- Accuracy report published with honest numbers per category (handwriting included, whatever it shows).

**Testing**: unit tests for validation & preprocessing (synthetic images generated in tests), engine adapter tested with a fake engine; integration tests with real Tesseract marked `@pytest.mark.ocr` (skipped if binary absent); component tests for the review table.

**Potential challenges**: poor handwriting accuracy (expected — the UI absorbs it); Tesseract path on Windows; EXIF rotation from phone photos; slow OCR on large images (downscale very large images, upscale tiny ones).

**Exercises**
1. Toggle each preprocessing step and record its effect on word error rate; keep only the steps that help.
2. Try two Tesseract page segmentation modes (`--psm 4` vs `--psm 6`) on list images and explain the difference.
3. Write a threat model for the upload endpoint (what could an attacker send?).

**Interview preparation**: "Design an image upload service." · "How do you evaluate an ML/OCR component?" · precision vs recall · "How do you handle a slow dependency in a request path?" (timeouts, limits, async jobs — and why we didn't need a queue yet).

---

### Sprint 6 — Product catalogue, search and matching

> **Status (2026-11-24): implemented.** Migrations `0005` (catalogue + `product_matches`) and `0006` (`matched_at`, `unmatched_reason` on items); 181 demo products / 470 offers from three fictional shops via an idempotent `seed-catalogue` command; catalogue and matching endpoints; parser brands read from the `brands` table; `/products`, `/products/[id]` and in-list matching UI. Acceptance results: "ashirvad ata" → Aashirvaad Atta at rank 1 in search; litres never matched to kg (tests); five signals on every match; **top-1 exact accuracy 95.7 % on 70 labelled lines**; search p95 25.8 ms (indexes serve the predicate; at 181 rows the planner prefers a sequential scan — see [`matching-evaluation.md`](matching-evaluation.md)); every UI price carries the demo badge.

**Learning objectives**
- Catalogue modelling and seeding (idempotent upserts).
- Full-text search internals (tsvector, tsquery, GIN indexes) and trigram similarity.
- Reading `EXPLAIN ANALYZE`; index selection.
- Rule-based ranking/scoring, explainability, building a labelled evaluation set, precision@k.
- Provider abstraction (adapter pattern).

**Implementation objectives**
1. Models + migration: `categories`, `brands`, `providers`, `products`, `product_offers`, `product_matches`; indexes per DB doc.
2. Seed files (~150–300 products, fictional providers, illustrative prices) + idempotent seed command + `backend/seed/README.md` stating the data is demo.
3. `ProductProvider` protocol + `SeedCatalogProvider`; `CatalogueService`.
4. `/products`, `/products/{id}`, `/products/{id}/offers`, `/categories`, `/providers`.
5. Parser brand lexicon switched to the `brands` table.
6. `domain/matching.py` (`rules-v1` scoring, pure) + `MatchingService` (candidate retrieval + persistence).
7. `/items/{id}/matches`, `/lists/{id}/match`.
8. Labelled matching evaluation set (≥ 60 items → expected product) + evaluation script reporting top-1 exact accuracy and alternative quality.
9. Frontend: product search with filters, product detail with offers + demo badges, match results per item with expandable "why this match" reasons.

**Deliverables**: searchable demo catalogue; explainable matches for list items; evaluation report.

**Dependencies**: Sprint 4; Sprint 1 domain units.

**Acceptance criteria**
- "ashirvad ata" returns Aashirvaad Atta in the top 3.
- Item in litres never matched to a product in kg (test).
- Every match has all five signals with explanations; scores reproducible across runs.
- Top-1 exact accuracy on the evaluation set ≥ 85 % (or thresholds documented with the measured figure if not reached).
- Search p95 < 300 ms on seeded data (`EXPLAIN ANALYZE` shows index use).
- Every price in the UI shows a demo badge.

**Testing**: pure scoring unit tests (each signal, re-normalisation with null signals, classification boundaries), repository tests on real PostgreSQL for trigram/full-text queries, evaluation script in CI (fails if accuracy regresses below threshold).

**Potential challenges**: tuning thresholds without overfitting to the evaluation set; trigram on short strings ("dal"); seed data quality; keeping reasons human-readable.

**Exercises**
1. Change one weight, re-run the evaluation, explain the effect.
2. Write the SQL for search by hand and compare `EXPLAIN` with and without the GIN index.
3. Add a brand alias and show the before/after match.

**Interview preparation**: "Design product search for an e-commerce site." · inverted indexes · ranking & relevance · offline evaluation of a ranking system · adapter pattern.

---

### Sprint 7 — Price comparison and budget management

> **Status (2026-11-25): implemented.** Pure comparison rules (`app/domain/comparison.py`), `ComparisonService`, `GET /items/{id}/comparison`, `GET /lists/{id}/comparison`, `GET`/`PUT /lists/{id}/budget` (the earlier `POST /compare` + `GET /summary` design was replaced); no migration. Frontend `/lists/[listId]/compare`: overview, budget panel, per-item comparison with alternatives and offer choice (use cheapest / keep selection), single-shop baskets, cheapest combination. Acceptance: the §7.2–7.3 worked examples pass as tests; mixed dimensions are never compared; savings = Σ(chosen − cheapest); 20-item compare p95 **66 ms** in **6 queries** (query count asserted constant); demo labels on every price and total. Not done: brand/provider/max-price filters (FR-CMP-04) and "open product page" links (all providers are fictional, so there are no pages). Details: [comparison-evaluation.md](comparison-evaluation.md).

**Learning objectives**
- Correct numerical computation (decimal precision, rounding policy, ceil for packs).
- Designing read models / aggregations; avoiding N+1 queries.
- Presenting comparisons clearly (UX for tables on mobile).

**Implementation objectives**
1. `ComparisonService`: options per item, packs needed, surplus, line cost, unit price, cheapest-acceptable flag, filters.
2. Offer selection via `PATCH /items/{id}` (`selected_offer_id` validation).
3. `/lists/{id}/compare`, `/lists/{id}/summary`.
4. Frontend `/lists/[listId]/compare`: per-item options (exact vs alternative sections), filters, select offer, sticky budget bar (total / remaining / over-budget / savings), "open product page" links (disabled for fictional providers).

**Deliverables**: full journey from list to costed, budget-checked plan.

**Dependencies**: Sprints 4, 6.

**Acceptance criteria**
- Unit-price and packs worked examples from [architecture.md §7.2–7.3](architecture.md#72-unit-price) pass as tests.
- Mixed-dimension offers never sorted together; unknown quantity → `unit_price: null` with status.
- Over-budget state clearly shown; savings equal Σ(chosen − cheapest) per formula.
- Compare for a 20-item list p95 < 2 s; query count bounded (no N+1, asserted in a test).
- `contains_demo_prices: true` shown in UI on totals.

**Testing**: property-style tests for totals (sum of lines = total), unit tests for edge cases (₹0 items, budget 0, no budget, all unmatched), integration tests for filters, component tests for budget bar, Playwright journey.

**Potential challenges**: rounding policy confusion (round only for display); stale selections after re-matching; mobile layout of comparison tables.

**Exercises**
1. Prove (with a test) that rounding only at the end gives a different result from rounding each line — and decide which the UI should show.
2. Add "cheapest overall basket" as a single-provider option and compare totals.
3. Count SQL queries for compare with 1, 10, 50 items.

**Interview preparation**: N+1 problem; rounding and money bugs in real systems; "Design a price comparison service" (a classic system-design prompt).

---

### Sprint 8 — Hardening, testing, deployment, documentation

**Learning objectives**
- End-to-end testing strategy and flakiness control.
- Application security review (OWASP Top 10 / ASVS checklist).
- Containerisation for production; 12-factor config; managed DB connections; migrations in deployment.
- Observability basics; writing a portfolio-grade README and demo.

**Implementation objectives**
1. Playwright suite for the main journeys (auth, list, parse, OCR with fixture image, match, compare).
2. Security review pass: headers, CORS, cookie flags, rate limits, upload limits, dependency audit (`pip-audit`/`npm audit` via uvx/npx, no new runtime deps), secrets scan.
3. Backend `Dockerfile` (multi-stage, non-root, Tesseract installed); migrations run as a release step.
4. Deployment: verify current free-tier limits; deploy frontend (Vercel), backend container, managed PostgreSQL; document in README.
5. Update all docs to match what was built; architecture diagram refresh; known limitations section.
6. Demo script, screenshots, short screen recording.

**Deliverables**: publicly reachable demo (demo data labelled), green CI, updated docs.

**Dependencies**: Sprints 1–7.

**Acceptance criteria**: all CI checks green; E2E suite passes 3 consecutive runs; no high-severity audit findings unresolved; production refuses to start with debug or placeholder secrets; README lets a new developer run the project in < 30 minutes.

**Testing**: full regression; manual exploratory test checklist on mobile and desktop.

**Potential challenges**: free-tier cold starts and sleep; Tesseract image size; DB connection limits on free tiers; CORS/cookie issues across domains (mitigated by the rewrite).

**Exercises**
1. Run through the OWASP Top 10 and write one sentence per item on how ShopWise addresses it.
2. Deliberately ship a broken migration to a local "staging" DB and practise rollback.
3. Write the "known limitations" section yourself.

**Interview preparation**: "How do you deploy and roll back?"; "What would you change to support 1M users?"; behavioural STAR stories from this project (a bug you debugged, a trade-off you made).

---

## 4. Definition of Done (every feature)

- [ ] Code follows the layering rules (architecture §4.1).
- [ ] Unit + integration tests written and passing; ownership tests for user data.
- [ ] Lint, format, type checks pass in CI.
- [ ] Migration (if any) reviewed, upgrade and downgrade tested.
- [ ] API matches `api-specification.md` (or the spec is updated in the same change).
- [ ] Errors use the standard envelope; no secrets/PII in logs.
- [ ] Demo data labelled wherever prices appear.
- [ ] Owner understands the change: concepts explained, exercises available.

## 5. Post-MVP backlog (ordered)

1. V2 — evaluation-driven LLM parser behind `ShoppingTextParser` (compare against `rules-v1` on the Sprint 4 set; cost note required before any paid API).
2. V2 — embeddings + pgvector semantic matching (`semantic-v1`) evaluated on the Sprint 6 set.
3. V3 — verify Flipkart Affiliate API and Amazon Creators API eligibility/ToS (architecture §9 checklist), then one integration.
4. V3 — `offer_price_history`, price charts, alerts (first background worker).
5. V4 — budget-constrained basket optimization; agentic assistant using services as tools.
