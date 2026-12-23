"""Faz 4e: sistem ayarları, marka dosyası, yedek kayıtları, hizmet durumu, denetimli kimliğe bürünme

Revision ID: 0009
Revises: 0008
"""
from __future__ import annotations

import re

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from performetre_api.config import get_settings

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

BACKUP_ROLE = "performetre_backup"  # deploy/db-init/10-roles.sh; geliştirmede olmayabilir


def _app_role() -> str:
    role = get_settings().app_db_role
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError(f"Geçersiz uygulama rolü adı: {role!r}")
    return role


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name=op.f("fk_system_settings_updated_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_system_settings")),
    )
    op.create_table(
        "brand_logo",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("content_type", sa.String(length=20), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_brand_logo_single_row")),
        sa.CheckConstraint("content_type IN ('image/png', 'image/jpeg')", name=op.f("ck_brand_logo_type")),
        sa.CheckConstraint("octet_length(data) <= 524288", name=op.f("ck_brand_logo_size")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brand_logo")),
    )
    op.create_table(
        "service_status",
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("detail", sa.String(length=300), server_default=sa.text("''"), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_service_status")),
    )
    op.create_table(
        "backup_runs",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("requested_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("file_name", sa.String(length=120), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("schema_revision", sa.String(length=32), nullable=True),
        sa.Column("error", sa.String(length=300), nullable=True),
        sa.CheckConstraint("kind IN ('manual', 'scheduled')", name=op.f("ck_backup_runs_kind")),
        sa.CheckConstraint("status IN ('queued', 'running', 'done', 'failed', 'expired')",
                           name=op.f("ck_backup_runs_status")),
        # Yol parçası olamaz: indirme ucu bu adı yedek klasöründe açar.
        sa.CheckConstraint("file_name IS NULL OR file_name ~ '^performetre_[0-9]{8}-[0-9]{6}_[0-9a-f]{8}[.]dump$'",
                           name=op.f("ck_backup_runs_file_name")),
        sa.CheckConstraint("status <> 'done' OR (file_name IS NOT NULL AND size_bytes IS NOT NULL AND sha256 IS NOT NULL)",
                           name=op.f("ck_backup_runs_done_has_file")),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], name=op.f("fk_backup_runs_requested_by_users"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backup_runs")),
    )
    op.create_index("ix_backup_runs_created", "backup_runs", ["created_at"])
    # Aynı anda tek bekleyen/çalışan yedek.
    op.create_index("uq_backup_runs_active", "backup_runs", [sa.text("(true)")], unique=True,
                    postgresql_where=sa.text("status IN ('queued', 'running')"))

    op.add_column("auth_sessions", sa.Column("impersonated_user_id", sa.UUID(), nullable=True))
    op.add_column("auth_sessions", sa.Column("impersonation_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("auth_sessions", sa.Column("impersonation_reason", sa.String(length=300), nullable=True))
    # Hedef hesap silinirse oturum da düşer: şeritsiz biçimde yönetici yetkisine dönülmez.
    op.create_foreign_key(op.f("fk_auth_sessions_impersonated_user_id_users"), "auth_sessions", "users",
                          ["impersonated_user_id"], ["id"], ondelete="CASCADE")
    op.create_check_constraint(op.f("ck_auth_sessions_impersonation_complete"), "auth_sessions",
                               "num_nonnulls(impersonated_user_id, impersonation_expires_at, impersonation_reason) IN (0, 3)")

    role = _app_role()
    op.execute(f"REVOKE ALL ON system_settings, brand_logo, service_status, backup_runs FROM {role}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON system_settings, service_status TO {role}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON brand_logo TO {role}")
    # API yalnız yedek İSTER; dosya adını, durumu ve özeti yazamaz (yedek hizmeti yazar).
    op.execute(f"GRANT SELECT ON backup_runs TO {role}")
    op.execute(f"GRANT INSERT (kind, requested_by) ON backup_runs TO {role}")
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{BACKUP_ROLE}') THEN
            GRANT SELECT, INSERT, UPDATE ON backup_runs, service_status TO {BACKUP_ROLE};
          END IF;
        END $$""")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_auth_sessions_impersonation_complete"), "auth_sessions", type_="check")
    op.drop_constraint(op.f("fk_auth_sessions_impersonated_user_id_users"), "auth_sessions", type_="foreignkey")
    for column in ("impersonation_reason", "impersonation_expires_at", "impersonated_user_id"):
        op.drop_column("auth_sessions", column)
    for table in ("backup_runs", "service_status", "brand_logo", "system_settings"):
        op.drop_table(table)
