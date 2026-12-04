"""Tests against a real PostgreSQL 17 test database (ADR-021).

Skipped locally when the database is unreachable; with REQUIRE_DB=1 (CI) they
fail instead, so they can never be silently bypassed.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from alembic import command
from app.main import create_app
from tests.fakes import FakeOcrEngine
from tests.helpers import alembic_config, make_settings

pytestmark = pytest.mark.db


def extension_installed(database_url: str, name: str) -> bool:
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = :name"), {"name": name}
            ).first()
            return row is not None
    finally:
        engine.dispose()


def test_tests_run_against_postgresql_17(test_database_url: str) -> None:
    """Guards ADR-021: the suite must use real PostgreSQL 17, never a substitute."""
    engine = create_engine(test_database_url)
    try:
        with engine.connect() as connection:
            assert connection.dialect.name == "postgresql"
            version = connection.execute(text("SHOW server_version_num")).scalar_one()
    finally:
        engine.dispose()
    assert 170000 <= int(version) < 180000


def test_health_ok_when_database_is_available(test_database_url: str) -> None:
    app = create_app(make_settings(database_url=test_database_url), ocr_engine=FakeOcrEngine())
    # "with" runs the app's lifespan, whose shutdown disposes the connection pool.
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "ocr_engine": "ok",
        "version": "0.1.0",
    }


def test_get_db_session_dependency_executes_queries(test_database_url: str) -> None:
    from fastapi import Depends
    from sqlalchemy.orm import Session

    from app.db.session import get_db

    app = create_app(make_settings(database_url=test_database_url))

    @app.get("/_test/db")
    def query(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI idiom
        return {"value": db.execute(text("SELECT 41 + 1")).scalar_one()}

    with TestClient(app) as client:
        assert client.get("/_test/db").json() == {"value": 42}


def test_migrations_upgrade_and_downgrade(test_database_url: str) -> None:
    config = alembic_config(test_database_url)

    command.upgrade(config, "head")
    assert extension_installed(test_database_url, "pg_trgm")

    # pg_trgm actually works (used for fuzzy search from Sprint 6).
    engine = create_engine(test_database_url)
    try:
        with engine.connect() as connection:
            score = connection.execute(
                text("SELECT similarity('aashirvaad atta', 'ashirvad ata')")
            ).scalar_one()
    finally:
        engine.dispose()
    assert score > 0.3

    command.downgrade(config, "base")
    assert not extension_installed(test_database_url, "pg_trgm")

    # Leave the database migrated for anything that runs afterwards.
    command.upgrade(config, "head")
    assert extension_installed(test_database_url, "pg_trgm")
