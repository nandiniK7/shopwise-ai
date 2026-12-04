# ShopWise AI — Technical Decisions (ADR log)

| Field | Value |
|---|---|
| Status | Draft v1.0 — decisions approved by owner on 2026-11-15 unless marked *Proposed* |
| Format | Lightweight Architecture Decision Records: Context → Decision → Alternatives → Consequences |
| Related | [architecture.md](architecture.md) · [database-design.md](database-design.md) · [api-specification.md](api-specification.md) |

An ADR records *why* a decision was made, so future-you (or an interviewer) can judge whether it still holds. ADRs are not edited after acceptance; if a decision changes, a new ADR **supersedes** the old one.

---

## Technology selection summary

| Area | Choice | Main reason | Main alternative considered |
|---|---|---|---|
| Architecture | Modular monolith | One developer, one deployable, clear internal boundaries | Microservices |
| Backend language/framework | Python 3.12 + FastAPI | Python AI/ML ecosystem; typed validation; automatic OpenAPI | Django REST Framework, Node/NestJS |
| Validation | Pydantic v2 | Native to FastAPI; same models produce OpenAPI | marshmallow |
| ORM | SQLAlchemy 2.0 (sync) | Industry standard, explicit SQL control | SQLModel, async SQLAlchemy |
| Migrations | Alembic | Standard with SQLAlchemy | hand-written SQL |
| Database | PostgreSQL 17 | Relational integrity, `NUMERIC`, `pg_trgm`, full-text, future `pgvector` | MySQL, MongoDB |
| Local DB runtime | Docker Desktop | Matches production, reproducible | Native Windows install |
| Python tooling | uv + Ruff | Fast, lock files, one tool for envs and deps | pip + venv, Poetry |
| Password hashing | Argon2id (argon2-cffi) | Memory-hard; current OWASP recommendation | bcrypt |
| Tokens | PyJWT access + opaque rotating refresh | Stateless API auth with revocable sessions | server sessions only |
| OCR | Tesseract + Pillow | Free, offline, mature | PaddleOCR, TrOCR, cloud OCR |
| Text understanding (MVP) | Rule-based parser | Deterministic, testable, free, baseline for V2 | LLM from day one |
| Search | PostgreSQL FTS + `pg_trgm` | No extra infrastructure | Elasticsearch/OpenSearch, Meilisearch |
| Frontend | Next.js + React + TypeScript + Tailwind | Industry standard, strong typing, free hosting | Vite + React SPA |
| UI components | shadcn/ui | Accessible Radix primitives; code is owned, not a dependency | MUI, Chakra |
| Server state | TanStack Query | Caching, retries, invalidation | SWR, hand-rolled `useEffect` |
| Forms | React Hook Form + Zod | Performant forms; schema validation | Formik + Yup |
| API contract | openapi-typescript | Generated types from backend schema | hand-written types |
| Tests | pytest · Vitest + RTL · Playwright | Standard per layer | Jest, Cypress |

---

## ADR-001 — Modular monolith

**Context.** One developer; MVP scope; no independent scaling needs yet.
**Decision.** One FastAPI backend process organised into capability modules with enforced layering; one Next.js frontend; one PostgreSQL database.
**Alternatives.** Microservices (independent deploys, polyglot) — rejected: network failure modes, distributed data, observability and DevOps overhead with no team-scaling benefit.
**Consequences.** + Simple local dev, single transaction scope, easy refactors. − Must keep module boundaries disciplined by convention and review. Extraction path exists (e.g. OCR worker) if a measured need appears.

## ADR-002 — Layered backend (API → service → repository, plus pure domain)

**Context.** Business rules (units, matching, budgets) must be testable without HTTP or DB; ownership checks must be impossible to forget.
**Decision.** Routers are thin; services hold use-cases and own transactions; repositories hold all queries and require `owner_id` for user data; `domain/` holds pure functions.
**Alternatives.** "Fat routers" calling the ORM directly — fewer files, but logic duplication and scattered authorization. Full hexagonal/clean architecture with ports for everything — too much ceremony for MVP.
**Consequences.** + Fast unit tests, single place for authorization. − More files; risk of "pass-through" services — acceptable, and avoided where a service adds nothing (YAGNI applies).

## ADR-003 — PostgreSQL 17, run locally with Docker Desktop

