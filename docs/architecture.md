# ShopWise AI — System Architecture

| Field | Value |
|---|---|
| Status | Draft v1.0 — awaiting review |
| Last updated | 2026-11-15 |
| Scope | MVP (V1), with extension points for V2–V4 |
| Decisions referenced | ADR-001 … ADR-022 in [technical-decisions.md](technical-decisions.md) |

---

## 1. Goals and constraints

**Architectural goals**

1. **Correctness first** — exact money and unit arithmetic, strict ownership checks.
2. **Learnability** — a clear layering a single developer can hold in their head.
3. **Replaceability** — the parts most likely to change (OCR engine, text parser, matching algorithm, product data provider) sit behind small interfaces.
4. **Honesty** — data provenance (`seed` vs `live`) is a first-class concept from the database to the UI.

**Constraints**

- One developer, free/open-source tooling, Windows development machine.
- No live provider APIs in MVP (see §9).
- Avoid infrastructure that the MVP does not need (no queues, caches, search clusters, or microservices).

---

## 2. Architectural style: modular monolith (ADR-001)

The system is **one Next.js frontend** and **one FastAPI backend process** backed by **one PostgreSQL database**. Inside the backend, code is organised into **modules by capability** (auth, lists, OCR, parsing, catalogue, matching, comparison) and **layers by responsibility** (API → service → repository).

Why not microservices? Microservices solve organisational scaling (many teams deploying independently) at the cost of network calls, distributed transactions, and operational overhead. We have one developer and one deployable — a monolith with strict internal boundaries gives the same separation of concerns at a fraction of the complexity, and a well-bounded module can be extracted later if a real need (e.g. CPU-heavy OCR scaling separately) appears.

---

## 3. System overview

### 3.1 Context diagram

```mermaid
flowchart LR
    U([Shopper - browser]) -->|HTTPS| FE[ShopWise Frontend<br/>Next.js]
    FE -->|"/api/v1/* (same-origin rewrite)"| BE[ShopWise Backend<br/>FastAPI]
    BE --> DB[(PostgreSQL 17<br/>pg_trgm)]
    BE --> TS[[Tesseract OCR<br/>local binary]]
    U -.->|opens product page| EXT[Provider websites]
    BE -. "V3: official APIs only, after verification" .-> PAPI[Provider APIs]
```

### 3.2 Container / component diagram

```mermaid
flowchart TB
    subgraph Browser
        UI[React pages and components]
        RQ[TanStack Query cache]
        AC[Typed API client<br/>generated OpenAPI types]
        UI --> RQ --> AC
    end

    subgraph Backend["FastAPI backend (single process)"]
        direction TB
        R[API routers - /api/v1]
        DEP[Dependencies<br/>auth, DB session, rate limit]
        subgraph Services
            S_AUTH[AuthService]
            S_LIST[ListService]
            S_OCR[OcrService]
            S_PARSE[ShoppingTextParser]
            S_CAT[CatalogueService]
            S_MATCH[MatchingService]
            S_CMP[ComparisonService]
        end
        subgraph Domain["domain/ (pure functions, no I/O)"]
            UNITS[units]
            MONEY[money]
            SCORE[match scoring]
        end
        subgraph Adapters
            REPO[Repositories - SQLAlchemy]
            OCRE[OcrEngine: TesseractEngine]
            PROV[ProductProvider: SeedCatalogProvider]
        end
        R --> DEP --> Services
        Services --> Domain
        Services --> REPO
        S_OCR --> OCRE
        S_CAT --> PROV
    end

    AC -->|JSON over HTTPS| R
    REPO --> PG[(PostgreSQL)]
    OCRE --> TES[[tesseract.exe]]
    PROV --> REPO
```

---

## 4. Backend architecture

### 4.1 Layers and their rules (ADR-002)

| Layer | Folder | Responsibility | May depend on | Must NOT |
|---|---|---|---|---|
| **API** | `app/api/` | HTTP: routing, request/response schemas, status codes, auth dependency | services, schemas | contain business rules or SQL |
| **Schemas** | `app/schemas/` | Pydantic models for request/response validation (the API contract) | — | import ORM models |
| **Services** | `app/services/` | Use-cases and business rules; transaction boundaries | domain, repositories, adapters | know about HTTP (`Request`, status codes) |
| **Domain** | `app/domain/` | Pure logic: unit conversion, money, match scoring | standard library only | perform I/O |
| **Repositories** | `app/repositories/` | All database queries; **ownership scoping** | models, db session | contain business decisions |
| **Models** | `app/models/` | SQLAlchemy ORM table mappings | db base | — |
| **Adapters** | `app/ocr/`, `app/providers/` | Talk to external things (Tesseract, provider data) behind interfaces | domain | leak vendor types to services |
| **Core** | `app/core/` | Config, security primitives, logging, rate limiting, error types | — | — |

