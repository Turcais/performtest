"""Faz 4b: KVKK (anonimleştirme, saklama süresi) ve sporcu taşıma.

- athletes.anonymized_at, users.anonymized_at, clubs.retention_years.
- Kulüp taşımada sporcu ve ona bağlı satırlar birlikte değişir: (athlete_id, club_id) anahtarları ertelenebilir.
- change_log ve audit_events yalnız eklenir kalır. Tek istisna: anonimleştirilmiş kişinin adını/e-postasını
  kayıttan silen iki SECURITY DEFINER işlev. İşlevler kişinin gerçekten anonimleştirildiğini kendileri denetler;
  uygulama rolünün bu tablolarda UPDATE yetkisi yoktur.

Revision ID: 0005
Revises: 0004
"""
import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from performetre_api.config import get_settings

revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ATHLETE_FKS = (("guardianships", "fk_guardianships_athlete_club"), ("test_results", "fk_test_results_athlete_club"),
               ("interest_surveys", "fk_interest_surveys_athlete_club"))


def _app_role() -> str:
    role = get_settings().app_db_role
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError(f"Geçersiz uygulama rolü adı: {role!r}")
    return role


_LOG_FK_ONLY = """
            IF TG_OP = 'UPDATE'
               AND (to_jsonb(NEW) - fk_cols) = (to_jsonb(OLD) - fk_cols) THEN
                FOREACH col IN ARRAY fk_cols LOOP
                    IF (to_jsonb(NEW) -> col) IS DISTINCT FROM (to_jsonb(OLD) -> col)
                       AND (to_jsonb(NEW) -> col) <> 'null'::jsonb THEN
                        RAISE EXCEPTION 'change_log is append-only';
                    END IF;
                END LOOP;
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'change_log is append-only';
"""


def _log_trigger(scrub: str) -> str:
    return f"""
        CREATE OR REPLACE FUNCTION change_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            fk_cols text[] := ARRAY['actor_user_id', 'athlete_id', 'result_id'];
            col text;
        BEGIN
            {scrub}
            {_LOG_FK_ONLY}
        END;
        $$;
    """


