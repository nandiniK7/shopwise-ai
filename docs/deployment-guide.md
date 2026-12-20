# ShopWise AI — production deployment

## Scope and release status

The V1 demo is a real Next.js + FastAPI + PostgreSQL application with OCR, account isolation, lists, explainable matching and price/budget comparison. Its 181 products and 470 offers are seeded examples from fictional retailers. Prices are not live, and checkout, delivery fees and third-party cart automation are not implemented. A public URL must not be described as verified until the checks below pass there.

## 1. Production architecture

Browser (HTTPS) → Caddy → Next.js → FastAPI → PostgreSQL 17.

The Next.js build rewrites same-origin /api/v1 requests to the private API. This preserves first-party refresh cookies. The API container includes Tesseract and is not exposed on a public port. Migrations and catalogue seeding run independently of server startup. Single API replica only: the rate limiter is process-local.

## 2. Prerequisites

- Docker Engine/Desktop with Compose v2, a host with sufficient build memory/disk, and a reachable PostgreSQL 17 database dedicated to ShopWise. The DB role must be able to apply migrations and enable pg_trgm (coordinate with a DB administrator if needed).
- For a public demo: an HTTPS hostname pointing to your server, and inbound 80/443 for Caddy. Review provider pricing/usage limits before provisioning. Do not expose PostgreSQL or FastAPI to the public Internet.
- A unique, random JWT secret and DB credentials. Use SSL with a remote database, preferably verify-full with the provider CA where supported. No credentials belong in Git or the frontend environment.

## 3. Configure and deploy

From the repository root:

```bash
cp .env.production.example .env.production
chmod 600 .env.production
# Set DATABASE_URL, JWT_SECRET_KEY and CORS_ALLOWED_ORIGINS in that file.
# Check that .env.production is ignored before committing anything.
git check-ignore .env.production
export SITE_ADDRESS=shopwise.example.com   # replace with YOUR HTTPS hostname
# CORS_ALLOWED_ORIGINS must match https://$SITE_ADDRESS in .env.production.
docker compose -f docker-compose.prod.yml --profile proxy config --quiet
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml run --rm migrate
docker compose -f docker-compose.prod.yml run --rm migrate python -m app.maintenance seed-catalogue
docker compose -f docker-compose.prod.yml --profile proxy up -d --wait
```

The standard Compose file uses an external database and does NOT create one. Do not point it at an unrelated or production database you do not own. The seed command is for the clearly labelled demo catalogue and is idempotent. For local TLS rehearsal, choose SITE_ADDRESS=localhost and CORS_ALLOWED_ORIGINS=https://localhost; trust Caddy's local CA only in your designated development trust store, never disable certificate validation for a public deployment.

## 4. Verify the release

```bash
docker compose -f docker-compose.prod.yml --profile proxy ps
curl --fail --show-error https://YOUR_HOST/api/v1/health
curl --fail --show-error --head https://YOUR_HOST/login
```

The health response must report a healthy database and an available OCR engine. Check that responses have HTTPS/security headers, and that protected routes reject unauthenticated requests. Use a fresh synthetic test account to register, sign out/in, reload (refresh cookie should be Secure/HttpOnly), create a list, paste text, upload a non-sensitive sample image, review/edit OCR suggestions, find products, compare prices, set a budget, and mark an item purchased. Verify a separate test account cannot access the first account's list. Confirm demo badges and incomplete-basket warnings, including on a narrow screen. Verify no public DB/API port. Document the tested URL, date, commit, CI run, and failures rather than assuming success.

## 5. Troubleshooting and rollback

- 502 / unreachable API: inspect container health and backend logs; verify migrations, credentials, network and database TLS. For a separate frontend host (e.g. Vercel), BACKEND_URL must be configured at build time and point to the reachable HTTPS API. Redeploy after changing it; never place secrets in NEXT_PUBLIC variables. Keep the same-origin rewrite and secure cookies.
- OCR 503: inspect /health, confirm Tesseract and the English language pack in the backend image, and check concurrency/timeouts.
- 429: inspect per-client rate limits and actual trusted proxy addresses; do not trust arbitrary forwarded IP headers.
- Missing products: check seed-catalogue ran after migrations against the intended database.
- Before upgrades, take a provider-supported verified database backup and record the last working commit/image tags. On a failed deployment, restore the previous application image only if its schema is compatible. Do not run a destructive downgrade on real data without a tested recovery plan and explicit approval.

## 6. Definition of deployed

- [ ] CI passes on the release commit (backend, frontend, E2E, image build and production smoke).
- [ ] Dedicated DB and HTTPS hosting provisioned; configuration and migrations validated.
- [ ] Public health endpoint and full user journey manually verified.
- [ ] Demo catalogue disclosure, known limitations and a truthful deployment URL recorded.

LLM-assisted parsing and real retailer integrations require separate evaluation, credentials/official API eligibility and cost review. They are not implied by passing V1 checks.
