#!/usr/bin/env bash
# 备案未通过期间，用 SSH 隧道看新站点。
# 用法：bash deploy/scripts/preview-tunnel.sh
# 然后浏览器打开 http://127.0.0.1:8090
set -euo pipefail

KEY="${KEY:-$HOME/.ssh/key_social_20261027.pem}"
HOST="${HOST:-root@81.68.192.59}"
PORT="${PORT:-8090}"

echo "隧道 $PORT -> $HOST:127.0.0.1:$PORT"
echo "打开 http://127.0.0.1:$PORT   （Ctrl+C 断开）"
exec ssh -i "$KEY" -o StrictHostKeyChecking=accept-new \
     -o ExitOnForwardFailure=yes -N \
     -L "$PORT:127.0.0.1:$PORT" "$HOST"
