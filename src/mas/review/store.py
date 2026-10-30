"""审批决定的只追加记录。不发布商品，只记决定。"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

LOG = Path(os.environ.get("MAS_REVIEW_LOG",
                          "~/.shopify-mas/review_decisions.jsonl")).expanduser()


def append(rec: dict[str, Any]) -> dict[str, Any]:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **rec}
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def latest() -> dict[str, dict[str, Any]]:
    """每个 product_id 取最后一次决定。"""
    out: dict[str, dict[str, Any]] = {}
    if not LOG.exists():
        return out
    for line in LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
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
        r = json.loads(line)
        if r.get("product_id") == product_id:
            out.append(r)
    return out
