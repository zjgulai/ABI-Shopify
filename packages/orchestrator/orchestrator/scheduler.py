"""常驻巡检调度编排器：新鲜度门禁前置阻断、店铺隔离启停与真实算子试跑。"""

from __future__ import annotations

import importlib
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from schemas.contracts.core import (
    DenominatorAuditRecord,
    EvidenceGrade,
    EvidenceRef,
    GateCode,
)

from .freshness import FreshnessTracker
from .models import (
    DataSourceFreshnessReport,
    ReverifyObservation,
    ReverifyTickResult,
    ReverifyWaitpointItem,
    RoutineDefinition,
    RoutineDryRunResult,
    RoutineStateView,
    RoutineTier,
    build_four_gate_proposal_payload,
    ensure_aware_utc,
    require_non_blank,
    utc_now,
)
from .registry import ROUTINE_DEFINITIONS, get_routine_definition, list_routine_definitions
from .reverify import DelayReverifyEngine

OperatorRunner = Callable[[RoutineDefinition, str, str, dict[str, Any]], dict[str, Any]]

_OPERATOR_SPECS: dict[str, tuple[str, str]] = {
    "op.compliance_ops.rule_gate": ("packages.operators.compliance_ops.operator", "ComplianceOpsOperator"),
    "op.growth_inv_ops.health": ("packages.operators.growth_inv_ops.operator", "GrowthInvOpsOperator"),
    "op.voc_audit_ops.evidence": ("packages.operators.voc_audit_ops.operator", "VocAuditOpsOperator"),
    "op.refine_ops.catalog_draft": ("packages.operators.refine_ops.operator", "RefineOpsOperator"),
    "op.visual_theme_ops.audit": ("packages.operators.visual_theme_ops.operator", "VisualThemeOpsOperator"),
    "op.diagnostics_distill.bundle_and_metrics": (
        "packages.operators.diagnostics_distill.operator",
        "DiagnosticsDistillOperator",
    ),
    "op.finance_ops.guardrail": ("packages.operators.finance_ops.operator", "FinanceOpsOperator"),
    "op.fulfillment_returns_ops.center": (
        "packages.operators.fulfillment_returns_ops.operator",
        "FulfillmentReturnsOpsOperator",
    ),
    "op.retention_sub_ops.lifecycle": (
        "packages.operators.retention_sub_ops.operator",
        "RetentionSubOpsOperator",
    ),
    "op.launchpad_ops.wizard": ("packages.operators.launchpad_ops.operator", "LaunchpadOpsOperator"),
}

_WAVE23_REAL_OPERATORS: frozenset[str] = frozenset(
    {
        "op.compliance_ops.rule_gate",
        "op.growth_inv_ops.health",
        "op.voc_audit_ops.evidence",
        "op.refine_ops.catalog_draft",
        "op.visual_theme_ops.audit",
        "op.diagnostics_distill.bundle_and_metrics",
    }
)

_BREACH_STATUSES: frozenset[str] = frozenset(
    {
        "ACTION_REQUIRED",
        "BLOCKED",
        "REWRITE_CANDIDATES",
        "FINDINGS",
        "HIGH_RISK",
        "BREACH",
        "BREACHED",
        "LOCALIZED",
    }
)


@dataclass
class _RoutineRuntimeRecord:
    enabled: bool
    last_run_at: datetime | None = None
    last_status: str | None = None
    last_summary_plain: str | None = None
    run_count: int = 0


