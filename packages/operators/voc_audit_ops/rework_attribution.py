"""运行账本、审批归因与 14 天可信返工率计量（从 v1 ledger/store/status/agents/backfill 无损吸收）。

原则：
- 名册（DEFAULT_AGENT_MANIFEST）只存静态身份与风险层级，运行态一律由 runs.jsonl + review_decisions.jsonl 实时派生
- 审批写入强制服务端覆盖 ts / agent / producing_agent，防止载荷伪造归因
- 14 天窗口可信返工率严格校验：总提案 >= 10、两周各 >= 5、review_seconds 齐全，否则为 None 并附 rework_blockers
- 店铺级 live_products 仅归属非 T0 写 Agent，绝不污染只读 Agent，且不输出 published / in_store 字段
"""

from __future__ import annotations

import copy
import fcntl
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_DEFAULT_HOME = Path.home() / ".shopify-mas"
RUN_LOG: Path = Path(os.environ.get("MAS_RUN_LOG", _DEFAULT_HOME / "runs.jsonl")).expanduser()
DECISION_LOG: Path = Path(
    os.environ.get("MAS_REVIEW_LOG", _DEFAULT_HOME / "review_decisions.jsonl")
).expanduser()

STALE_DAYS = 7

DEFAULT_AGENT_MANIFEST: list[dict[str, Any]] = [
    {
        "id": "listing",
        "version": "0.1.0",
        "name": "Listing Agent",
        "responsibility": "把商品资料包变成 Shopify DRAFT 商品",
        "can_do": [
            "创建商品（强制 DRAFT，买家不可见）",
            "上传图片（外链）",
            "写入变体、价格、SKU、划线价",
            "读取商品与列表（建前查重、写后校验）",
        ],
        "cannot_do": [
            "发布商品（无 publish/activate 工具，status 字段不存在于输入）",
            "修改已存在商品（无 update 工具）",
            "删除商品（无 delete 工具，清理孤儿仅在创建失败时内部触发）",
            "改价、退款、碰订单/客户/库存/优惠券（token scope 不含）",
        ],
        "tools": [
            "create_draft_product",
            "get_product",
            "list_products",
        ],
        "scopes": [
            "read_products",
            "write_products",
        ],
        "entry": "packages/operators/compliance_ops/precheck_rules.py",
        "contract_test": "tests/v2/test_wave7_rules_inspectors.py",
        "risk_tier": "T2",
        "mode": "runnable",
        "produces": "shopify_product_draft",
    },
    {
        "id": "inspector",
        "version": "0.1.0",
        "name": "商品审计 Agent",
        "responsibility": "对已建商品做结构审计，找出影响转化与对账的质量问题",
        "can_do": [
            "读取全部商品的完整结构（标题/描述/变体/SKU/图片/标签）",
            "按 8 类规则打分（0-100），按严重度分组",
            "输出可执行的修复建议（每个问题带 fix 字段）",
        ],
        "cannot_do": [
            "修改任何商品（无 update 工具）",
            "删除商品",
            "发布商品",
            "修改价格、库存、订单",
        ],
        "tools": [
            "list_products",
            "get_product",
        ],
        "scopes": [
            "read_products",
        ],
        "entry": "packages/operators/visual_theme_ops/catalog_inspectors.py",
        "risk_tier": "T0",
        "mode": "runnable",
        "produces": "product_audit_report",
    },
    {
        "id": "seo",
        "version": "0.1.0",
        "name": "SEO 元数据 Agent",
        "responsibility": "审计商品的可发现性：meta 字段、handle 质量、关键词布局",
        "can_do": [
            "读取商品标题、handle、seo.title、seo.description、描述正文、标签、图片 alt",
            "按 9 条规则打分（0-100），标出影响点击率与索引的问题",
            "输出可直接执行的修复建议",
        ],
        "cannot_do": [
            "生成关键词建议（无搜索量数据，做了就是假建议）",
            "评判文案质量（需主观判断，不在确定性规则范围）",
            "修改任何商品",
        ],
        "tools": [
            "list_products",
            "get_product",
        ],
        "scopes": [
            "read_products",
        ],
        "entry": "packages/operators/visual_theme_ops/catalog_inspectors.py",
        "risk_tier": "T0",
        "mode": "runnable",
        "produces": "seo_audit_report",
    },
    {
        "id": "dedup",
        "version": "0.1.0",
        "name": "重复商品 Agent",
        "responsibility": "找出被重复创建的商品，按证据强度分级",
        "can_do": [
            "比对全部商品的 SKU 集合、handle、标题归一化形式",
            "按 identical / subset / partial / title-similar 四级给证据",
            "给出保留建议（分不出高下时明确返回并列，不硬选）",
        ],
        "cannot_do": [
            "合并或删除商品（无 update/delete 工具）",
            "判断哪个商品「该」保留（需业务判断：渠道、库存、外链）",
            "修改任何字段",
        ],
        "tools": [
            "list_products",
        ],
        "scopes": [
            "read_products",
        ],
        "entry": "packages/operators/refine_ops/catalog_dedup.py",
        "risk_tier": "T0",
        "mode": "runnable",
        "produces": "duplicate_report",
    },
    {
        "id": "site_ready",
        "version": "0.1.0",
        "name": "建站就绪度 Agent",
        "responsibility": "审计店铺建站就绪度，按三级列出缺口并给确切下一步",
        "can_do": [
            "实测店铺状态：店名/邮箱/币种/时区/主域名/SSL/商品状态分布/集合",
            "17 项检查按上线阻塞/影响转化/后续优化三级分类",
            "每个缺口给确切下一步：能 API 的给调用，不能的给后台路径",
            "汇总缺失的 access scope 清单，可直接照做",
        ],
        "cannot_do": [
            "不创建/修改/删除任何 Shopify 资源（无写 mutation）",
            "不申请 scope（scope 授权必须商户在后台操作）",
            "不改店名/邮箱/币种/时区（Shop 对象只读）",
            "不连接域名/不改 DNS（无 domainCreate）",
            "不开通支付/不配税务/不写配送规则（无 API）",
            "不写主题文件（需 write_themes + Shopify exemption）",
            "不输出「已建站完成」，最高状态 ready_for_launch_review",
            "不把 unknown_scope / unknown_config 算作通过",
        ],
        "tools": [
            "list_products",
        ],
        "scopes": [
            "read_products",
        ],
        "entry": "packages/operators/visual_theme_ops/catalog_inspectors.py",
        "risk_tier": "T0",
        "mode": "runnable",
        "produces": "site_readiness_report",
    },
]


