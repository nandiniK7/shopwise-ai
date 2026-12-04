# ShopWise AI — REST API Specification (v1)

| Field | Value |
|---|---|
| Status | v1.0 — §3–11 implemented (Sprints 1–7; the generated OpenAPI is authoritative) |
| Last updated | 2026-11-15 |
| Base path | `/api/v1` |
| Format | JSON (UTF-8); `multipart/form-data` for image upload |
| Source of truth after implementation | FastAPI-generated OpenAPI at `/api/v1/openapi.json` (this document is the design target; differences must be resolved by updating one or the other) |
| Related | [architecture.md](architecture.md) · [database-design.md](database-design.md) · ADR-008, 009, 016, 019, 020 |

---

## 1. Endpoint index

| # | Method | Path | Auth | Purpose |
|---|---|---|---|---|
| 3.1 | POST | `/auth/register` | — | Create account |
| 3.2 | POST | `/auth/login` | — | Obtain access token + refresh cookie |
| 3.3 | POST | `/auth/refresh` | refresh cookie | Rotate refresh token, new access token |
| 3.4 | POST | `/auth/logout` | refresh cookie | Revoke session |
| 3.5 | GET | `/auth/me` | Bearer | Current user |
| 4.1 | POST | `/lists` | Bearer | Create list |
| 4.2 | GET | `/lists` | Bearer | List my lists |
| 4.3 | GET | `/lists/{list_id}` | Bearer | Get list with items |
| 4.4 | PATCH | `/lists/{list_id}` | Bearer | Update name / budget |
| 4.5 | DELETE | `/lists/{list_id}` | Bearer | Delete list |
| 5.1 | POST | `/lists/{list_id}/items` | Bearer | Add one item |
| 5.2 | POST | `/lists/{list_id}/items/bulk` | Bearer | Add confirmed items (from text parse or OCR) |
| 5.3 | PATCH | `/items/{item_id}` | Bearer | Edit item / mark purchased / select offer |
| 5.4 | DELETE | `/items/{item_id}` | Bearer | Delete item |
| 6.1 | POST | `/parse` | Bearer | Parse free text into item suggestions (not saved) |
| 7.1 | POST | `/ocr/extractions` | Bearer | Upload image, run OCR + parse |
| 7.2 | GET | `/ocr/extractions` | Bearer | My OCR history |
| 7.3 | GET | `/ocr/extractions/{extraction_id}` | Bearer | One extraction |
| 8.1 | GET | `/products` | optional | Search catalogue |
| 8.2 | GET | `/products/{product_id}` | optional | Product detail |
| 8.3 | GET | `/products/{product_id}/offers` | optional | Offers for a product |
| 8.4 | GET | `/categories` | optional | Category tree |
| 8.5 | GET | `/providers` | optional | Providers with integration status |
| 9.1 | POST | `/items/{item_id}/matches` | Bearer | Compute + store matches for one item |
| 9.2 | GET | `/items/{item_id}/matches` | Bearer | Read stored matches |
| 9.3 | POST | `/lists/{list_id}/match` | Bearer | Match every item in a list |
| 9.4 | GET | `/lists/{list_id}/matches` | Bearer | Stored matches for every item (Sprint 6 addition) |
| 9.5 | POST | `/items/{item_id}/matches/manual` | Bearer | Store a product the user chose from search (Sprint 6 addition) |
| 10.1 | GET | `/items/{item_id}/comparison` | Bearer | Offers for one item: packs, surplus, costs, ranking |
| 10.2 | GET | `/lists/{list_id}/comparison` | Bearer | Items, shop baskets, cheapest combination, plan, budget |
| 10.3 | GET | `/lists/{list_id}/budget` | Bearer | Budget state of the current plan |
| 10.4 | PUT | `/lists/{list_id}/budget` | Bearer | Set or remove the budget |
| 11.1 | GET | `/health` | — | Liveness + DB check |

Changes from the initial endpoint proposal (ADR-019): search is `GET /products` (read-only, cacheable) instead of `POST /products/search`; updates use `PATCH` instead of `PUT`; OCR is the resource `/ocr/extractions` (so history is `GET`-able) instead of the verb `/ocr/extract`; added `/auth/me`, `/items/bulk`, `/parse`, `/lists/{id}/match`, `/categories`, `/providers`, `/health`.

---

## 2. Conventions

### 2.1 Authentication

