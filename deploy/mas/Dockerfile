# MAS 控制面（审批台 + 名册 + 账本）。只读 Shopify，不发布商品。
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY deploy/mas/requirements.txt /tmp/req.txt
RUN pip install --timeout 120 --retries 5 \
      -i https://mirrors.tencent.com/pypi/simple \
      --trusted-host mirrors.tencent.com \
      -r /tmp/req.txt || \
    pip install --timeout 120 --retries 5 -r /tmp/req.txt

# 只拷运行需要的代码：core + review + status + 名册
COPY src/mas/__init__.py      /app/mas/__init__.py
COPY src/mas/status.py        /app/mas/status.py
COPY src/mas/agents.json      /app/mas/agents.json
COPY src/mas/core             /app/mas/core
COPY src/mas/review           /app/mas/review
COPY src/mas/inspector        /app/mas/inspector
COPY src/mas/seo              /app/mas/seo
COPY src/mas/dedup            /app/mas/dedup
COPY src/mas/site             /app/mas/site

# 非 root 运行
RUN useradd -r -u 10001 -s /sbin/nologin mas \
 && mkdir -p /data \
 && chown -R 10001:10001 /app /data
USER 10001

ENV MAS_REVIEW_BIND=0.0.0.0 \
    MAS_REVIEW_PORT=8099 \
    MAS_RUN_LOG=/data/runs.jsonl \
    MAS_REVIEW_LOG=/data/review_decisions.jsonl \
    TZ=Asia/Shanghai \
    PYTHONPATH=/app

EXPOSE 8099
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8099/api/health')" || exit 1

CMD ["python", "-m", "mas.review.app"]
