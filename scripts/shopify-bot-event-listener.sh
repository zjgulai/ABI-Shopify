#!/usr/bin/env bash
# Shopify 飞书专家 Agent 机器人：事件长连接监听 + p2p 私聊自动回复。
# 用法：bash scripts/shopify-bot-event-listener.sh --apply [duration] [consume 参数]
# EVENT_KEY 由环境提供；未显式 --apply 时不连接也不回复。

set -euo pipefail
if [[ "${1:-}" != "--apply" ]]; then
  printf '%s\n' 'DRY-RUN：未连接飞书；授权后使用 --apply 并从环境提供 EVENT_KEY。'
  exit 0
fi
shift
: "${EVENT_KEY:?请提供订阅事件名 EVENT_KEY}"
ONCE_DURATION=""
if [[ -n "${1:-}" && "$1" != --* ]]; then
  ONCE_DURATION="$1"
  shift
fi
SEEN=","

reply() {
  local message_id="$1" sender_id="$2" content="$3"
  # 接业务：把 content 交给问答/知识库逻辑，拿回 answer 后替换下面的固定文本
  lark-cli im +messages-reply --as bot --message-id "$message_id" \
    --text "已收到你的私聊消息，链路正常。你说的是：${content:0:200}" >/dev/null
}

consume_args=(lark-cli event consume "$EVENT_KEY" --as bot)
if [[ -n "$ONCE_DURATION" ]]; then
  consume_args+=(--timeout "$ONCE_DURATION")
fi
consume_args+=("$@")

"${consume_args[@]}" | while IFS= read -r line; do
  case "$line" in
    \[*\]*) continue ;;
  esac

  event_id=$(printf '%s' "$line" | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin).get("event_id",""))' 2>/dev/null || true)
  if [[ -z "$event_id" ]]; then
    continue
  fi
  if [[ "$SEEN" == *",$event_id,"* ]]; then
    echo "[dedup] skip replayed event $event_id"
    continue
  fi
  SEEN="$SEEN$event_id,"

  echo "[recv] event $event_id"
  message_id=$(printf '%s' "$line" | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin).get("id",""))' 2>/dev/null || true)
  sender_id=$(printf '%s' "$line" | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin).get("sender_id",""))' 2>/dev/null || true)
  content=$(printf '%s' "$line" | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin).get("content",""))' 2>/dev/null || true)
  chat_type=$(printf '%s' "$line" | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin).get("chat_type",""))' 2>/dev/null || true)

  if [[ "$chat_type" == "p2p" && -n "$message_id" ]]; then
    reply "$message_id" "$sender_id" "$content"
  fi
done
