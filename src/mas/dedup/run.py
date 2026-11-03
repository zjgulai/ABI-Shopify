"""重复商品检测 Agent 运行时。只读。"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
# 账本默认 agent 是 listing；不显式设置会让只读 Agent 的运行被误归因。
os.environ["MAS_AGENT_ID"] = "dedup"

from mas.core import config as cfg  # noqa: E402
from mas.core import shopify  # noqa: E402
from mas.core.ledger import log, log_failure  # noqa: E402
from mas.dedup.checks import find_duplicates, suggest_keep  # noqa: E402

Q = """
query Dedup($first: Int!) {
  products(first: $first) {
    nodes {
      id title handle status
      variants(first: 250) { nodes { id title price sku inventoryItem { sku } } }
      media(first: 5) { nodes { id mediaContentType } }
    }
  }
}
"""


def run(first: int = 250) -> dict[str, Any]:
    started = time.time()
    nodes = (shopify.graphql(Q, {"first": min(first, 250)}).get("products") or {}).get("nodes") or []

    groups = find_duplicates(nodes)
    idx = {p["id"]: p for p in nodes}

    for g in groups:
        keep = suggest_keep(g, idx)
        g["suggested_keep"] = keep
        g["suggested_remove"] = [p for p in g["product_ids"] if p != keep]
        # 补齐可读信息
        g["handles"] = [idx[p].get("handle") for p in g["product_ids"]]
        g["statuses"] = [idx[p].get("status") for p in g["product_ids"]]

    by_conf: dict[str, int] = {}
    for g in groups:
        by_conf[g["confidence"]] = by_conf.get(g["confidence"], 0) + 1

    result = {
        "scanned": len(nodes),
        "groups": len(groups),
        "by_confidence": by_conf,
        "details": groups,
        "duration_ms": int((time.time() - started) * 1000),
    }

    log({
        "tool": "detect_duplicates",
        "ok": True,
        "scanned": len(nodes),
        "groups": len(groups),
        "duration_ms": result["duration_ms"],
    })
    return result


def main() -> None:
    cfg.load_env()
    try:
        out = run()
    except Exception as exc:
        # 只读 Agent 也一样：失败不落账，控制台就会显示"从没失败过"
        log_failure('detect_duplicates', exc)
        raise
    print(json.dumps({k: v for k, v in out.items() if k != "details"},
                     ensure_ascii=False, indent=2))
    dest = Path(os.environ.get("MAS_DEDUP_OUT", "/tmp/mas_dedup.json"))
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n完整报告: {dest}")


if __name__ == "__main__":
    main()
