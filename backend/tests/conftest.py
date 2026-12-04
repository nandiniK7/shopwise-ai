"""Shared pytest fixtures.

Database tests use a *real* PostgreSQL test database (ADR-021), located via
``TEST_DATABASE_URL`` (environment variable, or the repository-root ``.env``).

* Locally, if that database is unreachable, ``db``-marked tests are **skipped**
  with a clear reason, so pure unit tests still run without Docker.
* With ``REQUIRE_DB=1`` (set in CI) an unreachable database **fails** the run,
  so CI can never pass by silently skipping the PostgreSQL tests.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import REPO_ROOT
from app.main import create_app
from app.providers.seed import SeedCatalogProvider
from app.services.catalogue_seed import CatalogueSeeder
from tests.fakes import FakeOcrEngine
from tests.helpers import alembic_config, make_settings


def _configured_test_database_url() -> str | None:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    env_file = REPO_ROOT / ".env"
    if env_file.exists():
        return dotenv_values(env_file).get("TEST_DATABASE_URL") or None
    return None


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """URL of a reachable PostgreSQL test database (skip or fail if there is none)."""
    require_db = os.environ.get("REQUIRE_DB") == "1"
    url = _configured_test_database_url()

    def unavailable(reason: str) -> None:
        if require_db:
            pytest.fail(f"REQUIRE_DB=1 but {reason}", pytrace=False)
        pytest.skip(reason)

    if not url:
        unavailable("TEST_DATABASE_URL is not set")
        raise AssertionError("unreachable")  # for type checkers; skip/fail raise

    engine = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        unavailable(f"PostgreSQL test database is unreachable ({type(exc).__name__})")
    finally:
        engine.dispose()
    return url


@pytest.fixture(scope="session")
def migrated_database_url(test_database_url: str) -> str:
    """The test database upgraded to the latest migration (once per test run)."""
    command.upgrade(alembic_config(test_database_url), "head")
    return test_database_url


@pytest.fixture
def ocr_engine() -> FakeOcrEngine:
    """The OCR engine db_app uses; override this fixture to script other results."""
    return FakeOcrEngine()


@pytest.fixture
def db_app(migrated_database_url: str, ocr_engine: FakeOcrEngine) -> Iterator[FastAPI]:
    """An app on the real test database, emptied first so every test is isolated."""
    engine = create_engine(migrated_database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "TRUNCATE users, refresh_tokens, shopping_lists, shopping_list_items,"
                    " product_matches, ocr_extractions"
                )
            )
            seeded = connection.execute(text("SELECT EXISTS (SELECT 1 FROM products)")).scalar()
        if not seeded:
            # The demo catalogue is shared, read-only reference data: seeded once
            # (again only if a migration test downgraded the schema meanwhile).
            with Session(engine) as session:
                CatalogueSeeder(session).run(SeedCatalogProvider())
    finally:
        engine.dispose()
    app = create_app(make_settings(database_url=migrated_database_url), ocr_engine=ocr_engine)
    yield app
    app.state.engine.dispose()


@pytest.fixture
def db_client(db_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(db_app) as client:
        yield client


@pytest.fixture
def db_session(db_app: FastAPI) -> Iterator[Session]:
    """A session for inspecting or arranging database state directly."""
    session = db_app.state.session_factory()
    try:
        yield session
    finally:
        session.close()
