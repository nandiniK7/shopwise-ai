"""The hand-written migrations must produce exactly the schema the ORM models
describe. If someone changes a model without a migration (or vice versa), this
test fails with the list of differences."""

from __future__ import annotations

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

import app.models  # noqa: F401  (registers all tables)
from alembic import command
from app.db.base import Base
from tests.helpers import alembic_config

pytestmark = pytest.mark.db


def test_migrated_schema_matches_models(migrated_database_url: str) -> None:
    engine = create_engine(migrated_database_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(connection, opts={"compare_type": True})
            differences = compare_metadata(context, Base.metadata)
    finally:
        engine.dispose()
    assert differences == []


def table_names(database_url: str) -> set[str]:
    engine = create_engine(database_url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_auth_migration_downgrades_cleanly(migrated_database_url: str) -> None:
    config = alembic_config(migrated_database_url)
    try:
        command.downgrade(config, "0001")
        assert {"users", "refresh_tokens"}.isdisjoint(table_names(migrated_database_url))
    finally:
        command.upgrade(config, "head")  # leave the database ready for other tests
    assert {"users", "refresh_tokens"} <= table_names(migrated_database_url)
