"""Catalogue and matching tables (docs/database-design.md §4.6-4.11).

Every price row carries ``data_source`` ("seed" = illustrative demo data,
"live" = from a real provider; none exist in the MVP). Fictional providers can
never be marked active (CHECK constraint).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

MATCH_TYPES = ("exact", "alternative", "manual")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )

    parent: Mapped[Category | None] = relationship(remote_side="Category.id", lazy="joined")


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (
        CheckConstraint("normalized_name = lower(normalized_name)", name="normalized_lowercase"),
        Index("ix_brands_aliases", "aliases", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(100), unique=True)
    aliases: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )


class Provider(Base):
    __tablename__ = "providers"
    __table_args__ = (
        CheckConstraint(
            "integration_status IN ('demo', 'planned', 'active', 'disabled')",
            name="integration_status_valid",
        ),
        # A fictional provider can never be presented as a real integration.
        CheckConstraint(
            "NOT is_fictional OR integration_status = 'demo'", name="fictional_is_demo"
        ),
        CheckConstraint(
            "website_url IS NULL OR website_url LIKE 'https://%'", name="website_https"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    website_url: Mapped[str | None] = mapped_column(String(255))
    integration_status: Mapped[str] = mapped_column(
        String(20), default="demo", server_default="demo"
    )
    is_fictional: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("package_quantity > 0", name="package_quantity_positive"),
        CheckConstraint("pack_count >= 1", name="pack_count_positive"),
        CheckConstraint("base_quantity > 0", name="base_quantity_positive"),
        CheckConstraint(
            "unit_dimension IN ('mass', 'volume', 'count')", name="unit_dimension_valid"
        ),
        CheckConstraint("data_source IN ('seed', 'live')", name="data_source_valid"),
        CheckConstraint("normalized_name = lower(normalized_name)", name="normalized_lowercase"),
        # PostgreSQL 15+: two unbranded "onion 1 kg" rows count as duplicates.
        UniqueConstraint(
            "brand_id",
            "normalized_name",
            "variant",
            "unit_dimension",
            "base_quantity",
            "pack_count",
            name="uq_products_identity",
            postgresql_nulls_not_distinct=True,
        ),
        Index(
            "ix_products_normalized_name_trgm",
            "normalized_name",
            postgresql_using="gin",
            postgresql_ops={"normalized_name": "gin_trgm_ops"},
        ),
        # Also index search_document (it holds brand aliases and the category), so a
        # misspelt brand ("ashirvad") finds its products through the index.
        Index(
            "ix_products_search_document_trgm",
            "search_document",
            postgresql_using="gin",
            postgresql_ops={"search_document": "gin_trgm_ops"},
        ),
        Index("ix_products_search_vector", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    normalized_name: Mapped[str] = mapped_column(String(200))
    brand_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("brands.id", ondelete="RESTRICT"), index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )
    variant: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    package_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    package_unit: Mapped[str] = mapped_column(String(10))
    pack_count: Mapped[int] = mapped_column(default=1, server_default="1")
    unit_dimension: Mapped[str] = mapped_column(String(10))
    base_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    data_source: Mapped[str] = mapped_column(String(10), default="seed", server_default="seed")
    search_document: Mapped[str] = mapped_column(Text)
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple'::regconfig, search_document)", persisted=True)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    brand: Mapped[Brand | None] = relationship(lazy="joined")
    category: Mapped[Category] = relationship(lazy="joined")
    offers: Mapped[list[ProductOffer]] = relationship(
        back_populates="product", passive_deletes=True, order_by="ProductOffer.price"
    )


class ProductOffer(Base):
    __tablename__ = "product_offers"
    __table_args__ = (
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("mrp IS NULL OR mrp >= price", name="mrp_not_below_price"),
        CheckConstraint(
            "availability IN ('in_stock', 'out_of_stock', 'unknown')", name="availability_valid"
        ),
        CheckConstraint("data_source IN ('seed', 'live')", name="data_source_valid"),
        CheckConstraint(
            "product_url IS NULL OR product_url LIKE 'https://%'", name="product_url_https"
        ),
        UniqueConstraint("product_id", "provider_id", name="uq_product_offers_product_provider"),
        Index("ix_product_offers_price", "price"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("providers.id", ondelete="RESTRICT"), index=True
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    mrp: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(CHAR(3), default="INR", server_default="INR")
    product_url: Mapped[str | None] = mapped_column(Text)
    availability: Mapped[str] = mapped_column(
        String(15), default="unknown", server_default="unknown"
    )
    data_source: Mapped[str] = mapped_column(String(10), default="seed", server_default="seed")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    product: Mapped[Product] = relationship(back_populates="offers", lazy="joined")
    provider: Mapped[Provider] = relationship(lazy="joined")


class ProductMatch(Base):
    __tablename__ = "product_matches"
    __table_args__ = (
        CheckConstraint(
            "match_type IN ('exact', 'alternative', 'manual')", name="match_type_valid"
        ),
        CheckConstraint("score >= 0 AND score <= 1", name="score_range"),
        CheckConstraint("rank >= 1", name="rank_positive"),
        UniqueConstraint(
            "shopping_list_item_id",
            "product_id",
            "algorithm_version",
            name="uq_product_matches_item_product_version",
        ),
        Index(
            "ix_product_matches_item_version_rank",
            "shopping_list_item_id",
            "algorithm_version",
            "rank",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    shopping_list_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("shopping_list_items.id", ondelete="CASCADE")
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    match_type: Mapped[str] = mapped_column(String(12))
    score: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    rank: Mapped[int] = mapped_column(SmallInteger)
    reasons: Mapped[dict[str, Any]] = mapped_column(JSONB)
    algorithm_version: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship(lazy="joined")
