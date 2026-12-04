# ShopWise AI — Backend

FastAPI + SQLAlchemy 2.0 (sync) + PostgreSQL 17. See the project [README](../README.md) and [docs](../docs/).

Quick start (from the repository root):

```bash
cp .env.example .env              # then edit values
docker compose up -d db           # PostgreSQL 17 (+ shopwise_test database)
cd backend
uv sync                           # create .venv from uv.lock
uv run alembic upgrade head       # apply migrations
uv run python -m app --reload       # = uvicorn app.main:app --no-proxy-headers
# → http://localhost:8000/api/v1/health
```

Checks:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest                     # DB tests skip if PostgreSQL is unreachable
REQUIRE_DB=1 uv run pytest        # DB tests fail instead of skip (used in CI)
```

Maintenance (safe to schedule, e.g. daily):

```bash
uv run python -m app.maintenance purge-refresh-tokens --dry-run   # count only
uv run python -m app.maintenance purge-refresh-tokens             # delete tokens expired > 1 day ago
```

> Do not start the server with plain `uvicorn app.main:app`: uvicorn then trusts
> `X-Forwarded-For` from 127.0.0.1 (the Next.js proxy), which forwards the header
> unchanged from browsers. Use `python -m app` or add `--no-proxy-headers`.

> **Windows + Smart App Control:** if Windows blocks `pytest.exe` or psycopg's
> `libpq` DLL ("An Application Control policy has blocked this file"), run tools as
> modules (`uv run python -m pytest`, `uv run python -m alembic ...`). The psycopg
> DLL block cannot be worked around that way; run the backend inside Docker/WSL or
> rely on CI for database tests.
