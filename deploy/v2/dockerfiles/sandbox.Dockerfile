# syntax=docker/dockerfile:1.7
# ABI-Shopify OS v2 — Hardened multi-stage Sandbox runtime with Ruby Liquid strict2 + Playwright Chromium.

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    GEM_HOME=/opt/gems \
    GEM_PATH=/opt/gems

RUN apt-get update && \
    apt-get install -y --no-install-recommends libatomic1 ruby ruby-dev build-essential ca-certificates && \
    rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir \
      "pydantic>=2.7,<3.0" \
      "pyyaml>=6.0,<7.0" \
      "playwright>=1.49,<2.0"

RUN gem install --no-document liquid && \
    ruby -e "require 'liquid'; Liquid::Template.parse('{{ x }}', error_mode: :strict2, line_numbers: true); puts Liquid::VERSION"

RUN /opt/venv/bin/python -m playwright install chromium

FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:/opt/gems/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    GEM_HOME=/opt/gems \
    GEM_PATH=/opt/gems \
    HOME=/tmp \
    TMPDIR=/tmp \
    XDG_CONFIG_HOME=/tmp \
    XDG_CACHE_HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SANDBOX_PORT=8080 \
    SANDBOX_STRICT_OFFLINE=true \
    PYTHONPATH="/app:/app/packages/sandbox:/app/packages/operators:/app/packages/orchestrator:/app/packages/connectors:/app/packages/control-plane:/app/packages/mcp-gateway:/app/packages/modules"

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/gems /opt/gems
COPY --from=builder /ms-playwright /ms-playwright

RUN apt-get update && \
    apt-get install -y --no-install-recommends libatomic1 ruby ca-certificates && \
    /opt/venv/bin/python -m playwright install-deps chromium && \
    ruby -e "require 'liquid'; Liquid::Template.parse('{{ x }}', error_mode: :strict2, line_numbers: true); puts Liquid::VERSION" && \
    chmod -R a+rX /ms-playwright /opt/gems && \
    rm -rf /var/lib/apt/lists/* /tmp/* /root/.cache && \
    groupadd -g 10001 abi && \
    useradd -u 10001 -g 10001 -d /tmp -s /usr/sbin/nologin -M abi

WORKDIR /app
COPY packages ./packages
COPY schemas ./schemas
COPY packs ./packs
RUN chmod -R a+rX /app

USER 10001:10001
EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import os, sys, urllib.request; port = os.getenv('SANDBOX_PORT', '8080'); op = urllib.request.build_opener(urllib.request.ProxyHandler({})); r = op.open(f'http://127.0.0.1:{port}/healthz', timeout=3); sys.exit(0 if r.status == 200 else 1)"]

CMD ["python", "-m", "sandbox.server"]
