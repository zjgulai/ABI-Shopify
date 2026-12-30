"""Wave 4 tests: 24 standing routines, 5-source freshness gate, and 48h/7d delay reverify."""

from __future__ import annotations

import ast
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
ORCH_PARENT = REPO_ROOT / "packages" / "orchestrator"
for _path in (str(REPO_ROOT), str(ORCH_PARENT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from orchestrator import (  # noqa: E402
    CANONICAL_SOURCE_IDS,
    COMPENSATING_TITLE_PREFIX,
    EXTERNAL_SOURCE_SLA_MINUTES,
    ROUTINE_DEFINITIONS,
    DelayReverifyEngine,
    FreshnessTracker,
    ReverifyObservation,
    ReverifyWaitpointItem,
    ReverifyWindow,
    RoutineOrchestrator,
    RoutineTier,
)
from schemas.contracts.core import (  # noqa: E402
    AutonomyLevel,
    ChangeProposal,
    DenominatorAuditRecord,
    EvidenceGrade,
    GateCode,
)

TENANT_ID = "tnt_momcozy"
STORE_US = "str_momcozy_us"
STORE_EU = "str_momcozy_eu"
BASE_NOW = datetime(2026, 12, 31, 10, 0, 0, tzinfo=timezone.utc)


class _MutableClock:
    """确定性可推进 UTC 时钟。"""

    def __init__(self, initial: datetime) -> None:
        self.current = initial

    def __call__(self) -> datetime:
        return self.current

    def advance(self, **kwargs: Any) -> datetime:
        self.current = self.current + timedelta(**kwargs)
        return self.current


def _assert_valid_four_gate_proposal(
    test_case: unittest.TestCase,
    payload: dict[str, Any] | None,
    *,
    tenant_id: str,
    store_id: str,
) -> ChangeProposal:
    test_case.assertIsNotNone(payload)
    assert payload is not None
    proposal = ChangeProposal(
        proposal_id=payload["proposal_id"],
        tenant_id=payload["tenant_id"],
        store_id=payload["store_id"],
        entity_gid=payload["entity_gid"],
        autonomy_level=payload["autonomy_level"],
        dry_run_diff=payload["dry_run_diff"],
        gate_results=payload["gate_results"],
        evidences=payload["evidences"],
    )
    test_case.assertEqual(proposal.tenant_id, tenant_id)
    test_case.assertEqual(proposal.store_id, store_id)
    test_case.assertEqual({g.gate_code for g in proposal.gate_results}, set(GateCode))
    test_case.assertTrue(all(g.passed for g in proposal.gate_results))
    test_case.assertTrue(
        any(ev.grade in (EvidenceGrade.R, EvidenceGrade.E) for ev in proposal.evidences)
    )
    # 同时确认兼容 control-plane repository._prepare_new_proposal 字段
    for key in (
        "title",
        "dry_run_diff_json",
        "gate_results_json",
        "evidences_json",
        "before_snapshot_json",
        "after_snapshot_json",
    ):
        test_case.assertIn(key, payload)
    return proposal


def _make_denominator(
    *,
    tenant_id: str = TENANT_ID,
    store_id: str = STORE_US,
    baseline: int = 468,
    excluded: int = 284,
    remediated: int = 142,
    newly_introduced: int = 16,
) -> DenominatorAuditRecord:
    return DenominatorAuditRecord(
        tenant_id=tenant_id,
        store_id=store_id,
        baseline_count=baseline,
        scope_excluded_count=excluded,
        true_remediated_count=remediated,
        newly_introduced_count=newly_introduced,
        current_open_count=baseline - excluded - remediated + newly_introduced,
        is_balanced=True,
    )


class TestWave4OrchestratorAndReverify(unittest.TestCase):
    """Wave 4 编排器、24 项巡检、5 源新鲜度与 48h/7d 延迟复核测试。"""

    def test_exact_24_standing_routines_and_static_hygiene(self) -> None:
        self.assertEqual(len(ROUTINE_DEFINITIONS), 24)
        by_tier: dict[RoutineTier, list[str]] = {tier: [] for tier in RoutineTier}
        for item in ROUTINE_DEFINITIONS:
            by_tier[item.tier].append(item.routine_id)
            self.assertIn(
                item.default_autonomy_level,
                (AutonomyLevel.L1, AutonomyLevel.L2, AutonomyLevel.L3),
            )
            self.assertTrue(item.enabled_by_default)
            for src in item.required_fresh_sources:
                self.assertIn(src, CANONICAL_SOURCE_IDS)

        self.assertEqual(by_tier[RoutineTier.REALTIME], ["RT-01", "RT-02", "RT-03", "RT-04"])
        self.assertEqual(by_tier[RoutineTier.DAILY], [f"DL-0{i}" for i in range(1, 10)])
        self.assertEqual(by_tier[RoutineTier.WEEKLY], [f"WK-0{i}" for i in range(1, 8)])
        self.assertEqual(by_tier[RoutineTier.MONTHLY_QUARTERLY], [f"MQ-0{i}" for i in range(1, 5)])

        rt_titles = {item.routine_id: item.plain_title for item in ROUTINE_DEFINITIONS if item.tier == RoutineTier.REALTIME}
        self.assertEqual(rt_titles["RT-01"], "毛利跌破底线预警")
        self.assertEqual(rt_titles["RT-02"], "异常大单与欺诈订单识别")
        self.assertEqual(rt_titles["RT-03"], "爆款断货广告止损")
        self.assertEqual(rt_titles["RT-04"], "线上店铺主题异常变动")

        # 静态红线：零 mcp 导入、零外网 HTTP 客户端导入
        orch_dir = REPO_ROOT / "packages" / "orchestrator" / "orchestrator"
        forbidden_modules = {"mcp", "httpx", "requests", "urllib3", "aiohttp"}
        py_files = sorted(orch_dir.glob("*.py"))
        self.assertEqual(len(py_files), 8)
        for py_file in py_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, forbidden_modules, f"{py_file} imports {top}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertNotIn(top, forbidden_modules, f"{py_file} imports {top}")

    def test_models_frozen_forbid_extra_and_reject_invalid_inputs(self) -> None:
        clock = _MutableClock(BASE_NOW)
        tracker = FreshnessTracker(clock=clock)
        report = tracker.get_freshness_status(TENANT_ID, STORE_US)
        with self.assertRaises(ValidationError):
            report.stale_count = 99  # type: ignore[misc]

        with self.assertRaises(ValidationError):
            ReverifyObservation(
                cvr_delta_pct=True,  # type: ignore[arg-type]
                return_rate_delta_pct=Decimal("0"),
                page_error_count=0,
            )

        with self.assertRaises(ValidationError):
            ReverifyObservation(
                cvr_delta_pct=Decimal("0.5"),
                return_rate_delta_pct=Decimal("0"),
                page_error_count=False,  # type: ignore[arg-type]
            )

        with self.assertRaises(ValidationError):
            ReverifyObservation(
                cvr_delta_pct=Decimal("0.5"),
                return_rate_delta_pct=Decimal("0"),
                page_error_count=0,
                extra_field="boom",  # type: ignore[call-arg]
            )

        with self.assertRaises(ValueError):
            tracker.set_source_synced_at(
                TENANT_ID,
                STORE_US,
                "shopify_orders_products",
                datetime(2026, 12, 31, 10, 0, 0),  # naive datetime
            )

        with self.assertRaises(KeyError):
            tracker.set_source_synced_at(TENANT_ID, STORE_US, "unknown_source", BASE_NOW)

    def test_store_isolated_toggle_us_vs_eu(self) -> None:
        clock = _MutableClock(BASE_NOW)
        orch = RoutineOrchestrator(clock=clock)

        us_before = orch.list_routines(TENANT_ID, STORE_US)
        eu_before = orch.list_routines(TENANT_ID, STORE_EU)
        self.assertEqual(len(us_before), 24)
        self.assertEqual(len(eu_before), 24)
        self.assertTrue(all(r.enabled for r in us_before))
        self.assertTrue(all(r.enabled for r in eu_before))

        # 翻转 US 的 RT-01，显式关闭 US 的 DL-05
        toggled_rt01 = orch.toggle_routine(TENANT_ID, STORE_US, "RT-01")
        self.assertFalse(toggled_rt01.enabled)
        toggled_dl05 = orch.toggle_routine(TENANT_ID, STORE_US, "DL-05", enabled=False)
        self.assertFalse(toggled_dl05.enabled)

        # EU 保持完全独立不受影响
        eu_rt_map = {r.routine_id: r.enabled for r in orch.list_routines(TENANT_ID, STORE_EU, tier=RoutineTier.REALTIME)}
        self.assertTrue(eu_rt_map["RT-01"])
        eu_dl_map = {r.routine_id: r.enabled for r in orch.list_routines(TENANT_ID, STORE_EU, tier="DAILY")}
        self.assertTrue(eu_dl_map["DL-05"])

        # 再次翻转 US 的 RT-01 恢复开启
        restored = orch.toggle_routine(TENANT_ID, STORE_US, "RT-01")
        self.assertTrue(restored.enabled)

        with self.assertRaises(KeyError):
            orch.toggle_routine(TENANT_ID, STORE_US, "XX-99")

    def test_freshness_sla_and_stale_source_blocking_then_recovery(self) -> None:
        self.assertEqual(
            EXTERNAL_SOURCE_SLA_MINUTES,
            {
                "shopify_orders_products": 15,
                "ads_meta_google": 30,
                "ga4_funnel": 60,
                "warehouse_3pl": 120,
                "competitor_360_crawler": 360,
            },
        )
        clock = _MutableClock(BASE_NOW)
        tracker = FreshnessTracker(clock=clock)
        orch = RoutineOrchestrator(clock=clock, freshness_tracker=tracker)

        # 初始 5 源全部正常
        initial = orch.get_freshness_status(TENANT_ID, STORE_US)
        self.assertEqual(initial.total_sources, 5)
        self.assertTrue(initial.all_fresh)
        self.assertEqual(initial.stale_count, 0)

        # 精确边界测试：elapsed == SLA (120m) 仍视为 fresh；+1s 变为 stale
        tracker.set_source_synced_at(TENANT_ID, STORE_US, "warehouse_3pl", BASE_NOW - timedelta(minutes=120))
        self.assertEqual(tracker.check_required_sources(TENANT_ID, STORE_US, ("warehouse_3pl",)), ())

        tracker.set_source_synced_at(
            TENANT_ID,
            STORE_US,
            "warehouse_3pl",
            BASE_NOW - timedelta(minutes=120, seconds=1),
        )
        stale_items = tracker.check_required_sources(TENANT_ID, STORE_US, ("warehouse_3pl",))
        self.assertEqual(len(stale_items), 1)
        self.assertTrue(stale_items[0].is_stale)

        # 过期时试跑 RT-03 必须被阻断，禁止盲目止损/调价
        blocked = orch.dry_run_routine(TENANT_ID, STORE_US, "RT-03")
        self.assertEqual(blocked.status, "BLOCKED_STALE_SOURCE")
        self.assertIsNone(blocked.proposal_payload)
        self.assertIn("warehouse_3pl", blocked.stale_sources)
        self.assertIsNotNone(blocked.warning_plain)
        self.assertIn("盲目", blocked.warning_plain or "")

        # EU 站不受 US 过期影响
        eu_status = orch.get_freshness_status(TENANT_ID, STORE_EU)
        self.assertTrue(eu_status.all_fresh)

        # 全量同步 US 后恢复，真实 GrowthInvOpsOperator 执行并产出四门禁提案
        synced = orch.sync_all_sources(TENANT_ID, STORE_US)
        self.assertTrue(synced.all_fresh)
        self.assertEqual(synced.stale_count, 0)

        recovered = orch.dry_run_routine(TENANT_ID, STORE_US, "RT-03")
        self.assertEqual(recovered.status, "PROPOSAL_READY")
        self.assertEqual(recovered.operator_mode, "real_operator")
        self.assertEqual(recovered.operator_status, "ACTION_REQUIRED")
        _assert_valid_four_gate_proposal(
            self,
            recovered.proposal_payload,
            tenant_id=TENANT_ID,
            store_id=STORE_US,
        )

    def test_dry_run_real_wave23_operators_and_fallback_and_custom_runner(self) -> None:
        clock = _MutableClock(BASE_NOW)
        orch = RoutineOrchestrator(clock=clock)

        for rid, expected_mode, expected_status in (
            ("DL-03", "real_operator", "PROPOSAL_READY"),
            ("DL-05", "real_operator", "PROPOSAL_READY"),
            ("DL-07", "real_operator", "PASS"),
            ("WK-01", "real_operator", "PROPOSAL_READY"),
            ("WK-02", "real_operator", "PASS"),
            ("RT-04", "real_operator", "PROPOSAL_READY"),
            ("MQ-02", "real_operator", "PASS"),
        ):
            res = orch.dry_run_routine(TENANT_ID, STORE_US, rid)
            self.assertEqual(res.operator_mode, expected_mode, rid)
            self.assertEqual(res.status, expected_status, rid)
            if expected_status == "PROPOSAL_READY":
                _assert_valid_four_gate_proposal(
                    self,
                    res.proposal_payload,
                    tenant_id=TENANT_ID,
                    store_id=STORE_US,
                )

        # RT-01 (finance_ops 兼容 Wave 1 骨架与 Wave 4 真实引擎)
        rt01 = orch.dry_run_routine(TENANT_ID, STORE_US, "RT-01")
        self.assertEqual(rt01.status, "PROPOSAL_READY")
        _assert_valid_four_gate_proposal(
            self,
            rt01.proposal_payload,
            tenant_id=TENANT_ID,
            store_id=STORE_US,
        )

        # 验证注入自定义 operator_runner
        def _fake_runner(defn: Any, tenant: str, store: str, payload: dict[str, Any]) -> dict[str, Any]:
            return {
                "status": "BREACH",
                "breached": True,
                "summary_plain": f"自定义试跑命中 {defn.routine_id}",
                "output": {"tenant": tenant, "store": store, "keys": sorted(payload.keys())},
            }

        custom_orch = RoutineOrchestrator(clock=clock, operator_runner=_fake_runner)
        custom_res = custom_orch.dry_run_routine(TENANT_ID, STORE_US, "DL-06", sample_payload={"sku": "SKU-X"})
        self.assertEqual(custom_res.operator_mode, "custom_runner")
        self.assertEqual(custom_res.status, "PROPOSAL_READY")
        _assert_valid_four_gate_proposal(
            self,
            custom_res.proposal_payload,
            tenant_id=TENANT_ID,
            store_id=STORE_US,
        )

        # 验证产出的 proposal_payload 可直接通过 control-plane InMemoryControlPlaneRepository 入库
        cp_parent = REPO_ROOT / "packages" / "control-plane"
        if str(cp_parent) not in sys.path:
            sys.path.insert(0, str(cp_parent))
        from control_plane.context import RequestTenantStoreContext
        from control_plane.repository import InMemoryControlPlaneRepository

        repo = InMemoryControlPlaneRepository(seed_momcozy=False)
        ctx = RequestTenantStoreContext(tenant_id=TENANT_ID, store_id=STORE_US)
        assert rt01.proposal_payload is not None
        created = repo.create_proposal(ctx, rt01.proposal_payload)
        self.assertEqual(created["status"], "WAITING_APPROVAL")

    def test_delay_reverify_seeded_7_items_and_target_met_conservation(self) -> None:
        clock = _MutableClock(BASE_NOW)
        engine = DelayReverifyEngine(clock=clock)
        orch = RoutineOrchestrator(clock=clock, reverify_engine=engine)

        items = orch.list_reverify_waitpoints(TENANT_ID, STORE_US)
        self.assertEqual(len(items), 7)
        by_id = {item.waitpoint_id: item for item in items}
        self.assertEqual(by_id["WP-REV-001"].title, "S12 Pro 详情页防漏奶改稿")
        self.assertEqual(by_id["WP-REV-001"].window, ReverifyWindow.D7)
        self.assertEqual(by_id["WP-REV-002"].title, "德国站商品常见问题补全")
        self.assertEqual(by_id["WP-REV-002"].window, ReverifyWindow.H48)
        self.assertEqual(by_id["WP-REV-003"].title, "断货款 SKU-MC-089 暂停广告")
        self.assertEqual(by_id["WP-REV-003"].state, "RESUMED")
        self.assertEqual(by_id["WP-REV-003"].verdict, "VERIFIED_SETTLED")
        self.assertTrue(by_id["WP-REV-003"].already_credited)
        self.assertEqual(by_id["WP-REV-003"].estimated_saving_usd, Decimal("2140"))

        # 当前时钟无到期 WAITING 项，推进不应误扣分母
        denom0 = _make_denominator(baseline=468, excluded=284, remediated=142, newly_introduced=16)
        self.assertEqual(denom0.current_open_count, 58)
        tick0 = orch.evaluate_due_reverify_waitpoints(TENANT_ID, STORE_US, denom0)
        self.assertEqual(tick0.due_count, 0)
        self.assertEqual(tick0.credited_remediation_delta, 0)
        self.assertEqual(tick0.updated_denominator.current_open_count, 58)
        self.assertEqual(tick0.conservation_error, 0)

        # 推进 +6h：德国站 48h 项 (WP-REV-002) 到期且 0 报错达标
        clock.advance(hours=6)
        tick1 = orch.evaluate_due_reverify_waitpoints(
            TENANT_ID,
            STORE_US,
            tick0.updated_denominator,
            observations={
                "WP-REV-002": ReverifyObservation(
                    cvr_delta_pct=Decimal("0.4"),
                    return_rate_delta_pct=Decimal("-0.2"),
                    page_error_count=0,
                )
            },
        )
        self.assertEqual(tick1.due_count, 1)
        self.assertEqual(tick1.settled_count, 1)
        self.assertEqual(tick1.degraded_count, 0)
        self.assertEqual(tick1.credited_remediation_delta, 1)
        self.assertEqual(tick1.updated_denominator.true_remediated_count, 143)
        self.assertEqual(tick1.updated_denominator.current_open_count, 57)
        self.assertTrue(tick1.updated_denominator.is_balanced)
        self.assertEqual(tick1.conservation_error, 0)

        # 推进 +15h（共 +21h）：S12 Pro 7d 项 (WP-REV-001) 与 WP-REV-004/007 到期
        clock.advance(hours=15)
        tick2 = orch.evaluate_due_reverify_waitpoints(
            TENANT_ID,
            STORE_US,
            tick1.updated_denominator,
            observations={
                "WP-REV-001": ReverifyObservation(
                    cvr_delta_pct=Decimal("1.8"),
                    return_rate_delta_pct=Decimal("-0.9"),
                    page_error_count=0,
                )
            },
        )
        self.assertEqual(tick2.settled_count, 3)  # WP-REV-001, WP-REV-004, WP-REV-007
        self.assertEqual(tick2.credited_remediation_delta, 3)
        self.assertEqual(tick2.updated_denominator.true_remediated_count, 146)
        self.assertEqual(tick2.updated_denominator.current_open_count, 54)
        self.assertEqual(tick2.conservation_error, 0)

        # 重复执行 tick 不得重复计入已结案项
        tick_dup = orch.evaluate_due_reverify_waitpoints(TENANT_ID, STORE_US, tick2.updated_denominator)
        self.assertEqual(tick_dup.due_count, 0)
        self.assertEqual(tick_dup.credited_remediation_delta, 0)
        self.assertEqual(tick_dup.updated_denominator.current_open_count, 54)

    def test_delay_reverify_degraded_emits_compensating_rollback_without_credit(self) -> None:
        clock = _MutableClock(BASE_NOW)
        engine = DelayReverifyEngine(clock=clock, seed_default=False)

        before_snap = {"headline": "Original headline", "price": "139.99"}
        after_snap = {"headline": "New risky headline", "price": "119.99"}

        specs = [
            ("WP-DEG-CVR", ReverifyWindow.H48, ReverifyObservation(cvr_delta_pct=Decimal("-0.6"), return_rate_delta_pct=Decimal("0.0"), page_error_count=0)),
            ("WP-DEG-RET", ReverifyWindow.D7, ReverifyObservation(cvr_delta_pct=Decimal("0.1"), return_rate_delta_pct=Decimal("0.7"), page_error_count=0)),
            ("WP-DEG-ERR", ReverifyWindow.H48, ReverifyObservation(cvr_delta_pct=Decimal("0.8"), return_rate_delta_pct=Decimal("-0.2"), page_error_count=2)),
        ]
        obs_map: dict[str, ReverifyObservation] = {}
        for wp_id, window, obs in specs:
            engine.register_waitpoint(
                ReverifyWaitpointItem(
                    waitpoint_id=wp_id,
                    tenant_id=TENANT_ID,
                    store_id=STORE_US,
                    proposal_id=f"PROP-{wp_id}",
                    entity_gid="gid://shopify/Product/8842099999",
                    sku="SKU-MC-TEST",
                    title=f"测试修改项 {wp_id}",
                    window=window,
                    launched_at=BASE_NOW - timedelta(hours=48),
                    expires_at=BASE_NOW,
                    before_snapshot=before_snap,
                    after_snapshot=after_snap,
                )
            )
            obs_map[wp_id] = obs

        # 中性波动项不应结案也不应回滚
        engine.register_waitpoint(
            ReverifyWaitpointItem(
                waitpoint_id="WP-NEUTRAL",
                tenant_id=TENANT_ID,
                store_id=STORE_US,
                proposal_id="PROP-WP-NEUTRAL",
                entity_gid="gid://shopify/Product/8842099998",
                sku="SKU-MC-NEU",
                title="中性观察项",
                window=ReverifyWindow.H48,
                launched_at=BASE_NOW - timedelta(hours=48),
                expires_at=BASE_NOW,
                min_cvr_delta_pct=Decimal("0.5"),
                max_return_delta_pct=Decimal("0.0"),
            )
        )
        obs_map["WP-NEUTRAL"] = ReverifyObservation(
            cvr_delta_pct=Decimal("0.1"),
            return_rate_delta_pct=Decimal("0.1"),
            page_error_count=0,
        )

        denom = _make_denominator(baseline=100, excluded=20, remediated=30, newly_introduced=5)
        self.assertEqual(denom.current_open_count, 55)

        result = engine.evaluate_due_reverify_waitpoints(TENANT_ID, STORE_US, denom, obs_map)
        self.assertEqual(result.due_count, 4)
        self.assertEqual(result.degraded_count, 3)
        self.assertEqual(result.settled_count, 0)
        self.assertEqual(result.still_waiting_count, 1)
        self.assertEqual(result.credited_remediation_delta, 0)
        self.assertEqual(result.updated_denominator.true_remediated_count, 30)
        self.assertEqual(result.updated_denominator.current_open_count, 55)
        self.assertEqual(result.conservation_error, 0)
        self.assertEqual(len(result.rollback_proposals), 3)

        for rbk in result.rollback_proposals:
            self.assertTrue(rbk["title"].startswith(COMPENSATING_TITLE_PREFIX))
            self.assertEqual(rbk["before_snapshot_json"], after_snap)
            self.assertEqual(rbk["after_snapshot_json"], before_snap)
            self.assertEqual(rbk["dry_run_diff"]["headline"], {"before": "New risky headline", "after": "Original headline"})
            self.assertEqual(rbk["dry_run_diff"]["price"], {"before": "119.99", "after": "139.99"})
            _assert_valid_four_gate_proposal(
                self,
                rbk,
                tenant_id=TENANT_ID,
                store_id=STORE_US,
            )

        # 跨店分母上下文不匹配必须 fail-closed
        eu_denom = _make_denominator(store_id=STORE_EU, baseline=50, excluded=10, remediated=10, newly_introduced=2)
        with self.assertRaises(ValueError):
            engine.evaluate_due_reverify_waitpoints(TENANT_ID, STORE_US, eu_denom)

        # 重复注册 waitpoint_id 必须拒绝
        with self.assertRaises(ValueError):
            engine.register_waitpoint(engine.list_waitpoints(TENANT_ID, STORE_US)[0])


if __name__ == "__main__":
    unittest.main()