@dataclass(frozen=True)
class LedgerPaths:
    """运行账本与审批决策账本路径对。"""

    run_log: Path
    decision_log: Path

    @classmethod
    def from_defaults(cls) -> LedgerPaths:
        return cls(run_log=RUN_LOG, decision_log=DECISION_LOG)

    @classmethod
    def from_dir(cls, directory: Path | str) -> LedgerPaths:
        base = Path(directory).expanduser()
        return cls(
            run_log=base / "runs.jsonl",
            decision_log=base / "review_decisions.jsonl",
        )


def load_agent_manifest(manifest_path: Path | str | None = None) -> list[dict[str, Any]]:
    """加载 5-Agent 静态名册（默认使用内嵌 DEFAULT_AGENT_MANIFEST 的深拷贝）。"""
    if manifest_path is None:
        return copy.deepcopy(DEFAULT_AGENT_MANIFEST)
    data = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    return list(data.get("agents", []))


def _resolve_run_log(run_log: Path | str | LedgerPaths | None) -> Path:
    if isinstance(run_log, LedgerPaths):
        return run_log.run_log
    if run_log is not None:
        return Path(run_log).expanduser()
    return Path(RUN_LOG).expanduser()


def _resolve_decision_log(decision_log: Path | str | LedgerPaths | None) -> Path:
    if isinstance(decision_log, LedgerPaths):
        return decision_log.decision_log
    if decision_log is not None:
        return Path(decision_log).expanduser()
    return Path(DECISION_LOG).expanduser()


def agent_id() -> str:
    """延迟读取环境变量中的 Agent 身份，避免 import 顺序决定身份。"""
    return os.environ.get("MAS_AGENT_ID", "listing")


def _review_agent_id() -> str:
    return os.environ.get("MAS_AGENT_ID", "review")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # 坏行跳过，避免一行截断拖垮整条归因链路
    return out


