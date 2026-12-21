# ShopWise AI

> An intelligent shopping assistant: turn a typed or photographed shopping list into matched products, compare offers by **unit price**, see clearly-labelled **alternatives**, and stay within a **budget**.

**Status:** Deployed MVP with authentication, persistent shopping lists, rule-based parsing and matching, OCR with a review step, a seeded demo catalogue, price comparisons, budgets and the Smart Basket Planner. GitHub CI and production smoke tests passed for the [planner release](https://github.com/nandiniK7/shopwise-ai/pull/4). Public signup, item persistence, product matching, saved offers and planner behavior were verified; live photo upload still needs an end-to-end check.

**[Try the live demo →](https://shopwise-ai-two.vercel.app)** — create a free account, add a shopping list, and open Compare prices to explore the Smart Basket Planner.

| Deployment layer | Platform |
|---|---|
| Frontend | Vercel (Hobby) |
| Backend API | Render (Free) |
| PostgreSQL | Neon (Free) |

The deployed catalogue uses fictional shops and illustrative prices. The free-tier backend may take a moment to wake up.

---

## What it does (MVP)

1. **Create shopping lists**: type items, paste free text, or upload a photo of a list.
2. **Extract text with OCR** (Tesseract): the original OCR text is always kept, and you review and correct every item before saving. Handwriting recognition is best-effort only.
3. **Parse items** into name, brand, quantity and unit, using deterministic rules.
4. **Match items to products** in a catalogue, with explainable reasons (name, brand, category, quantity, unit) and a clear split between **exact matches** and **alternatives**.
5. **Compare offers by normalized unit price** (₹/kg, ₹/litre, ₹/piece). Products measured in different ways (for example, by weight and by volume) are never compared with each other.
6. **Track a budget**: total cost, remaining budget, cost per item, and possible savings.
7. **Plan a smart basket**: enter estimated delivery fees, limit the number of checkouts, optionally keep your chosen offers, and find the lowest complete estimated basket cost.
8. **Open product pages** when provider links are available. ShopWise never touches third-party carts or checkout.

### ⚠️ Demo data notice

The MVP uses a **seeded demo catalogue**. Its providers are fictional (for example, "DemoMart"), and its prices are illustrative, **not real quotes**. Every price and total is labelled as demo data. No live shopping-platform integration exists yet. See [architecture §9](docs/architecture.md#9-third-party-integration-feasibility) for what has been researched and what remains unverified.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Hook Form + Zod |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (sync), Alembic, uv, Ruff |
| Database | PostgreSQL 17 with `pg_trgm` (run in Docker Desktop for local development) |
| OCR | Tesseract with Pillow preprocessing |
| Auth | Argon2id, short-lived JWT access tokens, and rotating refresh tokens stored as hashes in an HttpOnly cookie |
| Testing | pytest, Vitest, React Testing Library, Playwright |

Architecture: a **modular monolith**. The backend is layered (API → services → repositories, plus a pure `domain/` layer), and the parts most likely to change (OCR engine, text parser, matching algorithm, product providers) sit behind small interfaces.

## Documentation

| Document | Contents |
|---|---|
| [Product requirements](docs/product-requirements.md) | Vision, scope, functional and non-functional requirements, data policy, assumptions |
| [Architecture](docs/architecture.md) | System design, diagrams, domain logic (units, matching, budget), security, integration feasibility, repository structure |
| [Database design](docs/database-design.md) | ER diagram, tables, constraints, indexes, cascades |
| [API specification](docs/api-specification.md) | Versioned REST API: endpoints, schemas, errors |
| [Development roadmap](docs/development-roadmap.md) | Sprints 0–8, setup requirements, Definition of Done |
| [Technical decisions](docs/technical-decisions.md) | ADR-001 to ADR-022, technology justification, uncertainties |

## Repository layout

```text
shopwise-ai/
├── backend/     FastAPI app (api, core, db, models, schemas, repositories,
│                services, domain, ocr, parsing, providers), seed data, tests
├── frontend/    Next.js app (app routes, components, hooks, lib, types), e2e tests
├── docs/        Planning and design documents
├── docker/      Deployment and container configuration
└── bruno/       API request collections
```

## Local development prerequisites

- Git, Python 3.12, Node.js 24
- [uv](https://docs.astral.sh/uv/)
- Docker Desktop (with WSL 2 on Windows)
- Tesseract OCR (needed from Sprint 5)

Copy `.env.example` to `.env` and fill in local values. **Never commit `.env`.**

## Run locally

```bash
docker compose up -d db                              # PostgreSQL 17 (+ shopwise_test)
cd backend
python -m uv sync
python -m uv run python -m alembic upgrade head
python -m uv run python -m app.maintenance seed-catalogue   # DEMO catalogue; idempotent
python -m uv run python -m app --reload              # API on http://127.0.0.1:8000
# second terminal
cd frontend
cp .env.example .env.local                           # first time only
npm install
npm run dev                                          # open http://localhost:3000
```

### OCR (Tesseract)

Scanning needs the Tesseract 5 binary; everything else works without it (OCR answers
`503` and `/api/v1/health` reports `"ocr_engine": "unavailable"`). On Windows, install the
official build linked from the Tesseract project (UB Mannheim), from an elevated terminal:

```powershell
winget install --id UB-Mannheim.TesseractOCR --exact
# then either add C:\Program Files\Tesseract-OCR to PATH, or set in .env:
# TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
tesseract --version      # expect 5.x
tesseract --list-langs   # expect "eng"
```

Restart the backend afterwards; then measure accuracy with
`python -m uv run python -m tests.fixtures.ocr.evaluate` (writes `docs/ocr-accuracy.md`).

Use `python -m app` (not plain `uvicorn`) so uvicorn does not trust `X-Forwarded-For`
from the Next.js proxy. Database URLs use `127.0.0.1`, not `localhost` (on Windows
`localhost` resolves to IPv6 first and can stall). See [backend/README.md](backend/README.md)
and [frontend/README.md](frontend/README.md) for tests and checks.

### Demo catalogue and matching

`seed-catalogue` loads 181 demo products and 470 offers from three **fictional** shops
(see [backend/seed/README.md](backend/seed/README.md)); re-running it changes nothing.
Search at `/products`; in a list, **Find products** runs `rules-v1` matching and each item
shows its best match, a "Why this match?" breakdown, alternatives, and the offer you
choose. Measured accuracy: [docs/matching-evaluation.md](docs/matching-evaluation.md).

### Price comparison and budget

On a list, **Compare prices** (`/lists/<id>/compare`) shows, for every item, the cheapest
valid offer with packs needed, purchased and left-over quantity, unit price and total, plus
all alternatives; each demo shop's basket (complete / partial / unavailable); the cheapest
combination across shops; and your budget (within / near / over / incomplete). Your own
offer choices are never overwritten. The standard comparison totals are **estimated product cost from demo
prices** and exclude delivery and checkout fees; the separate Smart Basket Planner can include assumed delivery fees. Rules and measurements:
[docs/comparison-evaluation.md](docs/comparison-evaluation.md).

### Smart Basket Planner

In **Compare prices**, the planner computes a minimum-cost complete basket over eligible offers and up to ten shops, including nonnegative, user-entered delivery fees and an optional maximum-checkouts constraint. Valid selected offers are preserved by default. It calculates exact monetary amounts in integer paise and displays the estimated total and budget impact. The result is a read-only scenario: it does not change saved offers, place orders, account for promotions, taxes or minimum-order rules, or fetch real retailer fees.

For example, if a demo rice offer costs ₹108 at DemoMart and another costs ₹109 at SampleBazaar, entering a ₹10 delivery fee for DemoMart can make the ₹109 choice cheaper overall. The planner passed 12 algorithm tests (including 100 reference-oracle scenarios) and 3 UI interaction tests, and the fee/selection behavior was verified on the public deployment.

**Release evidence:** [PR #4](https://github.com/nandiniK7/shopwise-ai/pull/4) · [Main CI](https://github.com/nandiniK7/shopwise-ai/actions/runs/50737233303) · [Production smoke](https://github.com/nandiniK7/shopwise-ai/actions/runs/50737233281)

## Roadmap

| Version | Focus |
|---|---|
| **V1 (deployed MVP)** | Lists, OCR with a correction step (live upload verification pending), rule-based parsing and matching, unit-price comparison, budget and delivery-fee-aware basket optimization |
| V2 (planned) | Improve mobile navigation and session reliability; language-model-assisted parsing, embeddings and `pgvector` semantic matching, recommendations |
| V3 (planned) | Authorized official provider integrations, price history and alerts |
| V4 (planned) | Advanced budget optimization, intelligent substitutions, an agentic shopping assistant |

## Principles

- Demo data is always labelled. No invented "live" prices, and no integration is claimed unless it is verified.
- Every match explains its reasoning.
- Money and quantities use exact decimal arithmetic.
- Users can access only their own data.
