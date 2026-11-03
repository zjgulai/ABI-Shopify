"""Agent 状态计算。

原则：名册（agents.json）只存身份与边界，状态一律从账本实时算。
手填状态必然腐烂——仓库里 .kiro/plan 停在 3.5 个月前还标着 active 就是证据。

三类来源：
- runs.jsonl        执行次数、最后执行时间
- review_decisions  人工批准/打回 → 返工率
- Shopify 实时查询  产出物当前状态 → 已发布 = 真交付
"""

from __future__ import annotations

import json
import os
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HOME = Path.home() / ".shopify-mas"
RUN_LOG = Path(os.environ.get("MAS_RUN_LOG", HOME / "runs.jsonl")).expanduser()
DECISION_LOG = Path(os.environ.get("MAS_REVIEW_LOG", HOME / "review_decisions.jsonl")).expanduser()
MANIFEST = Path(__file__).resolve().parent / "agents.json"

STALE_DAYS = 7


def load_manifest() -> list[dict[str, Any]]:
    return json.loads(MANIFEST.read_text(encoding="utf-8")).get("agents", [])


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # 坏行不该让整个状态页挂掉
    return out


def _day(ts: str) -> str:
    return (ts or "")[:10]


def compute(agent_id: str, live_products: int | None = None) -> dict[str, Any]:
    runs = [r for r in _read_jsonl(RUN_LOG) if r.get("agent") == agent_id]
    # 决策按 producing_agent 归因。旧记录没有这个字段——它们属于哪个 Agent 已经
    # 无法可靠恢复，只能归入 unattributed，不摊给任何一个 Agent（摊了就是造假）。
    decisions = [d for d in _read_jsonl(DECISION_LOG)
                 if d.get("producing_agent") == agent_id]
    today = time.strftime("%Y-%m-%d")

    # 注意：账本里的 product_id 数是「创建次数」，不是「当前存活数」。
    # 实测 71 条记录里有 17 个商品已被删除，账本计数会虚报。存活数必须由
    # 调用方注入 Shopify 实时查询结果；拿不到就明确标 unknown，不猜。
    created_attempts = {r["product_id"] for r in runs if r.get("product_id")}
    approved = sum(1 for d in decisions if d.get("decision") == "approve")
    rejected = sum(1 for d in decisions if d.get("decision") == "reject")
    decided_total = approved + rejected
    rework = (rejected / decided_total) if decided_total else None

    last_ts = max((r.get("ts") or "" for r in runs), default="")
    runs_today = sum(1 for r in runs if _day(r.get("ts", "")) == today)
    failures = sum(1 for r in runs if r.get("ok") is False)

    # 状态判据按顺序短路，每个都能当场指出依据
    if not runs:
        state, why = "idle", "无运行记录"
    elif runs_today:
        state, why = "running", f"今日 {runs_today} 次运行"
    else:
        idle_days = 0
        if last_ts:
            try:
                idle_days = (time.mktime(time.strptime(today, "%Y-%m-%d"))
                             - time.mktime(time.strptime(_day(last_ts), "%Y-%m-%d"))) / 86400
            except ValueError:
                idle_days = 0
        if idle_days >= STALE_DAYS:
            state, why = "stalled", f"{int(idle_days)} 天无运行"
        else:
            state, why = "idle", f"最后运行 {_day(last_ts)}"

    return {
        "runs_total": len(runs),
        "runs_today": runs_today,
        "failures": failures,
        # 「没有失败记录」不等于「没失败过」。此前 log() 只写在成功路径，
        # failures 恒为 0。用 successes 对账：两者相加应等于 runs_total，
        # 差值为「既不成功也没记失败」的丢失记录，必须可见。
        "successes": sum(1 for r in runs if r.get("ok") is True),
        "unrecorded": sum(1 for r in runs if "ok" not in r),
        "created_attempts": len(created_attempts),
        "produced_live": live_products,   # None = 未查询，不假装知道
        "approved": approved,
        "rejected": rejected,
        "rework_rate": round(rework, 3) if rework is not None else None,
        "decisions_total": decided_total,
        "last_run": last_ts,
        "state": state,
        "state_reason": why,
    }


def unattributed_decisions() -> int:
    """没有 producing_agent 的旧决策条数。不为 0 说明账本里有无法归因的历史，
    必须在 UI 上明示，否则用户会把「已决定 3 条」当成 3 条都可归因。"""
    return sum(1 for d in _read_jsonl(DECISION_LOG)
               if not d.get("producing_agent"))


def snapshot(live_products: int | None = None) -> list[dict[str, Any]]:
    return [{**a, "status": compute(a["id"], live_products)} for a in load_manifest()]


if __name__ == "__main__":
    print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
