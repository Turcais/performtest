#!/bin/sh
# PostgreSQL ilk kurulumunda (boş veri hacmi) bir kez çalışır: uygulama rolleri. Sonradan yeni rol
# eklenince elle de çalıştırılır:  docker compose exec db sh /docker-entrypoint-initdb.d/10-roles.sh
#   PERFORMETRE_DB_OWNER (performetre)       tabloların sahibi; göç ve içe aktarma (migrate hizmeti)
#   PERFORMETRE_DB_APP_ROLE (performetre_app) API'nin bağlandığı rol: süper kullanıcı değil, RLS'i aşamaz
#   PERFORMETRE_DB_BACKUP_ROLE (performetre_backup) yedek hizmeti: her satırı okur (BYPASSRLS), yalnız yedek
#                                             kayıtlarına yazar; parolası yalnız `backup` kapsayıcısındadır
# Parolalar psql değişkeniyle geçer (%L ile tırnaklanır): parola içeriği SQL'e karışamaz.
# Tekrar çalıştırılabilir: var olan rol yeniden yaratılmaz.
set -eu

OWNER="${PERFORMETRE_DB_OWNER:-performetre}"
APP="${PERFORMETRE_DB_APP_ROLE:-performetre_app}"
BACKUP="${PERFORMETRE_DB_BACKUP_ROLE:-performetre_backup}"
DB="${POSTGRES_DB:-performetre}"
: "${PERFORMETRE_DB_OWNER_PASSWORD:?PERFORMETRE_DB_OWNER_PASSWORD verilmeli}"
: "${PERFORMETRE_DB_APP_PASSWORD:?PERFORMETRE_DB_APP_PASSWORD verilmeli}"
: "${PERFORMETRE_DB_BACKUP_PASSWORD:?PERFORMETRE_DB_BACKUP_PASSWORD verilmeli}"

psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER:-postgres}" --dbname "$DB" \
  -v owner="$OWNER" -v app="$APP" -v backup="$BACKUP" -v db="$DB" \
  -v owner_pw="$PERFORMETRE_DB_OWNER_PASSWORD" -v app_pw="$PERFORMETRE_DB_APP_PASSWORD" \
  -v backup_pw="$PERFORMETRE_DB_BACKUP_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', :'owner', :'owner_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner') \gexec
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', :'app', :'app_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app') \gexec
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS', :'backup', :'backup_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'backup') \gexec
SELECT format('GRANT pg_read_all_data TO %I', :'backup') \gexec
SELECT format('ALTER DATABASE %I OWNER TO %I', :'db', :'owner') \gexec
SELECT format('ALTER SCHEMA public OWNER TO %I', :'owner') \gexec
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'db') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I, %I, %I', :'db', :'owner', :'app', :'backup') \gexec
-- Var olan kurulumda rol göçten SONRA yaratıldıysa göçün veremediği yetki.
SELECT format('GRANT SELECT, INSERT, UPDATE ON backup_runs, service_status TO %I', :'backup')
 WHERE to_regclass('public.backup_runs') IS NOT NULL \gexec
SQL
