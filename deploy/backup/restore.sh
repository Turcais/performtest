#!/bin/sh
# Performetre yedekten geri yükleme. Süper kullanıcıyla (postgres) çalışır; yalnız sunucudan, elle:
#
#   docker compose stop web api backup
#   docker compose run --rm restore                      # yedekleri listeler
#   docker compose run --rm restore <dosya adı>          # denetler ve YENİ bir veritabanına yükler; canlıya dokunmaz
#   docker compose run --rm restore <dosya adı> --swap   # yükler ve yerine koyar; eski veritabanı adı değişerek DURUR
#   docker compose up -d                                 # göçler + API
#
# Yükleme yarıda kesilirse canlı veritabanı değişmemiştir.
set -eu
DB="${POSTGRES_DB:-performetre}"
OWNER="${PERFORMETRE_DB_OWNER:-performetre}"
APP="${PERFORMETRE_DB_APP_ROLE:-performetre_app}"
BACKUP="${PERFORMETRE_DB_BACKUP_ROLE:-performetre_backup}"
NEW="${DB}_restore"

if [ $# -eq 0 ]; then
  echo "Yedekler (/backups):"; ls -lh /backups | grep '\.dump$' || echo "  yok"
  exit 0
fi
case "$1" in */*) FILE="$1" ;; *) FILE="/backups/$1" ;; esac
[ -f "$FILE" ] || { echo "Dosya yok: $FILE" >&2; exit 1; }
admin() { psql -X -q -A -t -v ON_ERROR_STOP=1 -d postgres "$@"; }
in_db() { d="$1"; shift; psql -X -q -A -t -v ON_ERROR_STOP=1 -d "$d" "$@"; }

echo "1/4 Dosya denetleniyor: $FILE"
pg_restore --list "$FILE" | grep -q 'TABLE DATA public athletes' || { echo "Performetre yedeği değil ya da bozuk." >&2; exit 1; }
echo "    SHA-256: $(sha256sum "$FILE" | cut -d' ' -f1)"

echo "2/4 $NEW veritabanına yükleniyor"
admin -v db="$NEW" -v owner="$OWNER" -v app="$APP" -v backup="$BACKUP" <<'SQL'
DROP DATABASE IF EXISTS :"db";
CREATE DATABASE :"db" OWNER :"owner" TEMPLATE template0 ENCODING 'UTF8';
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO :"owner", :"app", :"backup";
SQL
in_db "$NEW" -c "ALTER SCHEMA public OWNER TO \"$OWNER\"" >/dev/null
pg_restore --exit-on-error --single-transaction --dbname="$NEW" "$FILE"

echo "3/4 Eski oturumlar kapatılıyor; yüklenen içerik:"
in_db "$NEW" >/dev/null <<'SQL'
-- Yedek anındaki oturumlar yeniden geçerli olmasın.
DELETE FROM auth_sessions;
UPDATE backup_runs SET status = 'failed', finished_at = now(), error = 'interrupted' WHERE status IN ('queued', 'running');
SQL
in_db "$NEW" <<'SQL'
SELECT '    şema sürümü ' || version_num FROM alembic_version;
SELECT '    kulüp ' || (SELECT count(*) FROM clubs) || ', hesap ' || (SELECT count(*) FROM users)
    || ', sporcu ' || (SELECT count(*) FROM athletes) || ', sonuç ' || (SELECT count(*) FROM test_results);
SQL

# KVKK: yedekten sonra kişisel verisi silinenler yedekte adıyla durur; geri yüklemeden sonra yeniden silinmelidir.
if [ "$(admin -v db="$DB" <<'SQL'
SELECT 1 FROM pg_database WHERE datname = :'db';
SQL
)" = 1 ]; then
  for table in athletes users; do
    again=$({ in_db "$DB" -c "SELECT id FROM $table WHERE anonymized_at IS NOT NULL"
              in_db "$NEW" -c "SELECT id FROM $table WHERE anonymized_at IS NULL"; } | sort | uniq -d)
    [ -z "$again" ] || { echo "    DİKKAT: yedekten sonra silinmişti, yeniden silinmeli ($table):"; echo "$again" | sed 's/^/      /'; }
  done
fi

if [ "${2:-}" != --swap ]; then
  echo "4/4 Yerine KONMADI. Canlıya almak için aynı komutu --swap ile çalıştırın."
  exit 0
fi
OLD="${DB}_eski_$(date -u +%Y%m%d%H%M%S)"
echo "4/4 Yerine konuyor: $DB -> $OLD, $NEW -> $DB"
admin -v db="$DB" -v new="$NEW" -v old="$OLD" <<'SQL'
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN (:'db', :'new') AND pid <> pg_backend_pid() \g /dev/null
BEGIN;
ALTER DATABASE :"db" RENAME TO :"old";
ALTER DATABASE :"new" RENAME TO :"db";
COMMIT;
SQL
echo "Bitti: 'docker compose up -d' ile başlatın. Eski veritabanı duruyor: $OLD"
