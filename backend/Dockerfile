# syntax=docker/dockerfile:1
# ShopWise AI — production API image (docs/deployment-guide.md).
#
#   docker build -t shopwise-api ./backend
#
# Configuration comes ONLY from environment variables at run time (no .env is
# copied: see .dockerignore). The app refuses to start in production with
# placeholder secrets, DEBUG=true, insecure cookies or http:// origins.

ARG PYTHON_IMAGE=python:3.12-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.8

# ---------------------------------------------------------------- uv binary
FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------- build
FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
# Runtime dependencies only (no pytest/ruff), exactly as locked.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

# ---------------------------------------------------------------- runtime
FROM ${PYTHON_IMAGE} AS runtime
# Tesseract for OCR (ADR-013). Without it the API still runs; OCR answers 503.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# Unprivileged user; the application code is owned by root and read-only to it.
RUN groupadd --system --gid 10001 shopwise \
    && useradd --system --uid 10001 --gid shopwise --no-create-home --shell /usr/sbin/nologin shopwise

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production

WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY alembic.ini ./
COPY alembic ./alembic
COPY seed ./seed
COPY app ./app

USER shopwise
EXPOSE 8000

# /api/v1/health answers 200 when the database is reachable, 503 otherwise.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, sys, urllib.request; port = os.getenv('PORT', '8000'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/health', timeout=4).status == 200 else 1)"]

# Exec form: uvicorn is PID 1 and receives SIGTERM directly for a graceful
# shutdown (in-flight requests finish, the DB pool is disposed in the lifespan).
# One process: the rate limiter is in-memory (ADR-020); scale with replicas only
# after moving it to a shared store.
CMD ["python", "-m", "app", "--host", "0.0.0.0", "--port", "8000"]