def _append_jsonl_locked(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with path.open("a", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(line)
            fh.flush()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def read_runs(run_log: Path | str | LedgerPaths | None = None) -> list[dict[str, Any]]:
    """读取全部运行记录，坏行静默跳过。"""
    return _read_jsonl(_resolve_run_log(run_log))


def log_run(
    record: dict[str, Any],
    *,
    run_log: Path | str | LedgerPaths | None = None,
    agent: str | None = None,
) -> dict[str, Any]:
    """独占锁追加一条运行记录。"""
    path = _resolve_run_log(run_log)
    writer = agent if agent is not None else agent_id()
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "agent": writer, **record}
    _append_jsonl_locked(path, entry)
    return entry


def log_failure(
    tool: str,
    error: Exception | str,
    *,
    run_log: Path | str | LedgerPaths | None = None,
    agent: str | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """失败落账：强制写入 ok=False 与截断错误文本，防止 failures 虚低。"""
    return log_run(
        {"tool": tool, "ok": False, "error": str(error)[:500], **fields},
        run_log=run_log,
        agent=agent,
    )


def _resolve_producing_agent_from_runs(
    runs: list[dict[str, Any]],
    product_id: str,
    task_id: str = "",
) -> str:
    matching = [
        r
        for r in runs
        if product_id
        and r.get("product_id") == product_id
        and r.get("tool") == "create_draft_product"
        and r.get("ok") is True
    ]
    for r in matching:
        if task_id and r.get("task_id") == task_id:
            return r.get("agent") or "unattributed"
    for r in matching:
        if product_id and r.get("product_id") == product_id:
            return r.get("agent") or "unattributed"
    return "unattributed"


def resolve_producing_agent(
    product_id: str,
    task_id: str = "",
    *,
    run_log: Path | str | LedgerPaths | None = None,
) -> str:
    """反查商品产出 Agent：优先 task_id 精确匹配，其次 product_id，仅限成功 create_draft_product。"""
    return _resolve_producing_agent_from_runs(
        read_runs(run_log=run_log),
        product_id,
        task_id,
    )


def append_decision(
    rec: dict[str, Any],
    *,
    decision_log: Path | str | LedgerPaths | None = None,
    run_log: Path | str | LedgerPaths | None = None,
    review_agent: str | None = None,
) -> dict[str, Any]:
    """独占锁追加人工审批决定；服务端强制覆盖 ts / agent / producing_agent 防伪造。"""
    path = _resolve_decision_log(decision_log)
    writer = review_agent if review_agent is not None else _review_agent_id()
    entry = {
        **rec,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "agent": writer,
        "producing_agent": resolve_producing_agent(
            str(rec.get("product_id") or ""),
            str(rec.get("task_id") or ""),
            run_log=run_log,
        ),
    }
    _append_jsonl_locked(path, entry)
    return entry


def latest_decisions(
    decision_log: Path | str | LedgerPaths | None = None,
) -> dict[str, dict[str, Any]]:
    """每个 product_id 取最后一次决定；坏行跳过。"""
    out: dict[str, dict[str, Any]] = {}
    for rec in _read_jsonl(_resolve_decision_log(decision_log)):
        pid = rec.get("product_id")
        if pid:
            out[pid] = rec
    return out


def decision_history(
    product_id: str,
    decision_log: Path | str | LedgerPaths | None = None,
) -> list[dict[str, Any]]:
    """返回指定商品的全部历史审批决定；坏行跳过。"""
    return [
        rec
        for rec in _read_jsonl(_resolve_decision_log(decision_log))
        if rec.get("product_id") == product_id
    ]


def _day(ts: str) -> str:
    return (ts or "")[:10]


def parse_ts(ts: str) -> float | None:
    """解析 ISO 时间戳（兼容 +0800 / +08:00 / Z 与无时区格式）。"""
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
    """按锚点时间 now 对齐分桶最近两周提案数：[本周, 上一周]。"""
    anchor = time.time() if now is None else now
    stamps = [t for d in proposals if (t := parse_ts(d.get("ts") or "")) is not None]
    return [
        sum(1 for t in stamps if anchor - 7 * 86400 < t <= anchor),
        sum(1 for t in stamps if anchor - 14 * 86400 < t <= anchor - 7 * 86400),
    ]


def compute_agent_status(
    agent_id: str,
    live_products: int | None = None,
    *,
    now: float | None = None,
    run_log: Path | str | LedgerPaths | None = None,
    decision_log: Path | str | LedgerPaths | None = None,
) -> dict[str, Any]:
    """计算单个 Agent 的实时运行态与 14 天可信返工率。"""
    anchor = time.time() if now is None else now
    runs = [r for r in read_runs(run_log=run_log) if r.get("agent") == agent_id]
    decisions = [
        d
        for d in _read_jsonl(_resolve_decision_log(decision_log))
        if d.get("producing_agent") == agent_id
    ]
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
    for d in sorted(real, key=lambda x: parse_ts(x.get("ts", "")) or 0.0):
        pid = d.get("product_id")
        if pid and pid not in first_by_pid:
            first_by_pid[pid] = d
    proposals = list(first_by_pid.values())

    agent_rejects = [
        d
        for d in proposals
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
                idle_days = (
                    time.mktime(time.strptime(today, "%Y-%m-%d"))
                    - time.mktime(time.strptime(_day(last_ts), "%Y-%m-%d"))
                ) / 86400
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


def unattributed_decisions(
    decision_log: Path | str | LedgerPaths | None = None,
) -> int:
    """统计没有 producing_agent 或值为 unattributed 的历史决策条数。"""
    return sum(
        1
        for d in _read_jsonl(_resolve_decision_log(decision_log))
        if not d.get("producing_agent") or d.get("producing_agent") == "unattributed"
    )


def snapshot_agents(
    live_products: int | None = None,
    *,
    now: float | None = None,
    manifest: list[dict[str, Any]] | None = None,
    run_log: Path | str | LedgerPaths | None = None,
    decision_log: Path | str | LedgerPaths | None = None,
) -> list[dict[str, Any]]:
    """生成全部 Agent 状态快照；仅向非 T0 写 Agent 赋值 live_products，只读 Agent 保持 None。"""
    agents = manifest if manifest is not None else load_agent_manifest()
    out: list[dict[str, Any]] = []
    for a in agents:
        agent_live = live_products if a.get("risk_tier") != "T0" else None
        out.append(
            {
                **a,
                "status": compute_agent_status(
                    a["id"],
                    agent_live,
                    now=now,
                    run_log=run_log,
                    decision_log=decision_log,
                ),
            }
        )
    return out


def backfill_decision_attribution(
    decision_log: Path | str,
    run_log: Path | str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """幂等回填历史审批决策的 producing_agent，非 dry_run 时通过 .tmp 原子替换写入。"""
    dpath = Path(decision_log).expanduser()
    rpath = Path(run_log).expanduser()
    if not dpath.exists():
        return {
            "exists": False,
            "total": 0,
            "changed": 0,
            "unresolved": 0,
            "written": False,
            "dry_run": dry_run,
            "path": str(dpath),
        }

    runs = read_runs(run_log=rpath)
    out: list[dict[str, Any]] = []
    changed = 0
    unresolved = 0

    for line in dpath.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("producing_agent"):
            out.append(rec)
            continue
        pid = str(rec.get("product_id") or "")
        tid = str(rec.get("task_id") or "")
        resolved = _resolve_producing_agent_from_runs(runs, pid, tid)
        if resolved != "unattributed":
            rec["producing_agent"] = resolved
            changed += 1
        else:
            rec["producing_agent"] = "unattributed"
            unresolved += 1
        out.append(rec)

    written = False
    if not dry_run and (changed + unresolved) > 0:
        tmp = dpath.with_name(dpath.name + ".tmp")
        tmp.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n",
            encoding="utf-8",
        )
        tmp.replace(dpath)
        written = True

    return {
        "exists": True,
        "total": len(out),
        "changed": changed,
        "unresolved": unresolved,
        "written": written,
        "dry_run": dry_run,
        "path": str(dpath),
    }


__all__ = [
    "DECISION_LOG",
    "DEFAULT_AGENT_MANIFEST",
    "LedgerPaths",
    "RUN_LOG",
    "STALE_DAYS",
    "agent_id",
    "append_decision",
    "backfill_decision_attribution",
    "compute_agent_status",
    "decision_history",
    "latest_decisions",
    "load_agent_manifest",
    "log_failure",
    "log_run",
    "parse_ts",
    "read_runs",
    "resolve_producing_agent",
    "snapshot_agents",
    "unattributed_decisions",
]