**Context.** Need relational integrity, exact decimals, text search, and a path to vector search; owner chose Docker Desktop.
**Decision.** PostgreSQL 17 in Docker Compose locally; managed PostgreSQL (e.g. Neon/Supabase) in production — free-tier limits to be verified in Sprint 8.
**Alternatives.** Native Windows install (simpler, but environment drift and harder reset); SQLite (no `pg_trgm`, different SQL semantics); MongoDB (weak fit for relational lists/items/offers and money integrity).
**Consequences.** + Same DB engine everywhere; easy reset (`docker compose down -v`). − Docker Desktop + WSL 2 setup on Windows; Docker Desktop licence terms must be respected (free for personal/education use — verify at install).

## ADR-004 — Synchronous SQLAlchemy 2.0 with psycopg 3

**Context.** FastAPI supports both sync and async. The learner is new to both ORMs and async Python; OCR work is CPU-bound.
**Decision.** Sync SQLAlchemy 2.0 (typed `Mapped[]` style) with psycopg 3; `def` endpoints run in FastAPI's thread pool.
**Alternatives.** Async SQLAlchemy + asyncpg — higher concurrency for I/O-bound loads, but subtler bugs (lazy loading errors, event-loop blocking) and harder debugging.
**Consequences.** + Simpler mental model, easier tests. − Thread-pool concurrency limits (default ~40 threads) — ample for MVP. Migration to async later is mechanical if load testing shows a need.

## ADR-005 — UUID primary keys

**Context.** IDs appear in URLs; sequential IDs leak counts and invite enumeration.
**Decision.** `uuid` PKs generated by the app (`uuid4`) for all tables.
**Alternatives.** `bigserial` (smaller, faster index locality); UUIDv7 (time-ordered — attractive; adopt when native generation is convenient in our stack).
**Consequences.** + Non-guessable, merge-friendly IDs. − 16 bytes vs 8; random insert locality — negligible at our scale. Ownership is still enforced by queries, not by ID secrecy.

## ADR-006 — Money as `NUMERIC(12,2)` + `currency CHAR(3)`, default INR

**Context.** Prices, totals and budgets must be exact.
**Decision.** `NUMERIC(12,2)` in DB, `Decimal` in Python, strings in JSON; `currency` column (ISO 4217) defaulting to `INR`; MVP rejects non-INR. Rounding (`ROUND_HALF_UP`, 2 dp) only at presentation boundaries.
**Alternatives.** `float` (inexact — rejected); integer paise (exact and fast, but every display/input needs conversion and it is easy to forget); PostgreSQL `money` type (locale-dependent — rejected).
**Consequences.** + Exact arithmetic, multi-currency-ready schema. − Frontend must never do arithmetic on money (server computes all totals).

## ADR-007 — Normalized quantities and unit dimensions

**Context.** Comparing "1 kg" with "2 × 500 g" or "500 ml" requires a common basis; mass and volume cannot be compared without density.
**Decision.** Store quantity + canonical unit + `unit_dimension` (`mass`/`volume`/`count`) + `base_quantity` (g/ml/pieces), on both products and list items. Conversions only within a dimension; incompatible comparisons are refused; unknown units rejected.
**Alternatives.** Store only display strings and parse on the fly (repeated, error-prone); a units library such as `pint` (powerful but a dependency for ~10 units we can table ourselves).
**Consequences.** + Correct unit prices, packs-needed and matching gates. − Must keep `base_quantity` consistent with quantity/unit (computed in one domain function; tested; validated in seed loader).

## ADR-008 — Auth: Argon2id, short-lived JWT access token, rotating hashed refresh token

**Context.** Need secure login for a browser SPA-style app with real logout.
**Decision.** Argon2id password hashes. Access token: JWT HS256, 15 min, held in memory by the frontend. Refresh token: 256-bit opaque random value in an `HttpOnly` cookie, stored as SHA-256 hash in `refresh_tokens`, rotated on every use, family revoked on reuse.
**Alternatives.** Server-side sessions only (simplest and very secure; every request hits the session store — viable, but JWT access + refresh is the industry pattern worth learning); long-lived JWT in `localStorage` (XSS-exfiltratable — rejected); bcrypt (acceptable, but not memory-hard and has a 72-byte input limit).
**Consequences.** + Revocable sessions, stolen refresh tokens detectable. − More moving parts; access tokens cannot be revoked before expiry (bounded to 15 min).