- **Access token**: JWT (HS256), 15-minute lifetime, sent as `Authorization: Bearer <token>`. Claims: `sub` (user UUID), `iat`, `exp`, `type: "access"`, `jti`.
- **Refresh token**: opaque 256-bit random string in cookie `sw_refresh` — `HttpOnly; Secure (prod); SameSite=Strict; Path=/api/v1/auth; Max-Age=604800` (7 days).
- `/auth/refresh` and `/auth/logout` additionally require the `Origin` header to match an allowed origin.
- "optional" auth = endpoint works anonymously; a valid token is accepted but not required.

### 2.2 Data formats

| Kind | JSON representation | Example |
|---|---|---|
| IDs | UUID string | `"3f2c…-…"` |
| Money | **string** with 2 decimals + separate `currency` | `"price": "240.00", "currency": "INR"` |
| Quantities | **string** decimal | `"quantity": "1.5"` |
| Scores | number 0–1 (display only) | `0.8612` |
| Timestamps | ISO 8601 UTC | `"2026-11-15T10:20:30Z"` |
| Units | canonical code | `mg`, `g`, `kg`, `ml`, `l`, `pc`, `dozen` |
| Unit dimension | enum | `mass`, `volume`, `count` |
| Data source | enum | `seed`, `live` |

Money and quantities are strings because JSON numbers are parsed as binary floats by JavaScript; `"0.10"` stays exact. The frontend formats them for display and never does arithmetic on them (all calculations happen on the server).

### 2.3 Pagination

Query params `limit` (1–100, default 20) and `offset` (≥ 0, default 0). Response envelope:

```json
{ "items": [ ... ], "total": 42, "limit": 20, "offset": 0 }
```

### 2.4 Ownership

Any request for a list, item, match or extraction **not owned by the caller returns `404 not_found`** — identical to a non-existent ID, so attackers cannot probe which IDs exist.

### 2.5 Error format

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": [
      { "field": "budget", "issue": "must be greater than or equal to 0" }
    ],
    "request_id": "01JD7…"
  }
}
```

| HTTP | `code` | When |
|---|---|---|
| 400 | `bad_request` | Malformed request not covered by validation (e.g. bad multipart) |
| 401 | `unauthenticated` | Missing/invalid/expired access token |
| 401 | `invalid_credentials` | Wrong email or password (same message either way) |
| 401 | `invalid_refresh_token` | Missing, expired, revoked or reused refresh token |
| 403 | `forbidden` | Authenticated but action not allowed (e.g. failed `Origin` check, disabled account) |
| 404 | `not_found` | Missing **or not owned** resource |
| 409 | `conflict` | Unique violation (e.g. email already registered) |
| 413 | `payload_too_large` | Upload > 5 MB |
| 415 | `unsupported_media_type` | Image is not JPEG/PNG/WebP after decoding |
| 422 | `validation_error` | Pydantic validation failure (field-level `details`) |
| 422 | `unprocessable_image` | Image decodes but is unusable (too many pixels, corrupt) |
| 429 | `rate_limited` | Rate limit exceeded; `Retry-After` header set |
| 500 | `internal_error` | Unexpected failure (details only in server logs) |
| 503 | `service_unavailable` | DB unreachable, OCR engine unavailable |
| 504 | `ocr_timeout` | OCR exceeded 30 s |

Every response includes `X-Request-ID`.

### 2.6 Rate limits (MVP, per client IP, in-process — ADR-020)

| Endpoints | Limit |
|---|---|
| `/auth/register`, `/auth/login`, `/auth/refresh` | 10 / minute |
| `POST /ocr/extractions` | 5 / minute (and per user) |
| Everything else | 120 / minute |

---

## 3. Authentication

### 3.1 `POST /auth/register`

Create an account. Does **not** log the user in (the client calls login next — keeps each endpoint single-purpose).

**Request**

```json
{ "email": "user@example.com", "password": "correct horse battery", "display_name": "Asha" }
```

| Field | Rules |
|---|---|
| email | required; valid email; ≤ 320 chars; trimmed + lower-cased |
| password | required; 10–128 chars |
| display_name | optional; 1–100 chars |

**Response `201 Created`**

```json
{ "id": "uuid", "email": "user@example.com", "display_name": "Asha", "created_at": "2026-11-15T10:20:30Z" }
```

**Errors**: `409 conflict` (email registered), `422`, `429`.

> Trade-off: `409` reveals that an email is registered (account enumeration). Acceptable for MVP UX; mitigated by rate limiting. A stricter flow (always "check your email") needs email delivery, which is out of scope.

### 3.2 `POST /auth/login`

**Request**: `{ "email": "user@example.com", "password": "..." }`

**Response `200 OK`** — body + `Set-Cookie: sw_refresh=...`

```json
{ "access_token": "eyJ…", "token_type": "bearer", "expires_in": 900,
  "user": { "id": "uuid", "email": "user@example.com", "display_name": "Asha" } }
