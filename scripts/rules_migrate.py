#!/usr/bin/env python3
"""给 rules.json 的 84 条规则回填稳定身份：id / statement / source。

id 按 bucket+数组下标生成，并与 rules.id.lock.json 比对：
- 只改 regex/why 不动顺序 → lock 校验通过
- 换序或增删 → lock 报警，必须人工确认后重生成 lock

statement / source 取自合规复核文档的「规则 | 触发（人读）」表，
不重写 why（why 是法律依据原文，其中若干条已被该文档标为证伪，
将在 P1-01 体检中处理，此处只搬运不判断）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "src/mas/review/rules.json"
LOCK = ROOT / "src/mas/review/rules.id.lock.json"
DOC = ROOT / "docs/knowledge/compliance-maternal-listing-claims-review-20261030.md"

# 表格里个别行带「（新增）」等后缀，如 | soft[44]（新增） | — | ... |
ROW = re.compile(r"^\|\s*(hard|soft)\[(\d+)\]\s*(?:[（(][^）)]*[）)])?\s*\|\s*(.+?)\s*\|")


def load_statements() -> dict[str, str]:
    """从合规文档抽取每条规则的人读触发描述。首次出现优先（4.x 分组总览最完整）。"""
    if not DOC.exists():
        print(f"WARN: 依据文档不存在，statement 留空: {DOC}", file=sys.stderr)
        return {}
    out: dict[str, str] = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if not m:
            continue
        key = f"{m.group(1)}[{m.group(2)}]"
        if key not in out:
            desc = _pick_cell(line) or m.group(3)
            out[key] = desc[:120]
    return out



PLACEHOLDER = {"", "—", "-", "–", "n/a", "N/A"}


def _pick_cell(line: str) -> str:
    """取该行第一个有意义的单元格。

    个别行（如 soft[44]）的「触发」列是占位符 —，真正描述在下一列，
    所以不能盲取 group(3)。
    """
    # 表格用 \| 转义内部竖线；必须先在占位符上换掉，否则 split 会把单元格切碎
    guard = line.strip().strip("|").replace("\\|", "\x00")
    cells = [c.strip() for c in guard.split("|")][1:]  # 跳过规则编号列
    for c in cells:
        if c in PLACEHOLDER:
            continue
        c = re.sub(r"\*\*(.+?)\*\*", r"\1", c)  # 去 markdown 粗体
        c = c.replace("`", "")                     # 去行内代码标记
        return re.sub(r"\s{2,}", " ", c.replace("\x00", "|")).strip()
    return ""


def build(data: dict, stmts: dict[str, str]) -> tuple[dict, list[str]]:
    problems: list[str] = []
    rel_doc = DOC.relative_to(ROOT).as_posix()
    for bucket, prefix in (("hard", "H"), ("soft", "S")):
        for i, r in enumerate(data.get(bucket, [])):
            key = f"{bucket}[{i}]"
            r["id"] = f"{prefix}{i + 1:02d}"
            if not r.get("statement"):
                desc = stmts.get(key)
                if desc:
                    r["statement"] = desc
                else:
                    r["statement"] = ""
                    problems.append(f"{key} 缺人读描述，statement 留空")
            if not r.get("source"):
                ln = _find_line(key)
                r["source"] = f"{rel_doc}#L{ln}" if ln else rel_doc
    return data, problems


def _find_line(key: str) -> int | None:
    if not DOC.exists():
        return None
    for i, line in enumerate(DOC.read_text(encoding="utf-8").splitlines(), 1):
        m = ROW.match(line)
        if m and f"{m.group(1)}[{m.group(2)}]" == key:
            return i
    return None


def fingerprint(data: dict) -> dict[str, str]:
    """id → why 摘要。why 变不影响顺序判定；顺序变则 id 与 why 的配对变了。"""
    out: dict[str, str] = {}
    for bucket in ("hard", "soft"):
        for r in data.get(bucket, []):
            out[r["id"]] = json.dumps(r.get("regex", ""), ensure_ascii=False)[:80]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="写回 rules.json 与 lock")
    ap.add_argument("--check", action="store_true", help="只校验 id 与 lock 是否一致")
    args = ap.parse_args()

    data = json.loads(RULES.read_text(encoding="utf-8"))

    if args.check:
        fp = fingerprint(data)
        if not LOCK.exists():
            print("FAIL: lock 不存在，先跑 --write", file=sys.stderr)
            raise SystemExit(1)
        lock = json.loads(LOCK.read_text(encoding="utf-8"))["ids"]
        drift = [k for k in lock if k in fp and lock[k] != fp[k]]
        missing = [k for k in lock if k not in fp]
        extra = [k for k in fp if k not in lock]
        if drift or missing or extra:
            for k in drift[:5]:
                print(f"  顺序漂移: {k}", file=sys.stderr)
            for k in missing[:5]:
                print(f"  消失: {k}", file=sys.stderr)
            for k in extra[:5]:
                print(f"  新增: {k}", file=sys.stderr)
            print("FAIL: 规则顺序或构成已变，确认后重跑 --write", file=sys.stderr)
            raise SystemExit(1)
        print(f"OK: {len(lock)} 条 id 与 lock 一致")
        return

    stmts = load_statements()
    data, problems = build(data, stmts)
    fp = fingerprint(data)

    if not args.write:
        total = len(fp)
        with_id = sum(1 for b in ("hard", "soft") for r in data[b] if r.get("id"))
        with_st = sum(1 for b in ("hard", "soft") for r in data[b] if r.get("statement"))
        print(json.dumps({
            "total": total, "with_id": with_id, "with_statement": with_st,
            "problems": problems,
        }, ensure_ascii=False, indent=2))
        return

    RULES.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    LOCK.write_text(json.dumps({"ids": fp}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写入 {len(fp)} 条 id 与 lock")


if __name__ == "__main__":
    main()
