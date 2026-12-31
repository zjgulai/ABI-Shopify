# syntax=docker/dockerfile:1.7
# ABI-Shopify OS v2 — Hardened multi-stage Control Plane API runtime (non-root, read-only ready).

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
COPY requirements-v2.txt /tmp/requirements-v2.txt
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements-v2.txt "uvicorn>=0.30,<1.0"

FROM python:3.12-slim AS runtime

RUN groupadd -g 10001 abi && \
    useradd -u 10001 -g 10001 -d /tmp -s /usr/sbin/nologin -M abi

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY packages ./packages
COPY schemas ./schemas
COPY packs ./packs
COPY marketplace ./marketplace
COPY metrics_registry ./metrics_registry
COPY kb ./kb
COPY graphify-out/GRAPH_REPORT.md ./graphify-out/GRAPH_REPORT.md
RUN chmod -R a+rX /app

ENV PATH="/opt/venv/bin:$PATH" \
    HOME=/tmp \
    TMPDIR=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app:/app/packages/control-plane:/app/packages/operators:/app/packages/sandbox:/app/packages/orchestrator:/app/packages/connectors:/app/packages/mcp-gateway:/app/packages/modules"

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; op = urllib.request.build_opener(urllib.request.ProxyHandler({})); r = op.open('http://127.0.0.1:8000/healthz', timeout=3); sys.exit(0 if r.status == 200 else 1)"]

CMD ["python", "-m", "uvicorn", "control_plane.app:app", "--host", "0.0.0.0", "--port", "8000"]