```

**Errors**: `401 invalid_credentials` (wrong email *or* password — same message, same timing: a dummy Argon2 verify runs when the email does not exist), `403 forbidden` (inactive account), `422`, `429`.

### 3.3 `POST /auth/refresh`

**Request**: no body; cookie `sw_refresh`; `Origin` header.

**Response `200 OK`**: same body as login; new `Set-Cookie` (rotated token).

**Behaviour**: valid → revoke old token, issue new one in same `family_id`. Already-revoked token presented → revoke **entire family**, clear cookie, `401` (token reuse indicates theft).

**Errors**: `401 invalid_refresh_token`, `403 forbidden` (Origin mismatch), `429`.

### 3.4 `POST /auth/logout`

**Request**: no body; cookie; `Origin` header.

**Response `204 No Content`**; cookie cleared. Idempotent: missing/unknown token still returns `204`.

**Errors**: `403 forbidden` (Origin mismatch).

> Access tokens are stateless and remain valid until expiry (≤ 15 min) after logout. This is the standard trade-off of JWT access tokens; the short lifetime bounds the risk. The frontend discards its in-memory token immediately.

### 3.5 `GET /auth/me`

**Response `200`**: `{ "id", "email", "display_name", "created_at" }` · **Errors**: `401`.

---

## 4. Shopping lists

### Schema: `ShoppingList`

```json
{
  "id": "uuid",
  "name": "Weekly groceries",
  "budget": "2500.00",
  "currency": "INR",
  "item_count": 12,
  "completed_count": 3,
  "created_at": "…",
  "updated_at": "…"
}
```

### 4.1 `POST /lists`

**Request**: `{ "name": "Weekly groceries", "budget": "2500.00" }`

| Field | Rules |
|---|---|
| name | required; trimmed; 1–100 chars |
| budget | optional; decimal string; ≥ 0; ≤ 2 dp; ≤ 9999999999.99 |

`currency` is not accepted in MVP (always `INR`).

**Response `201`**: `ShoppingList` · **Errors**: `401`, `422`.

### 4.2 `GET /lists`

**Query**: `limit`, `offset`. Sorted by `updated_at` desc.
**Response `200`**: paginated `ShoppingList[]` · **Errors**: `401`, `422`.

### 4.3 `GET /lists/{list_id}`

**Response `200`**: `ShoppingList` + `"items": ShoppingListItem[]` (ordered by `position`).
**Errors**: `401`, `404`, `422` (malformed UUID).

### 4.4 `PATCH /lists/{list_id}`

**Request** (all optional; `budget: null` clears it): `{ "name": "Diwali shopping", "budget": null }`
**Response `200`**: `ShoppingList` · **Errors**: `401`, `404`, `422` (incl. empty body).

### 4.5 `DELETE /lists/{list_id}`

Deletes the list, its items and their matches (OCR history is kept, unlinked).
**Response `204`** · **Errors**: `401`, `404`.

---

## 5. Shopping list items

### Schema: `ShoppingListItem`

```json
{
  "id": "uuid",
  "shopping_list_id": "uuid",
  "raw_text": "Aashirvaad atta 5kg",
  "name": "atta",
  "brand": "Aashirvaad",
  "quantity": "5",
  "unit": "kg",
  "unit_dimension": "mass",
  "base_quantity": "5000",
  "position": 0,
  "is_completed": false,
  "source": "manual",
  "ocr_extraction_id": null,
  "selected_offer_id": null,
  "created_at": "…",
  "updated_at": "…"
}
```

`name` maps to `normalized_name`; `quantity/unit/base_quantity` map to `requested_*` columns. `unit_dimension` and `base_quantity` are **computed by the server** and read-only.

### 5.1 `POST /lists/{list_id}/items`

**Request**

```json
{ "name": "atta", "brand": "Aashirvaad", "quantity": "5", "unit": "kg", "raw_text": "Aashirvaad atta 5kg" }
```

| Field | Rules |
|---|---|
| name | required; 1–200 chars |
| brand | optional; 1–100 chars |
| quantity / unit | both or neither; quantity > 0, ≤ 3 dp; unit ∈ accepted units or aliases (normalized to canonical) |
| raw_text | optional (defaults to a composition of name/brand/qty); ≤ 500 chars |
| position | optional; defaults to end of list. Positions are kept dense (`0..n-1`): inserting at a position shifts later items; values past the end are clamped. |

**Response `201`**: `ShoppingListItem` · **Errors**: `401`, `404` (list), `422` (e.g. `unknown_unit`, quantity without unit).

### 5.2 `POST /lists/{list_id}/items/bulk`

Saves items the user confirmed in the review step (from `/parse` or OCR). Atomic: all or none.

**Request**

```json
{
  "source": "ocr",
  "ocr_extraction_id": "uuid",
  "items": [
    { "raw_text": "Aashirvad ata 5kg", "name": "atta", "brand": "Aashirvaad", "quantity": "5", "unit": "kg" },
    { "raw_text": "tata salt", "name": "salt", "brand": "Tata" }
  ]
}
```

| Field | Rules |
|---|---|
| source | `text` or `ocr` |
| ocr_extraction_id | required iff `source = ocr`; must belong to the caller |
| items | 1–100 entries; each validated as in 5.1; `raw_text` **required** (it is the original line) |

**Response `201`**: `{ "items": ShoppingListItem[] }` · **Errors**: `401`, `404` (list or extraction), `422`.

> Since Sprint 5, `source: "ocr"` requires the caller's own succeeded extraction (§7.1).

### 5.3 `PATCH /items/{item_id}`

**Request** (all optional):

```json
{ "name": "atta", "brand": null, "quantity": "10", "unit": "kg",
  "position": 2, "is_completed": true, "selected_offer_id": "uuid" }
