"""shopping_lists and shopping_list_items (Sprint 4)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-23

Matches app/models/shopping_list.py (docs/database-design.md §4.3-4.4).
``ocr_extraction_id`` / ``selected_offer_id`` get their foreign keys in the
migrations that create ``ocr_extractions`` (Sprint 5) and ``product_offers``
(Sprint 6); their indexes exist already.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shopping_lists",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("budget", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.CHAR(length=3), server_default="INR", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shopping_lists")),
        sa.CheckConstraint("length(trim(name)) > 0", name=op.f("ck_shopping_lists_name_not_blank")),
        sa.CheckConstraint(
            "budget IS NULL OR budget >= 0", name=op.f("ck_shopping_lists_budget_non_negative")
        ),
        sa.CheckConstraint("currency = 'INR'", name=op.f("ck_shopping_lists_currency_inr")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_shopping_lists_user_id_users"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_shopping_lists_user_id_updated_at",
        "shopping_lists",
        ["user_id", sa.text("updated_at DESC")],
    )

    op.create_table(
        "shopping_list_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shopping_list_id", sa.Uuid(), nullable=False),
        sa.Column("raw_text", sa.String(length=500), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("requested_quantity", sa.Numeric(12, 3), nullable=True),
        sa.Column("requested_unit", sa.String(length=10), nullable=True),
        sa.Column("unit_dimension", sa.String(length=10), nullable=True),
        sa.Column("requested_base_quantity", sa.Numeric(14, 3), nullable=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_completed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("source", sa.String(length=10), server_default="manual", nullable=False),
        sa.Column("ocr_extraction_id", sa.Uuid(), nullable=True),
        sa.Column("selected_offer_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shopping_list_items")),
        sa.CheckConstraint(
            "requested_quantity > 0", name=op.f("ck_shopping_list_items_quantity_positive")
        ),
        sa.CheckConstraint(
            "unit_dimension IS NULL OR unit_dimension IN ('mass', 'volume', 'count')",
            name=op.f("ck_shopping_list_items_unit_dimension_valid"),
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'text', 'ocr')", name=op.f("ck_shopping_list_items_source_valid")
        ),
        sa.CheckConstraint(
            "length(trim(normalized_name)) > 0",
            name=op.f("ck_shopping_list_items_name_not_blank"),
        ),
        sa.CheckConstraint(
            "position >= 0", name=op.f("ck_shopping_list_items_position_non_negative")
        ),
        sa.CheckConstraint(
            "(requested_quantity IS NULL AND requested_unit IS NULL"
            " AND unit_dimension IS NULL AND requested_base_quantity IS NULL)"
            " OR (requested_quantity IS NOT NULL AND requested_unit IS NOT NULL"
            " AND unit_dimension IS NOT NULL AND requested_base_quantity IS NOT NULL)",
            name=op.f("ck_shopping_list_items_quantity_all_or_nothing"),
        ),
        sa.ForeignKeyConstraint(
            ["shopping_list_id"],
            ["shopping_lists.id"],
            name=op.f("fk_shopping_list_items_shopping_list_id_shopping_lists"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_shopping_list_items_list_position",
        "shopping_list_items",
        ["shopping_list_id", "position"],
    )
    op.create_index(
        op.f("ix_shopping_list_items_ocr_extraction_id"),
        "shopping_list_items",
        ["ocr_extraction_id"],
    )
    op.create_index(
        op.f("ix_shopping_list_items_selected_offer_id"),
        "shopping_list_items",
        ["selected_offer_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_shopping_list_items_selected_offer_id"), "shopping_list_items")
    op.drop_index(op.f("ix_shopping_list_items_ocr_extraction_id"), "shopping_list_items")
    op.drop_index("ix_shopping_list_items_list_position", "shopping_list_items")
    op.drop_table("shopping_list_items")
    op.drop_index("ix_shopping_lists_user_id_updated_at", "shopping_lists")
    op.drop_table("shopping_lists")
