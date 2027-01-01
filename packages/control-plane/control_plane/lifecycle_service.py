"""Wave 4/8 全生命周期业务服务：财务、开站、24 项巡检、48h/7d 复核、履约、复购、SOP 治理与三问画像。"""

from __future__ import annotations

import copy
import hashlib
import re
import sys
import threading
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote

from schemas.contracts import (
    AutonomyLevel,
    DenominatorAuditRecord,
    EvidenceGrade,
    EvidenceRef,
    GateCode,
)
from schemas.contracts.packs import BrandPack, BrandStoreSpec, VerticalPack

from .context import RequestTenantStoreContext
from .repository import (
    ConflictError,
    ContractRejectedError,
    ControlPlaneRepository,
    NotFoundError,
)
from .seed_data import (
    build_g1_g11_matrix,
    build_store_denominator,
)


def _ensure_v2_paths() -> None:
    """保证 PYTHONPATH=src 与多路径启动下均可导入 operators、orchestrator 与 sandbox。"""
    repo_root = Path(__file__).resolve().parents[3]
    for candidate in (
        repo_root,
        repo_root / "packages" / "operators",
        repo_root / "packages" / "orchestrator",
        repo_root / "packages" / "sandbox",
    ):
        text = str(candidate)
        if candidate.exists() and text not in sys.path:
            sys.path.insert(0, text)


_ensure_v2_paths()

from base import ContractViolationError  # noqa: E402
from finance_ops import (  # noqa: E402
    compute_cm_waterfall,
    reconcile_dual_payments,
    simulate_promo_stacking,
)
from fulfillment_returns_ops import (  # noqa: E402
    classify_returns_three_way,
    compute_clearance_pricing,
    detect_3pl_sla_breaches,
    score_order_fraud_risk,
)
from launchpad_ops import (  # noqa: E402
    MARKET_TAX_REQUIREMENTS,
    REQUIRED_POLICY_PAGES,
    LaunchpadStep5Result,
    complete_launchpad_handoff,
    evaluate_launchpad_state,
    run_launchpad_step5_e2e,
)
from onboarding_ops import compute_onboarding_activation_plan  # noqa: E402
from orchestrator import (  # noqa: E402
    DelayReverifyEngine,
    FreshnessTracker,
    ReverifyObservation,
    RoutineOrchestrator,
    RoutineTier,
    build_four_gate_proposal_payload,
)
from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402
from retention_sub_ops import (  # noqa: E402
    audit_retention_flows_and_upsell,
    segment_lifecycle_cohorts,
)
from sop_catalog import (  # noqa: E402
    VALID_SOP_GROUPS,
    load_kb_sop_inventory,
    search_sop_and_compliance_basis,
)

_BASE_TIME = datetime(2026, 12, 30, 15, 0, 0, tzinfo=timezone.utc)
_FUTURE_CERT_EXPIRY = (_BASE_TIME + timedelta(days=365)).isoformat()
_VALID_PERIODS = frozenset({"today", "7d", "month"})
_VALID_ORDER_ACTIONS = frozenset({"HOLD", "RELEASE", "VERIFY", "ESCALATE_3PL"})
_VALID_RETURN_CATEGORIES = frozenset(
    {"BUYER_MISUNDERSTANDING", "QUALITY_DEFECT", "SUSPECTED_RETURN_ABUSE", "NORMAL_RETURN"}
)
_PERIOD_SCALE: dict[str, Decimal] = {
    "today": Decimal("0.04"),
    "7d": Decimal("0.25"),
    "month": Decimal("1.00"),
}


@lru_cache(maxsize=8)
def _cached_sop_inventory(vertical_id: str | None = None) -> Any:
    if vertical_id:
        vpack = get_default_pack_registry().get_vertical_pack(vertical_id)
        return load_kb_sop_inventory(vertical_pack=vpack)
    return load_kb_sop_inventory()


def _resolve_pack(
    ctx: RequestTenantStoreContext,
) -> tuple[BrandPack, VerticalPack, BrandStoreSpec] | None:
    return get_default_pack_registry().resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)


def _format_currency(amount: Decimal, symbol: str) -> str:
    return f"{symbol}{amount:,.2f}"


def _build_unique_proposal_id(
    repo: ControlPlaneRepository,
    ctx: RequestTenantStoreContext,
    base_id: str,
) -> str:
    cleaned = base_id.strip() or f"PROP-AUTO-{uuid.uuid4().hex[:6].upper()}"
    existing_ids = {item["proposal_id"] for item in repo.list_proposals(ctx)}
    if cleaned not in existing_ids:
        return cleaned
    return f"{cleaned}-{uuid.uuid4().hex[:4].upper()}"


def _market_certs_for_vertical(
    vertical_pack: VerticalPack,
    brand_pack: BrandPack,
    market: str,
) -> list[dict[str, Any]]:
    req_certs = vertical_pack.compliance_profile.market_required_certs.get(market, ())
    prefix = brand_pack.short_brand_name[:2].upper()
    return [
        {
            "cert_type": cert_code,
            "certificate_id": f"{cert_code}-{prefix}-LP-2026",
            "market": market,
            "expires_at": _FUTURE_CERT_EXPIRY,
        }
        for cert_code in req_certs
    ]


def _launchpad_fixture_for_store(brand_pack: BrandPack, store_id: str) -> dict[str, Any]:
    by_store = (brand_pack.demo_fixtures.get("launchpad") or {}).get("by_store") or {}
    if store_id in by_store and isinstance(by_store[store_id], dict):
        return by_store[store_id]
    if brand_pack.launchpad_default_store_id in by_store:
        return by_store[brand_pack.launchpad_default_store_id]
    first = next(iter(by_store.values()), None)
    return first if isinstance(first, dict) else {}


def _build_migration_redirects(
    brand_pack: BrandPack,
    store_id: str,
    count: int = 142,
) -> tuple[list[dict[str, Any]], list[str]]:
    lp_fix = _launchpad_fixture_for_store(brand_pack, store_id)
    target_prefix = str(lp_fix.get("redirect_target_prefix") or f"/products/{brand_pack.brand_id}-item-")
    rules: list[dict[str, Any]] = []
    known_targets: list[str] = []
    for idx in range(1, count + 1):
        src = f"/old-store/product-{idx:03d}"
        tgt = f"{target_prefix}{idx:03d}"
        rules.append({"source_path": src, "target_path": tgt, "status_code": 301})
        known_targets.append(tgt)
    return rules, known_targets