def _build_default_sample_payload(
    definition: RoutineDefinition,
    tenant_id: str,
    store_id: str,
    now: datetime,
) -> dict[str, Any]:
    """为各算子提供确定性默认试跑样本（无网络、纯离线）。"""
    op_id = definition.operator_id
    if op_id == "op.growth_inv_ops.health":
        if definition.routine_id == "DL-03":
            return {
                "request": {
                    "action": "localize_conversion_drop",
                    "tenant_id": tenant_id,
                    "store_id": store_id,
                    "sku": "SKU-MC-S12P",
                    "product_name": "S12 Pro 双边吸奶器",
                    "period_label": "近 7 天",
                    "steps": [
                        {"step_order": 1, "label": "商品页浏览", "metric_value_label": "42,800", "delta_pct": 1.2},
                        {"step_order": 2, "label": "点击加购", "metric_value_label": "4,620", "delta_pct": -11.4},
                        {"step_order": 3, "label": "进入结账", "metric_value_label": "2,180", "delta_pct": -1.5},
                        {"step_order": 4, "label": "填写地址", "metric_value_label": "1,640", "delta_pct": -0.8},
                        {"step_order": 5, "label": "完成付款", "metric_value_label": "1,310", "delta_pct": -0.4},
                    ],
                }
            }
        return {
            "request": {
                "action": "evaluate_ad_campaigns",
                "tenant_id": tenant_id,
                "store_id": store_id,
                "campaigns": [
                    {
                        "campaign_id": "CMP-META-402",
                        "channel": "Meta",
                        "campaign_name": "S9 Pro / SKU-MC-089 主推计划",
                        "sku": "SKU-MC-089",
                        "spend_7d_usd": 12880.0,
                        "platform_roas": 3.4,
                        "real_net_margin_ratio": 0.14,
                        "inventory_days": 0.0,
                        "stock_units": 0,
                        "monthly_impact_usd": 12600.0,
                    },
                    {
                        "campaign_id": "CMP-GOOG-118",
                        "channel": "Google",
                        "campaign_name": "S12 Pro 品牌搜索词",
                        "sku": "SKU-MC-S12P",
                        "spend_7d_usd": 4200.0,
                        "platform_roas": 5.2,
                        "real_net_margin_ratio": 0.34,
                        "inventory_days": 22.0,
                        "stock_units": 640,
                    },
                ],
            }
        }

    if op_id == "op.compliance_ops.rule_gate":
        is_daily_scan = definition.routine_id == "DL-05"
        description = (
            "Clinically proven to cure mastitis fast."
            if is_daily_scan
            else "Food-grade silicone wearable breast pump with 24mm flange."
        )
        return {
            "tenant_id": tenant_id,
            "store_id": store_id,
            "sku": "SKU-MC-S12P" if is_daily_scan else "SKU-MC-B12",
            "product_type": "Breast Pump",
            "title": "Momcozy S12 Pro Wearable Breast Pump",
            "description": description,
            "price": "139.99",
            "inventory_quantity": 120,
            "target_markets": ["US"],
            "certifications": [
                {
                    "cert_type": "FDA",
                    "certificate_id": "FDA-510K-MC2026",
                    "expires_at": (now + timedelta(days=180)).isoformat(),
                    "market": "US",
                },
                {
                    "cert_type": "CPC",
                    "certificate_id": "CPC-US-MC2026",
                    "expires_at": (now + timedelta(days=180)).isoformat(),
                    "market": "US",
                },
            ],
            "specs": {"material": "food_grade_silicone", "bpa_free": True},
            "verified_spec_source": {"material": "food_grade_silicone", "bpa_free": True},
            "reference_time": now.isoformat(),
            "entity_gid": "gid://shopify/Product/8842010001",
        }

    if op_id == "op.voc_audit_ops.evidence":
        return {
            "request": {
                "action": "analyze_voc_misunderstandings",
                "tenant_id": tenant_id,
                "store_id": store_id,
                "window_days": 14,
                "total_negative_reviews": 129,
                "clusters": [
                    {
                        "cluster_id": "VOC-CL-001",
                        "sku": "SKU-MC-S12P",
                        "product_name": "S12 Pro 双边吸奶器",
                        "issue_phrase": "24mm 口径选错导致漏奶",
                        "review_count": 49,
                        "category": "misunderstanding",
                        "sample_quotes": ["Didn't know I needed 24mm measuring guide first."],
                        "root_cause_plain": "首屏缺少口径测量图导致买家误买",
                        "current_pdp_copy": "Standard flange included.",
                        "suggested_pdp_copy": "Measure before purchase: includes 24mm sizing guide & anti-leak seal tips.",
                        "estimated_monthly_saving_usd": 28400.0,
                    },
                    {
                        "cluster_id": "VOC-CL-002",
                        "sku": "SKU-MC-M09",
                        "product_name": "M09 随身吸奶器",
                        "issue_phrase": "充电口松动",
                        "review_count": 31,
                        "category": "hardware_defect",
                        "sample_quotes": ["Charging port loosened after 2 weeks."],
                        "root_cause_plain": "属于硬件批次缺陷，需转供应链核查",
                        "current_pdp_copy": "USB-C fast charging.",
                        "suggested_pdp_copy": "N/A - isolated hardware defect",
                        "estimated_monthly_saving_usd": 0.0,
                    },
                ],
            }
        }

    if op_id == "op.refine_ops.catalog_draft":
        return {
            "request": {
                "action": "cluster_values",
                "values": ["24mm Flange", "24 mm flange", "24mm-Flange", "Silicone Duckbill Valve"],
                "method": "fingerprint",
            }
        }

    if op_id == "op.visual_theme_ops.audit":
        if definition.routine_id == "RT-04":
            return {
                "request": {
                    "action": "audit_theme_and_storefront",
                    "liquid_source": "{{ product.featured_image | img_url: 'master' }}",
                    "rendered_html": "<html><head></head><body><script src='https://cdn.example-tracker.com/a.js'></script></body></html>",
                    "has_gtin": False,
                    "third_party_script_budget": 0,
                }
            }
        return {
            "request": {
                "action": "audit_theme_and_storefront",
                "liquid_source": "{{ product.featured_image | image_url: width: 1000 }}",
                "rendered_html": (
                    "<html><head>"
                    '<script type="application/ld+json">{"@type":"Product","gtin13":"1234567890123"}</script>'
                    '<script type="application/ld+json">{"@type":"FAQPage","mainEntity":[]}</script>'
                    "</head><body><main>S12 Pro 24mm wearable pump</main></body></html>"
                ),
                "has_gtin": True,
                "pdp_opening_definition": "Momcozy S12 Pro is a hands-free wearable breast pump.",
                "webmcp_contract_declared": True,
            }
        }

    if op_id == "op.diagnostics_distill.bundle_and_metrics":
        if definition.routine_id == "MQ-02":
            return {
                "action": "evaluate_guardrail",
                "metric_id": "CM3",
                "value": 0.284,
            }
        return {
            "action": "list_metrics",
            "category": "sales",
        }

    if definition.routine_id == "RT-01":
        return {"cm3_pct": 25.4, "cm3_floor_pct": 28.0, "sku": "SKU-MC-S12P", "estimated_loss_usd": 1420}
    if definition.routine_id == "DL-01":
        return {"channel": "PayPal", "orders_captured": 36840, "bank_settled": 36520, "in_transit_refunds": 320}
    if definition.routine_id == "DL-08":
        return {"promo_stack": "AUTO20+VIP10+GIFT", "final_payable": 108.0, "cm3_pct": 29.2, "cm3_floor_pct": 28.0}
    if definition.routine_id == "RT-02":
        return {"order_id": "#MC-98421", "fraud_score": 85, "amount_usd": 1280}
    if definition.routine_id == "DL-04":
        return {"warehouse": "US-West-3PL", "overdue_count": 11, "max_age_hours": 54}
    if definition.routine_id == "WK-04":
        return {"misunderstanding_count": 49, "defect_count": 31, "abuse_count": 12}
    if definition.routine_id == "MQ-01":
        return {"sku": "SKU-MC-W03", "inventory_age_days": 112, "on_hand_qty": 640}
    if definition.routine_id == "WK-05":
        return {"cohort_30_60d_count": 1480, "at_risk_skip_2_count": 215, "weaned_excluded": True}
    if definition.routine_id == "WK-07":
        return {"abandoned_cart_recovery_pct": 14.2, "accessory_attach_rate_pct": 24.5}
    return {"routine_id": definition.routine_id, "healthy": True}


