"""运行账本。每条记录必须带 agent 身份，否则多 Agent 共用一本账时无法归因。"""

from __future__ import annotations

import fcntl
import json
import os
import time
from pathlib import Path
from typing import Any

RUN_LOG = Path(os.environ.get("MAS_RUN_LOG", "~/.shopify-mas/runs.jsonl")).expanduser()


def agent_id() -> str:
    """延迟读取：模块级缓存会让 import 顺序决定身份，导致只读 Agent 被记成 listing。"""
    return os.environ.get("MAS_AGENT_ID", "listing")


def read_runs() -> list[dict[str, Any]]:
    """读全部运行记录。坏行跳过——一行 JSON 损坏不该让归因整条链路挂掉。"""
    if not RUN_LOG.exists():
        return []
    out = []
    for line in RUN_LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def log(record: dict[str, Any]) -> None:
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "agent": agent_id(), **record}
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with RUN_LOG.open("a", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(line)
            fh.flush()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def log_failure(tool: str, error: Exception | str, **fields: Any) -> None:
    """失败必须落账。只记成功路径会让 failures 恒为 0 —— 控制台显示"没失败"，
    实际跑挂过（实测 89 行 runs 里 0 条 ok:false，却有 2 条 _discard_orphan 残留）。"""
    log({"tool": tool, "ok": False, "error": str(error)[:500], **fields})