def _build_launchpad_products(
    ctx: RequestTenantStoreContext,
    brand_pack: BrandPack,
    vertical_pack: VerticalPack,
    market: str,
) -> list[dict[str, Any]]:
    certs = _market_certs_for_vertical(vertical_pack, brand_pack, market)
    req_specs = list(vertical_pack.compliance_profile.required_specs)
    verified_specs: dict[str, Any] = {}
    for spec_key in req_specs:
        verified_specs[spec_key] = True if spec_key.endswith("_free") else "verified-certified"

    lp_fix = _launchpad_fixture_for_store(brand_pack, ctx.store_id)
    title_prefix = str(
        lp_fix.get("sample_product_title_prefix")
        or f"{brand_pack.short_brand_name} {market} Launch Core Item"
    )
    items: list[dict[str, Any]] = []
    for idx in range(1, 11):
        sku = f"SKU-{market}-LP{idx:02d}"
        items.append(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "sku": sku,
                "entity_gid": f"gid://shopify/Product/9900{idx:04d}",
                "product_type": "Core Product" if idx <= 5 else "Accessory",
                "title": f"{title_prefix} {idx:02d}",
                "description": f"{brand_pack.brand_name} verified {market} launch item with full compliance specifications.",
                "price": f"{79 + idx * 10}.00",
                "inventory_quantity": 120 + idx * 10,
                "target_markets": [market],
                "certifications": certs,
                "specs": copy.deepcopy(verified_specs),
                "verified_spec_source": copy.deepcopy(verified_specs),
                "required_specs": list(req_specs),
                "metafields": [{"namespace": "custom", "key": "launch_pack", "value": f"{market}-core-{idx:02d}"}],
                "exceptions": [],
                "reference_time": _BASE_TIME.isoformat(),
            }
        )
    return items


class _MutableStoreClock:
    """线程安全的按店铺可控时钟（支持测试与演示推进 48h/7d 复核）。"""

    def __init__(self, initial: datetime) -> None:
        self._lock = threading.RLock()
        self._current = initial

    def now(self) -> datetime:
        with self._lock:
            return self._current

    def advance_hours(self, hours: float) -> datetime:
        with self._lock:
            self._current = self._current + timedelta(hours=hours)
            return self._current


