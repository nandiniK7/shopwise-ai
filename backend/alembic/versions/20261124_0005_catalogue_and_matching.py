"""catalogue (categories, brands, providers, products, offers) + product_matches (Sprint 6)

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-24

Matches app/models/catalogue.py (docs/database-design.md §4.6-4.11) and adds the
foreign key on shopping_list_items.selected_offer_id deferred since 0003.
Deviation from the design doc, documented there: an extra trigram index on
products.search_document (brand aliases + category) and match_type 'manual'.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        sa.UniqueConstraint("slug", name=op.f("uq_categories_slug")),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["categories.id"],
            name=op.f("fk_categories_parent_id_categories"), ondelete="RESTRICT",
        ),
    )  # fmt: skip
    op.create_index(op.f("ix_categories_parent_id"), "categories", ["parent_id"])

    op.create_table(
        "brands",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=100), nullable=False),
        sa.Column(
            "aliases", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brands")),
        sa.UniqueConstraint("normalized_name", name=op.f("uq_brands_normalized_name")),
        sa.CheckConstraint(
            "normalized_name = lower(normalized_name)", name=op.f("ck_brands_normalized_lowercase")
        ),
    )
    op.create_index("ix_brands_aliases", "brands", ["aliases"], postgresql_using="gin")

    op.create_table(
        "providers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("website_url", sa.String(length=255), nullable=True),
        sa.Column(
            "integration_status", sa.String(length=20), server_default="demo", nullable=False
        ),
        sa.Column("is_fictional", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_providers")),
        sa.UniqueConstraint("code", name=op.f("uq_providers_code")),
        sa.CheckConstraint(
            "integration_status IN ('demo', 'planned', 'active', 'disabled')",
            name=op.f("ck_providers_integration_status_valid"),
        ),
        sa.CheckConstraint(
            "NOT is_fictional OR integration_status = 'demo'",
            name=op.f("ck_providers_fictional_is_demo"),
        ),
        sa.CheckConstraint(
            "website_url IS NULL OR website_url LIKE 'https://%'",
            name=op.f("ck_providers_website_https"),
        ),
    )

    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.Column("brand_id", sa.Uuid(), nullable=True),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("variant", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("package_quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("package_unit", sa.String(length=10), nullable=False),
        sa.Column("pack_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("unit_dimension", sa.String(length=10), nullable=False),
        sa.Column("base_quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("data_source", sa.String(length=10), server_default="seed", nullable=False),
        sa.Column("search_document", sa.Text(), nullable=False),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple'::regconfig, search_document)", persisted=True),
            nullable=False,
        ),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.CheckConstraint(
            "package_quantity > 0", name=op.f("ck_products_package_quantity_positive")
        ),
        sa.CheckConstraint("pack_count >= 1", name=op.f("ck_products_pack_count_positive")),
        sa.CheckConstraint("base_quantity > 0", name=op.f("ck_products_base_quantity_positive")),
        sa.CheckConstraint(
            "unit_dimension IN ('mass', 'volume', 'count')",
            name=op.f("ck_products_unit_dimension_valid"),
        ),
        sa.CheckConstraint(
            "data_source IN ('seed', 'live')", name=op.f("ck_products_data_source_valid")
        ),
        sa.CheckConstraint(
            "normalized_name = lower(normalized_name)",
            name=op.f("ck_products_normalized_lowercase"),
        ),
        sa.UniqueConstraint(
            "brand_id", "normalized_name", "variant", "unit_dimension", "base_quantity",
            "pack_count", name="uq_products_identity", postgresql_nulls_not_distinct=True,
        ),
        sa.ForeignKeyConstraint(
            ["brand_id"], ["brands.id"], name=op.f("fk_products_brand_id_brands"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["categories.id"],
            name=op.f("fk_products_category_id_categories"), ondelete="RESTRICT",
        ),
    )  # fmt: skip
    op.create_index(op.f("ix_products_brand_id"), "products", ["brand_id"])
    op.create_index(op.f("ix_products_category_id"), "products", ["category_id"])
    op.create_index(
        "ix_products_normalized_name_trgm", "products", ["normalized_name"],
        postgresql_using="gin", postgresql_ops={"normalized_name": "gin_trgm_ops"},
    )  # fmt: skip
    op.create_index(
        "ix_products_search_document_trgm", "products", ["search_document"],
        postgresql_using="gin", postgresql_ops={"search_document": "gin_trgm_ops"},
    )  # fmt: skip
    op.create_index(
        "ix_products_search_vector", "products", ["search_vector"], postgresql_using="gin"
    )

    op.create_table(
        "product_offers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("mrp", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.CHAR(length=3), server_default="INR", nullable=False),
        sa.Column("product_url", sa.Text(), nullable=True),
        sa.Column("availability", sa.String(length=15), server_default="unknown", nullable=False),
        sa.Column("data_source", sa.String(length=10), server_default="seed", nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_offers")),
        sa.CheckConstraint("price >= 0", name=op.f("ck_product_offers_price_non_negative")),
        sa.CheckConstraint(
            "mrp IS NULL OR mrp >= price", name=op.f("ck_product_offers_mrp_not_below_price")
        ),
        sa.CheckConstraint(
            "availability IN ('in_stock', 'out_of_stock', 'unknown')",
            name=op.f("ck_product_offers_availability_valid"),
        ),
        sa.CheckConstraint(
            "data_source IN ('seed', 'live')", name=op.f("ck_product_offers_data_source_valid")
        ),
        sa.CheckConstraint(
            "product_url IS NULL OR product_url LIKE 'https://%'",
            name=op.f("ck_product_offers_product_url_https"),
        ),
        sa.UniqueConstraint(
            "product_id", "provider_id", name="uq_product_offers_product_provider"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"],
            name=op.f("fk_product_offers_product_id_products"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["provider_id"], ["providers.id"],
            name=op.f("fk_product_offers_provider_id_providers"), ondelete="RESTRICT",
        ),
    )  # fmt: skip
    op.create_index("ix_product_offers_price", "product_offers", ["price"])
    op.create_index(op.f("ix_product_offers_provider_id"), "product_offers", ["provider_id"])

    op.create_table(
        "product_matches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("shopping_list_item_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("match_type", sa.String(length=12), nullable=False),
        sa.Column("score", sa.Numeric(5, 4), nullable=False),
        sa.Column("rank", sa.SmallInteger(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("algorithm_version", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_matches")),
        sa.CheckConstraint(
            "match_type IN ('exact', 'alternative', 'manual')",
            name=op.f("ck_product_matches_match_type_valid"),
        ),
        sa.CheckConstraint(
            "score >= 0 AND score <= 1", name=op.f("ck_product_matches_score_range")
        ),
        sa.CheckConstraint("rank >= 1", name=op.f("ck_product_matches_rank_positive")),
        sa.UniqueConstraint(
            "shopping_list_item_id", "product_id", "algorithm_version",
            name="uq_product_matches_item_product_version",
        ),
        sa.ForeignKeyConstraint(
            ["shopping_list_item_id"], ["shopping_list_items.id"],
            name=op.f("fk_product_matches_shopping_list_item_id_shopping_list_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"],
            name=op.f("fk_product_matches_product_id_products"), ondelete="CASCADE",
        ),
    )  # fmt: skip
    op.create_index(
        "ix_product_matches_item_version_rank",
        "product_matches",
        ["shopping_list_item_id", "algorithm_version", "rank"],
    )
    op.create_index(op.f("ix_product_matches_product_id"), "product_matches", ["product_id"])

    op.create_foreign_key(
        op.f("fk_shopping_list_items_selected_offer_id_product_offers"),
        "shopping_list_items", "product_offers", ["selected_offer_id"], ["id"],
        ondelete="SET NULL",
    )  # fmt: skip


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_shopping_list_items_selected_offer_id_product_offers"),
        "shopping_list_items",
        type_="foreignkey",
    )
    op.drop_table("product_matches")
    op.drop_table("product_offers")
    op.drop_table("products")
    op.drop_table("providers")
    op.drop_table("brands")
    op.drop_table("categories")
