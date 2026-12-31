# syntax=docker/dockerfile:1.7
# ABI-Shopify OS v2 — Hardened multi-stage Narrow MCP Gateway runtime (non-root, read-only ready).

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
COPY requirements-v2.txt /tmp/requirements-v2.txt
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements-v2.txt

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
RUN chmod -R a+rX /app

ENV PATH="/opt/venv/bin:$PATH" \
    HOME=/tmp \
    TMPDIR=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app:/app/packages/control-plane:/app/packages/operators:/app/packages/sandbox:/app/packages/orchestrator:/app/packages/connectors:/app/packages/modules:/app/packages/mcp-gateway"

USER 10001:10001

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
  CMD ["python", "-m", "mcp_gateway", "--healthcheck"]

CMD ["python", "-m", "mcp_gateway", "--list-tools-json"]
