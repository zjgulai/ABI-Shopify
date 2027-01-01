"""Wave 10 商业盲区与 Day-1 离线冷启动控制面服务（PackRegistry 驱动，零品牌硬编码）。"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import sys
import threading
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from schemas.contracts import AutonomyLevel, EvidenceGrade, EvidenceRef, GateCode
from schemas.contracts.packs import BrandPack, BrandStoreSpec, VerticalPack

from .context import RequestTenantStoreContext
from .repository import ControlPlaneRepository


def _ensure_wave10_paths() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    for sub in ("", "packages/operators", "packages/orchestrator", "packages/connectors"):
        cand = (repo_root / sub) if sub else repo_root
        if cand.exists() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))


_ensure_wave10_paths()

from connectors.csv_cold_start import run_csv_cold_start_diagnosis  # noqa: E402
from orchestrator import build_four_gate_proposal_payload  # noqa: E402
from packages.operators.base import ContractViolationError  # noqa: E402
from packages.operators.finance_ops import evaluate_creator_unit_economics  # noqa: E402
from packages.operators.fulfillment_returns_ops import (  # noqa: E402
    audit_unfulfilled_addresses,
    build_chargeback_defense_pack,
    compute_landed_cost_and_po,
    verify_multi_carton_bom,
)
from packages.operators.growth_inv_ops import detect_leaked_discount_codes  # noqa: E402
from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402
from packages.operators.visual_theme_ops import build_aeo_product_entity, evaluate_ab_experiment  # noqa: E402

_CENT = Decimal("0.01")
_MARKET_LOCALES: dict[str, dict[str, str]] = {
    "US": {"country": "US", "province": "CA", "city": "San Francisco", "good_zip": "94107", "bad_province": "NY", "bad_zip": "90210", "street_ok": "548 Market St Suite 410", "street_apt": "720 Harbor Plaza Apartments", "street_pob": "PO Box 8842"},
    "EU": {"country": "DE", "province": "BE", "city": "Berlin", "good_zip": "10115", "bad_province": "BE", "bad_zip": "ABC12", "street_ok": "Friedrichstrasse 112", "street_apt": "Torstrasse 45 Apartments", "street_pob": "PO Box 4021"},
    "UK": {"country": "GB", "province": "LDN", "city": "London", "good_zip": "SW1A 1AA", "bad_province": "LDN", "bad_zip": "99999", "street_ok": "24 Baker Street Flat 4", "street_apt": "88 Regent Tower Residences", "street_pob": "PO Box 3190"},
    "CA": {"country": "CA", "province": "ON", "city": "Toronto", "good_zip": "M5V 2T6", "bad_province": "ON", "bad_zip": "V6B 1A1", "street_ok": "120 King St W Unit 900", "street_apt": "410 Bayview Plaza Tower", "street_pob": "PO Box 5501"},
}


def _money(val: Decimal) -> Decimal:
    return val.quantize(_CENT, rounding=ROUND_HALF_UP)


def _scale(usd: Decimal | str | float, fx: Decimal) -> Decimal:
    return _money(Decimal(str(usd)) * fx)


def _fmt_money(amount: Decimal | str | float, symbol: str) -> str:
    dec = _money(Decimal(str(amount)))
    return f"-{symbol}{abs(dec):,.2f}" if dec < Decimal("0") else f"{symbol}{dec:,.2f}"


def _stable_gid_num(seed: str) -> int:
    return int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10], 16)


def _csv_from_rows(headers: list[str], rows: list[list[Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue()


def _resolve_active_pack(ctx: RequestTenantStoreContext) -> tuple[BrandPack, VerticalPack, BrandStoreSpec]:
    reg = get_default_pack_registry()
    found = reg.resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
    if found is not None:
        return found
    if ctx.brand_id:
        bp = reg.get_brand_pack(ctx.brand_id)
        return bp, reg.get_vertical_pack(bp.vertical_id), bp.store_by_id(ctx.store_id) or bp.stores[0]
    bp = reg.list_brand_packs()[0]
    return bp, reg.get_vertical_pack(bp.vertical_id), bp.stores[0]


def _role_skus(bp: BrandPack) -> tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]:
    sm = bp.demo_fixtures.get("strategy_media") or {}
    parts = [p for p in str(sm.get("hero_sku") or "").split("-") if p]
    if len(parts) >= 2 and parts[0].upper() == "SKU":
        pref = parts[1].upper()
    else:
        slug_parts = [p for p in re.split(r"[^a-zA-Z0-9]+", bp.brand_id) if p]
        pref = (slug_parts[0][:2] if slug_parts else "BR").upper()
    roles = {str(r["role"]).upper(): r for r in (sm.get("sku_roles") or ()) if isinstance(r, dict) and r.get("role")}
    main = roles.get("MAIN") or {"sku": f"SKU-{pref}-01", "title": f"{bp.short_brand_name} Core Unit", "target_price": "159.00", "unit_cogs": "48.00"}
    acc = roles.get("ACCESSORY") or {"sku": f"SKU-{pref}-ACC", "title": f"{bp.short_brand_name} Refill Kit", "target_price": "39.00", "unit_cogs": "10.00"}
    bnd = roles.get("BUNDLE") or {"sku": f"SKU-{pref}-BND", "title": f"{bp.short_brand_name} Value Bundle", "target_price": "229.00", "unit_cogs": "78.00"}
    return pref, main, acc, bnd


def _store_fixture_list(bp: BrandPack, section: str, key: str, store_id: str) -> list[dict[str, Any]]:
    by_store = (bp.demo_fixtures.get(section) or {}).get(key) or {}
    raw = by_store.get(store_id) or next(iter(by_store.values()), [])
    return [dict(item) for item in raw if isinstance(item, dict)]


def _context_payload(ctx: RequestTenantStoreContext, bp: BrandPack, vp: VerticalPack, store: BrandStoreSpec) -> dict[str, Any]:
    return {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id,
        "brand_name": bp.brand_name, "vertical_id": vp.vertical_id,
        "currency_code": store.currency_code, "currency_symbol": store.currency_symbol, "market_code": store.market_code,
    }


def _pending_counts(repo: ControlPlaneRepository, ctx: RequestTenantStoreContext) -> tuple[int, int]:
    all_pending = repo.list_proposals(ctx, status="WAITING_APPROVAL")
    return len(all_pending), sum(1 for item in all_pending if item.get("autonomy_level") == "L2")


def _create_l2_proposal(
    ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, store: BrandStoreSpec, *,
    prefix: str, entity_type: str, entity_key: str, title: str, dry_run_diff: Mapping[str, Any],
    gates: tuple[str, str, str, str], r_src: str, r_sum: str, e_src: str, e_sum: str,
    before_snapshot: Mapping[str, Any], after_snapshot: Mapping[str, Any], cm3_impact: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    pid = f"PROP-{prefix}-{uuid.uuid4().hex[:6].upper()}"
    payload = build_four_gate_proposal_payload(
        tenant_id=ctx.tenant_id, store_id=store.store_id,
        entity_gid=f"gid://shopify/{entity_type}/{_stable_gid_num(f'{store.store_id}:{entity_key}')}",
        title=title, autonomy_level=AutonomyLevel.L2, dry_run_diff=dry_run_diff,
        gate_details={
            GateCode.INTAKE_COMPLIANCE: gates[0], GateCode.FINANCE_BOUNDARY: gates[1],
            GateCode.SANDBOX_DIFF: gates[2], GateCode.E2E_READBACK: gates[3],
        },
        evidences=[
            EvidenceRef(evidence_id=f"ev-r-{pid.lower()}", grade=EvidenceGrade.R, source=r_src, summary=r_sum),
            EvidenceRef(evidence_id=f"ev-e-{pid.lower()}", grade=EvidenceGrade.E, source=e_src, summary=e_sum),
        ],
        before_snapshot=before_snapshot, after_snapshot=after_snapshot,
        cm3_impact=cm3_impact, proposal_id=pid, created_at=datetime.now(timezone.utc),
    )
    return repo.create_proposal(ctx, payload)


def build_brand_sample_csvs(bp: BrandPack, vp: VerticalPack, store: BrandStoreSpec) -> dict[str, str]:
    """基于当前 BrandPack/VerticalPack 动态合成多行订单、商品、广告与评价样例 CSV。"""
    fx, cur = store.fx_rate_decimal, store.currency_code
    pref, main, acc, bnd = _role_skus(bp)
    p_main, p_acc, p_bnd = _scale(main.get("target_price", "159"), fx), _scale(acc.get("target_price", "39"), fx), _scale(bnd.get("target_price", "229"), fx)
    s1, s2, s3 = _money(p_main + p_acc), _money(p_bnd + p_acc), _money(p_main + p_acc)
    d1, d2, d3 = _money(s1 * Decimal("0.25")), _money(s2 * Decimal("0.25")), _money(s3 * Decimal("0.35"))
    vip_code, staff_code = f"{pref}-VIP25", f"{pref}-STAFF35"

    orders_csv = _csv_from_rows(
        ["Name", "Subtotal", "Shipping", "Taxes", "Total", "Discount Code", "Discount Amount", "Refunded Amount", "Financial Status", "Email", "Customer Segment", "Is New Customer", "Created At", "Currency", "Lineitem SKU", "Lineitem Name", "Lineitem quantity", "Lineitem price"],
        [
            [f"#{pref}-1001", f"{s1:.2f}", "0.00", "0.00", f"{_money(s1 - d1):.2f}", vip_code, f"{d1:.2f}", "0.00", "paid", "buyer1@example.test", "GENERAL", "true", "2026-12-29T10:15:00Z", cur, main["sku"], main["title"], 1, f"{p_main:.2f}"],
            [f"#{pref}-1001", f"{s1:.2f}", "0.00", "0.00", f"{_money(s1 - d1):.2f}", vip_code, f"{d1:.2f}", "0.00", "paid", "buyer1@example.test", "GENERAL", "true", "2026-12-29T10:15:00Z", cur, acc["sku"], acc["title"], 1, f"{p_acc:.2f}"],
            [f"#{pref}-1002", f"{s2:.2f}", "0.00", "0.00", f"{_money(s2 - d2):.2f}", vip_code, f"{d2:.2f}", "0.00", "paid", "buyer2@example.test", "GENERAL", "false", "2026-12-29T10:28:00Z", cur, bnd["sku"], bnd["title"], 1, f"{p_bnd:.2f}"],
            [f"#{pref}-1002", f"{s2:.2f}", "0.00", "0.00", f"{_money(s2 - d2):.2f}", vip_code, f"{d2:.2f}", "0.00", "paid", "buyer2@example.test", "GENERAL", "false", "2026-12-29T10:28:00Z", cur, acc["sku"], acc["title"], 1, f"{p_acc:.2f}"],
            [f"#{pref}-1003", f"{s3:.2f}", "0.00", "0.00", f"{_money(s3 - d3):.2f}", staff_code, f"{d3:.2f}", "0.00", "paid", "buyer3@example.test", "GENERAL", "false", "2026-12-29T11:05:00Z", cur, main["sku"], main["title"], 1, f"{p_main:.2f}"],
            [f"#{pref}-1003", f"{s3:.2f}", "0.00", "0.00", f"{_money(s3 - d3):.2f}", staff_code, f"{d3:.2f}", "0.00", "paid", "buyer3@example.test", "GENERAL", "false", "2026-12-29T11:05:00Z", cur, acc["sku"], acc["title"], 1, f"{p_acc:.2f}"],
        ],
    )

    market = store.market_code if store.market_code in vp.compliance_profile.market_required_certs else "US"
    req_certs = vp.compliance_profile.market_required_certs.get(market, ("CE",))
    spec_str = ";".join(f"{k}={'true' if k.endswith('_free') else 'verified'}" for k in vp.compliance_profile.required_specs)
    products_csv = _csv_from_rows(
        ["Handle", "Title", "Variant SKU", "Variant Price", "Variant Inventory Qty", "Type", "Body (HTML)", "Target Markets", "Certifications", "Specs"],
        [
            [f"{bp.brand_id}-main", f"{bp.short_brand_name} {main['title']}", main["sku"], f"{p_main:.2f}", 120, vp.short_label, f"{bp.short_brand_name} verified specification sheet.", market, ";".join(req_certs), spec_str],
            [f"{bp.brand_id}-draft", f"{bp.short_brand_name} {bnd['title']} Draft", bnd["sku"], f"{p_bnd:.2f}", 18, vp.short_label, f"Draft listing with unverified claim: {vp.compliance_profile.forbidden_claim_terms[0]}.", market, "", ""],
        ],
    )

    campaigns = _store_fixture_list(bp, "growth_voc", "campaigns_by_store", store.store_id)
    ad_rows = [
        [c.get("campaign_id", f"CMP-{pref}-{i}"), c.get("channel", "Meta"), c.get("campaign_name", f"{bp.short_brand_name} Group {i}"), c.get("sku", main["sku"]), f"{_scale(c.get('spend_7d_usd', 3200), fx):.2f}", c.get("platform_roas", 3.1), c.get("real_net_margin_ratio", 0.22), c.get("inventory_days", 2.0), c.get("stock_units", 35)]
        for i, c in enumerate(campaigns[:3], start=1)
    ] or [[f"CMP-{pref}-01", "Meta", f"{bp.short_brand_name} Core Group", main["sku"], f"{_scale(4200, fx):.2f}", 3.0, 0.19, 0.0, 0]]
    ads_csv = _csv_from_rows(["Campaign ID", "Channel", "Campaign Name", "SKU", "Spend", "ROAS", "Real Net Margin Ratio", "Inventory Days", "Stock Units"], ad_rows)

    vocs = _store_fixture_list(bp, "growth_voc", "voc_clusters_by_store", store.store_id)
    rev_rows = [
        [f"REV-{pref}-{i}{j}", cl.get("sku", main["sku"]), cl.get("product_name", main["title"]), 2, str(q), cl.get("category", "misunderstanding"), cl.get("issue_phrase", "使用说明前置提示不足")]
        for i, cl in enumerate(vocs[:2], start=1)
        for j, q in enumerate((cl.get("sample_quotes") or [cl.get("root_cause_plain") or "Expected clearer setup manual"])[:2], start=1)
    ] or [[f"REV-{pref}-01", main["sku"], main["title"], 2, "Expected clearer setup manual before first use", "misunderstanding", "首屏使用指引不清晰"]]
    reviews_csv = _csv_from_rows(["Review ID", "SKU", "Product Name", "Rating", "Review Text", "Category", "Issue Phrase"], rev_rows)
    return {"orders_csv": orders_csv, "products_csv": products_csv, "ads_csv": ads_csv, "reviews_csv": reviews_csv}


def build_brand_leaked_discount_input(ctx: RequestTenantStoreContext, bp: BrandPack, store: BrandStoreSpec) -> dict[str, Any]:
    """动态构造当前店铺的私密折扣码泄露审计输入。"""
    fx, cur = store.fx_rate_decimal, store.currency_code
    pref, main, _, _ = _role_skus(bp)
    sub = _scale(main.get("target_price", "160.00"), fx)
    vip, staff, clean = f"{pref}-VIP25", f"{pref}-STAFF35", f"{pref}-FIRST10"
    d_vip, d_staff, d_clean = str(_money(sub * Decimal("0.25"))), str(_money(sub * Decimal("0.35"))), str(_money(sub * Decimal("0.10")))
    return {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id, "currency": cur,
        "policies": [
            {"code": vip, "scope_type": "VIP_ONLY", "expected_segment": "VIP", "daily_usage_cap": 3, "max_discount_pct": "20.0"},
            {"code": staff, "scope_type": "INTERNAL_STAFF", "expected_segment": "STAFF", "daily_usage_cap": 2, "max_discount_pct": "25.0"},
            {"code": clean, "scope_type": "FIRST_ORDER", "expected_segment": "NEW_CUSTOMER", "daily_usage_cap": 15, "max_discount_pct": "10.0"},
        ],
        "redemptions": [
            {"order_id": f"#{pref}-D101", "code": vip, "customer_id": "C-101", "is_new_customer": True, "customer_segment": "GENERAL", "order_subtotal": str(sub), "discount_amount": d_vip, "redeemed_at_hour": "2026-12-29T10"},
            {"order_id": f"#{pref}-D102", "code": vip, "customer_id": "C-102", "is_new_customer": False, "customer_segment": "GENERAL", "order_subtotal": str(sub), "discount_amount": d_vip, "redeemed_at_hour": "2026-12-29T10"},
            {"order_id": f"#{pref}-D103", "code": vip, "customer_id": "C-103", "is_new_customer": False, "customer_segment": "GENERAL", "order_subtotal": str(sub), "discount_amount": d_vip, "redeemed_at_hour": "2026-12-29T10"},
            {"order_id": f"#{pref}-D104", "code": vip, "customer_id": "C-104", "is_new_customer": False, "customer_segment": "GENERAL", "order_subtotal": str(sub), "discount_amount": d_vip, "redeemed_at_hour": "2026-12-29T11"},
            {"order_id": f"#{pref}-D105", "code": vip, "customer_id": "C-105", "is_new_customer": False, "customer_segment": "VIP", "order_subtotal": str(sub), "discount_amount": str(_money(sub * Decimal("0.20"))), "redeemed_at_hour": "2026-12-29T11"},
            {"order_id": f"#{pref}-D201", "code": staff, "customer_id": "C-201", "is_new_customer": False, "customer_segment": "GENERAL", "order_subtotal": str(sub), "discount_amount": d_staff, "redeemed_at_hour": "2026-12-29T12"},
            {"order_id": f"#{pref}-D202", "code": staff, "customer_id": "C-202", "is_new_customer": False, "customer_segment": "GENERAL", "order_subtotal": str(sub), "discount_amount": d_staff, "redeemed_at_hour": "2026-12-29T12"},
            {"order_id": f"#{pref}-D203", "code": staff, "customer_id": "C-203", "is_new_customer": False, "customer_segment": "GENERAL", "order_subtotal": str(sub), "discount_amount": d_staff, "redeemed_at_hour": "2026-12-29T12"},
            {"order_id": f"#{pref}-D301", "code": clean, "customer_id": "C-301", "is_new_customer": True, "customer_segment": "NEW_CUSTOMER", "order_subtotal": str(sub), "discount_amount": d_clean, "redeemed_at_hour": "2026-12-29T13"},
        ],
    }


def build_brand_creator_economics_input(ctx: RequestTenantStoreContext, bp: BrandPack, store: BrandStoreSpec) -> dict[str, Any]:
    """动态构造当前品牌/站点的达人全口径单位经济样本（涵盖扩量、重谈、止损三态）。"""
    fx, cur = store.fx_rate_decimal, store.currency_code
    pref, _, _, _ = _role_skus(bp)
    slug = store.slug.replace("-", "_")
    t1 = str(_scale(5000, fx))
    tiers = [{"min_net_revenue": "0", "max_net_revenue": t1, "rate": "0.10"}, {"min_net_revenue": t1, "max_net_revenue": None, "rate": "0.15"}]
    return {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id, "currency": cur,
        "creators": [
            {"creator_id": f"CR-{pref}-001", "creator_handle": f"@{slug}_lab_picks", "channel": "YouTube", "attributed_gross_revenue": str(_scale(14800, fx)), "refunded_revenue": str(_scale(600, fx)), "product_cogs": str(_scale(4100, fx)), "fulfillment_shipping_cost": str(_scale(1200, fx)), "seeding_product_cogs": str(_scale(180, fx)), "seeding_shipping_cost": str(_scale(45, fx)), "flat_retainer_fee": str(_scale(500, fx)), "commission_tiers": tiers, "commission_clawback_on_refund": True},
            {"creator_id": f"CR-{pref}-002", "creator_handle": f"@{slug}_daily_home", "channel": "TikTok", "attributed_gross_revenue": str(_scale(9200, fx)), "refunded_revenue": str(_scale(900, fx)), "product_cogs": str(_scale(2950, fx)), "fulfillment_shipping_cost": str(_scale(920, fx)), "seeding_product_cogs": str(_scale(420, fx)), "seeding_shipping_cost": str(_scale(110, fx)), "flat_retainer_fee": str(_scale(1200, fx)), "commission_tiers": tiers, "commission_clawback_on_refund": True},
            {"creator_id": f"CR-{pref}-003", "creator_handle": f"@{slug}_unbox_vip", "channel": "Instagram", "attributed_gross_revenue": str(_scale(4600, fx)), "refunded_revenue": str(_scale(1400, fx)), "product_cogs": str(_scale(1350, fx)), "fulfillment_shipping_cost": str(_scale(480, fx)), "seeding_product_cogs": str(_scale(540, fx)), "seeding_shipping_cost": str(_scale(160, fx)), "flat_retainer_fee": str(_scale(1500, fx)), "commission_tiers": tiers, "commission_clawback_on_refund": False},
        ],
    }


def build_brand_supply_po_input(ctx: RequestTenantStoreContext, bp: BrandPack, store: BrandStoreSpec) -> dict[str, Any]:
    """动态构造当前店铺 SKU 的到岸成本与起订量补货计划输入。"""
    fx, cur = store.fx_rate_decimal, store.currency_code
    _, main, acc, bnd = _role_skus(bp)
    fob_m = _scale(Decimal(str(main.get("unit_cogs", "48"))) * Decimal("0.72"), fx)
    fob_a = _scale(Decimal(str(acc.get("unit_cogs", "10"))) * Decimal("0.75"), fx)
    fob_b = _scale(Decimal(str(bnd.get("unit_cogs", "78"))) * Decimal("0.74"), fx)
    return {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id, "currency": cur,
        "items": [
            {"sku": str(main["sku"]), "title": str(main["title"]), "fob_unit_cost": str(fob_m), "freight_mode": "AIR", "freight_unit_cost": str(_scale(11.50, fx)), "tariff_rate": "0.12", "insurance_unit_cost": str(_scale(0.85, fx)), "historical_landed_cost": str(_money(fob_m * Decimal("1.14"))), "on_hand_qty": 95, "in_transit_qty": 60, "weighted_daily_sales": "14.5", "lead_time_days": 22, "safety_stock_days": 10, "moq": 200, "cost_surge_warn_pct": "8.0"},
            {"sku": str(acc["sku"]), "title": str(acc["title"]), "fob_unit_cost": str(fob_a), "freight_mode": "SEA", "freight_unit_cost": str(_scale(1.40, fx)), "tariff_rate": "0.08", "insurance_unit_cost": str(_scale(0.15, fx)), "historical_landed_cost": str(_money(fob_a * Decimal("1.18"))), "on_hand_qty": 180, "in_transit_qty": 120, "weighted_daily_sales": "24.0", "lead_time_days": 25, "safety_stock_days": 10, "moq": 500, "cost_surge_warn_pct": "8.0"},
            {"sku": str(bnd["sku"]), "title": str(bnd["title"]), "fob_unit_cost": str(fob_b), "freight_mode": "SEA", "freight_unit_cost": str(_scale(7.20, fx)), "tariff_rate": "0.08", "insurance_unit_cost": str(_scale(0.95, fx)), "historical_landed_cost": str(_money(fob_b * Decimal("1.16"))), "on_hand_qty": 460, "in_transit_qty": 240, "weighted_daily_sales": "8.0", "lead_time_days": 25, "safety_stock_days": 10, "moq": 100, "cost_surge_warn_pct": "8.0"},
        ],
    }


def build_brand_bom_and_address_inputs(ctx: RequestTenantStoreContext, bp: BrandPack, store: BrandStoreSpec) -> tuple[dict[str, Any], dict[str, Any]]:
    """动态构造当前店铺的多箱套装齐套核验与发货前地址扫描输入。"""
    pref, main, acc, bnd = _role_skus(bp)
    loc = _MARKET_LOCALES.get(store.market_code, _MARKET_LOCALES["US"])
    bom_in = {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id,
        "bom_specs": [{"bundle_sku": str(bnd["sku"]), "bundle_title": str(bnd["title"]), "components": [
            {"carton_code": "BOX-1-MAIN", "component_sku": str(main["sku"]), "required_qty_per_bundle": 1},
            {"carton_code": "BOX-2-KIT", "component_sku": str(acc["sku"]), "required_qty_per_bundle": 1},
        ]}],
        "shipments": [
            {"order_id": f"#{pref}-BOM-01", "bundle_sku": str(bnd["sku"]), "bundle_qty": 1, "packed_cartons": [{"carton_code": "BOX-1-MAIN", "component_sku": str(main["sku"]), "packed_qty": 1}, {"carton_code": "BOX-2-KIT", "component_sku": str(acc["sku"]), "packed_qty": 1}]},
            {"order_id": f"#{pref}-BOM-02", "bundle_sku": str(bnd["sku"]), "bundle_qty": 1, "packed_cartons": [{"carton_code": "BOX-1-MAIN", "component_sku": str(main["sku"]), "packed_qty": 1}]},
        ],
    }
    addr_in = {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id,
        "addresses": [
            {"order_id": f"#{pref}-ADDR-01", "recipient_name": "Alex Morgan", "address1": loc["street_ok"], "address2": "", "city": loc["city"], "province_code": loc["province"], "postal_code": loc["good_zip"], "country_code": loc["country"], "is_oversize_or_heavy": False, "building_requires_unit": False},
            {"order_id": f"#{pref}-ADDR-02", "recipient_name": "Jordan Lee", "address1": loc["street_apt"], "address2": "", "city": loc["city"], "province_code": loc["province"], "postal_code": loc["good_zip"], "country_code": loc["country"], "is_oversize_or_heavy": False, "building_requires_unit": True},
            {"order_id": f"#{pref}-ADDR-03", "recipient_name": "Taylor Brooks", "address1": loc["street_pob"], "address2": "", "city": loc["city"], "province_code": loc["bad_province"], "postal_code": loc["bad_zip"], "country_code": loc["country"], "is_oversize_or_heavy": True, "building_requires_unit": False},
        ],
    }
    return bom_in, addr_in


def build_brand_chargeback_inputs(ctx: RequestTenantStoreContext, bp: BrandPack, store: BrandStoreSpec) -> list[dict[str, Any]]:
    """动态构造当前店铺的拒付抗辩样本（1 笔证据齐全 + 1 笔待补齐证明，严禁编造）。"""
    fx = store.fx_rate_decimal
    pref, main, _, bnd = _role_skus(bp)
    return [
        {
            "tenant_id": ctx.tenant_id, "store_id": store.store_id, "order_id": f"#{pref}-CB-901",
            "dispute_reason": "fraudulent", "dispute_amount": str(_scale(bnd.get("target_price", "249"), fx)),
            "avs_result": "Y", "cvv_result": "M", "ip_country_matches_shipping": True, "device_fingerprint_verified": True,
            "carrier_tracking_number": f"1Z999AA1012345{pref}", "carrier_delivered_timestamp": "2026-12-26T16:40:00Z",
            "delivery_photo_or_weight_proof_ref": f"carrier-pod://{store.slug}/cb-901-signed.jpg",
            "checkout_policy_accepted_at": "2026-12-22T09:12:00Z",
            "support_interaction_logs": ["2026-12-27 买家确认签收并咨询使用步骤"],
        },
        {
            "tenant_id": ctx.tenant_id, "store_id": store.store_id, "order_id": f"#{pref}-CB-902",
            "dispute_reason": "product_not_received", "dispute_amount": str(_scale(main.get("target_price", "169"), fx)),
            "avs_result": "Y", "cvv_result": "M", "ip_country_matches_shipping": True,
            "carrier_tracking_number": f"1Z999AA1098765{pref}", "carrier_delivered_timestamp": None,
            "checkout_policy_accepted_at": None, "support_interaction_logs": [],
        },
    ]


class CommercialBlindspotsService:
    """Wave 10 商业盲区与离线冷启动有状态服务（线程安全、按租户/店铺严格隔离）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._code_proposals: dict[tuple[str, str], dict[str, str]] = {}
        self._address_proposals: dict[tuple[str, str], dict[str, str]] = {}
        self._po_proposals: dict[tuple[str, str], dict[str, str]] = {}

    def _scope_key(self, ctx: RequestTenantStoreContext, store: BrandStoreSpec) -> tuple[str, str]:
        return (ctx.tenant_id, store.store_id)

    def run_csv_diagnose(self, ctx: RequestTenantStoreContext, payload: Mapping[str, Any]) -> dict[str, Any]:
        bp, vp, store = _resolve_active_pack(ctx)
        use_sample = bool(payload.get("use_sample", False))
        raw_brand, target_brand_id = payload.get("brand_id"), bp.brand_id
        if isinstance(raw_brand, str) and raw_brand.strip():
            cleaned = raw_brand.strip()
            if cleaned.casefold() == "neutral_default":
                target_brand_id = "neutral_default"
            elif cleaned != bp.brand_id:
                raise PermissionError(f"Cross-brand mismatch: active context is '{bp.brand_id}', got '{cleaned}'")

        samples = build_brand_sample_csvs(bp, vp, store)
        csv_fields = {k: (payload.get(k) or samples[k] if use_sample else payload.get(k)) for k in ("orders_csv", "products_csv", "ads_csv", "reviews_csv")}
        report = run_csv_cold_start_diagnosis({"tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": target_brand_id, **csv_fields})
        dumped = report.model_dump(mode="json")
        rev_summary = {**dumped["revenue_profit_summary"], "currency_symbol": store.currency_symbol}
        return {
            "context": _context_payload(ctx, bp, vp, store), "mode_label": dumped["mode_label"],
            "brand_mode": dumped["brand_mode"], "cm3_floor_pct": float(report.cm3_floor_pct),
            "revenue_profit_summary": rev_summary, "leaked_discounts": dumped["leaked_discounts"],
            "burning_ad_groups": dumped["burning_ad_groups"], "product_compliance_issues": list(dumped["product_compliance_issues"]),
            "fixable_review_clusters": dumped["fixable_review_clusters"], "day2_upgrade_checklist": list(dumped["day2_upgrade_checklist"]),
            "sample_csv_preview": samples, "summary_plain": dumped["summary_plain"], "used_sample": use_sample,
        }

    def get_commercial_leaks(self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository) -> dict[str, Any]:
        bp, vp, store = _resolve_active_pack(ctx)
        sym, scope = store.currency_symbol, self._scope_key(ctx, store)
        leaks_out = detect_leaked_discount_codes(build_brand_leaked_discount_input(ctx, bp, store), brand_pack=bp)
        creators_out = evaluate_creator_unit_economics(build_brand_creator_economics_input(ctx, bp, store), brand_pack=bp)
        with self._lock:
            proposed = dict(self._code_proposals.get(scope, {}))

        leaks_dict = leaks_out.model_dump(mode="json")
        leaks_dict["findings"] = [
            {**item, "estimated_profit_bleed_display": _fmt_money(item["estimated_profit_bleed"], sym),
             "proposal_status": "PROPOSED" if proposed.get(str(item["code"]).casefold()) else "OPEN",
             "linked_proposal_id": proposed.get(str(item["code"]).casefold())}
            for item in leaks_dict["findings"]
        ]
        leaks_dict["total_profit_bleed_display"] = _fmt_money(leaks_out.total_profit_bleed, sym)

        creators_dict = creators_out.model_dump(mode="json")
        creators_dict["rows"] = [
            {**r, "net_settled_revenue_display": _fmt_money(r["net_settled_revenue"], sym),
             "total_all_in_cost_display": _fmt_money(r["total_all_in_cost"], sym),
             "true_net_contribution_display": _fmt_money(r["true_net_contribution"], sym)}
            for r in creators_dict["rows"]
        ]
        creators_dict["total_true_net_contribution_display"] = _fmt_money(creators_out.total_true_net_contribution, sym)
        pending_count, pending_l2_count = _pending_counts(repo, ctx)
        return {
            "context": _context_payload(ctx, bp, vp, store), "cm3_floor_pct": float(bp.cm3_floor_pct),
            "leaked_discounts": leaks_dict, "total_profit_bleed_display": _fmt_money(leaks_out.total_profit_bleed, sym),
            "creator_economics": creators_dict, "pending_count": pending_count, "pending_l2_count": pending_l2_count,
        }

    def propose_disable_leaked_code(
        self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, *,
        code: str, reason: str = "", actor_id: str = "ops_lead",
    ) -> dict[str, Any]:
        cleaned = code.strip()
        if not cleaned or "*" in cleaned:
            raise ContractViolationError("请提供合法且不含通配符的折扣码。")
        bp, _vp, store = _resolve_active_pack(ctx)
        sym = store.currency_symbol
        leaks_out = detect_leaked_discount_codes(build_brand_leaked_discount_input(ctx, bp, store), brand_pack=bp)
        matched = next((f for f in leaks_out.findings if f.code.casefold() == cleaned.casefold()), None)
        bleed = matched.estimated_profit_bleed if matched is not None else _scale(Decimal("120.00"), store.fx_rate_decimal)
        reason_txt = reason.strip() or (matched.reason_plain if matched else f"人工申请停用异常扩散折扣码 {cleaned}")
        created = _create_l2_proposal(
            ctx, repo, store, prefix="DLC", entity_type="DiscountCodeNode", entity_key=f"code:{cleaned}",
            title=f"停用泄露私密折扣码：{cleaned}（预计止损 {_fmt_money(bleed, sym)}）",
            dry_run_diff={"discount_code": {"before": cleaned, "after": f"{cleaned} (DISABLED)"}, "segment_restriction": {"before": "PUBLIC_LEAKED", "after": "DISABLED_AWAITING_ROTATION"}},
            gates=(f"仅停用单一受限折扣码 {cleaned}，不影响正常满减活动", f"预计挽回利润失血 {_fmt_money(bleed, sym)}，守住 {float(bp.cm3_floor_pct):.1f}% 底线", f"经 {actor_id} 核验审批，零越权直接改店", "审批落库后写入 WAL 账本，支持一键撤回"),
            r_src="growth_inv_ops.detect_leaked_discount_codes", r_sum=reason_txt,
            e_src="pack_registry", e_sum=f"Scoped to {bp.brand_id}/{store.store_id} floor {float(bp.cm3_floor_pct):.1f}%",
            before_snapshot={"code": cleaned, "status": "ACTIVE", "estimated_profit_bleed": str(bleed)},
            after_snapshot={"code": cleaned, "status": "DISABLED", "requested_by": actor_id},
            cm3_impact={"estimated_saving": float(bleed), "currency": store.currency_code, "floor_pct": float(bp.cm3_floor_pct)},
        )
        with self._lock:
            self._code_proposals.setdefault(self._scope_key(ctx, store), {})[cleaned.casefold()] = created["proposal_id"]
        refreshed = self.get_commercial_leaks(ctx, repo)
        return {"proposal_id": created["proposal_id"], "proposal": created, "commercial_leaks": refreshed, "pending_count": refreshed["pending_count"], "pending_l2_count": refreshed["pending_l2_count"]}

    def get_supply_defense(self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository) -> dict[str, Any]:
        bp, vp, store = _resolve_active_pack(ctx)
        sym, scope = store.currency_symbol, self._scope_key(ctx, store)
        po_out = compute_landed_cost_and_po(build_brand_supply_po_input(ctx, bp, store), brand_pack=bp)
        bom_in, addr_in = build_brand_bom_and_address_inputs(ctx, bp, store)
        bom_out, addr_out = verify_multi_carton_bom(bom_in), audit_unfulfilled_addresses(addr_in)
        cb_raw = [build_chargeback_defense_pack(item) for item in build_brand_chargeback_inputs(ctx, bp, store)]
        with self._lock:
            po_map = dict(self._po_proposals.get(scope, {}))
            addr_map = dict(self._address_proposals.get(scope, {}))

        po_dict = po_out.model_dump(mode="json")
        po_dict["total_estimated_po_capital_display"] = _fmt_money(po_out.total_estimated_po_capital, sym)
        po_dict["rows"] = [
            {**r, "landed_cost_display": _fmt_money(r["landed_cost"], sym), "estimated_po_capital_display": _fmt_money(r["estimated_po_capital"], sym),
             "proposal_status": "PROPOSED" if po_map.get(str(r["sku"]).casefold()) else "OPEN", "linked_proposal_id": po_map.get(str(r["sku"]).casefold())}
            for r in po_dict["rows"]
        ]
        addr_dict = addr_out.model_dump(mode="json")
        addr_dict["findings"] = [
            {**f, "proposal_status": "PROPOSED" if addr_map.get(str(f["order_id"]).casefold()) else "OPEN", "linked_proposal_id": addr_map.get(str(f["order_id"]).casefold())}
            for f in addr_dict["findings"]
        ]
        cb_packs = [
            {**p.model_dump(mode="json"), "dispute_amount_display": _fmt_money(p.dispute_amount, sym),
             "status_label_plain": "证据齐全可提交" if p.status == "READY_TO_SUBMIT" else "待补齐证明"}
            for p in cb_raw
        ]
        pending_count, pending_l2_count = _pending_counts(repo, ctx)
        return {
            "context": _context_payload(ctx, bp, vp, store), "cm3_floor_pct": float(bp.cm3_floor_pct),
            "po_recommendations": po_dict, "multi_carton_bom": bom_out.model_dump(mode="json"),
            "address_fixes": addr_dict, "chargeback_packs": cb_packs,
            "pending_count": pending_count, "pending_l2_count": pending_l2_count,
        }

    def propose_address_fix(
        self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, *,
        order_id: str, suggested_address: str | None = None, actor_id: str = "ops_lead",
    ) -> dict[str, Any]:
        cleaned = order_id.strip()
        if not cleaned:
            raise ContractViolationError("请提供待修正地址的订单号。")
        bp, _vp, store = _resolve_active_pack(ctx)
        _, addr_in = build_brand_bom_and_address_inputs(ctx, bp, store)
        matched = next((f for f in audit_unfulfilled_addresses(addr_in).findings if f.order_id.casefold() == cleaned.casefold()), None)
        orig_addr = matched.original_address if matched else "待核对原始收货地址"
        fix_text = (suggested_address or "").strip() or (matched.suggested_fix if matched else "联系买家补齐门牌、室号与匹配邮编")
        created = _create_l2_proposal(
            ctx, repo, store, prefix="ADR", entity_type="Order", entity_key=f"addr:{cleaned}",
            title=f"发货前地址纠错挂起：{cleaned}", dry_run_diff={"shipping_address": {"before": orig_addr, "after": fix_text}},
            gates=(f"仅修正订单 {cleaned} 收货地址，不改动金额与商品", "避免错址退件与二次运费损耗，零毛利负面影响", f"经 {actor_id} 审批后更新地址并放行打单", "写入 WAL 账本，支持原地址一键撤回"),
            r_src="fulfillment_returns_ops.audit_unfulfilled_addresses", r_sum=matched.reason_plain if matched else f"Address review for {cleaned}",
            e_src="shipping_guardrail", e_sum=f"Pre-label address validation in {store.market_code}",
            before_snapshot={"order_id": cleaned, "shipping_address": orig_addr, "fulfillment_hold": False},
            after_snapshot={"order_id": cleaned, "shipping_address": fix_text, "fulfillment_hold": True},
        )
        with self._lock:
            self._address_proposals.setdefault(self._scope_key(ctx, store), {})[cleaned.casefold()] = created["proposal_id"]
        refreshed = self.get_supply_defense(ctx, repo)
        return {"proposal_id": created["proposal_id"], "proposal": created, "supply_defense": refreshed, "pending_count": refreshed["pending_count"], "pending_l2_count": refreshed["pending_l2_count"]}

    def propose_po_replenish(
        self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, *,
        sku: str, po_qty: int | None = None, actor_id: str = "ops_lead",
    ) -> dict[str, Any]:
        cleaned = sku.strip()
        if not cleaned:
            raise ContractViolationError("请提供需补货的商品 SKU。")
        if po_qty is not None and (isinstance(po_qty, bool) or po_qty <= 0):
            raise ContractViolationError("补货数量 po_qty 必须为大于 0 的整数。")
        bp, _vp, store = _resolve_active_pack(ctx)
        sym = store.currency_symbol
        po_out = compute_landed_cost_and_po(build_brand_supply_po_input(ctx, bp, store), brand_pack=bp)
        matched = next((r for r in po_out.rows if r.sku.casefold() == cleaned.casefold()), None)
        qty = po_qty if po_qty is not None else (matched.recommended_po_qty if (matched and matched.recommended_po_qty > 0) else (matched.moq if matched else 200))
        unit_cost = matched.landed_cost if matched else _scale(Decimal("40.00"), store.fx_rate_decimal)
        est_cap = _money(unit_cost * Decimal(qty))
        created = _create_l2_proposal(
            ctx, repo, store, prefix="POR", entity_type="InventoryItem", entity_key=f"po:{cleaned}",
            title=f"补货采购申请：{cleaned} x {qty} 件（预计 {_fmt_money(est_cap, sym)}）",
            dry_run_diff={"planned_po_qty": {"before": 0, "after": qty}, "estimated_po_capital": {"before": _fmt_money(Decimal("0.00"), sym), "after": _fmt_money(est_cap, sym)}},
            gates=(f"按交期与起订量核算 {cleaned} 补采 {qty} 件", f"单位到岸成本 {_fmt_money(unit_cost, sym)}，预计资金 {_fmt_money(est_cap, sym)}", f"由 {actor_id} 起草补货申请，零自动扣款或直下采购单", "审批通过后入账 WAL，支持撤销草案"),
            r_src="fulfillment_returns_ops.compute_landed_cost_and_po", r_sum=matched.summary_plain if matched else f"Manual replenishment {cleaned} x {qty}",
            e_src="pack_registry", e_sum=f"Currency {store.currency_code}, brand floor {float(bp.cm3_floor_pct):.1f}%",
            before_snapshot={"sku": cleaned, "planned_po_qty": 0}, after_snapshot={"sku": cleaned, "planned_po_qty": qty, "unit_landed_cost": str(unit_cost)},
            cm3_impact={"estimated_po_capital": float(est_cap), "currency": store.currency_code},
        )
        with self._lock:
            self._po_proposals.setdefault(self._scope_key(ctx, store), {})[cleaned.casefold()] = created["proposal_id"]
        refreshed = self.get_supply_defense(ctx, repo)
        return {"proposal_id": created["proposal_id"], "proposal": created, "supply_defense": refreshed, "pending_count": refreshed["pending_count"], "pending_l2_count": refreshed["pending_l2_count"]}

    def evaluate_ab(self, ctx: RequestTenantStoreContext, payload: Mapping[str, Any]) -> dict[str, Any]:
        bp, vp, store = _resolve_active_pack(ctx)
        body = dict(payload)
        if body.get("tenant_id") and body["tenant_id"] != ctx.tenant_id:
            raise PermissionError("Cross-tenant mismatch in AB evaluation payload")
        if body.get("store_id") and body["store_id"] != store.store_id:
            raise PermissionError("Cross-store mismatch in AB evaluation payload")
        body["tenant_id"], body["store_id"] = ctx.tenant_id, store.store_id
        return {"context": _context_payload(ctx, bp, vp, store), **evaluate_ab_experiment(body).model_dump(mode="json")}

    def generate_aeo_entity(self, ctx: RequestTenantStoreContext, payload: Mapping[str, Any]) -> dict[str, Any]:
        bp, vp, store = _resolve_active_pack(ctx)
        body = dict(payload)
        if body.get("tenant_id") and body["tenant_id"] != ctx.tenant_id:
            raise PermissionError("Cross-tenant mismatch in AEO entity payload")
        if body.get("store_id") and body["store_id"] != store.store_id:
            raise PermissionError("Cross-store mismatch in AEO entity payload")
        body["tenant_id"], body["store_id"] = ctx.tenant_id, store.store_id
        body.setdefault("brand_name", bp.short_brand_name)
        body.setdefault("currency", store.currency_code)
        return {"context": _context_payload(ctx, bp, vp, store), **build_aeo_product_entity(body, brand_pack=bp, vertical_pack=vp).model_dump(mode="json")}


__all__ = [
    "CommercialBlindspotsService", "build_brand_bom_and_address_inputs",
    "build_brand_chargeback_inputs", "build_brand_creator_economics_input",
    "build_brand_leaked_discount_input", "build_brand_sample_csvs", "build_brand_supply_po_input",
]
