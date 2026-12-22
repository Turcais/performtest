"""Faz 4c: katalog ve norm sürümleri (yayınlanmış sürüm değiştirilemez) + tek satırlık taslak

Revision ID: 0006
Revises: 0005
"""
from __future__ import annotations

import re

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from performetre_api.config import get_settings

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _app_role() -> str:
    role = get_settings().app_db_role
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError(f"Geçersiz uygulama rolü adı: {role!r}")
    return role


def upgrade() -> None:
    op.create_table(
        "catalog_releases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("published_by", sa.UUID(), nullable=True),
        sa.Column("note", sa.String(length=1000), server_default=sa.text("''"), nullable=False),
        sa.Column("payload", postgresql.JSON(), nullable=False),
        sa.Column("changes", postgresql.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["published_by"], ["users.id"], name=op.f("fk_catalog_releases_published_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_releases")),
    )
    op.create_table(
        "catalog_draft",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("payload", postgresql.JSON(), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_catalog_draft_single_row")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_catalog_draft_version_positive")),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name=op.f("fk_catalog_draft_updated_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_draft")),
    )
    # Sürümün içeriği değişmez; yalnız yayınlayan hesabın satırı silinirse bağ (published_by) boşalabilir.
    op.execute("""
        CREATE FUNCTION catalog_releases_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND NEW.published_by IS NULL
               AND (NEW.id, NEW.published_at, NEW.note, NEW.payload::text, NEW.changes::text)
                 = (OLD.id, OLD.published_at, OLD.note, OLD.payload::text, OLD.changes::text) THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'catalog_releases is append-only';
        END;
        $$;
        CREATE TRIGGER catalog_releases_no_update_delete BEFORE UPDATE OR DELETE ON catalog_releases
        FOR EACH ROW EXECUTE FUNCTION catalog_releases_immutable();
    """)
    role = _app_role()
    op.execute(f"REVOKE ALL ON catalog_releases, catalog_draft FROM {role}")  # varsayılan yetkiler geniş olabilir
    op.execute(f"GRANT SELECT, INSERT ON catalog_releases TO {role}")
    op.execute(f"GRANT USAGE ON SEQUENCE catalog_releases_id_seq TO {role}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON catalog_draft TO {role}")


def downgrade() -> None:
    op.drop_table("catalog_draft")
    op.drop_table("catalog_releases")
    op.execute("DROP FUNCTION IF EXISTS catalog_releases_immutable()")