## ADR-009 — Same-origin API via Next.js rewrites

**Context.** Cross-site cookies (frontend and backend on different domains) require `SameSite=None` and separate CSRF protection.
**Decision.** Browser calls `/api/v1/*` on the frontend origin; Next.js rewrites to the backend. Refresh cookie is `SameSite=Strict`, path-scoped to `/api/v1/auth`, plus an `Origin` header check.
**Alternatives.** Direct cross-origin calls with CORS + `SameSite=None` + CSRF tokens; a custom domain with shared parent (needs a paid domain).
**Consequences.** + Strong CSRF posture with no extra token plumbing; CORS largely unnecessary. − One extra proxy hop; upload size and timeouts must be allowed by the rewrite/proxy path (verify on the hosting platform in Sprint 8).

## ADR-010 — Search with PostgreSQL full-text + `pg_trgm`

**Context.** Need typo-tolerant search over hundreds of products; no budget for extra infrastructure.
**Decision.** `tsvector` (`simple` configuration) with GIN index for token search; `pg_trgm` GIN index on `normalized_name` for fuzzy similarity; combined ranking.
**Alternatives.** Elasticsearch/OpenSearch, Meilisearch, Typesense — better relevance tooling, but another service to run, sync and secure.
**Consequences.** + Zero extra infra, transactional consistency with the catalogue, same DB later hosts `pgvector`. − Fewer relevance features (synonyms, facets) — sufficient for MVP; revisit if catalogue grows to large scale.

## ADR-011 — Deterministic rule-based parser in MVP; LLM later behind an interface

**Context.** Need to turn "Aashirvaad atta 5kg, Tata salt 1kg" into structured items. LLMs do this well but cost money, add latency, can hallucinate, and are hard to test deterministically.
**Decision.** `RuleBasedParser` (`rules-v1`): splitting, regex for quantities/units, brand lexicon, category keywords, explicit warnings. Behind a `ShoppingTextParser` protocol.
**Alternatives.** LLM parsing from day one (better on messy input; requires paid API or heavy local model, and owner approval for costs).
**Consequences.** + Free, fast, fully testable, produces a **measured baseline** (labelled set from Sprint 4) that any V2 LLM parser must beat. − Weaker on unusual phrasing; mitigated by the review/correction step.

## ADR-012 — Provider abstraction, seeded demo catalogue, fictional demo providers, `data_source` labelling

**Context.** No verified, permitted live data source for MVP (see architecture §9). The product must never present invented prices as real.
**Decision.** `ProductProvider` interface; MVP implements only `SeedCatalogProvider`. Seeded providers are **fictional** (`is_fictional = true`, `integration_status = 'demo'`). Every product and offer carries `data_source` (`seed`/`live`); API responses carry `contains_demo_prices`; UI shows a demo badge on every price and total. Real product brands are used for realism; their prices are illustrative.
**Alternatives.** Seed offers under real platform names (misleading — rejected); scraping or third-party scraping APIs (violates project rules — rejected).
**Consequences.** + Honest demo; integrations can be added without schema changes. − The demo cannot answer "where is this cheapest *today*" — stated plainly in README and UI.

## ADR-013 — OCR with Tesseract + Pillow preprocessing; no image storage; mandatory review

**Context.** Free, offline OCR is required. Tesseract is designed for printed text; handwriting accuracy is poor.
**Decision.** Tesseract via `pytesseract`; Pillow-only preprocessing (EXIF transpose, grayscale, autocontrast, scale, threshold) versioned as a pipeline ID; raw text and parser output stored in `ocr_extractions`; images processed in memory and discarded; user must review before saving. Handwriting is documented as best-effort.
**Alternatives.** OpenCV for deskew/denoise (heavy dependency — add only if measured accuracy gain justifies it); PaddleOCR / TrOCR (better handwriting potential, heavier models — V2 candidates behind `OcrEngine`); cloud OCR / vision LLMs (paid, privacy implications — require approval).
**Consequences.** + Free, private, debuggable; the correction diff becomes a labelled dataset. − Mediocre results on handwriting by design; Tesseract is a native binary to install (local + Docker image).
**Amendment (Sprint 5).** Tesseract is called **directly as a subprocess** (`tesseract stdin stdout -l <langs> --psm 6 tsv`: an argv list, no shell, 30 s timeout) instead of through `pytesseract`, because `pytesseract` writes every image to a temporary file and NFR-SEC-08 requires images never to touch disk. The TSV output gives per-word confidences without inventing values. For the same reason uploads are read into memory with a streaming size cap instead of FastAPI's `UploadFile` (which spools uploads over 1 MB to disk). Net dependency change: no `pytesseract`; `python-multipart` for in-memory multipart parsing.

