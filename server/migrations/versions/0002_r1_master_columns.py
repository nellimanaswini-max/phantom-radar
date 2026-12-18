"""Add official R1 nullable store and SKU master metadata columns.

Revision ID: 0002_r1_master_columns
Revises: 0001_initial
Create Date: 2026-12-17 16:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_r1_master_columns"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("stores", sa.Column("size_sqft", sa.Integer(), nullable=True))
    op.add_column("stores", sa.Column("city", sa.String(length=128), nullable=True))
    op.add_column("stores", sa.Column("state", sa.String(length=128), nullable=True))
    op.add_column("stores", sa.Column("city_tier", sa.Integer(), nullable=True))
    op.add_column("stores", sa.Column("opening_date", sa.Date(), nullable=True))
    op.add_column("stores", sa.Column("label_split", sa.String(length=32), nullable=True))

    op.add_column("skus", sa.Column("sub_category", sa.String(length=128), nullable=True))
    op.add_column("skus", sa.Column("brand", sa.String(length=128), nullable=True))
    op.add_column("skus", sa.Column("pack_size", sa.String(length=64), nullable=True))
    op.add_column("skus", sa.Column("unit_cost", sa.Float(), nullable=True))
    op.add_column("skus", sa.Column("shelf_life_class", sa.String(length=32), nullable=True))
    op.add_column("skus", sa.Column("case_pack", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("skus", "case_pack")
    op.drop_column("skus", "shelf_life_class")
    op.drop_column("skus", "unit_cost")
    op.drop_column("skus", "pack_size")
    op.drop_column("skus", "brand")
    op.drop_column("skus", "sub_category")

    op.drop_column("stores", "label_split")
    op.drop_column("stores", "opening_date")
    op.drop_column("stores", "city_tier")
    op.drop_column("stores", "state")
    op.drop_column("stores", "city")
    op.drop_column("stores", "size_sqft")
