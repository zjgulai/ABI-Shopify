#!/usr/bin/env python3
"""项目静态基线快照。

计数会腐烂，所以 baseline 只做「同一时刻的可比对读数」，
不把数字写成不可变真值。`--check` 用于确认关键结构未被破坏，
不比对 nmem 总数与账本行数（两者都随运行增长）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from kb._build.build_rag import should_index_md

OUT = ROOT / "tmp" / "audit" / "baseline.json"

# 结构性计数：变化即代表结构被改动，值得告警
STRUCTURAL = {
    "kb_copy_files": ("kb", "*(1)*"),
    "kb_md_files": ("kb", "*.md"),
    "kg_entities": ("kb/_kg/graph.json", "entities"),
    "kg_relations": ("kb/_kg/graph.json", "relations"),
}


def sh(*args: str) -> str:
    r = subprocess.run(args, capture_output=True, text=True, cwd=ROOT)
    return r.stdout.strip()


def count_copies() -> int:
    return len(sh("find", "kb", "-name", "*(1)*", "-type", "file").splitlines())


def count_md() -> int:
    return len(sh("find", "kb", "-name", "*.md", "-type", "file").splitlines())


def kg_counts() -> tuple[int, int]:
    g = json.loads((ROOT / "kb/_kg/graph.json").read_text(encoding="utf-8"))
    return len(g["entities"]), len(g["relations"])


def chunk_stats() -> dict[str, int]:
    p = ROOT / "kb/_rag/chunks.jsonl"
    if not p.exists():
        return {"chunks": 0, "docs": 0, "empty_stage": 0, "copy_sourced": 0, "out_of_scope": 0}
    chunks = docs = empty = copy = out_of_scope = 0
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
    docs = len(seen)
    return {
        "chunks": chunks, "docs": docs, "empty_stage": empty,
        "copy_sourced": copy, "out_of_scope": out_of_scope,
    }


def rule_stats() -> dict[str, int]:
    p = ROOT / "src/mas/review/rules.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    hard, soft = d.get("hard", []), d.get("soft", [])
    return {
        "hard": len(hard),
        "soft": len(soft),
        "with_id": sum(1 for r in hard + soft if r.get("id")),
        "zero_hits": sum(1 for r in hard + soft if r.get("hits_54", 0) == 0),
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
    if rag["copy_sourced"] != 0:  # type: ignore[index]
        problems.append(f"RAG 已混入副本: {rag['copy_sourced']} 块")  # type: ignore[index]
    if rag["out_of_scope"] != 0:  # type: ignore[index]
        problems.append(f"RAG 来源越界: {rag['out_of_scope']} 块")  # type: ignore[index]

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

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(snap, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
