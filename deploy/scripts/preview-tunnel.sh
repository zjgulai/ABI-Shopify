#!/usr/bin/env bash
# 直连服务器回环端口排障用（公网入口已是 https://shopify.sagegogo.com）。
# 用法：KEY=~/.ssh/<key>.pem [PORT=8095] bash deploy/scripts/preview-tunnel.sh
#   PORT=8095 → 新容器（与线上同源）；PORT=8090 → 旧静态 release 兜底预览
set -euo pipefail

KEY="${KEY:-}"
HOST="${HOST:-root@81.68.192.59}"
PORT="${PORT:-8090}"

if [ -z "$KEY" ]; then
  echo "missing KEY: pass KEY=~/.ssh/<key>.pem" >&2
  exit 1
fi
if [ ! -f "$KEY" ]; then
  echo "SSH key not found: $KEY" >&2
  exit 1
fi

echo "隧道 $PORT -> $HOST:127.0.0.1:$PORT"
echo "打开 http://127.0.0.1:$PORT   （Ctrl+C 断开）"
exec ssh -i "$KEY" -o StrictHostKeyChecking=accept-new \
     -o ExitOnForwardFailure=yes -N \
     -L "$PORT:127.0.0.1:$PORT" "$HOST"
