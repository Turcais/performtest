#!/bin/sh
# serve: veritabanı göçlerini uygular, sonra API'yi başlatır.
# Diğer her komut olduğu gibi çalışır (ör. "python -m performetre_api.cli create-superadmin ...").
set -eu

if [ "${1:-serve}" = "serve" ]; then
  alembic upgrade head
  # İstemci IP'si uygulamanın kendi X-Forwarded-For mantığıyla okunur (PERFORMETRE_TRUST_PROXY_HEADERS);
  # uvicorn'un vekil başlığı işlemesi bu yüzden kapalı.
  exec uvicorn performetre_api.main:app \
    --host 0.0.0.0 --port 8000 \
    --workers "${PERFORMETRE_WORKERS:-2}" \
    --no-proxy-headers --no-server-header \
    --timeout-graceful-shutdown 20
fi

exec "$@"
