#!/bin/sh
# PostgreSQL ilk kurulumunda (boş veri hacmi) bir kez çalışır: iki uygulama rolü.
#   PERFORMETRE_DB_OWNER (performetre)       tabloların sahibi; göç ve içe aktarma (migrate hizmeti)
#   PERFORMETRE_DB_APP_ROLE (performetre_app) API'nin bağlandığı rol: süper kullanıcı değil, RLS'i aşamaz
# Parolalar psql değişkeniyle geçer (%L ile tırnaklanır): parola içeriği SQL'e karışamaz.
# Tekrar çalıştırılabilir: var olan rol yeniden yaratılmaz.
set -eu

OWNER="${PERFORMETRE_DB_OWNER:-performetre}"
APP="${PERFORMETRE_DB_APP_ROLE:-performetre_app}"
DB="${POSTGRES_DB:-performetre}"
: "${PERFORMETRE_DB_OWNER_PASSWORD:?PERFORMETRE_DB_OWNER_PASSWORD verilmeli}"
: "${PERFORMETRE_DB_APP_PASSWORD:?PERFORMETRE_DB_APP_PASSWORD verilmeli}"

psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER:-postgres}" --dbname "$DB" \
  -v owner="$OWNER" -v app="$APP" -v db="$DB" \
  -v owner_pw="$PERFORMETRE_DB_OWNER_PASSWORD" -v app_pw="$PERFORMETRE_DB_APP_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', :'owner', :'owner_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner') \gexec
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', :'app', :'app_pw')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app') \gexec
SELECT format('ALTER DATABASE %I OWNER TO %I', :'db', :'owner') \gexec
SELECT format('ALTER SCHEMA public OWNER TO %I', :'owner') \gexec
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'db') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I, %I', :'db', :'owner', :'app') \gexec
SQL