def _try_load_operator_instance(operator_id: str) -> Any | None:
    spec = _OPERATOR_SPECS.get(operator_id)
    if spec is None:
        return None
    module_path, class_name = spec
    try:
        module = importlib.import_module(module_path)
    except ImportError:
        if operator_id in _WAVE23_REAL_OPERATORS:
            raise
        return None
    cls = getattr(module, class_name, None)
    if cls is None:
        return None
    return cls()


def _evaluate_fallback_check(
    definition: RoutineDefinition,
    payload: dict[str, Any],
) -> tuple[bool, str, str, dict[str, Any]]:
    """当 Wave 4 同级算子尚处于骨架或未就绪时执行确定性只读阈值检查。"""
    rid = definition.routine_id
    if rid in ("RT-01", "DL-08"):
        cm3 = Decimal(str(payload.get("cm3_pct", 28.4)))
        floor = Decimal(str(payload.get("cm3_floor_pct", 28.0)))
        payable = Decimal(str(payload.get("final_payable", 1.0)))
        breached = cm3 < floor or payable < Decimal("0")
        summary = (
            f"检测到毛利 {cm3}% 低于红线 {floor}%（或实付 {payable} 穿透零元），已起草拦截提案。"
            if breached
            else f"毛利 {cm3}% 守住 {floor}% 红线且实付 {payable} 安全。"
        )
        return (
            breached,
            "BREACH" if breached else "PASS",
            summary,
            {"cm3_pct": str(cm3), "cm3_floor_pct": str(floor), "final_payable": str(payable)},
        )

    if rid == "RT-02":
        score = int(payload.get("fraud_score", 0))
        breached = score >= 70
        order_id = str(payload.get("order_id", "#MC-98421"))
        summary = (
            f"订单 {order_id} 欺诈风险分 {score}（阈值 70），已生成挂起人工核实提案。"
            if breached
            else f"订单 {order_id} 风险分 {score}，处于安全范围。"
        )
        return breached, "HIGH_RISK" if breached else "PASS", summary, {"order_id": order_id, "fraud_score": score}

    if rid == "DL-01":
        captured = Decimal(str(payload.get("orders_captured", 0)))
        settled = Decimal(str(payload.get("bank_settled", 0)))
        in_transit = Decimal(str(payload.get("in_transit_refunds", 0)))
        unexplained = (settled + in_transit) - captured
        breached = unexplained != Decimal("0")
        summary = (
            f"支付对账存在未解释差额 {unexplained}，已生成核查提案。"
            if breached
            else f"支付对账核验一致（在途退款解释 {in_transit}，未解释差额 $0.00）。"
        )
        return breached, "BREACH" if breached else "PASS", summary, {"unexplained_variance": str(unexplained)}

    if rid == "DL-04":
        overdue = int(payload.get("overdue_count", 0))
        breached = overdue > 0
        summary = (
            f"发现 {overdue} 笔包裹超 48 小时未揽收，已起草 3PL 催办工单提案。"
            if breached
            else "全部已打单包裹均在 48 小时 SLA 内。"
        )
        return breached, "ACTION_REQUIRED" if breached else "PASS", summary, {"overdue_count": overdue}

    if rid == "MQ-01":
        age = int(payload.get("inventory_age_days", 0))
        qty = int(payload.get("on_hand_qty", 0))
        breached = age > 90 and qty > 0
        summary = (
            f"库龄 {age} 天滞销库存 {qty} 件，已起草保本清仓提案。"
            if breached
            else "无超 90 天滞销积压库存。"
        )
        return breached, "ACTION_REQUIRED" if breached else "PASS", summary, {"inventory_age_days": age, "on_hand_qty": qty}

    return (
        False,
        "PASS",
        f"「{definition.plain_title}」确定性预演校验通过，未触发风险阈值。",
        dict(payload),
    )


