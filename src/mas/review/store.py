"""审批决定的只追加记录。不发布商品，只记决定。"""

from __future__ import annotations

import fcntl
import json
import os
import time
from pathlib import Path
from typing import Any

from mas.core import ledger

LOG = Path(os.environ.get("MAS_REVIEW_LOG",
                          "~/.shopify-mas/review_decisions.jsonl")).expanduser()


def _review_agent_id() -> str:
    """延迟读取：模块级缓存会让 import 顺序决定身份。"""
    return os.environ.get("MAS_AGENT_ID", "review")


def resolve_producing_agent(product_id: str, task_id: str = "") -> str:
    """这条决策针对的商品是哪个 Agent 造的。

    agent 字段记的是「谁写的这条决策」（= review），不能用来归因返工率——
    否则 5 个 Agent 共享同一组 approved/rejected。产出方只能从 runs 账本反查。
    优先用 task_id（精确），回退 product_id；查不到返回 unattributed，
    由调用方决定如何展示，绝不猜。
    """
    runs = [
        r for r in ledger.read_runs()
        if product_id and r.get("product_id") == product_id
        and r.get("tool") == "create_draft_product" and r.get("ok") is True
    ]
    for r in runs:
        if task_id and r.get("task_id") == task_id:
            return r.get("agent") or "unattributed"
    for r in runs:
        if product_id and r.get("product_id") == product_id:
            return r.get("agent") or "unattributed"
    return "unattributed"


def append(rec: dict[str, Any]) -> dict[str, Any]:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    # 服务端计算的权威字段放在 **rec 之后，防止请求载荷伪造归因、身份或时间戳。
    entry = {
        **rec,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "agent": _review_agent_id(),
        "producing_agent": resolve_producing_agent(
            str(rec.get("product_id") or ""),
            str(rec.get("task_id") or ""),
        ),
    }
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with LOG.open("a", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(line)
            fh.flush()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    return entry


def latest() -> dict[str, dict[str, Any]]:
    """每个 product_id 取最后一次决定。坏行跳过，避免一行截断拖垮审批队列。"""
    out: dict[str, dict[str, Any]] = {}
    if not LOG.exists():
        return out
    for line in LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        pid = r.get("product_id")
        if pid:
            out[pid] = r
    return out


def history(product_id: str) -> list[dict[str, Any]]:
    if not LOG.exists():
        return []
    out = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("product_id") == product_id:
            out.append(r)
    return out
