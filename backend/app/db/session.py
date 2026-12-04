"""SQLAlchemy engine and session lifecycle.

One engine (with its connection pool) per application instance, created by the
app factory and stored on ``app.state``. Each request gets its own ``Session``
from :func:`get_db`, which is always closed when the request ends.
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


def create_db_engine(settings: Settings) -> Engine:
    """Create the engine. No connection is opened until the first query."""
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        # Test each pooled connection before use; transparently replaces connections
        # that died (e.g. DB restart) instead of failing the next request.
        pool_pre_ping=True,
        # Fail fast when the server is unreachable instead of hanging the request.
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
        # Never echo SQL here: statements can contain user data.
        echo=False,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Session factory bound to ``engine``.

    ``expire_on_commit=False`` keeps loaded attributes usable after commit, which
    is what we want when returning ORM objects to the response layer.
    """
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency yielding a request-scoped session.

    Services own transactions (commit/rollback); this dependency only guarantees
    the session is closed — returning its connection to the pool — even on errors.
    """
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
