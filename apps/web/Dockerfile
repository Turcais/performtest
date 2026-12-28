# Performetre web — üretim imajı (Next.js standalone).
# Bağlam depo köküdür: docker build -f apps/web/Dockerfile -t performetre-web .
# PERFORMETRE_API_INTERNAL_URL derleme anında yönlendirme tablosuna yazılır (Next rewrites);
# çalışma anında da sunucu tarafı istekler için okunur — ikisi aynı olmalı.
ARG NODE_IMAGE=node:22-alpine

FROM ${NODE_IMAGE} AS base
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH NEXT_TELEMETRY_DISABLED=1
RUN corepack enable && corepack prepare pnpm@10.28.0 --activate
WORKDIR /repo

FROM base AS deps
COPY pnpm-lock.yaml pnpm-workspace.yaml package.json .npmrc tsconfig.base.json ./
COPY apps/web/package.json apps/web/
COPY packages/tokens/package.json packages/tokens/
COPY packages/field/package.json packages/field/
COPY packages/i18n/package.json packages/i18n/
COPY packages/api-client/package.json packages/api-client/
RUN --mount=type=cache,id=pnpm,target=/pnpm/store \
    pnpm install --frozen-lockfile --filter "@performetre/web..."

FROM deps AS build
COPY packages ./packages
COPY apps/web ./apps/web
ARG PERFORMETRE_API_INTERNAL_URL=http://api:8000
ENV PERFORMETRE_API_INTERNAL_URL=${PERFORMETRE_API_INTERNAL_URL}
RUN pnpm --filter @performetre/web build

FROM ${NODE_IMAGE} AS run
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
ARG PERFORMETRE_API_INTERNAL_URL=http://api:8000
ENV PERFORMETRE_API_INTERNAL_URL=${PERFORMETRE_API_INTERNAL_URL}
WORKDIR /app
COPY --from=build --chown=node:node /repo/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /repo/apps/web/.next/static ./apps/web/.next/static
COPY --from=build --chown=node:node /repo/apps/web/public ./apps/web/public
USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=5 \
  CMD wget -q -O /dev/null http://127.0.0.1:3000/tr/login || exit 1
CMD ["node", "apps/web/server.js"]
