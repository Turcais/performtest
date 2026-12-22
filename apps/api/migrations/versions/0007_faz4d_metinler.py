"""Faz 4d: arayüz ve rapor metinlerinde düzeltmeler + değişiklik geçmişi (yalnız ekleme)

Revision ID: 0007
Revises: 0006
"""
from __future__ import annotations

import re

import sqlalchemy as sa
from alembic import op

from performetre_api.config import get_settings

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def _app_role() -> str:
    role = get_settings().app_db_role
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError(f"Geçersiz uygulama rolü adı: {role!r}")
    return role


def upgrade() -> None:
    op.create_table(
        "text_overrides",
        sa.Column("area", sa.String(length=16), nullable=False),
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("locale", sa.String(length=5), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("reviewed", sa.String(length=32), nullable=True),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("area IN ('messages', 'reports')", name=op.f("ck_text_overrides_area")),
        sa.CheckConstraint("value IS NOT NULL OR reviewed IS NOT NULL", name=op.f("ck_text_overrides_not_empty")),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name=op.f("fk_text_overrides_updated_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("area", "key", "locale", name=op.f("pk_text_overrides")),
    )
    op.create_table(
        "text_revisions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("area", sa.String(length=16), nullable=False),
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("locale", sa.String(length=5), nullable=False),
        sa.Column("action", sa.String(length=10), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("reviewed", sa.Boolean(), nullable=False),
        sa.Column("changed_by", sa.UUID(), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"], name=op.f("fk_text_revisions_changed_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_text_revisions")),
    )
    op.create_index("ix_text_revisions_text", "text_revisions", ["area", "key", "locale", "id"])
    role = _app_role()
    op.execute(f"REVOKE ALL ON text_overrides, text_revisions FROM {role}")  # varsayılan yetkiler geniş olabilir
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON text_overrides TO {role}")
    op.execute(f"GRANT SELECT, INSERT ON text_revisions TO {role}")  # geçmiş değiştirilemez, silinemez
    op.execute(f"GRANT USAGE ON SEQUENCE text_revisions_id_seq TO {role}")


def downgrade() -> None:
    op.drop_table("text_revisions")
    op.drop_table("text_overrides")