## ADR-014 — Explainable, versioned rule-based matching (`rules-v1`)

**Context.** Users must trust why a product was suggested; future algorithms must be comparable.
**Decision.** Weighted signals (name 0.40, brand 0.25, quantity 0.20, category 0.15) with a unit-dimension gate; weights re-normalised over available signals; `exact` only when all stated requirements are met; reasons stored as structured JSONB; every match row carries `algorithm_version`. Scoring is a pure domain function; thresholds tuned against a labelled evaluation set.
**Alternatives.** Single similarity score (not explainable); ML ranking model (needs training data we don't have yet).
**Consequences.** + Transparent, testable, comparable across versions. − Hand-tuned weights; may overfit a small evaluation set — mitigated by keeping a held-out subset.
**Sprint 6 outcome.** Implemented as specified plus two tunings (alternative needs name similarity ≥ 0.50; unit-gated best candidate → `all_incompatible_dimension`). Measured top-1 exact accuracy 95.7 % on 70 labelled lines ([matching-evaluation.md](matching-evaluation.md)). No held-out subset exists yet — create one before further tuning.

## ADR-015 — Frontend stack: Next.js App Router, TanStack Query, React Hook Form + Zod, shadcn/ui

**Context.** Need a modern, accessible, responsive UI with strong typing and good learning value.
**Decision.** Next.js App Router + TypeScript (strict) + Tailwind; shadcn/ui components copied into the repo; TanStack Query for server state; React Hook Form + Zod for forms that have non-trivial validation (auth, item editor, OCR review). Simple toggles/buttons don't use form libraries.
**Alternatives.** Vite SPA (simpler, but no rewrites/SSR for landing page); MUI/Chakra (runtime dependency, heavier theming); Redux (unneeded — server state lives in TanStack Query, local state in React).
**Consequences.** + Industry-relevant stack, accessible primitives. − Several concepts to learn at once in Sprint 3 — introduced one at a time.

## ADR-016 — Frontend types generated from FastAPI's OpenAPI schema

**Context.** Hand-written frontend types drift from backend schemas.
**Decision.** `openapi-typescript` generates `src/types/api.generated.ts`; a small hand-written fetch wrapper uses these types. Regeneration is a script; generated file is committed and never edited manually; CI can check it is up to date.
**Alternatives.** Hand-written types; full generated clients (heavier, more magic); `openapi-fetch` (small and good — may adopt if the wrapper grows).
**Consequences.** + Compile-time detection of contract changes. − Backend schema naming quality directly affects frontend ergonomics (use explicit Pydantic model names).

## ADR-017 — uv for Python project management; Ruff for lint/format

**Context.** Need reproducible Python environments on Windows and CI.
**Decision.** `uv` manages the virtualenv, dependencies and `uv.lock`; Ruff for linting and formatting.
**Alternatives.** pip + venv + requirements.txt (no lock by default); Poetry (slower, heavier); black + flake8 + isort (three tools vs one).
**Consequences.** + Fast installs, single lock file, simple CI. − Newer tool; team members must install uv.

## ADR-018 — Authentication in Sprint 2 (moved from Sprint 6)

**Context.** Every list/item/OCR/match endpoint depends on knowing the current user.
**Decision.** Build auth immediately after the backend foundation; all later features are built with ownership checks and authorization tests from the start.
**Alternatives.** Auth last (original plan) — features first, but retrofitting ownership is a classic source of IDOR bugs and rework.
**Consequences.** + Security designed in, test helpers reused everywhere. − Visible user features arrive one sprint later.

## ADR-019 — REST conventions

**Context.** Consistent, predictable API.
**Decision.** Versioned base path `/api/v1`; plural nouns; `PATCH` for partial updates; `GET` with query params for search; resources over verbs (`/ocr/extractions`); `POST` for computations with structured input (`/compare`, `/match`); non-owned resources → `404`; single error envelope; money/quantities as strings; offset pagination.
**Alternatives.** `PUT` everywhere (forces full replacement); `POST /search` (not cacheable); cursor pagination (better for large/infinite feeds — unnecessary now).
**Consequences.** + Predictable client code. − `POST /compare` is a read-like operation using `POST` — documented trade-off for structured filters. *(Sprint 7: comparison shipped as `GET /lists/{id}/comparison` with a query parameter, since the structured filters were not built; see ADR-023.)*

## ADR-020 — In-process rate limiting for MVP

**Context.** Need to slow brute-force login and OCR abuse; single backend instance (assumption A5); minimise dependencies.
**Decision.** Small in-process fixed-window limiter (per IP, and per user for OCR) implemented in `core/rate_limit.py`, exposed as FastAPI dependencies.
**Alternatives.** `slowapi` (adds a dependency, similar capability); Redis-backed limiter (correct across instances — needed only when scaling out); platform/edge rate limiting.
**Consequences.** + No new dependency; good learning exercise. − Limits reset on restart and are per-instance; must move to a shared store before running multiple instances.

## ADR-021 — Tests run against real PostgreSQL

**Context.** Search (`pg_trgm`, full-text), constraints and `NULLS NOT DISTINCT` are PostgreSQL-specific.
**Decision.** Integration tests use a dedicated `shopwise_test` database (Docker locally, service container in CI); each test runs in a transaction rolled back afterwards; pure domain tests need no DB.
**Alternatives.** SQLite in-memory (fast but behaves differently — false confidence); Testcontainers (nice isolation, extra dependency).
**Consequences.** + Tests exercise the real behaviour. − Tests need Docker running.

## ADR-022 — Price history deferred to V3

**Context.** Seeded prices do not change; history adds no value until live data exists.
**Decision.** `product_offers` holds the current offer only (`UNIQUE(product_id, provider_id)`, `fetched_at`). `offer_price_history` (append-only) is designed but not created until V3.
**Alternatives.** Create history now (unused table, extra writes and tests).
**Consequences.** + Smaller MVP. − Adding history later requires a migration and a refresh job — already planned.

## ADR-023 — Comparison computed on read, as pure rules; baskets are estimates

**Context.** Sprint 7 needs per-item offer comparison, single-shop baskets, a mixed-shop cheapest combination and budget status, all of which change whenever items, matches, selections or prices change.
**Decision.** Compute everything on each `GET` from the stored items, matches and offers (6 queries, independent of list length) with a pure `app/domain/comparison.py` that reuses the Sprint 1 money/units functions. Store nothing derived. Only exact and manual matches are eligible by default; a valid user selection always wins; unbuyable selections are reported, never changed. A partial basket is never "cheapest complete". Incomplete estimates are never "within budget". Totals are labelled as estimated product cost excluding delivery and checkout fees. Budget reuses `shopping_lists.budget` with a `PUT /lists/{id}/budget` resource (no migration).
**Alternatives.** Materialised totals updated on every change (invalidation bugs, stale data); an optimiser over pack combinations and delivery fees (no fee data exists; V4).
**Consequences.** + Always consistent with current data, easy to test (47 pure unit tests), no new tables. − Recomputed on every request (66 ms p95 for 20 items, measured); per-item greedy choice, so not a true checkout optimum.

---

## Assumptions and uncertainties register

| # | Item | Type | Status / action |
|---|---|---|---|
| U1 | Amazon PA-API 5.0 deprecated in favour of the Creators API; India availability and eligibility for this project | External, **unverified** | Re-check official docs before V3 (architecture §9) |
| U2 | Flipkart Affiliate API current status, approval process, ToS on price display/caching | External, **unverified** | Re-check before V3 |
| U3 | No official public APIs for Blinkit, Zepto, Swiggy Instamart; Myntra not yet researched | External, **unverified (none found)** | Re-check before V3; no scraping regardless |
| U4 | Free-tier limits of Vercel / Render / Koyeb / Fly.io / Neon / Supabase | External, changes often | Verify in Sprint 8 |
| U5 | Docker Desktop licence terms for personal/education use | External | Verify at install (Sprint 1) |
| U6 | Tesseract handwriting accuracy on real user photos | Technical | Measured in Sprint 5; documented honestly |
| U7 | Matching thresholds (0.60 / 0.75 / 0.40) and weights | Technical | Tuned in Sprint 6 against a labelled set |
| U8 | Single backend instance is sufficient | Assumption A5 | Revisit if deploying multiple instances (ADR-020) |