**Why a `domain/` layer?** The most bug-prone logic in this product — unit conversion, unit price, packs needed, match scoring — is pure computation. Keeping it free of database and HTTP code makes it trivial to unit-test exhaustively (hundreds of cases in milliseconds).

**Why repositories?** They give one place where *every* query on user-owned data includes `user_id`. A service cannot "forget" an ownership check, because the repository method signature requires the owner (e.g. `get_list(list_id, owner_id)`).

### 4.2 Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant MW as Middleware<br/>(request ID, CORS, logging)
    participant R as Router
    participant D as Dependencies
    participant S as Service
    participant RP as Repository
    participant DB as PostgreSQL

    C->>MW: PATCH /api/v1/lists/{id}
    MW->>R: request + X-Request-ID
    R->>D: get_current_user(), get_db()
    D-->>R: user, session
    R->>R: validate body (Pydantic)
    R->>S: update_list(user.id, list_id, changes)
    S->>RP: get_list(list_id, owner_id=user.id)
    RP->>DB: SELECT ... WHERE id=:id AND user_id=:uid
    DB-->>RP: row / none
    alt not found or not owned
        S-->>R: raise NotFoundError
        R-->>C: 404 error envelope
    else owned
        S->>RP: save changes
        S->>S: commit transaction
        S-->>R: list
        R-->>C: 200 ShoppingListResponse
    end
```

### 4.3 Transactions and sessions

- One SQLAlchemy `Session` per request, provided by a FastAPI dependency and closed in `finally`.
- **Services own the transaction** (`commit` on success; rollback on exception). Repositories never commit.
- Synchronous SQLAlchemy 2.0 (ADR-004): FastAPI runs `def` endpoints in a thread pool, which is adequate for MVP load and much easier to learn and debug than async sessions.

### 4.4 Modules

| Module | Service | Key responsibilities |
|---|---|---|
| auth | `AuthService` | Register, login, token issue/rotation/revocation, password hashing |
| lists | `ListService` | Lists & items CRUD, budget, ordering, selection of offers |
| ocr | `OcrService` + `OcrEngine` | Validate upload, preprocess, run engine, persist `ocr_extractions`, call parser |
| parsing | `ShoppingTextParser` (`RuleBasedParser`) | Split text into lines/items, extract quantity/unit/brand, infer category, emit warnings |
| catalogue | `CatalogueService` + `ProductProvider` | Search, product detail, offers, seeding |
| matching | `MatchingService` | Candidate retrieval, scoring, classification, persistence of matches |
| comparison | `ComparisonService` | Per-item offer comparison, unit prices, packs, budget summary |

### 4.5 Interfaces that make the system evolvable

```python
# Illustrative signatures only — not implementation.
class OcrEngine(Protocol):
    name: str
    version: str
    def extract(self, image: PreprocessedImage, languages: str, timeout_s: int) -> OcrResult: ...

class ShoppingTextParser(Protocol):
    version: str                      # e.g. "rules-v1"
    def parse(self, text: str) -> ParseResult: ...   # items + warnings

class ProductProvider(Protocol):
    code: str                         # e.g. "seed"
    data_source: DataSource           # "seed" | "live"
    def search(self, query: ProviderQuery) -> list[ProviderOffer]: ...

class MatchingAlgorithm(Protocol):
    version: str                      # e.g. "rules-v1"
    def score(self, item: ItemRequirement, candidate: ProductCandidate) -> MatchEvaluation: ...
