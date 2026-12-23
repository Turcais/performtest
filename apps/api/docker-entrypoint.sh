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
    # Tanıtım kurulumu (yalnız hayali veri, docs/DEMO.md): boş veritabanına göç + örnek veri. Gerçek kurulumda verilmez.
    if [ "${PERFORMETRE_DEMO:-}" = "1" ]; then
      # Vercel projenin gerçek adresini kendisi verir; proje adı değişince ayar elle düzeltilmesin.
      if [ -n "${VERCEL_PROJECT_PRODUCTION_URL:-}" ]; then
        export PERFORMETRE_CORS_ORIGINS="https://${VERCEL_PROJECT_PRODUCTION_URL}"
      fi
      python -m performetre_api.cli demo-setup
      # Supabase: oturum havuzu (5432) en çok 15 bağlantı verir, birkaç kapsayıcıda dolar. API işlem havuzuna (6543) bağlanır;
      # göç ve kurulum yukarıda oturum havuzunda kaldı (oturum kilidi ister).
      case "${PERFORMETRE_DATABASE_URL:-}" in
        *.pooler.supabase.com:5432/*)
          PERFORMETRE_DATABASE_URL=$(printf '%s' "$PERFORMETRE_DATABASE_URL" | sed 's/\.pooler\.supabase\.com:5432/.pooler.supabase.com:6543/')
          PERFORMETRE_DB_TRANSACTION_POOLER=true
          export PERFORMETRE_DATABASE_URL PERFORMETRE_DB_TRANSACTION_POOLER
          ;;
      esac
      unset PERFORMETRE_MIGRATION_DATABASE_URL PERFORMETRE_DEMO_PASSWORD PERFORMETRE_DEMO_OWNER_PASSWORD
    fi
    # İstemci IP'si uygulamanın kendi X-Forwarded-For mantığıyla okunur (PERFORMETRE_TRUST_PROXY_HEADERS);
    # uvicorn'un vekil başlığı işlemesi bu yüzden kapalı.
    exec uvicorn performetre_api.main:app \
      --host 0.0.0.0 --port "${PORT:-8000}" \
      --workers "${PERFORMETRE_WORKERS:-2}" \
      --no-proxy-headers --no-server-header \
      --timeout-graceful-shutdown 20
    ;;
esac

exec "$@"
