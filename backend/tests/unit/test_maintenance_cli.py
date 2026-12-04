"""Argument handling of the maintenance CLI (database behaviour is tested in
tests/integration/test_refresh_token_purge.py)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.maintenance import main, purge_expired_refresh_tokens


def test_negative_grace_days_is_rejected_before_touching_the_database() -> None:
    with pytest.raises(SystemExit) as info:
        main(["purge-refresh-tokens", "--grace-days", "-1"])
    assert info.value.code == 2


def test_a_command_is_required() -> None:
    with pytest.raises(SystemExit):
        main([])


def test_negative_grace_is_rejected_by_the_function() -> None:
    with pytest.raises(ValueError, match="negative"):
        purge_expired_refresh_tokens(
            None,  # type: ignore[arg-type]  # never reached
            now=datetime.now(UTC),
            grace=timedelta(days=-1),
        )
