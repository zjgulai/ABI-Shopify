#!/usr/bin/env bash
# 直连服务器回环端口排障用（公网入口已是 https://shopify.sagegogo.com）。
# 用法：KEY=~/.ssh/<key>.pem [PORT=8090] bash deploy/scripts/preview-tunnel.sh
#   PORT=8090 → 预览入口（nginx 反代 8095，与线上同源）；PORT=8095 → 直连新容器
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
