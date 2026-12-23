#!/bin/sh
# Performetre yedek hizmeti (postgres:16-alpine; compose `backup`).
#   • Yönetim ekranındaki "Şimdi yedek al" isteğini ve günlük yedeği işler (saat UTC; ayar: system_settings.backup).
#   • pg_dump özel biçimi → pg_restore --list ile okunabilirlik denetimi → SHA-256 → yerine taşıma.
#   • Süresi dolan yedeği siler; EN SON başarılı yedek hiçbir zaman silinmez.
# Rol performetre_backup: her satırı okur (BYPASSRLS), yalnız backup_runs ve service_status'a yazar.
# Klasör sabittir (/backups): silinen yol değişkenden kurulmaz. Bağlantı: PGHOST, PGDATABASE, PGUSER, PGPASSWORD.
# Tek seferlik çalıştırma: worker.sh once
set -u
umask 022

POLL="${BACKUP_POLL_SECONDS:-15}"
DUMP_TIMEOUT="${BACKUP_TIMEOUT_SECONDS:-3600}"

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }
sql() { psql -X -q -A -t -v ON_ERROR_STOP=1 "$@"; }

beat() { # $1: idle | running
  sql -v detail="$1" <<'SQL' >/dev/null
INSERT INTO service_status (name, ok, detail, seen_at) VALUES ('backup', true, :'detail', now())
ON CONFLICT (name) DO UPDATE SET ok = true, detail = excluded.detail, seen_at = now();
SQL
}

schedule() { # Bugünün saati geldiyse ve yedek yoksa sıraya ekler; başarısız olursa 30 dakika arayla en çok 3 deneme.
  sql <<'SQL' >/dev/null
WITH cfg AS (
  SELECT coalesce((v->>'enabled')::boolean, true) AS enabled, coalesce((v->>'hour')::int, 3) AS hour
  FROM (SELECT (SELECT value FROM system_settings WHERE key = 'backup') AS v) s
), slot AS (
  SELECT enabled, (date_trunc('day', now() AT TIME ZONE 'UTC') + make_interval(hours => hour)) AT TIME ZONE 'UTC' AS at FROM cfg
)
INSERT INTO backup_runs (kind)
SELECT 'scheduled' FROM slot
WHERE enabled AND now() >= at
  AND NOT EXISTS (SELECT 1 FROM backup_runs WHERE status IN ('queued', 'running'))
  AND NOT EXISTS (SELECT 1 FROM backup_runs r WHERE r.kind = 'scheduled' AND r.created_at >= at AND r.status IN ('done', 'expired'))
  AND (SELECT count(*) FROM backup_runs r WHERE r.kind = 'scheduled' AND r.created_at >= at AND r.status = 'failed') < 3
  AND NOT EXISTS (SELECT 1 FROM backup_runs r WHERE r.kind = 'scheduled' AND r.status = 'failed' AND r.created_at > now() - interval '30 minutes')
ON CONFLICT DO NOTHING;
SQL
}

claim() { # Bekleyen isteği üstlenir; kimliğini yazar.
  sql <<'SQL'
UPDATE backup_runs SET status = 'running', started_at = now()
WHERE id = (SELECT id FROM backup_runs WHERE status = 'queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING id;
SQL
}

fail() { # $1 kimlik, $2 kısa neden
  log "HATA $1: $2"
  rm -f /backups/performetre_*.part
  sql -v id="$1" -v error="$2" <<'SQL' >/dev/null
UPDATE backup_runs SET status = 'failed', finished_at = now(), error = :'error' WHERE id = :'id';
SQL
}

run() { # $1 kimlik
  id="$1"
  name="performetre_$(date -u +%Y%m%d-%H%M%S)_$(printf %s "$id" | cut -c1-8).dump"
  part="/backups/$name.part"
  log "yedek başladı: $name"
  # Uzun yedekte de nabız sürsün.
  ( while sleep 60; do beat running; done ) & pulse=$!
  timeout "$DUMP_TIMEOUT" pg_dump --format=custom --compress=6 --file="$part"
  code=$?
  kill "$pulse" 2>/dev/null; wait "$pulse" 2>/dev/null
  if [ $code -eq 124 ] || [ $code -eq 143 ]; then fail "$id" timeout; return 1; fi
  if [ $code -ne 0 ]; then fail "$id" dump_failed; return 1; fi
  if ! pg_restore --list "$part" 2>/dev/null | grep -q 'TABLE DATA public athletes'; then fail "$id" verify_failed; return 1; fi
  sum=$(sha256sum "$part" | cut -d' ' -f1); size=$(wc -c <"$part" | tr -d ' ')
  mv "$part" "/backups/$name" || { fail "$id" disk; return 1; }
  sync
  sql -v id="$id" -v name="$name" -v size="$size" -v sum="$sum" <<'SQL' >/dev/null || return 1
UPDATE backup_runs SET status = 'done', finished_at = now(), file_name = :'name', size_bytes = :size, sha256 = :'sum',
       schema_revision = (SELECT version_num FROM alembic_version) WHERE id = :'id';
SQL
  log "yedek bitti: $name ($size bayt)"
}

expire() { # Dosya adından yalnız damga alınır; silinen yolun başı ve sonu sabittir.
  sql <<'SQL' | while read -r id stamp; do
SELECT id || ' ' || substring(file_name FROM '^performetre_([0-9]{8}-[0-9]{6}_[0-9a-f]{8})[.]dump$') FROM backup_runs
WHERE status = 'done'
  AND finished_at < now() - make_interval(days => coalesce((SELECT (value->>'keep_days')::int FROM system_settings WHERE key = 'backup'), 14))
  AND id <> (SELECT id FROM backup_runs WHERE status = 'done' ORDER BY finished_at DESC LIMIT 1);
SQL
    [ -n "$stamp" ] || continue
    rm -f "/backups/performetre_${stamp}.dump" || continue
    sql -v id="$id" <<'SQL' >/dev/null
UPDATE backup_runs SET status = 'expired' WHERE id = :'id';
SQL
    log "süresi doldu, silindi: performetre_${stamp}.dump"
  done
}

tick() {
  beat idle || { log "veritabanına ulaşılamadı"; return 0; }
  schedule
  id=$(claim)
  [ -n "$id" ] && run "$id"
  expire
}

[ -d /backups ] && [ -w /backups ] || { log "/backups klasörü yok ya da yazılamıyor"; exit 1; }
rm -f /backups/performetre_*.part
until sql -c "SELECT 1 FROM backup_runs LIMIT 1" >/dev/null 2>&1; do log "veritabanı bekleniyor"; sleep 5; done
# Önceki çalışmada yarım kalan yedek (kapsayıcı yeniden başladı).
sql -c "UPDATE backup_runs SET status = 'failed', finished_at = now(), error = 'interrupted' WHERE status = 'running'" >/dev/null

if [ "${1:-}" = once ]; then tick; exit 0; fi
trap 'log "durduruldu"; exit 0' TERM INT
log "yedek hizmeti hazır"
while :; do
  tick
  sleep "$POLL" & wait $!
done