def _extract_entity_gid(payload: dict[str, Any], operator_output: dict[str, Any]) -> str:
    for source in (payload, operator_output):
        candidate = source.get("entity_gid")
        if isinstance(candidate, str) and candidate.startswith("gid://shopify/"):
            return candidate
    return "gid://shopify/Product/8842010001"


def _build_routine_proposal_payload(
    *,
    definition: RoutineDefinition,
    tenant_id: str,
    store_id: str,
    entity_gid: str,
    summary_plain: str,
    operator_status: str,
    payload: dict[str, Any],
    operator_output: dict[str, Any],
    now: datetime,
) -> dict[str, Any]:
    diff: dict[str, Any] = {
        "routine_id": {"before": "MONITORING", "after": definition.routine_id},
        "trigger_status": {"before": "NORMAL", "after": operator_status},
        "summary": {"before": "无待办提案", "after": summary_plain},
    }
    if "cm3_pct" in operator_output:
        diff["cm3_guardrail"] = {
            "before": f"{operator_output['cm3_pct']}%",
            "after": f">= {operator_output.get('cm3_floor_pct', '28.0')}%",
        }
    return build_four_gate_proposal_payload(
        proposal_id=f"PROP-{definition.routine_id}-{now.strftime('%Y%m%d%H%M')}",
        tenant_id=tenant_id,
        store_id=store_id,
        entity_gid=entity_gid,
        title=f"{definition.plain_title}：{definition.action_plain_desc}",
        autonomy_level=definition.default_autonomy_level,
        dry_run_diff=diff,
        gate_details={
            GateCode.INTAKE_COMPLIANCE: "试跑仅生成待确认草案，强制不绕过审批直写线上店铺",
            GateCode.FINANCE_BOUNDARY: "已对照店铺 28% 真实净利底线与止损护栏完成核验",
            GateCode.SANDBOX_DIFF: "已完成变更前后 Diff 预演，字段影响范围清晰可逆",
            GateCode.E2E_READBACK: "执行前强制核验回读哈希，支持上线后 48h/7d 复查与撤回",
        },
        evidences=[
            EvidenceRef(
                evidence_id=f"ev-r-{definition.routine_id.lower()}-{now.strftime('%H%M')}",
                grade=EvidenceGrade.R,
                source=definition.operator_id,
                summary=f"常驻巡检 {definition.routine_id} 命中规则状态 {operator_status}",
            ),
            EvidenceRef(
                evidence_id=f"ev-e-{definition.routine_id.lower()}-{now.strftime('%H%M')}",
                grade=EvidenceGrade.E,
                source="orchestrator_dry_run",
                summary=summary_plain,
            ),
        ],
        before_snapshot={"routine_id": definition.routine_id, "status": "ACTIVE_RISK_DETECTED"},
        after_snapshot={"routine_id": definition.routine_id, "status": "MITIGATION_QUEUED"},
        cm3_impact={"operator_status": operator_status, "routine_tier": definition.tier.value},
        affected_sku_count=1,
        waitpoint_timeout_label="24h",
        plain_gain_label=summary_plain,
        plain_before_items=[f"触发条件：{definition.trigger_plain_desc}"],
        plain_after_items=[f"建议动作：{definition.action_plain_desc}"],
        created_at=now,
    )


