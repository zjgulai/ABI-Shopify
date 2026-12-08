"""Agent 状态计算。

原则：名册（agents.json）只存身份与边界，状态一律从账本实时算。
手填状态必然腐烂——名册只声明静态身份与权限层级，所有运行态均实时派生。

三类来源：
- runs.jsonl        执行次数、最后执行时间
- review_decisions  人工批准/打回 → 返工率
- Shopify 实时查询  产出物当前状态 → 已发布 = 真交付（仅绑定写 Agent，不污染只读 Agent）
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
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


def parse_ts(ts: str) -> float | None:
    """解析 ISO 时间戳（兼容带时区 +0800/+08:00/Z 与无时区格式）。"""
    if not ts or not isinstance(ts, str):
        return None
    s = ts.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    elif len(s) >= 24 and (s[19] in ("+", "-")) and ":" not in s[19:]:
        s = s[:22] + ":" + s[22:24]
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            return time.mktime(dt.timetuple())
        return dt.timestamp()
    except ValueError:
        try:
            return time.mktime(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))
        except (ValueError, TypeError):
            return None


def _in_window(ts: str, cutoff: float, upper: float | None = None) -> bool:
    epoch = parse_ts(ts)
    if epoch is None:
        return False
    if upper is not None and epoch > upper:
        return False
    return epoch >= cutoff


def _week_counts(proposals: list[dict[str, Any]], *, now: float | None = None) -> list[int]:
    """最近两周各自的提案数，按锚点时间 now 对齐分桶。

    返回 [本周, 上一周]，与设计文档 §3.3 的 week_proposals[0]/[1] 同序。
    支持显式注入 now 以确保单测与历史回放确定性，不埋时间炸弹。
    """
    anchor = time.time() if now is None else now
    stamps = [t for d in proposals if (t := parse_ts(d.get("ts") or "")) is not None]
    return [
        sum(1 for t in stamps if anchor - 7 * 86400 < t <= anchor),
        sum(1 for t in stamps if anchor - 14 * 86400 < t <= anchor - 7 * 86400),
    ]


def compute(
    agent_id: str,
    live_products: int | None = None,
    *,
    now: float | None = None,
) -> dict[str, Any]:
    anchor = time.time() if now is None else now
    runs = [r for r in _read_jsonl(RUN_LOG) if r.get("agent") == agent_id]
    decisions = [d for d in _read_jsonl(DECISION_LOG)
                 if d.get("producing_agent") == agent_id]
    today = datetime.fromtimestamp(anchor, tz=timezone.utc).astimezone().strftime("%Y-%m-%d")

    created_attempts = {r["product_id"] for r in runs if r.get("product_id")}
    approved = sum(1 for d in decisions if d.get("decision") == "approve")
    rejected = sum(1 for d in decisions if d.get("decision") == "reject")
    decided_total = approved + rejected

    window_days = 14
    cutoff = anchor - window_days * 86400
    window = [d for d in decisions if _in_window(d.get("ts", ""), cutoff, upper=anchor)]
    real = [d for d in window if d.get("run_kind", "real") == "real"]
    first_by_pid: dict[str, dict[str, Any]] = {}
    for d in sorted(real, key=lambda x: parse_ts(x["ts"])):
        pid = d.get("product_id")
        if pid and pid not in first_by_pid:
            first_by_pid[pid] = d
    proposals = list(first_by_pid.values())

    agent_rejects = [
        d for d in proposals
        if d.get("decision") == "reject" and d.get("reject_reason_code") == "agent"
    ]
    week_proposals = _week_counts(proposals, now=anchor)
    missing_review_seconds = any(d.get("review_seconds") is None for d in proposals)
    rework_blockers: list[str] = []
    if len(proposals) < 10:
        rework_blockers.append(f"14天窗口提案 {len(proposals)} < 10")
    if any(w < 5 for w in week_proposals):
        rework_blockers.append(f"周提案 {week_proposals} 有 < 5 的周")
    if missing_review_seconds:
        rework_blockers.append("review_seconds 缺失")
    rework = None if rework_blockers else len(agent_rejects) / len(proposals)

    last_ts = max((r.get("ts") or "" for r in runs), default="")
    runs_today = sum(1 for r in runs if _day(r.get("ts", "")) == today)
    failures = sum(1 for r in runs if r.get("ok") is False)

    if not runs:
        state, why = "idle", "无运行记录"
    elif runs_today:
        state, why = "running", f"今日 {runs_today} 次运行"
    else:
        idle_days = 0.0
        if last_ts:
            try:
                idle_days = (time.mktime(time.strptime(today, "%Y-%m-%d"))
                             - time.mktime(time.strptime(_day(last_ts), "%Y-%m-%d"))) / 86400
            except ValueError:
                idle_days = 0.0
        if idle_days >= STALE_DAYS:
            state, why = "stalled", f"{int(idle_days)} 天无运行"
        else:
            state, why = "idle", f"最后运行 {_day(last_ts)}"

    return {
        "runs_total": len(runs),
        "runs_today": runs_today,
        "failures": failures,
        "successes": sum(1 for r in runs if r.get("ok") is True),
        "unrecorded": sum(1 for r in runs if "ok" not in r),
        "created_attempts": len(created_attempts),
        "produced_live": live_products,
        "approved": approved,
        "rejected": rejected,
        "rework_rate": round(rework, 3) if rework is not None else None,
        "rework_blockers": rework_blockers,
        "proposals_in_window": len(proposals),
        "agent_rejects_in_window": len(agent_rejects),
        "week_proposals": week_proposals,
        "decisions_total": decided_total,
        "last_run": last_ts,
        "state": state,
        "state_reason": why,
    }


def unattributed_decisions() -> int:
    """没有 producing_agent 或值为 unattributed 的旧决策条数。"""
    return sum(
        1
        for d in _read_jsonl(DECISION_LOG)
        if not d.get("producing_agent") or d.get("producing_agent") == "unattributed"
    )


def snapshot(
    live_products: int | None = None,
    *,
    now: float | None = None,
) -> list[dict[str, Any]]:
    """只把店铺存活商品数赋给具备创建能力的非 T0 Agent（如 listing），只读 Agent 保持 None。"""
    out = []
    for a in load_manifest():
        agent_live = live_products if a.get("risk_tier") != "T0" else None
        out.append({**a, "status": compute(a["id"], agent_live, now=now)})
    return out


if __name__ == "__main__":
    print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
