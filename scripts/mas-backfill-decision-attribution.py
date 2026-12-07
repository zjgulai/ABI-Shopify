#!/usr/bin/env python3
"""给历史审批决策补 producing_agent（产出 Agent 归因）。

为什么要单独一个脚本：
服务器容器里的账本是从本机迁移过去的，同样缺这个字段。补归因必须在本机和
服务器各跑一次，所以要幂等、可重复执行、可先 dry-run。

用法：
    python3 scripts/mas-backfill-decision-attribution.py --dry-run
    python3 scripts/mas-backfill-decision-attribution.py

判定顺序：
1. 已有 producing_agent 的条目不动（幂等）
2. 先按 task_id 反查 runs（精确）
3. 回退按 product_id 反查（弱关联，但真实账本里 3/3 都能查到）
4. 都查不到写 unattributed，绝不猜一个 Agent 顶上
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mas.core import ledger  # noqa: E402

DECISION_LOG = Path(os.environ.get(
    "MAS_REVIEW_LOG", "~/.shopify-mas/review_decisions.jsonl")).expanduser()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not DECISION_LOG.exists():
        print(f"无决策账本: {DECISION_LOG}")
        return 0

    runs = ledger.read_runs()
    by_task = {r["task_id"]: r.get("agent") for r in runs if r.get("task_id")}
    by_product = {r["product_id"]: r.get("agent") for r in runs if r.get("product_id")}

    out, changed, unresolved = [], 0, 0
    for line in DECISION_LOG.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("producing_agent"):
            out.append(rec)
            continue
        pid = str(rec.get("product_id") or "")
        agent = by_task.get(str(rec.get("task_id") or "")) or by_product.get(pid)
        if agent:
            rec["producing_agent"] = agent
            changed += 1
        else:
            rec["producing_agent"] = "unattributed"
            unresolved += 1
        out.append(rec)

    print(f"决策 {len(out)} 条 | 补归因 {changed} | 无法归因 {unresolved}")
    if unresolved:
        print("  无法归因的决策已排除在各 Agent 返工率外（不摊给任何人）")

    if args.dry_run or changed + unresolved == 0:
        print("未写入（dry-run 或无需改动）")
        return 0

    # 原子替换：账本是唯一事实来源，写坏就没有第二份
    tmp = DECISION_LOG.with_suffix(".jsonl.tmp")
    tmp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n",
                   encoding="utf-8")
    tmp.replace(DECISION_LOG)
    print(f"已写入 {DECISION_LOG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
