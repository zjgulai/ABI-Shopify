# syntax=docker/dockerfile:1.7
# ABI-Shopify OS v2 — Hardened multi-stage stdlib fail-closed Egress Forward Proxy.

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /stage
COPY deploy/v2/egress_proxy.py ./egress_proxy.py
COPY deploy/v2/egress-allowlist.conf ./allowlist.conf
RUN python -B -m py_compile /stage/egress_proxy.py && \
    chmod 0644 /stage/egress_proxy.py /stage/allowlist.conf

FROM python:3.12-slim AS runtime

RUN groupadd -g 10001 abi && \
    useradd -u 10001 -g 10001 -d /tmp -s /usr/sbin/nologin -M abi && \
    mkdir -p /app /etc/abi-egress

WORKDIR /app
COPY --from=builder /stage/egress_proxy.py /app/egress_proxy.py
COPY --from=builder /stage/allowlist.conf /etc/abi-egress/allowlist.conf

ENV HOME=/tmp \
    TMPDIR=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EGRESS_LISTEN_PORT=3128 \
    EGRESS_DEFAULT_POLICY=DENY \
    EGRESS_ALLOWLIST_PATH=/etc/abi-egress/allowlist.conf

USER 10001:10001
EXPOSE 3128

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import os, sys, urllib.request; port = os.getenv('EGRESS_LISTEN_PORT', '3128'); op = urllib.request.build_opener(urllib.request.ProxyHandler({})); r = op.open(f'http://127.0.0.1:{port}/healthz', timeout=3); sys.exit(0 if r.status == 200 else 1)"]

CMD ["python", "/app/egress_proxy.py"]