```

Rules: `raw_text` is **not** editable. Changing `name`, `brand`, `quantity` or `unit` deletes the item's stored matches and clears `selected_offer_id`. `selected_offer_id` must be an offer of a product currently matched to this item (any algorithm version, including `manual`; else `422 invalid_offer_selection`); `null` clears it. Changing the requirement and selecting an offer in the same request is therefore rejected.

Since Sprint 6, `Item` responses also carry `selected_offer` (product name, package label, provider, price, unit price, `data_source`; `null` when nothing is selected) and `matched_at` (when `rules-v1` last ran for the item), so a reload shows the selection without another request.

`position` moves the item (others shift; positions stay `0..n-1`). Sending `raw_text` (or any unknown field) is rejected with `422`.

**Response `200`**: `ShoppingListItem` · **Errors**: `401`, `404`, `422`.

> Implementation note (Sprint 4): until matching exists (Sprint 6) every non-null `selected_offer_id` answers `422 invalid_offer_selection`.

### 5.4 `DELETE /items/{item_id}`

**Response `204`** · **Errors**: `401`, `404`.

---

## 6. Parsing

### 6.1 `POST /parse`

Parses free text into suggestions. **Nothing is saved.**

**Request**: `{ "text": "Aashirvaad atta 5kg, Tata salt 1kg, Amul milk 2 litres" }` — text 1–5000 chars.

**Response `200`**

```json
{
  "parser_version": "rules-v1",
  "items": [
    {
      "raw_text": "Aashirvaad atta 5kg",
      "name": "atta", "brand": "Aashirvaad",
      "quantity": "5", "unit": "kg", "unit_dimension": "mass", "base_quantity": "5000",
      "category_hint": "flours-grains",
      "confidence": "high",
      "warnings": []
    },
    {
      "raw_text": "milk 2",
      "name": "milk", "brand": null,
      "quantity": null, "unit": null, "unit_dimension": null, "base_quantity": null,
      "category_hint": "dairy",
      "confidence": "low",
      "warnings": [ { "code": "missing_unit", "message": "Found '2' but no unit. Please choose a unit." } ]
    }
  ],
  "discarded_lines": []
}
```

Warning codes: `missing_quantity`, `missing_unit`, `unknown_unit`, `invalid_quantity` (e.g. `1/3 kg`, too many decimals), `multiple_quantities` (e.g. `1 kg 500 g`: not combined, user decides), `possible_noise`, `low_ocr_confidence` (OCR, Sprint 5), `ambiguous_brand`.

Confidence: `high` (no warnings), `medium` (only `missing_quantity`), `low` (any other warning).

`discarded_lines` entries are `{ "raw_text": "----", "reason": "no_item_name" }`; reasons: `no_item_name`, `heading` (a line ending in `:`), `too_long` (> 500 chars), `too_many_items` (more than 100 items).

Multi-packs are returned as the total: `2 x 500 g sugar` → `quantity: "1000", unit: "g"`.

**Errors**: `401`, `422`.

---

## 7. OCR

### Schema: `OcrExtraction`

```json
{
  "id": "uuid",
  "status": "succeeded",
  "shopping_list_id": "uuid",
  "original_filename": "list.jpg",
  "image": { "mime_type": "image/jpeg", "size_bytes": 812345, "width": 3024, "height": 4032 },
  "engine": "tesseract", "engine_version": "5.4.0", "languages": "eng",
  "preprocessing": "gray-autocontrast-upscale-binarize-v1",
  "raw_text": "Aashirvad ata 5kg\ntata salt\nAmul milk 2 ltr",
  "lines": [ { "text": "Aashirvad ata 5kg", "confidence": 78.4 } ],
  "mean_confidence": 71.2,
  "parsed": { "parser_version": "rules-v1", "items": [ "…/parse items plus ocr_confidence…" ], "discarded_lines": [] },
  "warnings": [],
  "error_code": null,
  "reliability_notice": "OCR results may contain errors, especially for handwriting. Please review every item before saving.",
  "processing_ms": 2140,
  "created_at": "…"
}
```

As implemented (Sprint 5):

- `raw_text` is the recognised text exactly as returned: Tesseract's words joined by single spaces and lines by `\n` (built from its TSV output). `lines[].confidence` is the mean of the line's word confidences (0–100); `mean_confidence` is the mean over all words. Words Tesseract gives no estimate for (`-1`) are excluded; a line or extraction with no estimate reports `null`. Nothing is invented.
- `image.width` / `image.height` are after EXIF orientation (as the user sees the photo).
- `parsed.items[]` are `/parse` items plus `ocr_confidence` (the source line's confidence). Items from a line below 60 % get the warning `low_ocr_confidence` and `confidence: "low"`.
- `warnings` (whole extraction): `no_text_detected` (succeeded with empty text) or `low_ocr_confidence` (mean below 60 %).
- `status: "failed"` rows have an `error_code` (`ocr_timeout`, `ocr_failed`) and `null` `raw_text` / `parsed`.

### 7.1 `POST /ocr/extractions`

**Request** — `multipart/form-data`:

| Part | Rules |
|---|---|
| `file` | required; ≤ 5 MB (`OCR_MAX_UPLOAD_BYTES`); must **decode** as JPEG, PNG or WebP; ≤ 25 MP (`OCR_MAX_IMAGE_PIXELS`) |
| `shopping_list_id` | optional UUID; must belong to the caller |

**Processing**: the body is read into memory with the size limit enforced *while streaming* (no temporary files: FastAPI's `UploadFile` is deliberately not used because it spools uploads over 1 MB to disk) → the format is decided by decoding with Pillow, never by the filename or the client's `Content-Type` → the pixel count is checked from the header before pixel data is decoded (decompression-bomb guard) → EXIF orientation applied → preprocessing → Tesseract via stdin/stdout (30 s timeout; at most `OCR_MAX_CONCURRENCY` at once, extra requests wait `OCR_QUEUE_WAIT_SECONDS` then get `503` with `Retry-After`) → `rules-v1` parse → row in `ocr_extractions`. The image is discarded after the request; only its SHA-256, size and dimensions are kept.

**Response `201`**: `OcrExtraction` (status `succeeded`). If Tesseract finds no text → `201` with `raw_text: ""`, no items and warning `no_text_detected`.

**Errors**: `400 bad_request` (not multipart), `401`, `404` (list), `413 payload_too_large`, `415 unsupported_media_type` (not a JPEG/PNG/WebP once decoded), `422 validation_error` (missing `file`, malformed `shopping_list_id`), `422 unprocessable_image` (too many pixels, damaged file), `429` (5 per minute per client IP **and** per user), `503 service_unavailable` (Tesseract missing, OCR busy, or the engine crashed), `504 ocr_timeout`. Timeouts and engine crashes are recorded (`status: failed`); a missing Tesseract is not (no OCR was attempted).

**Saving**: confirmed items go through `POST /lists/{id}/items/bulk` with `source: "ocr"` and `ocr_extraction_id`, which must be the caller's own *succeeded* extraction (else `404` / `422 invalid_ocr_extraction`). Saved items get `ocr_extraction_id`; an extraction made without a list is linked to the list it is saved into.

### 7.2 `GET /ocr/extractions`

**Query**: `limit` (1–100, default 20), `offset`, optional `shopping_list_id`. Newest first.
**Response `200`**: paginated `OcrExtractionSummary[]`: an `OcrExtraction` without `raw_text`, `lines` and `parsed`, plus `shopping_list_name` (null if unlinked), `text_preview` (≤ 160 characters, lines joined with ` · `) and `suggestion_count`. · **Errors**: `401`, `422`.

### 7.3 `GET /ocr/extractions/{extraction_id}`

**Response `200`**: `OcrExtraction` · **Errors**: `401`, `404` (missing **or another user's**).

---

## 8. Catalogue

### Schemas

```json
// Product
{
  "id": "uuid",
  "name": "Aashirvaad Shudh Chakki Atta",
  "brand": { "id": "uuid", "name": "Aashirvaad" },
  "category": { "id": "uuid", "name": "Flours & Grains", "slug": "flours-grains" },
  "variant": null,
  "package": { "quantity": "5", "unit": "kg", "pack_count": 1, "unit_dimension": "mass", "base_quantity": "5000" },
  "data_source": "seed",
  "lowest_price": { "amount": "265.00", "currency": "INR", "unit_price": "53.00", "unit_price_basis": "per_kg" }
}