def upgrade() -> None:
    op.add_column("athletes", sa.Column("anonymized_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("anonymized_at", sa.DateTime(timezone=True)))
    op.add_column("clubs", sa.Column("retention_years", sa.SmallInteger()))
    op.create_check_constraint(op.f("ck_clubs_retention_sane"), "clubs", "retention_years IS NULL OR retention_years BETWEEN 1 AND 50")
    op.create_check_constraint(op.f("ck_athletes_anonymized_has_no_identity"), "athletes",
                               "anonymized_at IS NULL OR (birth_date IS NULL AND legacy_name = '' AND archived_at IS NOT NULL)")
    op.create_check_constraint(op.f("ck_users_anonymized_is_inactive"), "users",
                               "anonymized_at IS NULL OR NOT is_active")
    for table, fk in ATHLETE_FKS:
        op.execute(f"ALTER TABLE {table} ALTER CONSTRAINT {fk} DEFERRABLE INITIALLY IMMEDIATE")

    op.execute(_log_trigger("""
            IF TG_OP = 'UPDATE' AND current_setting('app.privacy_scrub', true) = 'on'
               AND (to_jsonb(NEW) - ARRAY['old_value', 'new_value', 'note'])
                 = (to_jsonb(OLD) - ARRAY['old_value', 'new_value', 'note']) THEN
                RETURN NEW;
            END IF;"""))
    op.execute("CREATE POLICY change_log_privacy_scrub ON change_log FOR UPDATE "
               "USING (app_is_superadmin() AND current_setting('app.privacy_scrub', true) = 'on')")
    op.execute("""
        CREATE OR REPLACE FUNCTION audit_events_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND current_setting('app.privacy_scrub', true) = 'on'
               AND (to_jsonb(NEW) - ARRAY['actor_email', 'ip', 'user_agent', 'details'])
                 = (to_jsonb(OLD) - ARRAY['actor_email', 'ip', 'user_agent', 'details']) THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'audit_events is append-only';
        END;
        $$;
    """)
    # Sporcu başka kulübe taşınmış olabilir: işlev bütün kulüplerin kaydına bakar (kendi içinde sistem bağlamı).
    op.execute("""
        CREATE FUNCTION privacy_scrub_change_log(p_athlete uuid, p_names text[], p_label text) RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            n integer;
            was text := coalesce(current_setting('app.superadmin', true), '');
        BEGIN
            PERFORM set_config('app.superadmin', 'on', true), set_config('app.privacy_scrub', 'on', true);
            IF NOT EXISTS (SELECT 1 FROM athletes WHERE id = p_athlete AND anonymized_at IS NOT NULL) THEN
                RAISE EXCEPTION 'athlete is not anonymized';
            END IF;
            -- Kimliği artık olmayan sporcu = bu kayda birleştirilmiş eski kayıt: onun adı da silinir.
            UPDATE change_log SET
                note = '',
                old_value = CASE WHEN old_value ->> 'id' = p_athlete::text OR (old_value ? 'id' AND NOT EXISTS
                                      (SELECT 1 FROM athletes a WHERE a.id::text = old_value ->> 'id')) THEN jsonb_set(old_value, '{name}', to_jsonb(p_label))
                                 WHEN jsonb_typeof(old_value) = 'string' AND old_value #>> '{}' = ANY (p_names) THEN to_jsonb(p_label)
                                 ELSE old_value END,
                new_value = CASE WHEN new_value ->> 'id' = p_athlete::text OR (new_value ? 'id' AND NOT EXISTS
                                      (SELECT 1 FROM athletes a WHERE a.id::text = new_value ->> 'id')) THEN jsonb_set(new_value, '{name}', to_jsonb(p_label))
                                 WHEN jsonb_typeof(new_value) = 'string' AND new_value #>> '{}' = ANY (p_names) THEN to_jsonb(p_label)
                                 ELSE new_value END
            WHERE athlete_id = p_athlete
               OR result_id IN (SELECT id FROM test_results WHERE athlete_id = p_athlete)
               OR old_value ->> 'id' = p_athlete::text OR new_value ->> 'id' = p_athlete::text;
            GET DIAGNOSTICS n = ROW_COUNT;
            PERFORM set_config('app.superadmin', was, true), set_config('app.privacy_scrub', '', true);
            RETURN n;
        END;
        $$;
        CREATE FUNCTION privacy_scrub_audit(p_user uuid, p_email text, p_label text) RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE n integer;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_user AND anonymized_at IS NOT NULL)
               OR EXISTS (SELECT 1 FROM users WHERE email = p_email) THEN
                RAISE EXCEPTION 'user is not anonymized';
            END IF;
            PERFORM set_config('app.privacy_scrub', 'on', true);
            UPDATE audit_events SET details = jsonb_set(details, '{email}', to_jsonb(p_label))
            WHERE details ->> 'email' = p_email;
            UPDATE audit_events SET details = details #- '{before,full_name}' #- '{after,full_name}'
            WHERE target_type = 'user' AND target_id = p_user::text;
            UPDATE audit_events SET actor_email = p_label, ip = NULL, user_agent = ''
            WHERE actor_user_id = p_user OR actor_email = p_email;
            GET DIAGNOSTICS n = ROW_COUNT;
            PERFORM set_config('app.privacy_scrub', '', true);
            RETURN n;
        END;
        $$;
    """)
    for sig in ("privacy_scrub_change_log(uuid, text[], text)", "privacy_scrub_audit(uuid, text, text)"):
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {_app_role()}")


def downgrade() -> None:
    op.execute("DROP FUNCTION privacy_scrub_audit(uuid, text, text)")
    op.execute("DROP FUNCTION privacy_scrub_change_log(uuid, text[], text)")
    op.execute("DROP POLICY change_log_privacy_scrub ON change_log")
    op.execute(_log_trigger(""))
    op.execute("""
        CREATE OR REPLACE FUNCTION audit_events_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is append-only';
        END;
        $$;
    """)
    for table, fk in ATHLETE_FKS:
        op.execute(f"ALTER TABLE {table} ALTER CONSTRAINT {fk} NOT DEFERRABLE")
    op.drop_constraint(op.f("ck_users_anonymized_is_inactive"), "users", type_="check")
    op.drop_constraint(op.f("ck_athletes_anonymized_has_no_identity"), "athletes", type_="check")
    op.drop_constraint(op.f("ck_clubs_retention_sane"), "clubs", type_="check")
    op.drop_column("clubs", "retention_years")
    op.drop_column("users", "anonymized_at")
    op.drop_column("athletes", "anonymized_at")
