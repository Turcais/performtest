#!/bin/sh
# migrate: veritabanı göçlerini uygular (tablo sahibi rolle: PERFORMETRE_MIGRATION_DATABASE_URL). Tek seferlik
#          `migrate` hizmeti çalıştırır; API kapsayıcısı sahip rolün parolasını hiç görmez.
# serve:   API'yi başlatır (uygulama rolüyle: PERFORMETRE_DATABASE_URL). Göç YAPMAZ — uygulama rolü DDL yapamaz.
# Diğer her komut olduğu gibi çalışır (ör. "python -m performetre_api.cli create-superadmin ...").
set -eu

case "${1:-serve}" in
  migrate)
    exec alembic upgrade head
    ;;
  serve)
    # İstemci IP'si uygulamanın kendi X-Forwarded-For mantığıyla okunur (PERFORMETRE_TRUST_PROXY_HEADERS);
    # uvicorn'un vekil başlığı işlemesi bu yüzden kapalı.
    exec uvicorn performetre_api.main:app \
      --host 0.0.0.0 --port 8000 \
      --workers "${PERFORMETRE_WORKERS:-2}" \
      --no-proxy-headers --no-server-header \
      --timeout-graceful-shutdown 20
    ;;
esac

exec "$@"
