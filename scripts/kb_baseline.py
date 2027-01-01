#!/usr/bin/env python3
"""项目静态基线快照薄封装：转发至 scripts/v2/kb_baseline.py。

保留本入口以兼容现有门禁命令及重写 `baseline.ROOT` 的沙箱单测。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tmp" / "audit" / "baseline.json"


def _load_v2_module():
    v2_path = Path(__file__).resolve().parent / "v2" / "kb_baseline.py"
    spec = importlib.util.spec_from_file_location("_scripts_v2_kb_baseline", v2_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_v2 = _load_v2_module()
STRUCTURAL = _v2.STRUCTURAL


def _sync() -> None:
    """将本模块 ROOT 补丁同步到 v2 基线模块；临时沙箱兼容回退仅在重写 ROOT 时生效。"""
    _v2.ROOT = ROOT
    _v2.OUT = ROOT / "tmp" / "audit" / "baseline.json"
    v2_rules = ROOT / "kb" / "rules" / "rules.json"
    legacy_rules = ROOT / "src" / "mas" / "review" / "rules.json"
    if not v2_rules.exists() and ROOT.resolve() != _v2._REPO_ROOT.resolve() and legacy_rules.exists():
        _v2.RULES_PATH_OVERRIDE = legacy_rules
    else:
        _v2.RULES_PATH_OVERRIDE = None


def sh(*args: str) -> str:
    _sync()
    return _v2.sh(*args)


def count_copies() -> int:
    _sync()
    return _v2.count_copies()


def count_md() -> int:
    _sync()
    return _v2.count_md()


def kg_counts() -> tuple[int, int]:
    _sync()
    return _v2.kg_counts()


def chunk_stats() -> dict[str, int]:
    _sync()
    return _v2.chunk_stats()


def rule_stats() -> dict[str, Any]:
    _sync()
    return _v2.rule_stats()


def ledger_stats() -> dict[str, int]:
    _sync()
    return _v2.ledger_stats()


def git_state() -> dict[str, object]:
    _sync()
    return _v2.git_state()


def build() -> dict[str, object]:
    _sync()
    return _v2.build()


def fail(msg: str) -> None:
    _v2.fail(msg)


def check(snap: dict[str, object]) -> None:
    _sync()
    _v2.check(snap)


def main() -> None:
    _sync()
    _v2.main()


if __name__ == "__main__":
    main()
