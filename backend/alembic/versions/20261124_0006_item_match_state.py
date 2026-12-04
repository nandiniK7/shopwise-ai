"""shopping_list_items: matched_at + unmatched_reason (Sprint 6)

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-24

Records when ``rules-v1`` last ran for an item and, when it found nothing, why.
Without these an item with zero stored matches is ambiguous after a reload:
"never matched" and "matched, nothing found" look the same. Both are cleared
when the item's requirement (name, brand, quantity) changes.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "shopping_list_items", sa.Column("matched_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "shopping_list_items", sa.Column("unmatched_reason", sa.String(length=30), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_shopping_list_items_unmatched_reason_valid"),
        "shopping_list_items",
        "unmatched_reason IS NULL OR unmatched_reason IN "
        "('no_candidates', 'all_incompatible_dimension', 'below_threshold')",
    )
    op.create_check_constraint(
        op.f("ck_shopping_list_items_unmatched_reason_needs_run"),
        "shopping_list_items",
        "unmatched_reason IS NULL OR matched_at IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_shopping_list_items_unmatched_reason_needs_run"),
        "shopping_list_items",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_shopping_list_items_unmatched_reason_valid"), "shopping_list_items", type_="check"
    )
    op.drop_column("shopping_list_items", "unmatched_reason")
    op.drop_column("shopping_list_items", "matched_at")