class LifecycleService:
    """控制面 Wave 4/8 全生命周期业务服务（严格按 tenant_id + store_id 隔离，零品牌硬编码）。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._launchpad_mode: dict[tuple[str, str], Literal["new_store", "migration"]] = {}
        self._launchpad_step5: dict[tuple[str, str], LaunchpadStep5Result] = {}
        self._order_actions: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        self._clocks: dict[tuple[str, str], _MutableStoreClock] = {}
        self._orchestrators: dict[tuple[str, str], RoutineOrchestrator] = {}
        self._onboarding_plans: dict[tuple[str, str], dict[str, Any]] = {}

    def _store_key(self, ctx: RequestTenantStoreContext) -> tuple[str, str]:
        return (ctx.tenant_id, ctx.store_id)

    def _get_store_clock_and_orchestrator(
        self,
        ctx: RequestTenantStoreContext,
    ) -> tuple[_MutableStoreClock, RoutineOrchestrator]:
        key = self._store_key(ctx)
        with self._lock:
            if key not in self._clocks:
                clock = _MutableStoreClock(_BASE_TIME)
                freshness = FreshnessTracker(clock=clock.now)
                reverify = DelayReverifyEngine(clock=clock.now, seed_default=True)
                orchestrator = RoutineOrchestrator(
                    clock=clock.now,
                    freshness_tracker=freshness,
                    reverify_engine=reverify,
                )
                orchestrator.get_freshness_status(ctx.tenant_id, ctx.store_id)
                orchestrator.list_reverify_waitpoints(ctx.tenant_id, ctx.store_id)
                self._clocks[key] = clock
                self._orchestrators[key] = orchestrator
            return self._clocks[key], self._orchestrators[key]

    # ------------------------------------------------------------------
    # Packs & Smart Onboarding (Wave 8)
    # ------------------------------------------------------------------

    def list_packs(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        """返回已注册全部行业包与品牌包元数据及当前活跃上下文。"""
        registry = get_default_pack_registry()
        resolved = _resolve_pack(ctx)
        verticals = [
            {
                "vertical_id": vp.vertical_id,
                "display_name": vp.display_name,
                "short_label": vp.short_label,
                "compliance_gate_label": vp.compliance_profile.compliance_gate_label,
                "market_required_certs": {
                    k: list(v) for k, v in vp.compliance_profile.market_required_certs.items()
                },
                "required_specs": list(vp.compliance_profile.required_specs),
                "default_sop_tags": list(vp.default_sop_tags),
                "lifecycle_template_count": len(vp.lifecycle_templates),
                "evidence_basis_card_count": len(vp.evidence_basis_cards),
            }
            for vp in registry.list_vertical_packs()
        ]
        brands = [
            {
                "brand_id": bp.brand_id,
                "legacy_brand_ids": list(bp.legacy_brand_ids),
                "brand_name": bp.brand_name,
                "short_brand_name": bp.short_brand_name,
                "workbench_title": bp.workbench_title,
                "vertical_id": bp.vertical_id,
                "tenant_id": bp.tenant_id,
                "cm3_floor": bp.cm3_floor,
                "cm3_floor_pct": float(bp.cm3_floor_pct),
                "default_store_id": bp.default_store_id,
                "launchpad_default_store_id": bp.launchpad_default_store_id,
                "operator_handle": bp.operator_handle,
                "operator_display_name": bp.operator_display_name,
                "operator_initials": bp.operator_initials,
                "stores": [s.model_dump(mode="json") for s in bp.stores],
            }
            for bp in registry.list_brand_packs()
        ]
        return {
            "active_tenant_id": ctx.tenant_id,
            "active_store_id": ctx.store_id,
            "active_brand_id": resolved[0].brand_id if resolved is not None else ctx.brand_id,
            "active_vertical_id": resolved[1].vertical_id if resolved is not None else None,
            "vertical_count": len(verticals),
            "brand_count": len(brands),
            "verticals": verticals,
            "brands": brands,
        }

    def recommend_onboarding(
        self,
        ctx: RequestTenantStoreContext,
        raw_payload: dict[str, Any],
    ) -> dict[str, Any]:
        """校验三问画像输入并返回确定性 OnboardingActivationPlan（不修改运行态）。"""
        resolved = _resolve_pack(ctx)
        brand_pack = resolved[0] if resolved is not None else None
        try:
            plan = compute_onboarding_activation_plan(
                raw_payload,
                brand_pack=brand_pack,
            )
        except ContractViolationError as exc:
            raise ContractRejectedError(str(exc)) from exc
        return {
            **plan.model_dump(mode="json"),
            "tenant_id": ctx.tenant_id,
            "store_id": ctx.store_id,
        }

    def apply_onboarding(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        raw_payload: dict[str, Any],
    ) -> dict[str, Any]:
        """应用三问画像到当前 (tenant_id, store_id) 的 24 例程启停与 L3 权限（严格单店隔离）。"""
        resolved = _resolve_pack(ctx)
        brand_pack = resolved[0] if resolved is not None else None
        try:
            plan = compute_onboarding_activation_plan(
                raw_payload,
                brand_pack=brand_pack,
            )
        except ContractViolationError as exc:
            raise ContractRejectedError(str(exc)) from exc

        _clock, orchestrator = self._get_store_clock_and_orchestrator(ctx)
        updated_routines = orchestrator.apply_routine_enablement(
            ctx.tenant_id,
            ctx.store_id,
            plan.enabled_routine_ids,
        )
        applied_l3 = repo.set_store_allowed_l3_actions(ctx, plan.allowed_l3_actions)
        plan_dump = plan.model_dump(mode="json")
        with self._lock:
            self._onboarding_plans[self._store_key(ctx)] = copy.deepcopy(plan_dump)

        return {
            "status": "APPLIED",
            "tenant_id": ctx.tenant_id,
            "store_id": ctx.store_id,
            "brand_id": brand_pack.brand_id if brand_pack is not None else ctx.brand_id,
            "plan": plan_dump,
            "enabled_routine_ids": list(plan.enabled_routine_ids),
            "paused_routine_ids": list(plan.paused_routine_ids),
            "enabled_routine_count": plan.enabled_routine_count,
            "paused_routine_count": plan.paused_routine_count,
            "allowed_l3_actions": list(applied_l3),
            "recommended_autonomy_ceiling": plan.recommended_autonomy_ceiling,
            "routines": [r.model_dump(mode="json") for r in updated_routines],
        }

    # ------------------------------------------------------------------
    # Stores
    # ------------------------------------------------------------------

    def get_stores_overview(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        raw_stores = repo.list_stores(ctx)
        stores = [
            {
                **store,
                "is_current": store["store_id"] == ctx.store_id,
            }
            for store in raw_stores
        ]
        currency_pills = [s["market_pill"] for s in stores]
        return {
            "tenant_id": ctx.tenant_id,
            "current_store_id": ctx.store_id,
            "total": len(stores),
            "stores": stores,
            "currency_pills": currency_pills,
            "isolation_banner": (
                "已启用租户 + 店铺双键行级物理隔离：切换站点后仅加载当前站点的商品、提案、"
                "规则例外与不可变操作账本，跨站数据互不可见。"
            ),
        }

    # ------------------------------------------------------------------
    # Finance Reconciliation
    # ------------------------------------------------------------------

    def get_finance_reconciliation(
        self,
        ctx: RequestTenantStoreContext,
        *,
        period: str = "month",
    ) -> dict[str, Any]:
        normalized_period = period.strip().lower()
        if normalized_period not in _VALID_PERIODS:
            raise ContractRejectedError(
                f"period must be one of {sorted(_VALID_PERIODS)}, got {period!r}"
            )
        resolved = _resolve_pack(ctx)
        scale = _PERIOD_SCALE[normalized_period]
        if resolved is None:
            return {
                "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
                "period": normalized_period,
                "currency_code": "USD",
                "currency_symbol": "$",
                "is_empty": True,
                "waterfall": None,
                "payment_reconciliation": None,
                "promo_stacking": None,
            }

        brand_pack, _vertical_pack, store_spec = resolved
        currency_code = store_spec.currency_code
        currency_symbol = store_spec.currency_symbol
        fin_by_store = (brand_pack.demo_fixtures.get("finance") or {}).get("by_store") or {}
        fin = fin_by_store.get(ctx.store_id) or fin_by_store.get(brand_pack.default_store_id)
        if not isinstance(fin, dict):
            return {
                "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
                "period": normalized_period,
                "currency_code": currency_code,
                "currency_symbol": currency_symbol,
                "is_empty": True,
                "waterfall": None,
                "payment_reconciliation": None,
                "promo_stacking": None,
            }

        base_rev = Decimal(str(fin["base_rev"]))
        base_cogs = Decimal(str(fin["base_cogs"]))
        base_fulfill = Decimal(str(fin["base_fulfill"]))
        base_fee = Decimal(str(fin["base_fee"]))
        base_ads = {k: Decimal(str(v)) for k, v in (fin.get("base_ads") or {}).items()}
        sp_cap = Decimal(str(fin["sp_cap"]))
        sp_set = Decimal(str(fin["sp_set"]))
        sp_fee = Decimal(str(fin["sp_fee"]))
        pp_cap = Decimal(str(fin["pp_cap"]))
        pp_set = Decimal(str(fin["pp_set"]))
        pp_transit = Decimal(str(fin["pp_transit"]))
        discrepancy_orders = copy.deepcopy(fin.get("discrepancy_orders") or [])

        def _s(v: Decimal) -> Decimal:
            return (v * scale).quantize(Decimal("0.01"))

        scaled_ads = {k: _s(v) for k, v in base_ads.items()}
        waterfall = compute_cm_waterfall(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "currency": currency_code,
                "period_label": normalized_period,
                "net_revenue": _s(base_rev),
                "cogs": _s(base_cogs),
                "fulfillment_and_packaging_cost": _s(base_fulfill),
                "payment_fee_cost": _s(base_fee),
                "ad_channel_spends": scaled_ads,
                "cm3_floor_pct": brand_pack.cm3_floor_pct,
            },
            brand_pack=brand_pack,
        )

        if normalized_period == "month":
            reconcil_channels = [
                {
                    "channel_name": "Shopify Payments",
                    "orders_captured": sp_cap,
                    "bank_settled": sp_set,
                    "gateway_fee": sp_fee,
                    "in_transit_refunds": Decimal("0.00"),
                    "discrepancy_orders": [],
                },
                {
                    "channel_name": "PayPal",
                    "orders_captured": pp_cap,
                    "bank_settled": pp_set,
                    "gateway_fee": Decimal("0.00"),
                    "in_transit_refunds": pp_transit,
                    "discrepancy_orders": discrepancy_orders,
                },
            ]
        else:
            s_pp_transit = _s(pp_transit)
            s_pp_cap = _s(pp_cap)
            reconcil_channels = [
                {
                    "channel_name": "Shopify Payments",
                    "orders_captured": _s(sp_cap),
                    "bank_settled": _s(sp_set),
                    "gateway_fee": _s(sp_fee),
                    "in_transit_refunds": Decimal("0.00"),
                    "discrepancy_orders": [],
                },
                {
                    "channel_name": "PayPal",
                    "orders_captured": s_pp_cap,
                    "bank_settled": s_pp_cap - s_pp_transit,
                    "gateway_fee": Decimal("0.00"),
                    "in_transit_refunds": s_pp_transit,
                    "discrepancy_orders": (
                        [
                            {
                                "order_id": f"{discrepancy_orders[0]['order_id']}-{normalized_period}",
                                "amount": f"-{s_pp_transit:.2f}",
                                "reason": f"{normalized_period} 周期汇总在途退款",
                                "status": "IN_TRANSIT_REFUND",
                            }
                        ]
                        if s_pp_transit > Decimal("0.00") and discrepancy_orders
                        else []
                    ),
                },
            ]

        payment_reconciliation = reconcile_dual_payments(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "currency": currency_code,
                "period_label": normalized_period,
                "channels": reconcil_channels,
            }
        )

        sm_roles = (brand_pack.demo_fixtures.get("strategy_media") or {}).get("sku_roles") or []
        main_role = next((r for r in sm_roles if str(r.get("role")).upper() == "MAIN"), None)
        gift_role = next((r for r in sm_roles if str(r.get("role")).upper() == "GIFT"), None)
        order_subtotal = Decimal(str(main_role["target_price"])) if main_role else Decimal("139.99")
        order_cogs = Decimal(str(main_role["unit_cogs"])) if main_role else Decimal("46.00")
        order_fulfill = Decimal(str(main_role["fulfillment_cost"])) if main_role else Decimal("14.50")
        ad_alloc = (order_subtotal * Decimal("0.1286")).quantize(Decimal("0.01"))
        gift_entry = {
            "sku": str(gift_role["sku"]) if gift_role else "GIFT-ITEM-01",
            "title": str(gift_role["title"]) if gift_role else "0 元随单赠品",
            "unit_cogs": str(gift_role["unit_cogs"]) if gift_role else "5.00",
            "unit_fulfillment_cost": str(gift_role["fulfillment_cost"]) if gift_role else "2.50",
            "threshold_amount": "100.00",
        }
        promo_stacking = simulate_promo_stacking(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "currency": currency_code,
                "order_subtotal": order_subtotal,
                "order_cogs": order_cogs,
                "order_fulfillment_cost": order_fulfill,
                "ad_cost_allocated": ad_alloc,
                "cm3_floor_pct": brand_pack.cm3_floor_pct,
                "coupon_codes": [
                    {"code": "VIP15", "discount_type": "PERCENT", "value": "15", "stackable": True},
                ],
                "auto_discounts": [
                    {"rule_id": "AUTO20", "label": "满额自动立减 20%", "discount_type": "PERCENT", "value": "20", "stackable": True},
                ],
                "member_discount_pct": Decimal("10"),
                "bundle_discount_amount": Decimal("12.00"),
                "free_gifts": [gift_entry],
            },
            brand_pack=brand_pack,
        )

        return {
            "context": {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "brand_id": brand_pack.brand_id,
                "tax_regime": store_spec.tax_regime,
            },
            "period": normalized_period,
            "currency_code": currency_code,
            "currency_symbol": currency_symbol,
            "is_empty": False,
            "waterfall": {
                **waterfall.model_dump(mode="json"),
                "formatted_net_revenue": _format_currency(waterfall.net_revenue, currency_symbol),
                "formatted_cm1": _format_currency(waterfall.cm1_amount, currency_symbol),
                "formatted_cm2": _format_currency(waterfall.cm2_amount, currency_symbol),
                "formatted_cm3": _format_currency(waterfall.cm3_amount, currency_symbol),
            },
            "payment_reconciliation": payment_reconciliation.model_dump(mode="json"),
            "promo_stacking": promo_stacking.model_dump(mode="json"),
        }

    # ------------------------------------------------------------------
    # Launchpad (6-step hard-gated wizard)
    # ------------------------------------------------------------------

    def _build_launchpad_input(
        self,
        ctx: RequestTenantStoreContext,
        brand_pack: BrandPack,
        vertical_pack: VerticalPack,
        store_spec: BrandStoreSpec,
        *,
        mode: Literal["new_store", "migration"],
        step5_report: LaunchpadStep5Result | None,
    ) -> dict[str, Any]:
        market = store_spec.market_code
        if market not in MARKET_TAX_REQUIREMENTS:
            market = "US"
        redirect_rules, known_targets = (
            _build_migration_redirects(brand_pack, ctx.store_id, 142) if mode == "migration" else ([], None)
        )
        return {
            "tenant_id": ctx.tenant_id,
            "store_id": ctx.store_id,
            "mode": mode,
            "step1": {
                "target_market": market,
                "category_positioning": f"{vertical_pack.display_name}官方旗舰店",
                "cm3_floor_pct": str(brand_pack.cm3_floor_pct),
                "selected_hero_skus": (f"SKU-{market}-LP01", f"SKU-{market}-LP02"),
            },
            "step2": {
                "liquid_template": (
                    "<section class='pdp-hero'>"
                    "{{ product.featured_image | image_url: width: 1000 }}"
                    "<h1>{{ product.title }}</h1>"
                    "</section>"
                ),
                "allowed_variables": ("product.featured_image", "product.title"),
                "policy_pages": REQUIRED_POLICY_PAGES,
                "installed_plugins": ("judge-me-lite", "klaviyo-sync", "ga4-server", "search-schema"),
                "max_plugins": 6,
            },
            "step3": {
                "shopify_payments_enabled": True,
                "paypal_enabled": True,
                "shipping_table_configured": True,
                "tax_profile": MARKET_TAX_REQUIREMENTS[market],
            },
            "step4": {
                "products": _build_launchpad_products(ctx, brand_pack, vertical_pack, market),
                "min_core_skus": 10,
                "media_warnings": ("2 款辅图建议补充白底方图",),
                "feed_warnings": (),
                "redirect_rules": redirect_rules,
                "known_target_paths": known_targets,
            },
            "step5_e2e_report": step5_report.model_dump(mode="json") if step5_report is not None else None,
        }

    def get_launchpad_state(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        store = repo.get_store(ctx)
        resolved = _resolve_pack(ctx)
        if resolved is None:
            raise NotFoundError(f"Store '{ctx.store_id}' has no registered brand pack")
        brand_pack, vertical_pack, store_spec = resolved
        key = self._store_key(ctx)
        with self._lock:
            mode = self._launchpad_mode.get(key, "new_store")
            step5_report = self._launchpad_step5.get(key)
        raw_input = self._build_launchpad_input(
            ctx,
            brand_pack,
            vertical_pack,
            store_spec,
            mode=mode,
            step5_report=step5_report,
        )
        state = evaluate_launchpad_state(
            raw_input,
            brand_pack=brand_pack,
            vertical_pack=vertical_pack,
        )
        return {
            **state.model_dump(mode="json"),
            "db_store_status": store["store_status"],
            "badge": store["badge"],
            "currency_code": store["currency_code"],
            "currency_symbol": store["currency_symbol"],
            "step5_e2e_report": step5_report.model_dump(mode="json") if step5_report is not None else None,
        }

    def set_launchpad_mode(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        mode: str,
    ) -> dict[str, Any]:
        cleaned = mode.strip().lower() if isinstance(mode, str) else ""
        if cleaned not in ("new_store", "migration"):
            raise ContractRejectedError("mode must be 'new_store' or 'migration'")
        repo.get_store(ctx)
        with self._lock:
            self._launchpad_mode[self._store_key(ctx)] = cleaned  # type: ignore[assignment]
        return self.get_launchpad_state(ctx, repo)

    def run_step5_e2e(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        repo.get_store(ctx)
        resolved = _resolve_pack(ctx)
        if resolved is None:
            raise NotFoundError(f"Store '{ctx.store_id}' has no registered brand pack")
        brand_pack, _vertical_pack, store_spec = resolved
        market = store_spec.market_code
        lp_fix = _launchpad_fixture_for_store(brand_pack, ctx.store_id)
        title_prefix = str(
            lp_fix.get("sample_product_title_prefix")
            or f"{brand_pack.short_brand_name} {market} Core Item"
        )
        step5_result = run_launchpad_step5_e2e(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "sku": f"SKU-{market}-LP01",
                "product_title": f"{title_prefix} 01",
                "force_runner": "local_http_verifier",
            }
        )
        with self._lock:
            self._launchpad_step5[self._store_key(ctx)] = step5_result
        updated_state = self.get_launchpad_state(ctx, repo)
        return {
            "step5_e2e_report": step5_result.model_dump(mode="json"),
            "state": updated_state,
        }

    def complete_launchpad(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        repo.get_store(ctx)
        resolved = _resolve_pack(ctx)
        if resolved is None:
            raise NotFoundError(f"Store '{ctx.store_id}' has no registered brand pack")
        brand_pack, vertical_pack, store_spec = resolved
        key = self._store_key(ctx)
        with self._lock:
            mode = self._launchpad_mode.get(key, "new_store")
            step5_report = self._launchpad_step5.get(key)
        raw_input = self._build_launchpad_input(
            ctx,
            brand_pack,
            vertical_pack,
            store_spec,
            mode=mode,
            step5_report=step5_report,
        )
        handoff = complete_launchpad_handoff(
            raw_input,
            brand_pack=brand_pack,
            vertical_pack=vertical_pack,
        )
        if not handoff.unlocked:
            raise ConflictError(
                "开站移交已锁定，请先完成第 1–5 步全部硬门禁检查："
                + "；".join(handoff.blocking_reasons)
            )
        updated_store = repo.update_store_status(ctx, "ACTIVE")
        return {
            **handoff.model_dump(mode="json"),
            "store_status": updated_store["store_status"],
            "badge": updated_store["badge"],
            "store": updated_store,
        }

    # ------------------------------------------------------------------
    # Routines (24 standing tasks) & 48h/7d Delay Reverify
    # ------------------------------------------------------------------

    def get_routines_overview(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        *,
        tier: str | None = None,
    ) -> dict[str, Any]:
        _clock, orchestrator = self._get_store_clock_and_orchestrator(ctx)
        tier_filter = None
        if tier and tier.strip():
            try:
                tier_filter = RoutineTier(tier.strip().upper())
            except ValueError as exc:
                raise ContractRejectedError(f"Unsupported routine tier: {tier!r}") from exc

        all_routines = orchestrator.list_routines(ctx.tenant_id, ctx.store_id)
        filtered = (
            [r for r in all_routines if r.tier == tier_filter]
            if tier_filter is not None
            else list(all_routines)
        )
        counts_by_tier = {
            t.value: sum(1 for r in all_routines if r.tier == t)
            for t in RoutineTier
        }
        freshness = orchestrator.get_freshness_status(ctx.tenant_id, ctx.store_id)
        waitpoints = orchestrator.list_reverify_waitpoints(ctx.tenant_id, ctx.store_id)
        denom = repo.get_cockpit_overview(ctx)["denominator_audit"]
        allowed_l3 = sorted(repo.get_store_allowed_l3_actions(ctx))
        with self._lock:
            applied_plan = copy.deepcopy(self._onboarding_plans.get(self._store_key(ctx)))

        return {
            "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
            "total": len(all_routines),
            "enabled_count": sum(1 for r in all_routines if r.enabled),
            "paused_count": sum(1 for r in all_routines if not r.enabled),
            "counts_by_tier": counts_by_tier,
            "allowed_l3_actions": allowed_l3,
            "onboarding_plan": applied_plan,
            "routines": [r.model_dump(mode="json") for r in filtered],
            "freshness": freshness.model_dump(mode="json"),
            "reverify_waitpoints": [wp.model_dump(mode="json") for wp in waitpoints],
            "denominator_audit": denom,
        }

    def toggle_routine(
        self,
        ctx: RequestTenantStoreContext,
        routine_id: str,
        *,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        _clock, orchestrator = self._get_store_clock_and_orchestrator(ctx)
        try:
            state = orchestrator.toggle_routine(
                ctx.tenant_id,
                ctx.store_id,
                routine_id,
                enabled=enabled,
            )
        except Exception as exc:
            raise NotFoundError(f"Routine '{routine_id}' not found") from exc
        return state.model_dump(mode="json")

    def dry_run_routine(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        routine_id: str,
        *,
        sample_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        _clock, orchestrator = self._get_store_clock_and_orchestrator(ctx)
        try:
            result = orchestrator.dry_run_routine(
                ctx.tenant_id,
                ctx.store_id,
                routine_id,
                sample_payload=sample_payload,
            )
        except (KeyError, ValueError) as exc:
            raise NotFoundError(f"Routine '{routine_id}' not found or invalid sample payload: {exc}") from exc

        created_proposal = None
        if result.status == "PROPOSAL_READY" and result.proposal_payload is not None:
            payload = copy.deepcopy(result.proposal_payload)
            payload["proposal_id"] = _build_unique_proposal_id(
                repo,
                ctx,
                str(payload.get("proposal_id") or f"PROP-{routine_id}"),
            )
            created_proposal = repo.create_proposal(ctx, payload)

        return {
            **result.model_dump(mode="json"),
            "created_proposal_id": created_proposal["proposal_id"] if created_proposal else None,
            "created_proposal": created_proposal,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    def run_reverify_tick(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        *,
        advance_hours: float = 0.0,
        observations: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        clock, orchestrator = self._get_store_clock_and_orchestrator(ctx)
        if advance_hours > 0:
            clock.advance_hours(advance_hours)
        elif advance_hours < 0:
            raise ContractRejectedError("advance_hours must be >= 0")

        current_denom_dict = repo.get_cockpit_overview(ctx)["denominator_audit"]
        if not current_denom_dict:
            current_denom = build_store_denominator(ctx.tenant_id, ctx.store_id)
        else:
            current_denom = DenominatorAuditRecord.model_validate(
                {
                    "tenant_id": current_denom_dict["tenant_id"],
                    "store_id": current_denom_dict["store_id"],
                    "audit_scope": current_denom_dict["audit_scope"],
                    "baseline_count": current_denom_dict["baseline_count"],
                    "scope_excluded_count": current_denom_dict["scope_excluded_count"],
                    "true_remediated_count": current_denom_dict["true_remediated_count"],
                    "newly_introduced_count": current_denom_dict["newly_introduced_count"],
                    "current_open_count": current_denom_dict["current_open_count"],
                    "is_balanced": bool(current_denom_dict.get("is_balanced", True)),
                }
            )

        parsed_obs: dict[str, ReverifyObservation] | None = None
        if observations:
            parsed_obs = {}
            for wp_id, raw_item in observations.items():
                try:
                    parsed_obs[wp_id] = ReverifyObservation.model_validate(raw_item)
                except Exception as exc:
                    raise ContractRejectedError(f"Invalid observation for {wp_id}: {exc}") from exc

        tick = orchestrator.evaluate_due_reverify_waitpoints(
            ctx.tenant_id,
            ctx.store_id,
            current_denom,
            observations=parsed_obs,
        )

        persisted_rollback_ids: list[str] = []
        for raw_prop in tick.rollback_proposals:
            payload = copy.deepcopy(raw_prop)
            payload["proposal_id"] = _build_unique_proposal_id(
                repo,
                ctx,
                str(payload.get("proposal_id") or "PROP-RBK"),
            )
            created = repo.create_proposal(ctx, payload)
            persisted_rollback_ids.append(created["proposal_id"])

        persisted_denom = None
        if tick.settled_count > 0 or tick.credited_remediation_delta > 0:
            persisted_denom = repo.record_denominator_audit(ctx, tick.updated_denominator)

        return {
            **tick.model_dump(mode="json"),
            "persisted_rollback_proposal_ids": persisted_rollback_ids,
            "persisted_denominator_audit": persisted_denom,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    # ------------------------------------------------------------------
    # Fulfillment & Returns
    # ------------------------------------------------------------------

    def _fulfillment_inputs(
        self,
        ctx: RequestTenantStoreContext,
        brand_pack: BrandPack,
        store_spec: BrandStoreSpec,
    ) -> dict[str, Any]:
        by_store = (brand_pack.demo_fixtures.get("fulfillment_returns") or {}).get("by_store") or {}
        raw = copy.deepcopy(by_store.get(ctx.store_id) or by_store.get(brand_pack.default_store_id) or {})
        ref_time = _BASE_TIME
        shipments = []
        for sh in raw.get("shipments") or []:
            created_at = sh.get("created_at") or (
                ref_time - timedelta(hours=int(sh.get("age_hours", 24)))
            ).isoformat()
            shipments.append(
                {
                    "order_id": sh["order_id"],
                    "warehouse": sh["warehouse"],
                    "created_at": created_at,
                    "carrier_picked_at": sh.get("carrier_picked_at"),
                    "sla_hours": int(sh.get("sla_hours", 48)),
                }
            )
        return {
            "currency_code": store_spec.currency_code,
            "currency_symbol": store_spec.currency_symbol,
            "ref_time": ref_time,
            "fraud_orders": raw.get("fraud_orders") or [],
            "shipments": shipments,
            "clearance_items": raw.get("clearance_items") or [],
            "returns": raw.get("returns") or [],
        }

    def get_fulfillment_overview(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        resolved = _resolve_pack(ctx)
        if resolved is None:
            return {
                "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
                "is_empty": True,
                "fraud": None,
                "sla_breaches": None,
                "clearance": None,
                "returns": None,
                "order_actions": {},
            }

        brand_pack, _vertical_pack, store_spec = resolved
        data = self._fulfillment_inputs(ctx, brand_pack, store_spec)
        fraud = score_order_fraud_risk(
            {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "orders": data["fraud_orders"]}
        )
        sla = detect_3pl_sla_breaches(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "reference_time": data["ref_time"],
                "shipments": data["shipments"],
            }
        )
        clearance = compute_clearance_pricing(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "currency": data["currency_code"],
                "items": data["clearance_items"],
            }
        )
        returns = classify_returns_three_way(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "currency": data["currency_code"],
                "returns": data["returns"],
            }
        )
        with self._lock:
            actions = copy.deepcopy(self._order_actions.get(self._store_key(ctx), {}))
        return {
            "context": {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "brand_id": brand_pack.brand_id,
                "currency_code": data["currency_code"],
                "currency_symbol": data["currency_symbol"],
            },
            "is_empty": False,
            "fraud": fraud.model_dump(mode="json"),
            "sla_breaches": sla.model_dump(mode="json"),
            "clearance": clearance.model_dump(mode="json"),
            "returns": returns.model_dump(mode="json"),
            "order_actions": actions,
        }

    def apply_order_action(
        self,
        ctx: RequestTenantStoreContext,
        order_id: str,
        *,
        action: str,
        note: str = "",
    ) -> dict[str, Any]:
        cleaned_action = action.strip().upper() if isinstance(action, str) else ""
        if cleaned_action not in _VALID_ORDER_ACTIONS:
            raise ContractRejectedError(
                f"action must be one of {sorted(_VALID_ORDER_ACTIONS)}, got {action!r}"
            )
        normalized_oid = unquote(order_id).strip() if isinstance(order_id, str) else ""
        if normalized_oid and not normalized_oid.startswith("#") and re.fullmatch(r"[A-Za-z]{2,4}-\d+", normalized_oid):
            normalized_oid = f"#{normalized_oid}"
        overview = self.get_fulfillment_overview(ctx)
        if overview.get("is_empty"):
            raise NotFoundError(f"Order '{normalized_oid}' not found in active store context")
        valid_ids = {s["order_id"] for s in overview["fraud"]["scores"]} | {
            b["order_id"] for b in overview["sla_breaches"]["breaches"]
        }
        upper_map = {vid.upper(): vid for vid in valid_ids}
        if normalized_oid.upper() in upper_map:
            normalized_oid = upper_map[normalized_oid.upper()]
        else:
            # Generic market-prefix alias fallback (e.g., #US-98421 -> unique *-98421 in current store)
            resolved = _resolve_pack(ctx)
            market_code = resolved[2].market_code if resolved is not None else ""
            match = re.fullmatch(r"#([A-Za-z]{2,4})-(\d+)", normalized_oid)
            if match and match.group(1).upper() == market_code.upper():
                suffix = f"-{match.group(2)}"
                candidates = [vid for vid in valid_ids if vid.endswith(suffix)]
                if len(candidates) == 1:
                    normalized_oid = candidates[0]
        if normalized_oid not in valid_ids:
            raise NotFoundError(f"Order '{normalized_oid}' not found in active store context")
        record = {
            "order_id": normalized_oid,
            "action": cleaned_action,
            "note": note.strip(),
            "updated_at": _BASE_TIME.isoformat(),
        }
        with self._lock:
            self._order_actions.setdefault(self._store_key(ctx), {})[normalized_oid] = record
        return record

    def propose_clearance(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        sku: str,
    ) -> dict[str, Any]:
        overview = self.get_fulfillment_overview(ctx)
        if overview.get("is_empty"):
            raise NotFoundError(f"Clearance SKU '{sku}' not found in active store context")
        item = next(
            (p for p in overview["clearance"]["proposals"] if p["sku"] == sku),
            None,
        )
        if item is None:
            raise NotFoundError(f"Clearance SKU '{sku}' not found or not eligible for clearance")

        sym = overview["context"]["currency_symbol"]
        currency = overview["context"]["currency_code"]
        stable_num = int(hashlib.sha256(f"{ctx.store_id}:{sku}".encode("utf-8")).hexdigest()[:10], 16)
        proposal_payload = build_four_gate_proposal_payload(
            proposal_id=_build_unique_proposal_id(repo, ctx, f"PROP-CLR-{sku}"),
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            entity_gid=f"gid://shopify/Product/{stable_num}",
            title=f"保本清仓调价：{item['title']} ({sku}) -> {sym}{item['suggested_price']}",
            autonomy_level=AutonomyLevel.L2,
            dry_run_diff={
                "price": {"before": f"{sym}{item['current_price']}", "after": f"{sym}{item['suggested_price']}"},
                "breakeven_floor": {"before": "未锁定", "after": f"{sym}{item['breakeven_floor']}（向上取整保护）"},
            },
            gate_details={
                GateCode.INTAKE_COMPLIANCE: f"库龄 {item['inventory_age_days']} 天且在库 {item['on_hand_qty']} 件，符合滞销清仓条件",
                GateCode.FINANCE_BOUNDARY: f"建议清仓价 {currency} {item['suggested_price']} 不低于保本底价 {item['breakeven_floor']}",
                GateCode.SANDBOX_DIFF: "仅修改单 SKU 清仓价格草稿，未影响常规在售品",
                GateCode.E2E_READBACK: "执行前强制回读价格并留存 48h 观察快照",
            },
            evidences=[
                EvidenceRef(
                    evidence_id=f"ev-r-clr-{sku.lower()}",
                    grade=EvidenceGrade.R,
                    source="fulfillment_returns_ops/clearance_pricing",
                    summary=item["proposal_draft"]["plain_summary"],
                ),
                EvidenceRef(
                    evidence_id=f"ev-e-clr-{sku.lower()}",
                    grade=EvidenceGrade.E,
                    source="inventory_aging_audit",
                    summary=f"预计可回笼现金流 {sym}{item['recoverable_revenue']}",
                ),
            ],
            before_snapshot={"sku": sku, "price": item["current_price"]},
            after_snapshot={"sku": sku, "price": item["suggested_price"], "breakeven_floor": item["breakeven_floor"]},
            cm3_impact={"breakeven_floor": item["breakeven_floor"], "floor_protected": item["floor_protected"]},
            plain_gain_label=f"预计回笼资金 {sym}{item['recoverable_revenue']}",
            plain_before_items=[f"{sku} 当前售价 {sym}{item['current_price']}，库龄 {item['inventory_age_days']} 天"],
            plain_after_items=[f"保本清仓建议价 {sym}{item['suggested_price']}（底价保护 {sym}{item['breakeven_floor']}）"],
            created_at=_BASE_TIME,
        )
        created = repo.create_proposal(ctx, proposal_payload)
        return {
            "status": "PROPOSAL_CREATED",
            "sku": sku,
            "clearance_item": item,
            "proposal_id": created["proposal_id"],
            "proposal": created,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    def route_return_category(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        category: str,
    ) -> dict[str, Any]:
        cleaned = category.strip().upper()
        if cleaned not in _VALID_RETURN_CATEGORIES:
            raise NotFoundError(f"Unknown return category '{category}'")
        overview = self.get_fulfillment_overview(ctx)
        if overview.get("is_empty"):
            raise NotFoundError(f"Return category '{cleaned}' has no records in active store context")
        bucket = next((b for b in overview["returns"]["buckets"] if b["category"] == cleaned), None)
        if bucket is None:
            raise NotFoundError(f"Return category '{cleaned}' not found")

        resolved = _resolve_pack(ctx)
        hero_sku = (
            str((resolved[0].demo_fixtures.get("strategy_media") or {}).get("hero_sku") or "SKU-HERO")
            if resolved is not None
            else "SKU-HERO"
        )
        sym = overview["context"]["currency_symbol"]
        created_proposal = None
        if cleaned == "BUYER_MISUNDERSTANDING":
            skus = ", ".join(bucket["action_payload"]["affected_skus"]) or hero_sku
            proposal_payload = build_four_gate_proposal_payload(
                proposal_id=_build_unique_proposal_id(repo, ctx, f"PROP-RET-{ctx.store_id.split('_')[-1].upper()}"),
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                entity_gid=f"gid://shopify/Product/{int(hashlib.sha256(skus.encode()).hexdigest()[:10], 16)}",
                title=f"退货误解分流改稿：{skus} 首屏补充规格与使用指引",
                autonomy_level=AutonomyLevel.L2,
                dry_run_diff={
                    "pdp_guidance_notice": {
                        "before": "缺少显性规格对照与首次使用提示",
                        "after": "首屏增加规格引导、适配对照卡与常见误解操作提示",
                    }
                },
                gate_details={
                    GateCode.INTAKE_COMPLIANCE: "仅补充规格与使用提醒，不涉及夸大或违禁宣称",
                    GateCode.FINANCE_BOUNDARY: f"对应退款损失 {sym}{bucket['refund_total']}，改善后预计显著降低误解退货",
                    GateCode.SANDBOX_DIFF: "详情页局部改稿，保留回滚原样快照",
                    GateCode.E2E_READBACK: "上线后自动挂入 7d 退货率延迟复核",
                },
                evidences=[
                    EvidenceRef(
                        evidence_id=f"ev-r-ret-{cleaned.lower()}",
                        grade=EvidenceGrade.R,
                        source="fulfillment_returns_ops/classify_returns",
                        summary=f"识别买家预期误解退货 {bucket['count']} 笔（占比 {bucket['share_pct']}%）",
                    ),
                    EvidenceRef(
                        evidence_id=f"ev-e-ret-{cleaned.lower()}",
                        grade=EvidenceGrade.E,
                        source="return_reason_samples",
                        summary="；".join(bucket["sample_reasons"]) or "规格或使用说明误解",
                    ),
                ],
                before_snapshot={"return_category": cleaned, "pdp_guidance": "missing"},
                after_snapshot={"return_category": cleaned, "pdp_guidance": "added_guidance_and_faq"},
                cm3_impact={"refund_total": bucket["refund_total"], "count": bucket["count"]},
                plain_gain_label=f"关联误解退货 {bucket['count']} 笔（退款 {sym}{bucket['refund_total']}）",
                plain_before_items=list(bucket["sample_reasons"]) or ["买家误解商品规格或用法"],
                plain_after_items=["首屏补齐规格与首次使用对照卡，避免误解退货"],
                created_at=_BASE_TIME,
            )
            created_proposal = repo.create_proposal(ctx, proposal_payload)

        return {
            "category": cleaned,
            "action_type": bucket["action_type"],
            "bucket": bucket,
            "proposal_id": created_proposal["proposal_id"] if created_proposal else None,
            "proposal": created_proposal,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    # ------------------------------------------------------------------
    # Retention & Subscription Cohorts
    # ------------------------------------------------------------------

    def get_retention_overview(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        resolved = _resolve_pack(ctx)
        if resolved is None:
            return {
                "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
                "is_empty": True,
                "cohorts": None,
                "flows_audit": None,
            }
        brand_pack, vertical_pack, store_spec = resolved
        currency_code = store_spec.currency_code
        currency_symbol = store_spec.currency_symbol
        by_store = (brand_pack.demo_fixtures.get("retention") or {}).get("by_store") or {}
        rtn_fix = copy.deepcopy(by_store.get(ctx.store_id) or by_store.get(brand_pack.default_store_id) or {})
        ref = _BASE_TIME

        customers: list[dict[str, Any]] = []
        for idx, raw_cust in enumerate(rtn_fix.get("customers") or [], start=1):
            days_ago = int(raw_cust.get("days_ago", 30))
            item = {
                "customer_id": str(raw_cust.get("customer_id") or f"{ctx.store_id}-C{idx:02d}"),
                "last_purchase_at": (ref - timedelta(days=days_ago)).isoformat(),
                "primary_product_category": str(raw_cust.get("primary_product_category") or "CORE_PRODUCT"),
                "lifecycle_stage": str(raw_cust.get("lifecycle_stage") or "ACTIVE"),
                "is_subscriber": bool(raw_cust.get("is_subscriber", False)),
                "consecutive_skipped_deliveries": int(raw_cust.get("consecutive_skipped_deliveries", 0)),
                "estimated_recall_value": str(raw_cust.get("estimated_recall_value", "30.00")),
            }
            if "opt_out" in raw_cust:
                item["opt_out"] = bool(raw_cust["opt_out"])
            if "weaned_opt_out" in raw_cust:
                item["weaned_opt_out"] = bool(raw_cust["weaned_opt_out"])
            customers.append(item)

        cohorts = segment_lifecycle_cohorts(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "currency": currency_code,
                "reference_time": ref,
                "customers": customers,
            },
            vertical_pack=vertical_pack,
            brand_pack=brand_pack,
        )
        flows = audit_retention_flows_and_upsell(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "currency": currency_code,
                "flows": copy.deepcopy(rtn_fix.get("flows") or []),
                "cart_upsell": copy.deepcopy(
                    rtn_fix.get("cart_upsell")
                    or {
                        "eligible_orders": 500,
                        "upsell_attached_orders": 90,
                        "baseline_aov": "100.00",
                        "upsell_aov": "115.00",
                        "target_attach_rate_pct": "18.0",
                    }
                ),
            },
            vertical_pack=vertical_pack,
            brand_pack=brand_pack,
        )
        return {
            "context": {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "brand_id": brand_pack.brand_id,
                "currency_code": currency_code,
                "currency_symbol": currency_symbol,
                "opt_out_label": str(rtn_fix.get("opt_out_label") or "已退订"),
            },
            "is_empty": False,
            "cohorts": cohorts.model_dump(mode="json"),
            "flows_audit": flows.model_dump(mode="json"),
        }

    def create_retention_action_proposal(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        *,
        action_key: str,
        title: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        cleaned_key = action_key.strip()
        if not cleaned_key:
            raise ContractRejectedError("action_key must be non-blank")
        overview = self.get_retention_overview(ctx)
        if overview.get("is_empty"):
            raise NotFoundError(f"Retention action '{cleaned_key}' not available in active store context")

        resolved = _resolve_pack(ctx)
        floor_pct = resolved[0].cm3_floor_pct if resolved is not None else Decimal("28.0")
        sym = overview["context"]["currency_symbol"]
        opt_out_label = str(overview["context"].get("opt_out_label") or "已退订")
        resolved_title = (title or f"复购留存动作：{cleaned_key}（自动排除{opt_out_label}客户）").strip()
        proposal_payload = build_four_gate_proposal_payload(
            proposal_id=_build_unique_proposal_id(repo, ctx, f"PROP-RTN-{uuid.uuid4().hex[:6].upper()}"),
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            entity_gid="gid://shopify/MarketingEvent/9400000001",
            title=resolved_title,
            autonomy_level=AutonomyLevel.L2,
            dry_run_diff={
                "retention_action": {"before": "IDLE", "after": cleaned_key},
                "opt_out_guard": {"before": "ACTIVE", "after": "EXCLUDED_STRICT"},
            },
            gate_details={
                GateCode.INTAKE_COMPLIANCE: f"已强制排除 opt_out=True 客户，避免打扰{opt_out_label}用户",
                GateCode.FINANCE_BOUNDARY: f"预估召回与加购收益守住 {floor_pct:.1f}% 真实净利底线（币种 {sym}）",
                GateCode.SANDBOX_DIFF: "仅创建待审批邮件流/加购动作草案，未直接群发",
                GateCode.E2E_READBACK: "批准后挂入 7d 复购效果与退订率监测",
            },
            evidences=[
                EvidenceRef(
                    evidence_id=f"ev-r-rtn-{uuid.uuid4().hex[:6]}",
                    grade=EvidenceGrade.R,
                    source="retention_sub_ops/segment_lifecycle_cohorts",
                    summary=f"目标动作 {cleaned_key} 已通过{opt_out_label}排除规则核验",
                ),
                EvidenceRef(
                    evidence_id=f"ev-e-rtn-{uuid.uuid4().hex[:6]}",
                    grade=EvidenceGrade.E,
                    source="retention_flows_audit",
                    summary=note.strip() or f"当前预期召回总值 {sym}{overview['cohorts']['total_cohort_recall_revenue']}",
                ),
            ],
            before_snapshot={"action_key": cleaned_key, "enabled": False},
            after_snapshot={"action_key": cleaned_key, "enabled": True, "opt_out_excluded": True},
            cm3_impact={"estimated_revenue": overview["cohorts"]["total_cohort_recall_revenue"]},
            plain_gain_label=f"预估召回收入 {sym}{overview['cohorts']['total_cohort_recall_revenue']}",
            plain_before_items=[f"复购动作 {cleaned_key} 尚未提交上线"],
            plain_after_items=[f"排除{opt_out_label}客户后按分群触达，上线后盯盘 7 天"],
            created_at=_BASE_TIME,
        )
        created = repo.create_proposal(ctx, proposal_payload)
        return {
            "status": "PROPOSAL_CREATED",
            "action_key": cleaned_key,
            "proposal_id": created["proposal_id"],
            "proposal": created,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    # ------------------------------------------------------------------
    # Governance, Field Exceptions, Source Sync & SOP Search
    # ------------------------------------------------------------------

    def get_governance_overview(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        _clock, orchestrator = self._get_store_clock_and_orchestrator(ctx)
        freshness = orchestrator.get_freshness_status(ctx.tenant_id, ctx.store_id)
        exceptions = repo.list_field_exceptions(ctx)
        denom = repo.get_cockpit_overview(ctx)["denominator_audit"]
        resolved = _resolve_pack(ctx)
        brand_pack = resolved[0] if resolved is not None else None
        vertical_id = resolved[1].vertical_id if resolved is not None else None
        inventory = _cached_sop_inventory(vertical_id)
        return {
            "context": {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "brand_id": brand_pack.brand_id if brand_pack is not None else ctx.brand_id,
            },
            "exceptions": exceptions,
            "freshness": freshness.model_dump(mode="json"),
            "denominator_audit": denom,
            "g1_g11_matrix": build_g1_g11_matrix(brand_pack=brand_pack),
            "sop_summary": {
                "node_count": inventory.node_count,
                "loop_count": inventory.loop_count,
                "total_sop_items": inventory.total_sop_items,
                "total_markdown_files": inventory.total_markdown_files,
                "coverage_pct": float(inventory.coverage_pct),
                "basis_summary": inventory.basis_summary.model_dump(mode="json"),
                "groups": list(VALID_SOP_GROUPS),
                "read_only": True,
            },
        }

    def create_governance_exception(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return repo.create_field_exception(ctx, payload)

    def sync_governance_sources(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        _clock, orchestrator = self._get_store_clock_and_orchestrator(ctx)
        return orchestrator.sync_all_sources(ctx.tenant_id, ctx.store_id).model_dump(mode="json")

    def search_governance_sop(
        self,
        ctx: RequestTenantStoreContext | None = None,
        *,
        q: str = "",
        group: str | None = None,
    ) -> dict[str, Any]:
        vertical_id: str | None = None
        if ctx is not None:
            resolved = _resolve_pack(ctx)
            if resolved is not None:
                vertical_id = resolved[1].vertical_id
        inventory = _cached_sop_inventory(vertical_id)
        normalized_group = group.strip() if isinstance(group, str) and group.strip() else None
        if normalized_group is not None and normalized_group not in VALID_SOP_GROUPS:
            raise ContractRejectedError(
                f"group must be one of {list(VALID_SOP_GROUPS)}, got {group!r}"
            )
        result = search_sop_and_compliance_basis(
            inventory,
            query=q.strip(),
            group=normalized_group,
        )
        items_dump = [
            item.model_dump(mode="json") if hasattr(item, "model_dump") else item
            for item in result["items"]
        ]
        basis_cards_dump = [
            card.model_dump(mode="json") if hasattr(card, "model_dump") else card
            for card in result.get("featured_basis_cards", ())
        ]
        basis_summary = result.get("basis_summary")
        basis_summary_dump = (
            basis_summary.model_dump(mode="json")
            if hasattr(basis_summary, "model_dump")
            else (basis_summary or inventory.basis_summary.model_dump(mode="json"))
        )
        return {
            **{k: v for k, v in result.items() if k not in ("items", "featured_basis_cards", "basis_summary")},
            "items": items_dump,
            "total_items": len(items_dump),
            "inventory_total_sop_items": inventory.total_sop_items,
            "node_count": inventory.node_count,
            "loop_count": inventory.loop_count,
            "total_markdown_files": inventory.total_markdown_files,
            "coverage_pct": float(inventory.coverage_pct),
            "basis_summary": basis_summary_dump,
            "featured_basis_cards": basis_cards_dump,
            "groups": list(VALID_SOP_GROUPS),
            "read_only": True,
        }


__all__ = ["LifecycleService"]
