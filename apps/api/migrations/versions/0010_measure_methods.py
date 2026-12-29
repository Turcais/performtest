"""Ölçüm yöntemi: kamerayla ölçülen değişkenlerin kaydı (test_results.methods)

Revision ID: 0010
Revises: 0009

Boş olabilen sütun: tabloyu yeniden yazmaz, eski API sürümü sütunu görmeden çalışmayı sürdürür.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("test_results", sa.Column("methods", sa.JSON(), nullable=True))
    op.create_check_constraint(op.f("ck_test_results_methods_object"), "test_results",
                               "methods IS NULL OR json_typeof(methods) = 'object'")


def downgrade() -> None:
    op.drop_column("test_results", "methods")
