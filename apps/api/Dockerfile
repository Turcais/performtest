# Performetre API — üretim imajı. Bağlam depo köküdür (bilimsel motor `olcut/` ve `veri/` de girer):
#   docker build -f apps/api/Dockerfile -t performetre-api .
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PERFORMETRE_ENGINE_ROOT=/app/engine \
    PERFORMETRE_MESSAGES_ROOT=/app/messages/reports \
    PERFORMETRE_DEMO_ROOT=/app/demo

WORKDIR /app

# Sunucuda PDF (Faz 3): başsız Chromium + 7 dilin yazı tipleri (Latin, Kiril, Arap: Noto; yedek DejaVu).
# Konteyner salt okunur, yalnız /tmp yazılabilir: Chromium profili, yazı tipi önbelleği ve HOME oraya.
RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-noto-core fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
ENV PERFORMETRE_CHROMIUM_PATH=/usr/bin/chromium \
    HOME=/tmp \
    XDG_CONFIG_HOME=/tmp/.config \
    XDG_CACHE_HOME=/tmp/.cache

# Önce yalnız kilit dosyası: bağımlılık katmanı kod değişince yeniden kurulmaz.
COPY apps/api/requirements.lock.txt ./
RUN pip install --no-deps -r requirements.lock.txt

# Bilimsel motor (Ölçüt çekirdeği): değiştirilmeden, salt okunur.
COPY olcut /app/engine/olcut
COPY veri /app/engine/veri
# Rapor metinleri (7 dil) ve arayüz metinleri (çeviri editörünün yerleşik kaynağı).
COPY packages/i18n/reports /app/messages/reports
COPY packages/i18n/messages /app/messages/messages
COPY packages/i18n/catalog /app/messages/catalog

# Tanıtım kurulumunun hayali sporcuları (yalnız `cli demo-setup` okur).
COPY tohum_veri /app/demo

COPY apps/api/pyproject.toml apps/api/alembic.ini ./
COPY apps/api/migrations ./migrations
COPY apps/api/performetre_api ./performetre_api
COPY apps/api/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN pip install --no-deps . \
 && chmod 0755 /usr/local/bin/docker-entrypoint.sh \
 && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin performetre

USER performetre
ENV PERFORMETRE_ENV=production
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=4).status == 200 else 1)"

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["serve"]