```

V2 adds `LlmParser` and `SemanticMatcher` (pgvector) as new implementations; V3 adds real `ProductProvider`s. Routers and the database schema do not need to change.

---

## 5. Frontend architecture (ADR-015, ADR-016)

### 5.1 Structure

| Concern | Approach |
|---|---|
| Framework | Next.js (App Router) + React + TypeScript (strict) |
| Styling | Tailwind CSS; **shadcn/ui** components copied into `src/components/ui` (we own the code; no runtime UI library lock-in) |
| Server state | **TanStack Query** — caching, loading/error states, invalidation after mutations |
| Forms | **React Hook Form + Zod** — used for auth forms, item editor, OCR review table |
| API types | `openapi-typescript` generates `src/types/api.generated.ts` from FastAPI's `/openapi.json` |
| API client | Small hand-written `fetch` wrapper in `src/lib/api/` using the generated types; attaches the access token; on `401` calls `/auth/refresh` once and retries |
| Auth state | Access token held **in memory** (React context) — not `localStorage` (XSS-readable). Refresh token is an `HttpOnly` cookie the JS cannot read. |
| Rendering | Authenticated app pages are client components (data is per-user and interactive). Marketing/landing page can be static. |

### 5.2 Routes (planned)

| Route | Purpose |
|---|---|
| `/` | Landing page |
| `/login`, `/register` | Auth (route group `(auth)`) |
| `/lists` | User's lists |
| `/lists/[listId]` | List editor: items, add item, paste text, upload image |
| `/lists/[listId]/scan` | OCR upload + review/correct workflow |
| `/lists/[listId]/compare` | Comparison + budget summary |
| `/products` | Catalogue search with filters |
| `/products/[productId]` | Product detail + offers |

### 5.3 Same-origin API (ADR-009)

The browser talks only to the Next.js origin. `next.config` **rewrites** `/api/v1/*` to the FastAPI backend. Consequences:

- The refresh cookie can be `SameSite=Strict`, which blocks cross-site request forgery on `/auth/refresh` and `/auth/logout` without a separate CSRF-token mechanism.
- No CORS is needed in production for browser traffic (CORS remains configured with an explicit allow-list for local tools and as defence in depth).

---

## 6. Key flows

### 6.1 OCR → review → save

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant FE as Frontend
    participant API as OCR router
    participant OS as OcrService
    participant TE as TesseractEngine
    participant P as RuleBasedParser
    participant DB as PostgreSQL

    User->>FE: choose image
    FE->>FE: client-side checks (type, ≤ 5 MB)
    FE->>API: POST /api/v1/ocr/extractions (multipart)
    API->>OS: extract(user_id, upload)
    OS->>OS: read ≤ 5 MB, decode with Pillow,<br/>verify format & pixel count
    OS->>OS: preprocess (grayscale, autocontrast,<br/>upscale small images, binarize)
    OS->>TE: extract(image, "eng", timeout=30s)
    TE-->>OS: raw text, per-line text + confidence
    OS->>P: parse(raw_text)
    P-->>OS: item suggestions + warnings
    OS->>DB: INSERT ocr_extractions (raw_text, parsed_items, versions)
    OS-->>API: extraction
    API-->>FE: 201 {raw_text, lines, suggestions, warnings}
    FE->>User: editable review table + "check results" notice
    User->>FE: correct rows, delete noise, confirm
    FE->>API: POST /api/v1/lists/{id}/items/bulk<br/>(source=ocr, ocr_extraction_id)
    API->>DB: INSERT items (raw_text = original OCR line)
    API-->>FE: 201 items
```

The image bytes exist only in memory for the duration of the request (NFR-SEC-08). The original OCR text is preserved twice: whole-document in `ocr_extractions.raw_text`, and per-line in each item's `raw_text`.

### 6.2 Authentication with refresh rotation

```mermaid
sequenceDiagram
    autonumber
    participant FE as Frontend
    participant A as Auth router
    participant DB as refresh_tokens

    FE->>A: POST /auth/login {email, password}
    A->>A: Argon2id verify (constant work even if user missing)
    A->>DB: INSERT hash(token), family_id, expires_at
    A-->>FE: 200 {access_token} + Set-Cookie refresh (HttpOnly, Secure, SameSite=Strict)
    Note over FE: access token kept in memory (15 min)
    FE->>A: any API call → 401 (expired)
    FE->>A: POST /auth/refresh (cookie)
    A->>DB: find by hash(token)
    alt valid & not revoked
        A->>DB: revoke old, INSERT new (same family)
        A-->>FE: 200 {access_token} + new cookie
    else already revoked (reuse = likely theft)
        A->>DB: revoke entire family
        A-->>FE: 401 + clear cookie
    end
```

### 6.3 Matching a list

```mermaid
flowchart TD
    A[Item: name, brand?, qty?, unit?] --> B[Normalize: lower-case, strip,<br/>unit → dimension + base qty,<br/>infer category from keywords]
    B --> C[Retrieve ≤ 50 candidates<br/>pg_trgm similarity OR full-text]
    C --> D{Unit dimension<br/>compatible?}
    D -->|No| X[Discard candidate<br/>reason: incompatible_dimension]
    D -->|Yes / unknown| E[Score signals:<br/>name, brand, category, quantity]
    E --> F[Weighted score over known signals]
    F --> G{Meets all stated<br/>requirements?}
    G -->|Yes| H[exact]
    G -->|No, score ≥ 0.40| I[alternative]
    G -->|No, score < 0.40| X2[Drop]
    H --> J[Rank, keep top 3 exact + 5 alternatives,<br/>store with reasons + algorithm_version]
    I --> J
    J --> K{Any results?}
    K -->|No| U[Item reported unmatched with reason]
```

---

## 7. Domain logic specification

### 7.1 Quantity and unit normalization (ADR-007)

Every quantity is stored three ways: the user-facing **quantity + unit** (`5`, `kg`), its **dimension** (`mass`), and its **base quantity** in the dimension's base unit (`5000` g).

| Dimension | Base unit | Canonical units (factor to base) | Accepted aliases (case-insensitive) |
|---|---|---|---|
| `mass` | gram (g) | `mg` 0.001 · `g` 1 · `kg` 1000 | gm, gms, gram, grams, gr · kgs, kilo, kilos, kilogram, kilograms |
| `volume` | millilitre (ml) | `ml` 1 · `l` 1000 | millilitre(s), milliliter(s) · ltr, lt, litre(s), liter(s) |
| `count` | piece | `pc` 1 · `dozen` 12 | pcs, piece, pieces, nos, no, unit, units, pack, packs · dz |

Rules:

- `base_quantity = quantity × factor × pack_count` using `Decimal`.
- Unknown units are rejected at the API (`422`) and flagged as a warning by the parser (never silently guessed).
- Imperial units (lb, oz) are out of scope for MVP.
- Conversions are only defined **within** a dimension. Converting mass ↔ volume would need density, which we do not have — so it is refused.

### 7.2 Unit price

```
unit_price = price / base_quantity × display_factor
display_factor: mass → 1000 (₹ per kg) · volume → 1000 (₹ per litre) · count → 1 (₹ per piece)
```

- Computed in `Decimal` at full precision; quantized to 2 dp with `ROUND_HALF_UP` only for the response.
- If `base_quantity` is missing or zero → `unit_price = null`, `unit_price_status = "unknown_quantity"`.
- Offers are ranked by unit price **only within the same dimension**. When an item's dimension is known, candidates of another dimension never reach comparison (filtered in matching). If a user compares across a mixed result set (e.g. free search), each offer carries its own `unit_price_basis` (`per_kg`, `per_litre`, `per_piece`) and the UI groups them — values with different bases are never sorted against each other.

**Worked example** (illustrative demo values)

| Offer | Pack | Price | Base | Unit price |
|---|---|---|---|---|
| A | 1 kg | ₹240.00 | 1000 g | ₹240.00 / kg |
| B | 500 g × 2 | ₹230.00 | 1000 g | ₹230.00 / kg |
| C | 5 kg | ₹1,050.00 | 5000 g | ₹210.00 / kg |
| D | 1 l | ₹68.00 | 1000 ml | ₹68.00 / litre — *different dimension; not compared with A–C* |

### 7.3 Packs needed and line cost

```
packs_needed = 1                                              if item has no base quantity
packs_needed = ceil(item.base_quantity / product.base_quantity) otherwise (dimensions must match)
line_cost    = offer.price × packs_needed
surplus      = packs_needed × product.base_quantity − item.base_quantity   (shown to the user)
```

Example: item "milk 2 l" vs product "1 l" → 2 packs; vs product "500 ml" → 4 packs; vs product "1.5 l" → 2 packs with 1 l surplus (shown, so the user can judge).

### 7.4 Matching algorithm `rules-v1` (ADR-014)

**Signals** (each scored 0–1, or `null` when it cannot be evaluated):

| Signal | Weight | Scoring | Example reason text |
|---|---|---|---|
| `name_similarity` | 0.40 | pg_trgm `word_similarity(item_name, product.normalized_name)` | "Name 'atta' is 0.86 similar to 'aashirvaad whole wheat atta'" |
| `brand` | 0.25 | 1 = same brand (via alias table); 0 = different; `null` if item has no brand | "Brand matches: Aashirvaad" / "Different brand: Pillsbury (requested Aashirvaad)" |
| `quantity` | 0.20 | 1 = equal base qty; 0.9 = whole-pack multiple; else `min/max` ratio; `null` if either unknown | "2 × 1 l packs cover the requested 2 l" |
| `category` | 0.15 | 1 = same category; 0.5 = same parent category; 0 = different; `null` if item category not inferred | "Category: Flours & Grains" |
| `unit_dimension` | gate | compatible / incompatible / unknown — incompatible discards the candidate | "Both measured by mass" |

**Overall score** = Σ(weightᵢ × scoreᵢ) / Σ(weightᵢ) over signals that are **not** `null`. Re-normalising means an item without a brand is not penalised for lacking one.

**Classification**

- **`exact`** — the product satisfies every requirement the user stated: `name_similarity ≥ 0.60`; brand = 1 if a brand was given; quantity ≥ 0.9 if a quantity was given; dimension compatible; overall score ≥ 0.75.
- **`alternative`** — not exact, and overall score ≥ 0.40.
- Otherwise dropped. If no candidate survives, the item is **unmatched** with a reason (e.g. `no_candidates`, `all_incompatible_dimension`, `below_threshold`).

**Sprint 6 tuning** (see [matching-evaluation.md](matching-evaluation.md)): an `alternative` additionally needs `name_similarity ≥ 0.50`, so a product sharing a few trigrams cannot become an alternative on quantity alone; and when nothing survives, the reason is `all_incompatible_dimension` if the most name-similar candidate was gated out by its unit. Candidates come from `search_document %> :name OR search_vector @@ plainto_tsquery('simple', :name)` with a transaction-local `word_similarity` threshold of 0.4. A manual choice (`POST /items/{id}/matches/manual`) is scored by the same rules for its explanation, refused (`422 incompatible_unit_dimension`) if its unit dimension differs, and stored as `match_type = 'manual'`.

**Ranking**: exact before alternative; then score descending; then lowest unit price; then product ID (deterministic tie-break). Keep top 3 exact and top 5 alternatives.

**Stored reasons** (JSONB, per match):

```json
{
  "algorithm_version": "rules-v1",
  "signals": {
    "name_similarity": { "score": 0.86, "weight": 0.40, "explanation": "..." },
    "brand":           { "score": 1.0,  "weight": 0.25, "explanation": "Brand matches: Aashirvaad" },
    "quantity":        { "score": 1.0,  "weight": 0.20, "explanation": "Pack 5 kg equals requested 5 kg" },
    "category":        { "score": 1.0,  "weight": 0.15, "explanation": "Category: Flours & Grains" },
    "unit_dimension":  { "result": "compatible", "explanation": "Both measured by mass" }
  },
  "classification_rule": "all_stated_requirements_met"
}
```

**The thresholds and weights are starting values, not truths.** Sprint 6 builds a small labelled evaluation set so they can be tuned with measured precision/recall — and that same set becomes the benchmark V2 semantic matching must beat.

### 7.5 Budget summary

> **As implemented in Sprint 7** (`app/domain/comparison.py`; details and measurements in [comparison-evaluation.md](comparison-evaluation.md)): offers are *valid* when in stock, sized and dimension-compatible, and *eligible* when they are also exact or manual matches (alternatives only with `include_alternatives`). The **current plan** uses the user's selection when valid, otherwise the cheapest eligible offer by line cost; an unbuyable selection is left unchanged and reported. Besides the plan, the comparison builds one **single-shop basket** per provider (complete / partial / unavailable, with missing items and reasons) and a **mixed basket** (cheapest eligible offer per item across shops); savings vs the cheapest *complete* single-shop basket are reported only when both are complete. Budget status: `no_budget`, `within_budget` (< 80 %), `near_budget` (80–100 %), `over_budget` (> 100 %, even if incomplete), `incomplete`, decided on exact amounts. Totals are estimated product cost only; delivery and checkout fees are not modelled. The comparison is read-only and loads in 6 SQL queries regardless of list length.

For each **not-purchased** item:

1. Chosen offer = `item.selected_offer_id` if set (and still valid), else the cheapest in-stock **exact** match by line cost.
2. Cheapest acceptable = cheapest in-stock line cost among exact matches (and alternatives, if the user enabled them).

```
estimated_total   = Σ chosen line_cost
remaining_budget  = budget − estimated_total        (null if no budget; negative = overspend)
possible_savings  = Σ max(0, chosen line_cost − cheapest acceptable line_cost)
unpriced_items    = items with no chosen offer (listed, not silently ignored)
```

All values carry `currency: "INR"` and `contains_demo_prices: true|false`. Mixing currencies is rejected (MVP is INR-only).

### 7.6 Rule-based parser `rules-v1` (ADR-011)

1. Split input into candidate items on newlines, commas, semicolons and bullet characters.
2. Drop empty lines and lines that are only punctuation/digits noise (kept as warnings).
3. Extract quantity + unit with regex supporting `5kg`, `5 kg`, `1.5 l`, `500gm`, `2 x 500 g`, `x2`, `12 pcs`, `1 dozen`.
4. Match a known brand from the catalogue's brand/alias list (longest match first).
5. Remaining tokens → `name`; infer `category` from a keyword map (e.g. atta → Flours & Grains).
6. Emit per-item `warnings` (`missing_quantity`, `unknown_unit`, `low_ocr_confidence`, `possible_noise`) and a per-item `confidence` (`high` / `medium` / `low`).

The parser never fabricates a value: missing fields stay `null`.

---

## 8. Cross-cutting concerns

### 8.1 Security architecture

| Threat | Control |
|---|---|
| Credential theft / weak storage | Argon2id (argon2-cffi defaults or stronger), min password length 10 |
| Token theft | Access JWT 15 min, in memory; refresh token opaque, 256-bit random, stored as SHA-256 hash, rotated, reuse ⇒ revoke family |
| CSRF on cookie endpoints | Same-origin rewrite + `SameSite=Strict` + `Origin` header check on `/auth/refresh` and `/auth/logout` |
| XSS | React escaping by default; no `dangerouslySetInnerHTML`; strict Content-Security-Policy headers in Next.js; tokens not in `localStorage` |
| IDOR (accessing others' data) | Repository methods require `owner_id`; non-owned resources return `404`; dedicated authorization tests |
| SQL injection | SQLAlchemy bound parameters only; no f-string SQL; trigram/full-text inputs passed as parameters |
| Malicious uploads | Size limit enforced while streaming; Pillow decode + format allow-list; `Image.MAX_IMAGE_PIXELS`; no disk writes; Tesseract subprocess timeout; concurrency cap on OCR |
| Brute force / abuse | In-process rate limiter on `/auth/*` and `/ocr/*` (ADR-020) |
| Secret leakage | Env vars via `pydantic-settings`; `.env` git-ignored; tokens/passwords redacted in logs |
| Open redirect / unsafe links | `product_url` validated as `https://` on an allow-listed domain per provider; rendered with `rel="noopener noreferrer"` |

### 8.2 Errors

All errors use one envelope (details in [api-specification.md §2.5](api-specification.md#25-error-format)). Services raise typed domain errors (`NotFoundError`, `ConflictError`, `ValidationError`, `AuthError`, `RateLimitedError`); a single exception handler maps them to HTTP. Unexpected exceptions → `500` with a request ID, full trace only in logs.

### 8.3 Logging and observability

- JSON logs to stdout: timestamp, level, request ID, method, path, status, latency, user ID (UUID only).
- Never log passwords, tokens, cookies, raw images, or full OCR text at INFO level (OCR text is user data; available in DB for the owner).
- `GET /api/v1/health` reports app and DB status for deployment checks.

### 8.4 Configuration

`pydantic-settings` loads typed config from environment variables (template: [`.env.example`](../.env.example)). The app refuses to start in `production` if `JWT_SECRET_KEY` is a placeholder or `DEBUG=true`.

---

## 9. Third-party integration feasibility

> **Status: research notes, not verified integrations.** Nothing here has been tested by this project. Each row must be re-verified against the provider's current official documentation and terms before any implementation (V3). Checked on 2026-11-15.

| Platform | Official API found? | What it appears to offer | Eligibility / constraints | MVP decision |
|---|---|---|---|---|
| **Amazon (India)** | Yes — but in transition. Amazon's notice states **PA-API 5.0 is deprecated and replaced by the Creators API**; a retirement date of 15 May 2026 appears in Amazon's legacy docs. | Product catalogue data for affiliates/creators (search, item details, offers per their docs). | Requires an approved Amazon Associates account; access historically tied to qualifying sales; credentials per locale. India-specific availability of the Creators API **not confirmed**. | Not used. Re-evaluate Creators API eligibility in V3. |
| **Flipkart** | Yes — **Flipkart Affiliate API** (versioned endpoints: product feed, delta feed, keyword search, product-ID lookup; unversioned endpoints deprecated). | Product feeds and search for affiliates. | Requires affiliate registration and API token; documented limit 20 calls/s per affiliate; feed URLs expire. Current 2026 status and approval process **not confirmed**. | Not used. Strongest V3 candidate; verify ToS (caching, price display, attribution). |
| **Blinkit** | **None found.** | — | Only third-party *scraping* vendors advertise data APIs. | Not used. Scraping is out of bounds for this project. |
| **Zepto** | **None found.** | — | Same as above. | Not used. |
| **Swiggy Instamart** | **None found.** | — | Same as above. | Not used. |
| **Myntra** | **Not researched yet**; none known. | — | — | Not used. |

**Ground rules (from the PRD):** no scraping, no private/undocumented APIs, no bypassing authentication or anti-bot measures, no invented prices, no claimed integrations without tests. Third-party "price APIs" that are built on scraping are treated the same as scraping.

**Integration checklist (per provider, before V3 work starts):** official API exists · eligibility & registration · documentation reviewed · rate limits · licence/ToS (storage, caching duration, display, attribution) · product search permitted · price data permitted · deep links permitted · cart integration (assumed **not** available unless documented) · sandbox/test credentials · written ADR.

Sources consulted: [Amazon PA-API 5 deprecation notice](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation) · [PA-API 5 documentation](https://webservices.amazon.com/paapi5/documentation/) · [Flipkart Affiliate API overview](https://affiliate.flipkart.com/api-docs/af_overview.html) · [Flipkart Affiliate API changelog](https://affiliate.flipkart.com/api-docs/af_changelog.html) · [Flipkart Affiliate FAQ](https://affiliate.flipkart.com/api-docs/af_faq.html).

### 9.1 Provider abstraction

```mermaid
classDiagram
    class ProductProvider {
        <<interface>>
        +code: str
        +data_source: DataSource
        +search(query) list~ProviderOffer~
    }
    class SeedCatalogProvider {
        +code = "seed"
        +data_source = seed
        reads seed files / DB
    }
    class FlipkartAffiliateProvider {
        +code = "flipkart_affiliate"
        +data_source = live
        V3 - only after verification
    }
    ProductProvider <|.. SeedCatalogProvider
    ProductProvider <|.. FlipkartAffiliateProvider
    CatalogueService --> ProductProvider
```

---

## 10. Repository structure

```text
shopwise-ai/
├── README.md
├── .gitignore
├── .env.example                  # backend + docker compose variables (no secrets)
├── docker-compose.yml            # Sprint 1: PostgreSQL 17 (+ pg_trgm)
├── .github/workflows/ci.yml      # Sprint 1: lint + tests
│
├── docs/                         # product, architecture, DB, API, roadmap, ADRs
│
├── backend/
│   ├── pyproject.toml            # uv-managed dependencies
│   ├── uv.lock
│   ├── alembic.ini
│   ├── Dockerfile                # Sprint 8: includes Tesseract
│   ├── alembic/versions/         # migrations (Sprint 1+)
│   ├── seed/                     # demo catalogue: categories, brands, products, offers (JSON)
│   ├── app/
│   │   ├── main.py               # app factory, middleware, router registration
│   │   ├── api/
│   │   │   ├── deps.py           # get_db, get_current_user, rate-limit deps
│   │   │   ├── errors.py         # exception → HTTP mapping
│   │   │   └── v1/               # auth, lists, items, ocr, parsing, products, matching, comparison, health
│   │   ├── core/                 # config, security (hashing, JWT), logging, rate_limit
│   │   ├── db/                   # engine, session, declarative base
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── schemas/              # Pydantic request/response models
│   │   ├── repositories/         # queries, ownership scoping
│   │   ├── services/             # use-cases / business rules
│   │   ├── domain/               # pure logic: units, money, match scoring
│   │   ├── ocr/                  # OcrEngine interface, TesseractEngine, preprocessing
│   │   ├── parsing/              # ShoppingTextParser interface, RuleBasedParser, lexicons
│   │   └── providers/            # ProductProvider interface, SeedCatalogProvider
│   └── tests/
│       ├── unit/                 # domain, parser, scoring (no DB)
│       ├── integration/          # API + real PostgreSQL
│       ├── fixtures/             # sample images, labelled evaluation sets
│       └── conftest.py
│
├── frontend/
│   ├── package.json
│   ├── next.config.ts            # /api/v1 rewrite to backend, security headers
│   ├── public/
│   ├── e2e/                      # Playwright tests
│   └── src/
│       ├── app/                  # routes: (auth), lists, products ...
│       ├── components/
│       │   ├── ui/               # shadcn/ui primitives (owned code)
│       │   └── lists/ ocr/ products/ comparison/ layout/
│       ├── hooks/                # useLists, useCompare, ... (TanStack Query)
│       ├── lib/
│       │   ├── api/              # fetch wrapper, auth refresh, query keys
│       │   └── utils/            # formatting (₹, units), helpers
│       ├── types/
│       │   └── api.generated.ts  # generated — never edited by hand
│       └── test/                 # Vitest setup
│
└── scripts/                      # cross-platform helper scripts (type generation, seeding)
```

Changes from the original proposal and why:

| Change | Reason |
|---|---|
| Added `domain/`, `ocr/`, `parsing/` to backend | Isolate pure logic and replaceable engines; clearer than one large `services/` folder. |
| Added `backend/seed/` | Demo data is versioned, reviewable, and clearly separate from code. |
| `frontend/src/services` + `utils` → `src/lib/api` + `src/lib/utils` | Next.js convention; "services" is already a backend term — avoids confusion. |
| Added `frontend/e2e/` | Playwright tests live beside the app they test. |
| Docs flattened to six files | Fewer, denser documents are easier to keep consistent; ADRs live in `technical-decisions.md` and can be split into `docs/decisions/` if it grows. |
| Added `docker-compose.yml`, CI workflow | Reproducible local DB and automated checks from Sprint 1. |

---

## 11. Environments and deployment (ADR-003)

| Environment | Frontend | Backend | Database | OCR |
|---|---|---|---|---|
| Local | `next dev` (port 3000) | `uvicorn --reload` (port 8000), run natively via uv | PostgreSQL 17 in Docker Desktop | Tesseract installed on Windows |
| Test / CI | — | pytest | PostgreSQL service container | Tesseract installed in CI image (OCR integration tests can be marked and skipped when absent) |
| Production (Sprint 8, candidates) | Vercel (free tier) | Container on Render / Koyeb / Fly.io (free or low tier) — Docker image bundling Tesseract | Neon or Supabase PostgreSQL (free tier) | in backend image |

> Free-tier limits of hosting providers change frequently. **Verify current limits in Sprint 8**; no paid service will be adopted without a cost note and owner approval.

```mermaid
flowchart LR
    B([Browser]) --> V[Vercel<br/>Next.js]
    V -->|rewrite /api/v1| C[Backend container<br/>FastAPI + Tesseract]
    C --> N[(Managed PostgreSQL)]
```

---

## 12. Evolution path

| Version | Change | Where it plugs in |
|---|---|---|
| V2 | LLM-assisted parsing | New `ShoppingTextParser` implementation; `rules-v1` remains fallback + baseline |
| V2 | Embeddings + semantic matching | `pgvector` extension; `product_embeddings` table; new `MatchingAlgorithm` (`semantic-v1`); evaluated against the Sprint 6 labelled set |
| V3 | Official provider integrations | New `ProductProvider`s; offers with `data_source = live`; scheduled refresh job (first real need for a background worker) |
| V3 | Price history & alerts | `offer_price_history` table (append on each refresh); notification service |
| V4 | Budget optimization | Optimization over per-item option sets (already produced by `ComparisonService`) — e.g. integer programming / greedy with constraints |
| V4 | Agentic assistant | Orchestrates existing services as tools; the services' clean interfaces are what make this feasible |