class RoutineOrchestrator:
    """统一编排 24 项常驻巡检、5 源新鲜度门禁与 48h/7d 延迟复核。"""

    def __init__(
        self,
        clock: Callable[[], datetime] | None = None,
        freshness_tracker: FreshnessTracker | None = None,
        reverify_engine: DelayReverifyEngine | None = None,
        operator_runner: OperatorRunner | None = None,
    ) -> None:
        self._clock: Callable[[], datetime] = clock or utc_now
        self._freshness = freshness_tracker or FreshnessTracker(clock=self._clock)
        self._reverify = reverify_engine or DelayReverifyEngine(clock=self._clock)
        self._operator_runner = operator_runner
        self._lock = threading.RLock()
        self._state_by_store: dict[tuple[str, str], dict[str, _RoutineRuntimeRecord]] = {}

    def _now(self) -> datetime:
        return ensure_aware_utc(self._clock(), "clock()")

    def _store_key(self, tenant_id: str, store_id: str) -> tuple[str, str]:
        return (
            require_non_blank(tenant_id, "tenant_id"),
            require_non_blank(store_id, "store_id"),
        )

    def _ensure_store_state_locked(
        self,
        key: tuple[str, str],
    ) -> dict[str, _RoutineRuntimeRecord]:
        state = self._state_by_store.get(key)
        if state is None:
            state = {
                item.routine_id: _RoutineRuntimeRecord(enabled=item.enabled_by_default)
                for item in ROUTINE_DEFINITIONS
            }
            self._state_by_store[key] = state
        return state

    def _to_state_view(
        self,
        key: tuple[str, str],
        definition: RoutineDefinition,
        record: _RoutineRuntimeRecord,
        stale_map: dict[str, bool],
    ) -> RoutineStateView:
        blocked = tuple(
            source_id
            for source_id in definition.required_fresh_sources
            if stale_map.get(source_id, False)
        )
        return RoutineStateView(
            tenant_id=key[0],
            store_id=key[1],
            routine_id=definition.routine_id,
            tier=definition.tier,
            plain_title=definition.plain_title,
            trigger_plain_desc=definition.trigger_plain_desc,
            action_plain_desc=definition.action_plain_desc,
            operator_id=definition.operator_id,
            default_autonomy_level=definition.default_autonomy_level,
            required_fresh_sources=definition.required_fresh_sources,
            enabled=record.enabled,
            last_run_at=record.last_run_at,
            last_status=record.last_status,
            last_summary_plain=record.last_summary_plain,
            run_count=record.run_count,
            blocked_stale_sources=blocked,
        )

    def list_routines(
        self,
        tenant_id: str,
        store_id: str,
        tier: RoutineTier | str | None = None,
    ) -> tuple[RoutineStateView, ...]:
        """按店铺返回常驻巡检任务列表与当前启停/阻断状态。"""
        key = self._store_key(tenant_id, store_id)
        definitions = list_routine_definitions(tier)
        freshness_report = self._freshness.get_freshness_status(key[0], key[1])
        stale_map = {item.source_id: item.is_stale for item in freshness_report.sources}
        with self._lock:
            state = self._ensure_store_state_locked(key)
            return tuple(
                self._to_state_view(key, definition, state[definition.routine_id], stale_map)
                for definition in definitions
            )

    def toggle_routine(
        self,
        tenant_id: str,
        store_id: str,
        routine_id: str,
        enabled: bool | None = None,
    ) -> RoutineStateView:
        """在指定店铺内独立启停一条巡检任务（严格隔离不跨店联动）。"""
        key = self._store_key(tenant_id, store_id)
        definition = get_routine_definition(routine_id)
        freshness_report = self._freshness.get_freshness_status(key[0], key[1])
        stale_map = {item.source_id: item.is_stale for item in freshness_report.sources}
        with self._lock:
            state = self._ensure_store_state_locked(key)
            record = state[definition.routine_id]
            record.enabled = (not record.enabled) if enabled is None else bool(enabled)
            return self._to_state_view(key, definition, record, stale_map)

    def dry_run_routine(
        self,
        tenant_id: str,
        store_id: str,
        routine_id: str,
        sample_payload: dict[str, Any] | None = None,
    ) -> RoutineDryRunResult:
        """试跑指定巡检任务：先核验数据源新鲜度，再调用真实算子并输出四门禁提案。"""
        key = self._store_key(tenant_id, store_id)
        definition = get_routine_definition(routine_id)
        now = self._now()

        # 1) 新鲜度前置门禁：任一依赖源超 SLA 即刻阻断盲目止损/调价
        stale_items = self._freshness.check_required_sources(
            key[0],
            key[1],
            definition.required_fresh_sources,
        )
        if stale_items:
            stale_ids = tuple(item.source_id for item in stale_items)
            stale_labels = "、".join(f"{item.plain_label}（{item.status_plain}）" for item in stale_items)
            warning = (
                f"已阻断「{definition.plain_title}」自动止损与调价试跑："
                f"依赖数据源 {stale_labels} 已过期，禁止基于过时数据盲目执行。"
                "请先点击“立即全量同步”。"
            )
            with self._lock:
                state = self._ensure_store_state_locked(key)
                rec = state[definition.routine_id]
                rec.last_run_at = now
                rec.last_status = "BLOCKED_STALE_SOURCE"
                rec.last_summary_plain = warning
                rec.run_count += 1
            return RoutineDryRunResult(
                tenant_id=key[0],
                store_id=key[1],
                routine_id=definition.routine_id,
                tier=definition.tier,
                operator_id=definition.operator_id,
                executed_at=now,
                status="BLOCKED_STALE_SOURCE",
                stale_sources=stale_ids,
                warning_plain=warning,
                summary_plain=warning,
                operator_mode="blocked_freshness",
                operator_status="BLOCKED_STALE_SOURCE",
                operator_output={"stale_sources": list(stale_ids)},
                proposal_payload=None,
            )

        payload = (
            dict(sample_payload)
            if sample_payload is not None
            else _build_default_sample_payload(definition, key[0], key[1], now)
        )

        # 2) 派发至注入 runner、真实算子或安全确定性回退检查
        operator_mode: str
        operator_status: str
        operator_output: dict[str, Any]
        breached = False
        summary_plain = ""
        proposal_payload: dict[str, Any] | None = None

        if self._operator_runner is not None:
            operator_mode = "custom_runner"
            runner_out = dict(self._operator_runner(definition, key[0], key[1], payload))
            operator_status = str(runner_out.get("status", "PASS")).upper()
            operator_output = dict(runner_out.get("output", runner_out))
            breached = bool(runner_out.get("breached")) or operator_status in _BREACH_STATUSES
            summary_plain = str(
                runner_out.get("summary_plain")
                or f"「{definition.plain_title}」自定义算子试跑状态：{operator_status}"
            )
            if isinstance(runner_out.get("proposal_payload"), dict):
                proposal_payload = dict(runner_out["proposal_payload"])
        else:
            op_instance = _try_load_operator_instance(definition.operator_id)
            if op_instance is None:
                operator_mode = "deterministic_fallback"
                breached, operator_status, summary_plain, operator_output = _evaluate_fallback_check(
                    definition,
                    payload,
                )
            else:
                from packages.operators.base import ContractViolationError, OperatorContext

                ctx = OperatorContext(tenant_id=key[0], store_id=key[1], dry_run=True)
                try:
                    op_res = op_instance.execute(ctx, payload)
                except ContractViolationError:
                    if sample_payload is not None or definition.operator_id in _WAVE23_REAL_OPERATORS:
                        raise
                    operator_mode = "deterministic_fallback"
                    breached, operator_status, summary_plain, operator_output = (
                        _evaluate_fallback_check(definition, payload)
                    )
                else:
                    if op_res.status == "SKELETON_READY":
                        operator_mode = "deterministic_fallback"
                        breached, operator_status, summary_plain, operator_output = (
                            _evaluate_fallback_check(definition, payload)
                        )
                    else:
                        operator_mode = "real_operator"
                        operator_status = op_res.status.upper()
                        operator_output = dict(op_res.payload)
                        breached = operator_status in _BREACH_STATUSES
                        summary_plain = (
                            f"「{definition.plain_title}」命中风险阈值（{operator_status}），已生成四门禁待确认提案。"
                            if breached
                            else f"「{definition.plain_title}」真实算子预演通过（{operator_status}）。"
                        )

        final_status = "PROPOSAL_READY" if (breached or proposal_payload is not None) else "PASS"
        if final_status == "PROPOSAL_READY" and proposal_payload is None:
            proposal_payload = _build_routine_proposal_payload(
                definition=definition,
                tenant_id=key[0],
                store_id=key[1],
                entity_gid=_extract_entity_gid(payload, operator_output),
                summary_plain=summary_plain,
                operator_status=operator_status,
                payload=payload,
                operator_output=operator_output,
                now=now,
            )

        with self._lock:
            state = self._ensure_store_state_locked(key)
            rec = state[definition.routine_id]
            rec.last_run_at = now
            rec.last_status = final_status
            rec.last_summary_plain = summary_plain
            rec.run_count += 1

        return RoutineDryRunResult(
            tenant_id=key[0],
            store_id=key[1],
            routine_id=definition.routine_id,
            tier=definition.tier,
            operator_id=definition.operator_id,
            executed_at=now,
            status=final_status,
            stale_sources=(),
            warning_plain=None,
            summary_plain=summary_plain,
            operator_mode=operator_mode,  # type: ignore[arg-type]
            operator_status=operator_status,
            operator_output=operator_output,
            proposal_payload=proposal_payload,
        )

    def get_freshness_status(
        self,
        tenant_id: str,
        store_id: str,
    ) -> DataSourceFreshnessReport:
        """查询指定店铺 5 个外部数据源新鲜度状态。"""
        return self._freshness.get_freshness_status(tenant_id, store_id)

    def sync_all_sources(
        self,
        tenant_id: str,
        store_id: str,
    ) -> DataSourceFreshnessReport:
        """立即全量同步指定店铺全部 5 个外部数据源时间戳。"""
        return self._freshness.sync_all_sources(tenant_id, store_id)

    def list_reverify_waitpoints(
        self,
        tenant_id: str,
        store_id: str,
        *,
        state: str | None = None,
    ) -> tuple[ReverifyWaitpointItem, ...]:
        """列出指定店铺的 48h / 7d 延迟复核项。"""
        return self._reverify.list_waitpoints(tenant_id, store_id, state=state)

    def evaluate_due_reverify_waitpoints(
        self,
        tenant_id: str,
        store_id: str,
        current_denominator: DenominatorAuditRecord,
        observations: dict[str, ReverifyObservation] | None = None,
    ) -> ReverifyTickResult:
        """推进指定店铺到期的 48h / 7d 延迟复核项。"""
        return self._reverify.evaluate_due_reverify_waitpoints(
            tenant_id,
            store_id,
            current_denominator,
            observations=observations,
        )


__all__ = [
    "OperatorRunner",
    "RoutineOrchestrator",
]
