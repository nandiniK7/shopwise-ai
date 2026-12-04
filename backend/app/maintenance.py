"""Maintenance commands, run by hand or from a scheduler (cron / Task Scheduler)::

    uv run python -m app.maintenance purge-refresh-tokens [--grace-days 1] [--dry-run]
    uv run python -m app.maintenance seed-catalogue

``seed-catalogue`` imports the DEMO catalogue from ``backend/seed/`` (fictional
providers, illustrative prices). It is idempotent: a second run reports every
row as unchanged.

``purge-refresh-tokens`` deletes refresh-token rows that expired more than
``--grace-days`` ago. Expired tokens are useless (refresh rejects them), so
deleting them only reclaims space. The grace period keeps recently expired rows
for a short while for investigating suspicious activity. Rows that are revoked
but not yet expired are never deleted: they power reuse detection.

Safe to run at any time and repeatedly (idempotent), including while the API is
serving traffic: it is a single short DELETE in its own transaction.
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.security import utcnow
from app.db.session import create_db_engine, create_session_factory
from app.models.refresh_token import RefreshToken
from app.providers.seed import SeedCatalogProvider
from app.repositories.refresh_tokens import RefreshTokenRepository
from app.services.catalogue_seed import CatalogueSeeder

logger = logging.getLogger(__name__)

DEFAULT_GRACE_DAYS = 1


def purge_expired_refresh_tokens(
    session: Session, *, now: datetime, grace: timedelta, dry_run: bool = False
) -> int:
    """Delete (or with ``dry_run`` just count) tokens expired before ``now - grace``."""
    if grace < timedelta(0):
        raise ValueError("grace must not be negative")
    cutoff = now - grace
    if dry_run:
        count = session.scalar(
            select(func.count()).select_from(RefreshToken).where(RefreshToken.expires_at < cutoff)
        )
        return int(count or 0)
    deleted = RefreshTokenRepository(session).delete_expired_before(cutoff)
    session.commit()
    return deleted


def _seed_catalogue(settings: Settings) -> int:
    engine = create_db_engine(settings)
    try:
        with create_session_factory(engine)() as session:
            report = CatalogueSeeder(session).run(SeedCatalogProvider())
    finally:
        engine.dispose()
    print(json.dumps(report.as_dict(), sort_keys=True))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.maintenance")
    commands = parser.add_subparsers(dest="command", required=True)
    purge = commands.add_parser("purge-refresh-tokens", help="delete long-expired refresh tokens")
    purge.add_argument("--grace-days", type=int, default=DEFAULT_GRACE_DAYS)
    purge.add_argument("--dry-run", action="store_true", help="count only, delete nothing")
    commands.add_parser("seed-catalogue", help="import the demo catalogue (idempotent)")
    args = parser.parse_args(argv)
    if args.command == "purge-refresh-tokens" and args.grace_days < 0:
        parser.error("--grace-days must be >= 0")

    settings = get_settings()
    configure_logging(settings.log_level)
    if args.command == "seed-catalogue":
        return _seed_catalogue(settings)
    engine = create_db_engine(settings)
    try:
        with create_session_factory(engine)() as session:
            count = purge_expired_refresh_tokens(
                session, now=utcnow(), grace=timedelta(days=args.grace_days), dry_run=args.dry_run
            )
    finally:
        engine.dispose()
    logger.info(
        "refresh token purge finished",
        extra={"count": count, "dry_run": args.dry_run, "grace_days": args.grace_days},
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
