# syntax=docker/dockerfile:1.7
# ABI-Shopify OS v2 — Hardened multi-stage Next.js Workbench runtime (non-root, read-only ready).

FROM node:22-alpine3.21 AS builder

WORKDIR /src/apps/workbench
COPY apps/workbench/package.json apps/workbench/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY apps/workbench/ ./
COPY packs /src/packs
ENV NEXT_TELEMETRY_DISABLED=1 \
    NEXT_STANDALONE=1 \
    ABI_PACKS_DIR=/src/packs

RUN npm run build && \
    mkdir -p /out/.next && \
    if [ -f .next/standalone/server.js ]; then \
      cp -R .next/standalone/. /out/ && \
      cp -R .next/static /out/.next/static && \
      if [ -d public ]; then cp -R public /out/public; fi; \
    else \
      cp package.json package-lock.json /out/ && \
      if [ -f next.config.ts ]; then cp next.config.ts /out/; fi && \
      if [ -f next.config.mjs ]; then cp next.config.mjs /out/; fi && \
      cp -R .next/. /out/.next/ && \
      cp -R node_modules /out/node_modules && \
      if [ -d public ]; then cp -R public /out/public; fi; \
    fi && \
    mkdir -p /out/.next/cache && \
    (test -f /out/server.js || test -f /out/.next/BUILD_ID) && \
    printf '%s\n' \
      '#!/bin/sh' \
      'set -eu' \
      'export PORT="${PORT:-3000}"' \
      'export HOSTNAME="${HOSTNAME:-0.0.0.0}"' \
      'if [ -f /app/server.js ]; then' \
      '  exec node /app/server.js' \
      'fi' \
      'exec /app/node_modules/.bin/next start -H "$HOSTNAME" -p "$PORT"' \
      > /out/start-workbench.sh && \
    chmod 0755 /out/start-workbench.sh

FROM node:22-alpine3.21 AS runtime

RUN addgroup -g 10001 -S abi && \
    adduser -u 10001 -S -G abi -h /tmp abi

WORKDIR /app
COPY --from=builder --chown=10001:10001 /out /app
COPY --from=builder --chown=10001:10001 /src/packs /app/packs

ENV NODE_ENV=production \
    PORT=3000 \
    HOSTNAME=0.0.0.0 \
    HOME=/tmp \
    TMPDIR=/tmp \
    NEXT_CACHE_DIR=/tmp/next-cache \
    NEXT_TELEMETRY_DISABLED=1 \
    ABI_PACKS_DIR=/app/packs

USER 10001:10001
EXPOSE 3000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["node", "-e", "fetch('http://127.0.0.1:' + (process.env.PORT || 3000) + '/launchpad').then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"]

CMD ["/app/start-workbench.sh"]