// Offer
{
  "id": "uuid",
  "product_id": "uuid",
  "provider": { "id": "uuid", "code": "demomart", "display_name": "DemoMart (demo)", "is_fictional": true },
  "price": "265.00", "mrp": "299.00", "currency": "INR",
  "unit_price": "53.00", "unit_price_basis": "per_kg", "unit_price_status": "ok",
  "availability": "in_stock",
  "product_url": null,
  "data_source": "seed",
  "fetched_at": "2026-11-15T00:00:00Z"
}
```

`unit_price_basis` ∈ `per_kg`, `per_litre`, `per_piece`. `unit_price_status` ∈ `ok`, `unknown_quantity`. Prices shown above are illustrative.

**Implementation notes (Sprint 6).** `Product.package` also has `label` ("5 kg", "70 g × 4"). The search response and `/products/{id}/offers` include `contains_demo_data`. `category` accepts a parent slug (includes its children). `min_price`/`max_price` allow at most 2 decimal places. A blank `q` → `422 invalid_query`; `min_price > max_price` → `422 invalid_price_range`. The catalogue endpoints are public (no token needed).

### 8.1 `GET /products`

**Query parameters**

| Param | Rules |
|---|---|
| `q` | optional; 1–100 chars; fuzzy (trigram) + full-text |
| `brand` | optional; repeatable (`brand=Amul&brand=Nandini`) |
| `category` | optional; category slug |
| `provider` | optional; provider code, repeatable |
| `min_price`, `max_price` | optional decimal strings ≥ 0; `min ≤ max`; applied to lowest offer price |
| `in_stock` | optional bool |
| `sort` | `relevance` (default when `q`), `price_asc`, `unit_price_asc`, `name` |
| `limit`, `offset` | pagination |

`unit_price_asc` sorts **within each unit dimension**; results are returned grouped by `unit_dimension` when this sort is used.

**Response `200`**: paginated `Product[]` + `"contains_demo_data": true` · **Errors**: `422`.

### 8.2 `GET /products/{product_id}`

**Response `200`**: `Product` + `description` + `offers: Offer[]` · **Errors**: `404`, `422`.

### 8.3 `GET /products/{product_id}/offers`

**Query**: `in_stock`, `provider`. Sorted by `price` asc.
**Response `200`**: `{ "items": Offer[] }` · **Errors**: `404`, `422`.

### 8.4 `GET /categories`

**Response `200`**: `{ "items": [ { "id", "name", "slug", "children": [ … ] } ] }`

### 8.5 `GET /providers`

**Response `200`**: `{ "items": [ { "id", "code", "display_name", "integration_status", "is_fictional", "website_url" } ] }`

---

## 9. Matching

### Schema: `ProductMatch`

```json
{
  "id": "uuid",
  "match_type": "exact",
  "score": 0.9344,
  "rank": 1,
  "algorithm_version": "rules-v1",
  "product": { "…Product…" },
  "reasons": {
    "signals": {
      "name_similarity": { "score": 0.86, "weight": 0.40, "explanation": "Name 'atta' is 0.86 similar to 'aashirvaad shudh chakki atta'" },
      "brand":           { "score": 1.0,  "weight": 0.25, "explanation": "Brand matches: Aashirvaad" },
      "quantity":        { "score": 1.0,  "weight": 0.20, "explanation": "Pack 5 kg equals requested 5 kg" },
      "category":        { "score": 1.0,  "weight": 0.15, "explanation": "Category: Flours & Grains" },
      "unit_dimension":  { "result": "compatible", "explanation": "Both measured by mass" }
    },
    "classification_rule": "all_stated_requirements_met",
    "summary": "Exact: same brand, same pack size, name closely matches."
  },
  "created_at": "…"
}
```

**Implementation notes (Sprint 6).** Each `ProductMatch` also includes `offers: Offer[]` (cheapest first) so a client can select one directly, and `reasons.unmet_requirements` (why an alternative is not exact). Item results (`9.1`–`9.5`) also include `matched_at`, `manual: ProductMatch[]` (the user's own picks) and `contains_demo_data`. The `include_alternatives` default is `true`.

### 9.1 `POST /items/{item_id}/matches`

Computes and stores matches for one item (replacing previous results of the same algorithm version).

**Request** (optional): `{ "include_alternatives": true }`

**Response `200`**

```json
{
  "item_id": "uuid",
  "algorithm_version": "rules-v1",
  "status": "matched",
  "exact": [ "ProductMatch…" ],
  "alternatives": [ "ProductMatch…" ],
  "unmatched_reason": null
}
```

`status` ∈ `matched`, `alternatives_only`, `unmatched`. `unmatched_reason` ∈ `no_candidates`, `all_incompatible_dimension`, `below_threshold`.

**Errors**: `401`, `404`.

### 9.2 `GET /items/{item_id}/matches`

**Query**: `algorithm_version` (default: current) — *not implemented in Sprint 6: only one version (`rules-v1`, plus `manual` picks) exists, and it is always returned.* **Response `200`**: same shape as 9.1 (empty arrays + `status: "not_computed"` if never run). **Errors**: `401`, `404`.

### 9.3 `POST /lists/{list_id}/match`

Matches all items (optionally only `not completed`). One transaction per list.

**Request** (optional): `{ "include_alternatives": true, "only_pending": true }`
**Response `200`**: `{ "list_id", "algorithm_version", "results": [ <9.1 response per item> ] }`
**Errors**: `401`, `404`.

### 9.4 `GET /lists/{list_id}/matches`

Stored results for every item of the list, in list order (same shape as 9.3, no recomputation). Items never matched have `status: "not_computed"`.
**Errors**: `401`, `404`.

### 9.5 `POST /items/{item_id}/matches/manual`

**Request**: `{ "product_id": "uuid" }`. The product is scored with the same rules (so its reasons explain the fit) and stored as `match_type: "manual"`, `algorithm_version: "manual"`; re-running `rules-v1` does not remove it. Choosing the same product twice is a no-op.
**Response `200`**: the item's result (as 9.1). **Errors**: `401`; `404` (item or product); `422 incompatible_unit_dimension` (e.g. a product sold by the litre for an item in kg).

---

## 10. Comparison and budget

> **Implemented in Sprint 7**, replacing the earlier design (`POST /lists/{id}/compare`, `GET /lists/{id}/summary`): a read-only `GET` per list and per item, and a budget resource. Rules and worked examples: [comparison-evaluation.md](comparison-evaluation.md). Every response carries `contains_demo_prices` and a `notice` that totals are **estimated product cost only, excluding delivery fees and retailer checkout conditions**. All amounts are decimal strings.

### 10.1 `GET /items/{item_id}/comparison`

**Query**: `include_alternatives` (bool, default `false`: alternatives are listed but not used for "cheapest"; a valid user selection is always honoured).

**Response `200`** (`ItemComparisonOut`):

```json
{
  "item_id": "uuid", "name": "atta", "brand": "Aashirvaad", "raw_text": "Aashirvaad atta 7kg",
  "requested": { "quantity": "7", "unit": "kg", "unit_dimension": "mass", "base_quantity": "7000", "label": "7 kg" },
  "status": "priced",
  "options": [
    {
      "offer_id": "uuid", "product_id": "uuid", "product_name": "Aashirvaad Shudh Chakki Atta",
      "package_label": "1 kg", "provider": { "code": "samplebazaar", "display_name": "SampleBazaar (demo)" },
      "match_type": "exact", "status": "valid", "eligible": true, "availability": "in_stock",
      "price": "47.00", "currency": "INR", "unit_price": "47.00", "unit_price_basis": "per_kg",
      "packs": 7, "purchased_quantity": "7 kg", "surplus_quantity": "0 g", "line_cost": "329.00",
      "cost_per_required_unit": "47.00",
      "is_cheapest": true, "is_lowest_unit_price": true, "is_selected": false, "is_chosen": true,
      "reasons": ["7 packs needed (packs cannot be split)."], "data_source": "seed"
    }
  ],
  "cheapest_offer_id": "uuid", "lowest_unit_price_offer_id": "uuid",
  "selected_offer_id": null, "chosen_offer_id": "uuid", "chosen_by": "cheapest",
  "chosen_line_cost": "329.00", "saving_available": "0.00", "notes": [], "contains_demo_prices": true
}
```

Item `status` ∈ `priced`, `no_valid_offers` (matched, but nothing buyable/comparable), `not_matched`, `completed` (purchased: excluded from totals). Option `status` ∈ `valid`, `out_of_stock`, `availability_unknown`, `incompatible_unit` (never priced against the request: `packs`/`line_cost` are `null`), `unknown_pack_size`. Ranking: eligible → valid alternatives → invalid; then `line_cost`, `unit_price`, provider, id.

**Errors**: `401`, `404` (missing or another user's item), `422`.

### 10.2 `GET /lists/{list_id}/comparison`

**Query**: `include_alternatives` (as 10.1).

**Response `200`** (`ListComparisonOut`): `items` (10.1 per item, list order); `provider_baskets` (one `BasketOut` per provider: `provider`, `status` ∈ `complete`/`partial`/`unavailable`, `total` (of available items only), `item_count`, `available_count`, `unavailable_count`, `incompatible_count`, `not_matched_count`, `missing[{item_id, item_name, reason}]`, `lines[]`); `cheapest_complete_provider` (code, or `null` when no shop has everything); `mixed_basket` (cheapest eligible offer per item across shops) and `mixed_savings` (cheapest complete single-shop total − mixed total; `null` unless both are complete); `current_plan` (user selections, else cheapest) and `possible_savings` (Σ chosen − cheapest); `budget` (10.3); `items_compared`, `unresolved_count`, `notes`, `notice`, `contains_demo_prices`.

Missing `reason` ∈ `not_matched`, `not_sold`, `out_of_stock`, `incompatible_unit`, `no_valid_offers`.

Read-only: never changes a selection. A fixed number of SQL queries (6) regardless of list length.

**Errors**: `401`, `404`.

### 10.3 `GET /lists/{list_id}/budget`

**Response `200`** (`BudgetOut`):

```json
{
  "list_id": "uuid", "currency": "INR", "budget": "2500.00", "estimated_total": "1874.00",
  "is_complete": true, "remaining": "626.00", "over_budget_amount": "0.00",
  "utilization_percent": "75.0", "status": "within_budget", "unresolved": [],
  "savings_vs_best_complete_basket": "112.00", "contains_demo_prices": true,
  "notice": "Estimated product cost only. …"
}
```

`status` ∈ `no_budget`, `within_budget` (< 80 %), `near_budget` (80–100 %), `over_budget` (> 100 %, even when incomplete), `incomplete` (some items unpriced and not already over). Thresholds use exact amounts. `remaining` is negative when over; `utilization_percent` is `null` for a ₹0 budget; with no budget `remaining`, `over_budget_amount` and `utilization_percent` are `null`.

**Errors**: `401`, `404`.

### 10.4 `PUT /lists/{list_id}/budget`

**Request**: `{ "budget": "2500" }` (decimal string or int, ≥ 0, ≤ 2 dp); `{ "budget": null }` removes it. Same validation and storage as `PATCH /lists/{id}` (`shopping_lists.budget`).
**Response `200`**: as 10.3. **Errors**: `401`, `404`, `422` (missing key, negative, float, more than 2 dp, not a number).

---

## 11. Health

### 11.1 `GET /health`

**Response `200`**: `{ "status": "ok", "database": "ok", "ocr_engine": "ok", "version": "0.1.0" }`
**Response `503`**: same shape with `status` and `database` set to `"unavailable"`.

Component values: `ok` · `unavailable`. `ocr_engine` reports whether the Tesseract binary can actually be run (checked with `tesseract --version`, cached for 60 s).

**Overall `status` follows the database only** (decided in Sprint 5, replacing the earlier plan that a missing OCR engine would make the service unavailable): without Tesseract every feature except image upload still works, and a `503` health check would make a load balancer take the whole API out of rotation. OCR requests themselves answer `503` in that case.

---

## 12. Status-code summary

| Code | Used for |
|---|---|
| 200 | Successful read / update / computation |
| 201 | Resource created (register, list, item(s), OCR extraction) |
| 204 | Delete, logout |
| 400 / 401 / 403 / 404 / 409 / 413 / 415 / 422 / 429 | See §2.5 |
| 500 / 503 / 504 | Server-side failures |
