"""ocr_extractions + FK from shopping_list_items (Sprint 5)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-23

Matches app/models/ocr_extraction.py (docs/database-design.md §4.5) and adds the
foreign key on shopping_list_items.ocr_extraction_id that 0003 deferred (its
index already exists).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ocr_extractions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("shopping_list_id", sa.Uuid(), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=50), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("image_sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("image_width", sa.Integer(), nullable=False),
        sa.Column("image_height", sa.Integer(), nullable=False),
        sa.Column("engine", sa.String(length=50), nullable=False),
        sa.Column("engine_version", sa.String(length=50), nullable=False),
        sa.Column("languages", sa.String(length=50), nullable=False),
        sa.Column("preprocessing", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("mean_confidence", sa.Numeric(5, 2), nullable=True),
        sa.Column("parsed_items", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("parser_version", sa.String(length=20), nullable=True),
        sa.Column("error_code", sa.String(length=50), nullable=True),
        sa.Column("processing_ms", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ocr_extractions")),
        sa.CheckConstraint(
            "status IN ('succeeded', 'failed')", name=op.f("ck_ocr_extractions_status_valid")
        ),
        sa.CheckConstraint(
            "mean_confidence IS NULL OR (mean_confidence >= 0 AND mean_confidence <= 100)",
            name=op.f("ck_ocr_extractions_mean_confidence_range"),
        ),
        sa.CheckConstraint(
            "file_size_bytes > 0", name=op.f("ck_ocr_extractions_file_size_positive")
        ),
        sa.CheckConstraint(
            "image_width > 0 AND image_height > 0",
            name=op.f("ck_ocr_extractions_dimensions_positive"),
        ),
        sa.CheckConstraint(
            "processing_ms >= 0", name=op.f("ck_ocr_extractions_processing_ms_non_negative")
        ),
        sa.CheckConstraint(
            "char_length(image_sha256) = 64", name=op.f("ck_ocr_extractions_image_sha256_length")
        ),
        sa.CheckConstraint(
            "(status = 'succeeded' AND raw_text IS NOT NULL AND error_code IS NULL)"
            " OR (status = 'failed' AND error_code IS NOT NULL)",
            name=op.f("ck_ocr_extractions_status_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ocr_extractions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["shopping_list_id"],
            ["shopping_lists.id"],
            name=op.f("fk_ocr_extractions_shopping_list_id_shopping_lists"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_ocr_extractions_user_id_created_at",
        "ocr_extractions",
        ["user_id", sa.text("created_at DESC")],
    )
    op.create_index(
        op.f("ix_ocr_extractions_shopping_list_id"), "ocr_extractions", ["shopping_list_id"]
    )
    op.create_foreign_key(
        op.f("fk_shopping_list_items_ocr_extraction_id_ocr_extractions"),
        "shopping_list_items",
        "ocr_extractions",
        ["ocr_extraction_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_shopping_list_items_ocr_extraction_id_ocr_extractions"),
        "shopping_list_items",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_ocr_extractions_shopping_list_id"), "ocr_extractions")
    op.drop_index("ix_ocr_extractions_user_id_created_at", "ocr_extractions")
    op.drop_table("ocr_extractions")
