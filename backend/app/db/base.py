"""Declarative base shared by all ORM models.

Alembic reads ``Base.metadata`` to compare models against the database. Model
modules live in ``app.models``; importing that package registers every table.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Deterministic constraint names make migrations reviewable and reversible:
# without them PostgreSQL invents names that differ between environments.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for SQLAlchemy 2.0 typed declarative models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
