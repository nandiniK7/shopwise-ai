"""Alembic migration environment.

URL resolution order:
1. ``sqlalchemy.url`` set programmatically on the Alembic Config (used by tests
   to migrate the test database);
2. otherwise ``DATABASE_URL`` from application settings.
"""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import create_engine, pool

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from alembic import context
from app.db.base import Base

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

# Models register their tables on Base.metadata; autogenerate compares against it.
target_metadata = Base.metadata


def _database_url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    from app.core.config import get_settings  # deferred: only needed without an explicit URL

    return get_settings().database_url.get_secret_value()


def run_migrations_offline() -> None:
    """Emit SQL to stdout instead of executing it (``alembic upgrade head --sql``)."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database inside a transaction.

    PostgreSQL supports transactional DDL, so a failing migration rolls back
    completely instead of leaving the schema half-changed.
    """
    # Fail fast (instead of hanging) when the database is unreachable.
    engine = create_engine(
        _database_url(), poolclass=pool.NullPool, connect_args={"connect_timeout": 10}
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
