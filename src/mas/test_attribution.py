"""账本归因契约测试：证明返工率按产出 Agent 归属，且失败会被落账。

不需要 token、不联网。跑法：
    python3 src/mas/test_attribution.py

背景：status.compute 曾全量读 decisions 而不按 agent 过滤，于是 5 个 Agent
共享同一组 approved/rejected，只读 Agent 也显示全店 published。返工率是
第一阶段唯一的扩编验收口径，归因错了验收直接失效。
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # src/
sys.path.insert(0, str(ROOT))

from mas.core import ledger  # noqa: E402
from mas import status  # noqa: E402
from mas.review import store  # noqa: E402

TMP: Path | None = None


def _setup(runs: list[dict], decisions: list[dict] | None = None) -> None:
    """把账本指向临时目录。绝不能碰 ~/.shopify-mas 的真实账本。"""
    assert TMP is not None
    ledger.RUN_LOG = TMP / "runs.jsonl"
    store.LOG = TMP / "decisions.jsonl"
    status.RUN_LOG = TMP / "runs.jsonl"
    status.DECISION_LOG = TMP / "decisions.jsonl"
    for line in map(json.dumps, runs):
        ledger.RUN_LOG.write_text(
            (ledger.RUN_LOG.read_text() if ledger.RUN_LOG.exists() else "")
            + line + "\n", encoding="utf-8")
    if decisions:
        store.LOG.write_text(
            "\n".join(json.dumps(d) for d in decisions) + "\n", encoding="utf-8")


def test_decision_is_attributed_to_producing_agent() -> None:
    """决策必须带 producing_agent，且值是「造商品的 Agent」不是「写决策的 review」。"""
    _setup(
        [{"agent": "listing", "tool": "create_draft_product", "ok": True,
          "product_id": "gid://shopify/Product/1", "task_id": "t1"}],
        [{"product_id": "gid://shopify/Product/1", "decision": "reject", "task_id": "t1"}],
    )
    got = store.resolve_producing_agent("gid://shopify/Product/1", "t1")
    assert got == "listing", f"产出 Agent 应为 listing，实为 {got}"


def test_unknown_product_is_unattributed_not_guessed() -> None:
    """查不到归属必须返回 unattributed，不许猜一个 Agent 顶上。"""
    _setup([{"agent": "listing", "tool": "x", "ok": True, "product_id": "gid://shopify/Product/9"}])
    got = store.resolve_producing_agent("gid://shopify/Product/404", "")
    assert got == "unattributed", f"未知商品应 unattributed，实为 {got}"


def test_task_attribution_is_bound_to_the_created_product() -> None:
    _setup([
        {"agent": "inspector", "tool": "inspect_products", "ok": True,
         "product_id": "gid://shopify/Product/1", "task_id": "audit-1"},
        {"agent": "failed-writer", "tool": "create_draft_product", "ok": False,
         "product_id": "gid://shopify/Product/1", "task_id": "failed-1"},
        {"agent": "listing", "tool": "create_draft_product", "ok": True,
         "product_id": "gid://shopify/Product/1", "task_id": "create-1"},
        {"agent": "other-writer", "tool": "create_draft_product", "ok": True,
         "product_id": "gid://shopify/Product/2", "task_id": "create-2"},
    ])
    pid = "gid://shopify/Product/1"
    for task_id in ("", "create-1", "create-2", "audit-1", "failed-1"):
        assert store.resolve_producing_agent(pid, task_id) == "listing", task_id
    assert store.resolve_producing_agent("gid://shopify/Product/404", "create-2") == "unattributed"


def test_failed_or_read_only_runs_are_not_product_producers() -> None:
    _setup([
        {"agent": "inspector", "tool": "inspect_products", "ok": True,
         "product_id": "gid://shopify/Product/1", "task_id": "audit-1"},
        {"agent": "listing", "tool": "create_draft_product", "ok": False,
         "product_id": "gid://shopify/Product/1", "task_id": "failed-1"},
    ])
    assert store.resolve_producing_agent("gid://shopify/Product/1") == "unattributed"
    assert store.resolve_producing_agent("gid://shopify/Product/1", "audit-1") == "unattributed"


def test_first_review_uses_chronological_order_across_timezones() -> None:
    decisions = [
        {"product_id": str(i), "producing_agent": "listing", "run_kind": "real",
         "ts": "2026-12-05T00:00:00Z" if i < 5 else "2026-11-28T00:00:00+0000",
         "decision": "reject" if i == 0 else "approve",
         "reject_reason_code": "agent" if i == 0 else None, "review_seconds": 30}
        for i in range(10)
    ]
    decisions.append({
        "product_id": "0", "producing_agent": "listing", "run_kind": "real",
        "ts": "2026-12-04T23:00:00-08:00", "decision": "approve", "review_seconds": 30,
    })
    _setup([], decisions)
    anchor = status.parse_ts("2026-12-07T12:00:00Z")
    result = status.compute("listing", now=anchor)
    assert result["week_proposals"] == [5, 5]
    assert result["proposals_in_window"] == 10
    assert result["rework_blockers"] == []
    assert result["agent_rejects_in_window"] == 1
    assert result["rework_rate"] == 0.1


def test_append_writes_producing_agent() -> None:
    _setup(
        [{"agent": "listing", "tool": "create_draft_product", "ok": True,
          "product_id": "gid://shopify/Product/1", "task_id": "t1"}],
    )
    rec = store.append({"product_id": "gid://shopify/Product/1",
                        "task_id": "t1", "decision": "reject"})
    assert rec["producing_agent"] == "listing", f"producing_agent 未写对: {rec}"
    assert rec["agent"] != rec["producing_agent"], "写决策的与产出方不能是同一个字段"


def test_rework_rate_is_per_agent_not_global() -> None:
    """核心回归：两个 Agent 各有一条决策时，彼此的 approved/rejected 不能相同。"""
    _setup(
        [
            {"agent": "listing", "tool": "create_draft_product", "ok": True,
             "product_id": "gid://shopify/Product/1", "task_id": "t1"},
            {"agent": "listing", "tool": "create_draft_product", "ok": True,
             "product_id": "gid://shopify/Product/2", "task_id": "t2"},
        ],
        [
            {"product_id": "gid://shopify/Product/1", "task_id": "t1",
             "decision": "reject", "producing_agent": "listing"},
            {"product_id": "gid://shopify/Product/2", "task_id": "t2",
             "decision": "approve", "producing_agent": "listing"},
        ],
    )
    listing = status.compute("listing")
    inspector = status.compute("inspector")
    assert listing["rejected"] == 1, f"listing 应有 1 条打回，实为 {listing['rejected']}"
    assert inspector["rejected"] == 0, f"inspector 不该背 listing 的打回，实为 {inspector['rejected']}"
    assert inspector["decisions_total"] == 0, "只读 Agent 不该有决策计数"
    # 2 个提案 < 设计文档 §3.3 要求的 10 个，返工率必须是 None 而不是 0.5
    assert listing["rework_rate"] is None, f"数据不足时不该给出返工率，实为 {listing['rework_rate']}"


def test_rework_rate_none_when_data_insufficient() -> None:
    """§3.3：窗口不完整 / 周提案 <5 / review_seconds 缺失 → None，不得输出数字。"""
    runs = [
        {"agent": "listing", "tool": "create_draft_product", "ok": True,
         "product_id": f"gid://shopify/Product/{i}", "task_id": f"t{i}"}
        for i in range(3)
    ]
    decisions = [
        {"product_id": f"gid://shopify/Product/{i}", "task_id": f"t{i}",
         "decision": "reject" if i == 0 else "approve",
         "reject_reason_code": "agent" if i == 0 else None,
         "review_seconds": 60,
         "producing_agent": "listing",
         "ts": f"2026-11-0{5 - i}T10:00:00+0800"}
        for i in range(3)
    ]
    _setup(runs, decisions)
    anchor = status.parse_ts("2026-11-05T18:00:00+0800")
    got = status.compute("listing", now=anchor)
    assert got["rework_rate"] is None, f"3 个提案不足 10 个，应为 None，实为 {got['rework_rate']}"
    assert got["rework_blockers"], "必须说明为什么是 None"
    assert got["proposals_in_window"] == 3, f"窗口提案数应为 3，实为 {got['proposals_in_window']}"


def test_rework_rate_computed_when_data_sufficient() -> None:
    """窗口内 10 个提案、每周 ≥5、review_seconds 齐全 → 才输出数字。"""
    runs = [
        {"agent": "listing", "tool": "create_draft_product", "ok": True,
         "product_id": f"gid://shopify/Product/{i}", "task_id": f"t{i}"}
        for i in range(10)
    ]
    # 5 个在第 1 周（11-04），5 个在第 2 周（10-30），距 11-05 都在 14 天内
    decisions = []
    for i in range(10):
        # 11-04 落在本周桶；10-28 距 11-05 是 8 天，落上一周桶（10-30 只有 6 天，会误入本周）
        day = "2026-11-04" if i < 5 else "2026-10-28"
        decisions.append({
            "product_id": f"gid://shopify/Product/{i}", "task_id": f"t{i}",
            "decision": "reject" if i < 2 else "approve",
            "reject_reason_code": "agent" if i < 2 else None,
            "review_seconds": 60,
            "producing_agent": "listing",
            "ts": f"{day}T10:00:00+0800",
        })
    _setup(runs, decisions)
    anchor = status.parse_ts("2026-11-05T18:00:00+0800")
    got = status.compute("listing", now=anchor)
    assert got["rework_rate"] is not None, f"数据充分时应给出返工率，blockers={got['rework_blockers']}"
    assert got["rework_rate"] == 0.2, f"10 提案 2 个 agent 打回应为 0.2，实为 {got['rework_rate']}"
    assert got["week_proposals"] == [5, 5], f"周提案应各 5，实为 {got['week_proposals']}"


def test_legacy_decisions_excluded_from_agent_rework() -> None:
    """旧决策没有 producing_agent 时只能排除，不能摊给某个 Agent。"""
    _setup(
        [{"agent": "listing", "tool": "x", "ok": True, "product_id": "gid://shopify/Product/1"}],
        [{"product_id": "gid://shopify/Product/1", "decision": "reject"}],  # 无 producing_agent
    )
    assert status.compute("listing")["decisions_total"] == 0, "无归因的旧决策被算进了 Agent"
    assert status.unattributed_decisions() == 1, "未归因条数应可见"


def test_store_level_fields_not_copied_to_each_agent() -> None:
    """published/in_store 是店铺级事实，不能出现在每个 Agent 的 status 里。"""
    _setup([{"agent": "listing", "tool": "x", "ok": True}])
    assert "published" not in status.compute("listing"), "published 不该按 Agent 复制"
    assert "in_store" not in status.compute("listing"), "in_store 不该按 Agent 复制"


def test_failure_is_recorded_not_swallowed() -> None:
    """失败必须落账，否则 failures 恒为 0 而实际跑挂过。"""
    _setup([])
    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        ledger.log_failure("create_draft_product", exc, phase="write_variants")
    runs = ledger.read_runs()
    assert len(runs) == 1, "失败未落账"
    assert runs[0]["ok"] is False, f"ok 应为 False: {runs[0]}"
    assert "boom" in runs[0]["error"], "错误信息丢失"


def test_unrecorded_runs_are_visible() -> None:
    """既不成功也没失败的丢失记录必须可见，不能被当成成功。"""
    _setup([
        {"agent": "listing", "tool": "x", "ok": True},
        {"agent": "listing", "tool": "y", "ok": False},
        {"agent": "listing", "tool": "z"},  # 无 ok 字段
    ])
    st = status.compute("listing")
    assert st["successes"] == 1 and st["failures"] == 1, f"对账失败: {st}"
    assert st["unrecorded"] == 1, f"丢失记录应可见: {st}"


def _main() -> int:
    global TMP
    failed = 0
    with tempfile.TemporaryDirectory() as td:
        for name, fn in sorted(globals().items()):
            if not name.startswith("test_") or not callable(fn):
                continue
            TMP = Path(td) / name
            TMP.mkdir()
            try:
                fn()
                print(f"PASS  {name}")
            except AssertionError as exc:
                failed += 1
                print(f"FAIL  {name}: {exc}")
    print(f"\n{'OK' if failed == 0 else f'{failed} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())
