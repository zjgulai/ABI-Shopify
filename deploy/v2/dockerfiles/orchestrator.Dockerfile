# syntax=docker/dockerfile:1.7
# ABI-Shopify OS v2 — Hardened multi-stage Routine Orchestrator daemon (non-root, read-only ready).

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir \
      "pydantic>=2.7,<3.0" \
      "pyyaml>=6.0,<7.0" \
      "duckdb>=1.0,<2.0" \
      "pillow>=10.3,<12.0" \
      "httpx>=0.27,<1.0"

FROM python:3.12-slim AS runtime

RUN groupadd -g 10001 abi && \
    useradd -u 10001 -g 10001 -d /tmp -s /usr/sbin/nologin -M abi

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY packages ./packages
COPY schemas ./schemas
COPY packs ./packs
COPY metrics_registry ./metrics_registry
RUN chmod -R a+rX /app

ENV PATH="/opt/venv/bin:$PATH" \
    HOME=/tmp \
    TMPDIR=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ORCHESTRATOR_HEALTH_PORT=8090 \
    PYTHONPATH="/app:/app/packages/orchestrator:/app/packages/operators:/app/packages/sandbox:/app/packages/connectors:/app/packages/control-plane:/app/packages/mcp-gateway:/app/packages/modules"

USER 10001:10001
EXPOSE 8090

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import os, sys, urllib.request; port = os.getenv('ORCHESTRATOR_HEALTH_PORT', '8090'); op = urllib.request.build_opener(urllib.request.ProxyHandler({})); r = op.open(f'http://127.0.0.1:{port}/healthz', timeout=3); sys.exit(0 if r.status == 200 else 1)"]

CMD ["python", "-m", "orchestrator.daemon"]
