#!/usr/bin/env python3
"""v2 项目静态基线快照与结构校验。

特性：
- 规则单一源：`kb/rules/rules.json`（39 hard / 45 soft）与 `kb/rules/rules.id.lock.json`
- 零历史依赖：不读取旧运行态或只读门户目录
- 完整仓库模式下同时校验 14 个数字 KB 目录与 Loop A-M 13 项资产；
  最小临时沙箱（重写 ROOT 时）自动兼容，仅强校验 kb/kg/rag/rules 核心不变量。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ROOT = _REPO_ROOT
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
from kb._build.build_rag import should_index_md

OUT = ROOT / "tmp" / "audit" / "baseline.json"
RULES_PATH_OVERRIDE: Path | None = None

# 结构性计数：变化即代表结构被改动，值得告警
STRUCTURAL = {
    "kb_copy_files": ("kb", "*(1)*"),
    "kb_md_files": ("kb", "*.md"),
    "kg_entities": ("kb/_kg/graph.json", "entities"),
    "kg_relations": ("kb/_kg/graph.json", "relations"),
}

EXPECTED_KB_NODE_CODES: tuple[str, ...] = (
    "00",
    "01",
    "02",
    "03",
    "04",
    "05",
    "06",
    "07",
    "08",
    "09",
    "10",
    "90",
    "91",
    "92",
)

EXPECTED_LOOP_ASSETS: dict[str, tuple[str, ...]] = {
    "Loop A": (
        "kb/10-自动化编排/LoopEngineering总控状态面板.md",
        "kb/T4b生产检索启用TODO.md",
    ),
    "Loop B": (
        "kb/10-自动化编排/LoopEngineering总控状态面板.md",
        "kb/tools/t6_multisource_intake.py",
    ),
    "Loop C": (
        "kb/10-自动化编排/T7测试店授权前置包.md",
        "kb/10-自动化编排/T7授权作战台PRD与执行TODO.md",
        "kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md",
        "kb/tools/t7_test_store_preflight.py",
    ),
    "Loop D": (
        "kb/10-自动化编排/Catalog只读发现执行包.md",
        "kb/10-自动化编排/UCP接入SOP.md",
    ),
    "Loop E": (
        "kb/10-自动化编排/运营Agent真实数据接入执行包.md",
        "kb/10-自动化编排/运营Agent只读巡检报告执行包.md",
        "kb/10-自动化编排/运营Agent动作审批包执行包.md",
        "kb/tools/render_ops_patrol_report.py",
        "kb/tools/render_ops_action_approval_packet.py",
    ),
    "Loop F": (
        "kb/10-自动化编排/LoopEngineering总控状态面板.md",
        "kb/tools/render_loop_status_dashboard.py",
    ),
    "Loop G": (
        "kb/10-自动化编排/LoopEngineering资源投入路线图.md",
        "kb/tools/render_loop_resource_roadmap.py",
    ),
    "Loop H": (
        "kb/10-自动化编排/LoopEngineeringOwnerReview会议包.md",
        "kb/tools/render_owner_review_briefing.py",
    ),
    "Loop I": (
        "kb/10-自动化编排/LoopEngineeringStakeholder请求包.md",
        "kb/tools/render_stakeholder_request_pack.py",
    ),
    "Loop J": (
        "kb/10-自动化编排/LoopEngineeringStakeholder回复接收与路由包.md",
        "kb/tools/render_stakeholder_response_intake.py",
    ),
    "Loop K": (
        "kb/10-自动化编排/LoopEngineeringStakeholder回复Fixture路由Smoke包.md",
        "kb/tools/smoke_stakeholder_response_routing.py",
    ),
    "Loop L": (
        "kb/10-自动化编排/LoopEngineeringRouteSpecific交接包模板.md",
        "kb/tools/render_route_specific_handoff_templates.py",
    ),
    "Loop M": (
        "kb/10-自动化编排/LoopEngineering外部输入等待台账.md",
        "kb/tools/render_external_input_tracker.py",
    ),
}

_NODE_DIR_RE = re.compile(r"^(\d{2})-(.+)$")


def sh(*args: str) -> str:
    r = subprocess.run(args, capture_output=True, text=True, cwd=ROOT)
    return r.stdout.strip()


def count_copies() -> int:
    kb_dir = ROOT / "kb"
    if not kb_dir.is_dir():
        return 0
    return sum(1 for p in kb_dir.rglob("*(1)*") if p.is_file() and not p.is_symlink())


def count_md() -> int:
    kb_dir = ROOT / "kb"
    if not kb_dir.is_dir():
        return 0
    return sum(1 for p in kb_dir.rglob("*.md") if p.is_file() and not p.is_symlink())


def kg_counts() -> tuple[int, int]:
    g = json.loads((ROOT / "kb/_kg/graph.json").read_text(encoding="utf-8"))
    return len(g["entities"]), len(g["relations"])


def chunk_stats() -> dict[str, int]:
    p = ROOT / "kb/_rag/chunks.jsonl"
    if not p.exists():
        return {"chunks": 0, "docs": 0, "empty_stage": 0, "copy_sourced": 0, "out_of_scope": 0}
    chunks = empty = copy = out_of_scope = 0
    seen: set[str] = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        c = json.loads(line)
        chunks += 1
        sf = c.get("source_file", "")
        if not isinstance(sf, str):
            sf = ""
        seen.add(sf)
        if not c.get("stage"):
            empty += 1
        if "(1)" in sf:
            copy += 1
        if not should_index_md(sf, root=ROOT / "kb"):
            out_of_scope += 1
    return {
        "chunks": chunks,
        "docs": len(seen),
        "empty_stage": empty,
        "copy_sourced": copy,
        "out_of_scope": out_of_scope,
    }


def _rules_path() -> Path:
    if RULES_PATH_OVERRIDE is not None:
        return RULES_PATH_OVERRIDE
    return ROOT / "kb" / "rules" / "rules.json"


def _rules_lock_path() -> Path:
    return ROOT / "kb" / "rules" / "rules.id.lock.json"


def _fingerprint_rules(data: dict[str, Any]) -> dict[str, str]:
    fp: dict[str, str] = {}
    for bucket in ("hard", "soft"):
        for r in data.get(bucket, []):
            rid = r.get("id")
            if rid:
                fp[str(rid)] = json.dumps(r.get("regex", ""), ensure_ascii=False)[:80]
    return fp


def rule_stats() -> dict[str, Any]:
    p = _rules_path()
    d = json.loads(p.read_text(encoding="utf-8"))
    hard, soft = d.get("hard", []), d.get("soft", [])
    stats: dict[str, Any] = {
        "hard": len(hard),
        "soft": len(soft),
        "with_id": sum(1 for r in hard + soft if r.get("id")),
        "zero_hits": sum(1 for r in hard + soft if r.get("hits_54", 0) == 0),
    }

    lock_path = _rules_lock_path()
    if RULES_PATH_OVERRIDE is None and lock_path.exists():
        lock_ids = json.loads(lock_path.read_text(encoding="utf-8")).get("ids", {})
        fp = _fingerprint_rules(d)
        drift = [k for k in lock_ids if k in fp and lock_ids[k] != fp[k]]
        missing = [k for k in lock_ids if k not in fp]
        extra = [k for k in fp if k not in lock_ids]
        stats["lock_present"] = True
        stats["lock_count"] = len(lock_ids)
        stats["lock_ok"] = (
            not drift
            and not missing
            and not extra
            and len(fp) == len(hard) + len(soft)
        )
        stats["lock_drift"] = len(drift)
        stats["lock_missing"] = len(missing)
        stats["lock_extra"] = len(extra)
    else:
        stats["lock_present"] = False
        stats["lock_ok"] = True
    return stats


def _is_full_repo(root: Path) -> bool:
    return (
        root.resolve() == _REPO_ROOT.resolve()
        or (root / "packages").is_dir()
        or (root / "kb" / "10-自动化编排").is_dir()
    )


def kb_structure_stats() -> dict[str, Any]:
    """统计 14 个数字 KB 节点与 Loop A-M 13 项资产（完整仓库下强校验）。"""
    enforced = _is_full_repo(ROOT)
    kb_dir = ROOT / "kb"
    found: dict[str, str] = {}
    duplicates: list[str] = []
    if kb_dir.is_dir():
        for entry in sorted(kb_dir.iterdir()):
            if not entry.is_dir():
                continue
            m = _NODE_DIR_RE.match(entry.name)
            if not m:
                continue
            code = m.group(1)
            if code in found:
                duplicates.append(code)
            else:
                found[code] = entry.name

    missing_nodes = [c for c in EXPECTED_KB_NODE_CODES if c not in found]
    extra_nodes = [c for c in sorted(found) if c not in EXPECTED_KB_NODE_CODES]

    missing_loops: dict[str, list[str]] = {}
    loops_ready = 0
    for code, rel_paths in EXPECTED_LOOP_ASSETS.items():
        absent = [rel for rel in rel_paths if not (ROOT / rel).is_file()]
        if absent:
            missing_loops[code] = absent
        else:
            loops_ready += 1

    return {
        "enforced": enforced,
        "numeric_nodes": len(found),
        "expected_numeric_nodes": len(EXPECTED_KB_NODE_CODES),
        "missing_nodes": missing_nodes,
        "extra_nodes": extra_nodes,
        "duplicate_nodes": duplicates,
        "loops_ready": loops_ready,
        "expected_loops": len(EXPECTED_LOOP_ASSETS),
        "missing_loops": missing_loops,
    }


def ledger_stats() -> dict[str, int]:
    p = Path("~/.shopify-mas/runs.jsonl").expanduser()
    if not p.exists():
        return {"runs": 0, "agents": 0, "with_task_id": 0}
    lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    agents: set[str] = set()
    with_task = 0
    for ln in lines:
        try:
            r = json.loads(ln)
        except json.JSONDecodeError:
            continue
        agents.add(r.get("agent", ""))
        if r.get("task_id"):
            with_task += 1
    return {"runs": len(lines), "agents": len(agents), "with_task_id": with_task}


def git_state() -> dict[str, object]:
    porcelain = sh("git", "status", "--porcelain").splitlines()
    tracked = [x for x in porcelain if x[:2].strip() and x[0] != "?"]
    return {
        "branch": sh("git", "branch", "--show-current"),
        "head": sh("git", "rev-parse", "--short", "HEAD"),
        "porcelain_lines": len(porcelain),
        "tracked_modified": len(tracked),
        "dirty": len(porcelain) > 0,
    }


def build() -> dict[str, object]:
    entities, relations = kg_counts()
    return {
        "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git": git_state(),
        "kb": {"copy_files": count_copies(), "md_files": count_md()},
        "kb_structure": kb_structure_stats(),
        "kg": {"entities": entities, "relations": relations},
        "rag": chunk_stats(),
        "rules": rule_stats(),
        "ledger": ledger_stats(),
    }


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


def check(snap: dict[str, object]) -> None:
    kb = snap["kb"]  # type: ignore[index]
    kb_struct = snap.get("kb_structure") or {}
    kg = snap["kg"]  # type: ignore[index]
    rag = snap["rag"]  # type: ignore[index]
    rules = snap["rules"]  # type: ignore[index]
    problems: list[str] = []

    # 副本已清零；出现任何 *(1)* 副本即告警。
    if kb["copy_files"] != 0:  # type: ignore[index]
        problems.append(f"kb 副本数异常: {kb['copy_files']}")  # type: ignore[index]
    if kg["entities"] != 260 or kg["relations"] != 785:  # type: ignore[index]
        problems.append(f"图谱结构变化: {kg['entities']}/{kg['relations']}")  # type: ignore[index]
    if rules["hard"] != 39 or rules["soft"] != 45:  # type: ignore[index]
        problems.append(f"规则数变化: {rules['hard']}/{rules['soft']}")  # type: ignore[index]
    if rules.get("lock_present") and not rules.get("lock_ok"):  # type: ignore[union-attr]
        problems.append(
            "规则 lock 校验失败: "
            f"drift={rules.get('lock_drift')} "
            f"missing={rules.get('lock_missing')} "
            f"extra={rules.get('lock_extra')}"
        )
    if rag["copy_sourced"] != 0:  # type: ignore[index]
        problems.append(f"RAG 已混入副本: {rag['copy_sourced']} 块")  # type: ignore[index]
    if rag["out_of_scope"] != 0:  # type: ignore[index]
        problems.append(f"RAG 来源越界: {rag['out_of_scope']} 块")  # type: ignore[index]

    if isinstance(kb_struct, dict) and kb_struct.get("enforced"):
        if (
            kb_struct.get("numeric_nodes") != len(EXPECTED_KB_NODE_CODES)
            or kb_struct.get("missing_nodes")
            or kb_struct.get("extra_nodes")
            or kb_struct.get("duplicate_nodes")
        ):
            problems.append(
                f"KB 数字目录结构异常: count={kb_struct.get('numeric_nodes')}/14 "
                f"missing={kb_struct.get('missing_nodes')} "
                f"extra={kb_struct.get('extra_nodes')}"
            )
        if kb_struct.get("loops_ready") != len(EXPECTED_LOOP_ASSETS) or kb_struct.get("missing_loops"):
            problems.append(
                f"Loop A-M 资产缺失: ready={kb_struct.get('loops_ready')}/{len(EXPECTED_LOOP_ASSETS)} "
                f"missing={sorted((kb_struct.get('missing_loops') or {}).keys())}"
            )

    if problems:
        fail("; ".join(problems))
    print("OK: 结构基线通过")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只用当前状态做结构校验，不写文件")
    args = ap.parse_args()

    snap = build()
    if args.check:
        check(snap)
        return

    out_path = ROOT / "tmp" / "audit" / "baseline.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(snap, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
