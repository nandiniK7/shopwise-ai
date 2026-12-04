"""``ocr_extractions`` (docs/database-design.md §4.5).

One row per OCR attempt that got past image decoding, successful or not. The
image itself is never stored: only its hash, size and dimensions. ``raw_text``
is the engine's output exactly as returned; ``parsed_items`` is what the
parser suggested (what the user was shown), so comparing it with the items the
user actually saved gives a labelled correction dataset.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

STATUSES = ("succeeded", "failed")


class OcrExtraction(Base):
    __tablename__ = "ocr_extractions"
    __table_args__ = (
        CheckConstraint("status IN ('succeeded', 'failed')", name="status_valid"),
        CheckConstraint(
            "mean_confidence IS NULL OR (mean_confidence >= 0 AND mean_confidence <= 100)",
            name="mean_confidence_range",
        ),
        CheckConstraint("file_size_bytes > 0", name="file_size_positive"),
        CheckConstraint("image_width > 0 AND image_height > 0", name="dimensions_positive"),
        CheckConstraint("processing_ms >= 0", name="processing_ms_non_negative"),
        CheckConstraint("char_length(image_sha256) = 64", name="image_sha256_length"),
        # A success always has text (possibly ""); a failure always says why.
        CheckConstraint(
            "(status = 'succeeded' AND raw_text IS NOT NULL AND error_code IS NULL)"
            " OR (status = 'failed' AND error_code IS NOT NULL)",
            name="status_consistent",
        ),
        # "My OCR history, newest first" (and covers the user_id foreign key).
        Index("ix_ocr_extractions_user_id_created_at", "user_id", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Deleting the list keeps the history (unlinked).
    shopping_list_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("shopping_lists.id", ondelete="SET NULL"), index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255))  # display only, never a path
    mime_type: Mapped[str] = mapped_column(String(50))  # detected by decoding
    file_size_bytes: Mapped[int]
    image_sha256: Mapped[str] = mapped_column(CHAR(64))
    image_width: Mapped[int]
    image_height: Mapped[int]
    engine: Mapped[str] = mapped_column(String(50))
    engine_version: Mapped[str] = mapped_column(String(50))
    languages: Mapped[str] = mapped_column(String(50))
    preprocessing: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(10))
    raw_text: Mapped[str | None] = mapped_column(Text)
    lines: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    mean_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    parsed_items: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    parser_version: Mapped[str | None] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(50))
    processing_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"OcrExtraction(id={self.id}, status={self.status})"
