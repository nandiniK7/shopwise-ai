"""``shopping_lists`` and ``shopping_list_items`` (docs/database-design.md §4.3-4.4).

``ocr_extraction_id`` references ``ocr_extractions`` (FK added in migration
0004, Sprint 5); ``selected_offer_id`` references ``product_offers`` (FK added
in 0005, Sprint 6).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.catalogue import ProductOffer

LIST_NAME_MAX_LENGTH = 100
ITEM_NAME_MAX_LENGTH = 200
BRAND_MAX_LENGTH = 100
RAW_TEXT_MAX_LENGTH = 500
ITEM_SOURCES = ("manual", "text", "ocr")
UNIT_DIMENSIONS = ("mass", "volume", "count")


class ShoppingList(Base):
    __tablename__ = "shopping_lists"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
        CheckConstraint("budget IS NULL OR budget >= 0", name="budget_non_negative"),
        CheckConstraint("currency = 'INR'", name="currency_inr"),
        # "My lists, most recent first" (and it covers the user_id foreign key).
        Index("ix_shopping_lists_user_id_updated_at", "user_id", text("updated_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(LIST_NAME_MAX_LENGTH))
    # Money: NUMERIC(12,2), never float (ADR-006).
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(CHAR(3), default="INR", server_default="INR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list[ShoppingListItem]] = relationship(
        back_populates="shopping_list",
        order_by="ShoppingListItem.position",
        # The database deletes items (ON DELETE CASCADE); the ORM must not try first.
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"ShoppingList(id={self.id})"


class ShoppingListItem(Base):
    __tablename__ = "shopping_list_items"
    __table_args__ = (
        CheckConstraint("requested_quantity > 0", name="quantity_positive"),
        CheckConstraint(
            "unit_dimension IS NULL OR unit_dimension IN ('mass', 'volume', 'count')",
            name="unit_dimension_valid",
        ),
        CheckConstraint("source IN ('manual', 'text', 'ocr')", name="source_valid"),
        CheckConstraint("length(trim(normalized_name)) > 0", name="name_not_blank"),
        CheckConstraint("position >= 0", name="position_non_negative"),
        # A quantity is all-or-nothing: never a number without a unit, or vice versa.
        CheckConstraint(
            "(requested_quantity IS NULL AND requested_unit IS NULL"
            " AND unit_dimension IS NULL AND requested_base_quantity IS NULL)"
            " OR (requested_quantity IS NOT NULL AND requested_unit IS NOT NULL"
            " AND unit_dimension IS NOT NULL AND requested_base_quantity IS NOT NULL)",
            name="quantity_all_or_nothing",
        ),
        Index("ix_shopping_list_items_list_position", "shopping_list_id", "position"),
        CheckConstraint(
            "unmatched_reason IS NULL OR unmatched_reason IN "
            "('no_candidates', 'all_incompatible_dimension', 'below_threshold')",
            name="unmatched_reason_valid",
        ),
        CheckConstraint(
            "unmatched_reason IS NULL OR matched_at IS NOT NULL", name="unmatched_reason_needs_run"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    shopping_list_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("shopping_lists.id", ondelete="CASCADE")
    )
    # The original text as typed or pasted. Never modified after creation.
    raw_text: Mapped[str] = mapped_column(String(RAW_TEXT_MAX_LENGTH))
    normalized_name: Mapped[str] = mapped_column(String(ITEM_NAME_MAX_LENGTH))
    brand: Mapped[str | None] = mapped_column(String(BRAND_MAX_LENGTH))
    requested_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    requested_unit: Mapped[str | None] = mapped_column(String(10))
    unit_dimension: Mapped[str | None] = mapped_column(String(10))
    requested_base_quantity: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    position: Mapped[int] = mapped_column(default=0, server_default="0")
    is_completed: Mapped[bool] = mapped_column(default=False, server_default=false())
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")
    # The extraction these items were confirmed from; history outlives the link.
    ocr_extraction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ocr_extractions.id", ondelete="SET NULL"), index=True
    )
    # The offer the user chose (from this item's matches); cleared when the offer goes.
    selected_offer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("product_offers.id", ondelete="SET NULL"), index=True
    )
    # When rules-v1 last ran for this item, and why it found nothing (if it didn't).
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unmatched_reason: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    shopping_list: Mapped[ShoppingList] = relationship(back_populates="items")
    # Loaded with the item so responses can show the selection after a reload.
    selected_offer: Mapped[ProductOffer | None] = relationship(lazy="joined")

    def __repr__(self) -> str:
        return f"ShoppingListItem(id={self.id})"
