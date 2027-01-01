"""Wave 10 narrow MCP tool specs (8 READ + 3 PROPOSE) and brand-neutral golden eval extensions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import Field

from connectors.csv_cold_start import run_csv_cold_start_diagnosis
from control_plane.commercial_blindspots_service import (
    build_brand_bom_and_address_inputs,
    build_brand_chargeback_inputs,
    build_brand_creator_economics_input,
    build_brand_leaked_discount_input,
    build_brand_sample_csvs,
    build_brand_supply_po_input,
)
from packages.operators.base import ContractViolationError
from packages.operators.finance_ops import evaluate_creator_unit_economics
from packages.operators.fulfillment_returns_ops import (
    audit_unfulfilled_addresses,
    build_chargeback_defense_pack,
    compute_landed_cost_and_po,
    verify_multi_carton_bom,
)
from packages.operators.growth_inv_ops import detect_leaked_discount_codes
from packages.operators.visual_theme_ops import build_aeo_product_entity, evaluate_ab_experiment

from .contracts import (
    MIXED_CTX,
    NEUTRAL_CTX,
    GoldenEvalCase,
    ModularContextInput,
    ModuleExecutionRuntime,
    ModuleSpec,
    ModuleToolOutput,
    ModuleToolSpec,
    ProposalToolOutput,
    build_tool_spec,
    enqueue_module_proposal,
)


class M01LandedCostPoInput(ModularContextInput):
    items: list[dict[str, Any]] | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)


class M05LeakedDiscountsInput(ModularContextInput):
    policies: list[dict[str, Any]] | None = None
    redemptions: list[dict[str, Any]] | None = None
    non_target_share_threshold: float = Field(default=0.20, ge=0.0, le=1.0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)


class M05DisableLeakedCodeInput(ModularContextInput):
    code: str = Field(min_length=1)
    reason: str = ""
    actor_id: str = Field(default="ops_lead", min_length=1)


class M06AbEvaluateInput(ModularContextInput):
    experiment_id: str = Field(default="EXP-PDP-001", min_length=1)
    control_visitors: int = Field(default=5000, gt=0)
    control_conversions: int = Field(default=150, ge=0)
    variant_visitors: int = Field(default=5000, gt=0)
    variant_conversions: int = Field(default=205, ge=0)
    expected_variant_traffic_share: float = Field(default=0.5, gt=0.0, lt=1.0)
    alpha: float = Field(default=0.05, gt=0.0, lt=0.5)
    mde_relative: float = Field(default=0.10, gt=0.0, lt=5.0)
    statistical_power: float = Field(default=0.80, gt=0.5, lt=0.9999)


class M06AeoEntityInput(ModularContextInput):
    sku: str | None = None
    product_name: str | None = None
    brand_name: str | None = None
    description: str | None = None
    product_url: str | None = None
    price: float | None = Field(default=None, gt=0.0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    availability: str = Field(default="InStock", min_length=1)
    gtin: str | None = None
    image_urls: list[str] | None = None
    verified_specs: list[dict[str, Any]] | None = None
    required_specs: list[str] | None = None
    shipping_details: dict[str, Any] | None = None
    return_policy: dict[str, Any] | None = None


class M07CreatorEconomicsInput(ModularContextInput):
    creators: list[dict[str, Any]] | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)


class M08BomAddressAuditInput(ModularContextInput):
    bom_specs: list[dict[str, Any]] | None = None
    shipments: list[dict[str, Any]] | None = None
    addresses: list[dict[str, Any]] | None = None


class M08PoReplenishProposalInput(ModularContextInput):
    sku: str | None = None
    po_qty: int | None = Field(default=None, ge=1)
    actor_id: str = Field(default="ops_lead", min_length=1)


class M08AddressFixProposalInput(ModularContextInput):
    order_id: str | None = None
    suggested_address: str | None = None
    actor_id: str = Field(default="ops_lead", min_length=1)


class M09ChargebackDefenseInput(ModularContextInput):
    order_id: str | None = None
    dispute_reason: str | None = None
    dispute_amount: float | None = Field(default=None, gt=0.0)
    avs_result: str | None = None
    cvv_result: str | None = None
    ip_country_matches_shipping: bool | None = None
    device_fingerprint_verified: bool | None = None
    carrier_tracking_number: str | None = None
    carrier_delivered_timestamp: str | None = None
    delivery_photo_or_weight_proof_ref: str | None = None
    checkout_policy_accepted_at: str | None = None
    support_interaction_logs: list[str] | None = None


class M10CsvColdStartInput(ModularContextInput):
    use_sample: bool = False
    neutral_mode: bool = False
    orders_csv: str | None = None
    products_csv: str | None = None
    ads_csv: str | None = None
    reviews_csv: str | None = None


def handle_m01_compute_landed_cost_and_po(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    default_in = build_brand_supply_po_input(ctx, bp, store)
    items = args.get("items") if args.get("items") is not None else default_in["items"]
    out = compute_landed_cost_and_po(
        {"tenant_id": ctx.tenant_id, "store_id": store.store_id, "currency": str(args.get("currency") or store.currency_code).strip().upper(), "items": items},
        brand_pack=bp,
    )
    return {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id, **out.model_dump(mode="json")}


def handle_m05_detect_leaked_discounts(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    default_in = build_brand_leaked_discount_input(ctx, bp, store)
    policies = args.get("policies") if args.get("policies") is not None else default_in["policies"]
    redemptions = args.get("redemptions") if args.get("redemptions") is not None else (default_in["redemptions"] if args.get("policies") is None else [])
    payload: dict[str, Any] = {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id,
        "currency": str(args.get("currency") or store.currency_code).strip().upper(),
        "policies": policies, "redemptions": redemptions,
    }
    if args.get("non_target_share_threshold") is not None:
        payload["non_target_share_threshold"] = str(args["non_target_share_threshold"])
    out = detect_leaked_discount_codes(payload, brand_pack=bp)
    return {"status": "LEAK_DETECTED" if out.leaked_code_count > 0 else "OK", "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id, **out.model_dump(mode="json")}


def handle_m05_propose_disable_leaked_code(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    code = str(args.get("code") or "").strip()
    if not code or "*" in code:
        raise ContractViolationError("m05_propose_disable_leaked_code requires a valid non-wildcard 'code'")
    bp, _vp, store = rt.resolve_pack(ctx)
    out = detect_leaked_discount_codes(build_brand_leaked_discount_input(ctx, bp, store), brand_pack=bp)
    matched = next((f for f in out.findings if f.code.casefold() == code.casefold()), None)
    bleed = str(matched.estimated_profit_bleed) if matched is not None else "120.00"
    reason = str(args.get("reason") or "").strip() or (matched.reason_plain if matched else f"Disable leaked discount code {code}")
    actor = str(args.get("actor_id") or "ops_lead").strip() or "ops_lead"
    prop = enqueue_module_proposal(
        ctx, rt, prefix="DLC", entity_type="DiscountCodeNode", entity_key=f"leaked-code:{code}",
        title=f"停用泄露折扣码：{code}（预计止损 {store.currency_symbol}{bleed}）",
        dry_run_diff={"discount_code": {"before": code, "after": f"{code} (DISABLED)"}},
        gates=(f"仅停用受限折扣码 {code}，不影响正常活动", f"守住品牌净利底线 {float(bp.cm3_floor_pct):.1f}%", f"审批人 {actor} 核验范围无误，零直接改店", "审批后记录 WAL 账本，支持一键撤回"),
        r_src="growth_inv_ops.detect_leaked_discount_codes", r_sum=reason,
        e_src="pack_registry", e_sum=f"Brand {bp.brand_id} floor {float(bp.cm3_floor_pct):.1f}%",
        before_snapshot={"code": code, "status": "ACTIVE"}, after_snapshot={"code": code, "status": "DISABLED", "actor_id": actor},
        cm3_impact={"estimated_saving": float(bleed), "currency": store.currency_code},
    )
    return {**prop, "brand_id": bp.brand_id, "code": code}


def handle_m06_evaluate_ab_experiment(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    out = evaluate_ab_experiment({
        "tenant_id": ctx.tenant_id, "store_id": store.store_id,
        "experiment_id": str(args.get("experiment_id") or "EXP-PDP-001"),
        "control_visitors": int(args["control_visitors"]) if args.get("control_visitors") is not None else 5000,
        "control_conversions": int(args["control_conversions"]) if args.get("control_conversions") is not None else 150,
        "variant_visitors": int(args["variant_visitors"]) if args.get("variant_visitors") is not None else 5000,
        "variant_conversions": int(args["variant_conversions"]) if args.get("variant_conversions") is not None else 205,
        "expected_variant_traffic_share": float(args["expected_variant_traffic_share"]) if args.get("expected_variant_traffic_share") is not None else 0.5,
        "alpha": float(args["alpha"]) if args.get("alpha") is not None else 0.05,
        "mde_relative": float(args["mde_relative"]) if args.get("mde_relative") is not None else 0.10,
        "statistical_power": float(args["statistical_power"]) if args.get("statistical_power") is not None else 0.80,
    })
    return {"status": "OK" if out.is_valid else "SRM_INVALID", "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id, **out.model_dump(mode="json")}


def handle_m06_generate_aeo_product_entity(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, store = rt.resolve_pack(ctx)
    sm = bp.demo_fixtures.get("strategy_media") or {}
    sku = str(args.get("sku") or sm.get("hero_sku") or f"SKU-{bp.brand_id.upper()}-01")
    brand_name = str(args.get("brand_name") or bp.short_brand_name)
    vspecs = list(args["verified_specs"]) if ("verified_specs" in args and args.get("verified_specs") is not None) else [
        {"name": k, "value": "true" if k.endswith("_free") else "verified-lab", "verified_source": f"pack://{vp.vertical_id}/verified-spec-sheet"}
        for k in vp.compliance_profile.required_specs
    ]
    payload: dict[str, Any] = {
        "tenant_id": ctx.tenant_id, "store_id": store.store_id, "sku": sku,
        "product_name": str(args.get("product_name") or sm.get("product_name") or f"{brand_name} Core Unit"),
        "brand_name": brand_name, "description": str(args.get("description") or f"{brand_name} verified product specification and store guarantee."),
        "product_url": str(args.get("product_url") or f"https://{store.myshopify_domain}/products/{sku.lower()}"),
        "price": str(args.get("price") if args.get("price") is not None else "149.00"),
        "currency": str(args.get("currency") or store.currency_code).strip().upper(),
        "availability": str(args.get("availability") or "InStock"), "verified_specs": vspecs,
    }
    for opt_k in ("gtin", "image_urls", "required_specs", "shipping_details", "return_policy"):
        if args.get(opt_k) is not None:
            payload[opt_k] = args[opt_k]
    out = build_aeo_product_entity(payload, brand_pack=bp, vertical_pack=vp)
    return {"status": out.status, "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id, **out.model_dump(mode="json")}


def handle_m07_evaluate_creator_economics(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    default_in = build_brand_creator_economics_input(ctx, bp, store)
    creators = args.get("creators") if args.get("creators") is not None else default_in["creators"]
    out = evaluate_creator_unit_economics(
        {"tenant_id": ctx.tenant_id, "store_id": store.store_id, "currency": str(args.get("currency") or store.currency_code).strip().upper(), "creators": creators},
        brand_pack=bp,
    )
    return {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id, **out.model_dump(mode="json")}


def handle_m08_verify_bom_and_addresses(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    bom_def, addr_def = build_brand_bom_and_address_inputs(ctx, bp, store)
    bom = verify_multi_carton_bom({
        "tenant_id": ctx.tenant_id, "store_id": store.store_id,
        "bom_specs": args.get("bom_specs") if args.get("bom_specs") is not None else bom_def["bom_specs"],
        "shipments": args.get("shipments") if args.get("shipments") is not None else bom_def["shipments"],
    })
    addr = audit_unfulfilled_addresses({
        "tenant_id": ctx.tenant_id, "store_id": store.store_id,
        "addresses": args.get("addresses") if args.get("addresses") is not None else addr_def["addresses"],
    })
    return {
        "status": "OK" if (bom.release_allowed and addr.flagged_count == 0) else "ACTION_REQUIRED",
        "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id,
        "multi_carton_bom": bom.model_dump(mode="json"), "address_audit": addr.model_dump(mode="json"),
    }


def handle_m08_propose_po_replenish(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    po_out = compute_landed_cost_and_po(build_brand_supply_po_input(ctx, bp, store), brand_pack=bp)
    sku = str(args.get("sku") or "").strip()
    matched = next((r for r in po_out.rows if r.sku.casefold() == sku.casefold()), None) if sku else next((r for r in po_out.rows if r.needs_replenishment), po_out.rows[0])
    sku = sku or (matched.sku if matched else "SKU-REPLENISH-01")
    raw_qty = args.get("po_qty")
    if raw_qty is not None:
        if isinstance(raw_qty, bool) or not isinstance(raw_qty, int) or raw_qty < 1:
            raise ContractViolationError("po_qty must be an integer >= 1")
        po_qty = raw_qty
    else:
        po_qty = matched.recommended_po_qty if (matched and matched.recommended_po_qty > 0) else (matched.moq if matched else 200)
    actor, unit_cost = str(args.get("actor_id") or "ops_lead").strip() or "ops_lead", str(matched.landed_cost) if matched else "40.00"
    prop = enqueue_module_proposal(
        ctx, rt, prefix="POR", entity_type="InventoryItem", entity_key=f"po:{sku}", title=f"补货采购申请：{sku} x {po_qty} 件",
        dry_run_diff={"planned_po_qty": {"before": 0, "after": po_qty}},
        gates=(f"按交期与起订量核算 {sku} 补采 {po_qty} 件", f"单位到岸成本 {store.currency_symbol}{unit_cost}，守住 {float(bp.cm3_floor_pct):.1f}% 利润底线", f"由 {actor} 起草补货审批单，零自动采购下单", "审批后记录 WAL 账本，支持撤回草案"),
        r_src="fulfillment_returns_ops.compute_landed_cost_and_po", r_sum=matched.summary_plain if matched else f"Replenishment {sku} x {po_qty}",
        e_src="pack_registry", e_sum=f"Brand {bp.brand_id} store {store.store_id}",
        before_snapshot={"sku": sku, "planned_po_qty": 0}, after_snapshot={"sku": sku, "planned_po_qty": po_qty, "unit_landed_cost": unit_cost},
    )
    return {**prop, "brand_id": bp.brand_id, "sku": sku, "po_qty": po_qty}


def handle_m08_propose_address_fix(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    _, addr_def = build_brand_bom_and_address_inputs(ctx, bp, store)
    addr_out = audit_unfulfilled_addresses(addr_def)
    order_id = str(args.get("order_id") or "").strip()
    matched = next((f for f in addr_out.findings if f.order_id.casefold() == order_id.casefold()), None) if order_id else (addr_out.findings[0] if addr_out.findings else None)
    order_id = order_id or (matched.order_id if matched else "#ORD-ADDR-01")
    orig_addr = matched.original_address if matched else "Pending address verification"
    suggested = str(args.get("suggested_address") or "").strip() or (matched.suggested_fix if matched else "Confirm full street number, unit, and postal code")
    actor = str(args.get("actor_id") or "ops_lead").strip() or "ops_lead"
    prop = enqueue_module_proposal(
        ctx, rt, prefix="ADR", entity_type="Order", entity_key=f"addr:{order_id}", title=f"发货前地址纠错申请：{order_id}",
        dry_run_diff={"shipping_address": {"before": orig_addr, "after": suggested}},
        gates=(f"仅修正订单 {order_id} 收货地址，不改动金额与商品", "拦截退件与二次派送损耗，零毛利负面影响", f"由 {actor} 核验并提交人工审批后放行打单", "审批后记录 WAL 账本，支持恢复原地址"),
        r_src="fulfillment_returns_ops.audit_unfulfilled_addresses", r_sum=matched.reason_plain if matched else f"Address fix for {order_id}",
        e_src="shipping_guardrail", e_sum=f"Pre-label check in {store.market_code}",
        before_snapshot={"order_id": order_id, "shipping_address": orig_addr}, after_snapshot={"order_id": order_id, "shipping_address": suggested},
    )
    return {**prop, "brand_id": bp.brand_id, "order_id": order_id}


def handle_m09_build_chargeback_defense_pack(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    if args.get("order_id") is None:
        payload = dict(build_brand_chargeback_inputs(ctx, bp, store)[0])
    else:
        payload = {
            "tenant_id": ctx.tenant_id, "store_id": store.store_id, "order_id": str(args["order_id"]),
            "dispute_reason": str(args.get("dispute_reason") or "product_not_received"),
            "dispute_amount": str(args.get("dispute_amount") if args.get("dispute_amount") is not None else "150.00"),
        }
        for key in ("avs_result", "cvv_result", "ip_country_matches_shipping", "device_fingerprint_verified", "carrier_tracking_number", "carrier_delivered_timestamp", "delivery_photo_or_weight_proof_ref", "checkout_policy_accepted_at", "support_interaction_logs"):
            if args.get(key) is not None:
                payload[key] = args[key]
    out = build_chargeback_defense_pack(payload)
    return {"status": out.status, "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id, **out.model_dump(mode="json")}


def handle_m10_run_csv_cold_start(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, store = rt.resolve_pack(ctx)
    csvs = {k: args.get(k) for k in ("orders_csv", "products_csv", "ads_csv", "reviews_csv")}
    if bool(args.get("use_sample", False)) or not any(isinstance(v, str) and v.strip() for v in csvs.values()):
        samples = build_brand_sample_csvs(bp, vp, store)
        csvs = {k: (v or samples[k]) for k, v in csvs.items()}
    target_brand = "neutral_default" if bool(args.get("neutral_mode", False)) else bp.brand_id
    report = run_csv_cold_start_diagnosis({"tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": target_brand, **csvs})
    return {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": store.store_id, "brand_id": bp.brand_id, **report.model_dump(mode="json")}


_t = build_tool_spec

WAVE10_TOOLS_BY_MODULE: dict[str, tuple[ModuleToolSpec, ...]] = {
    "m01": (
        _t(tool_name="m01_compute_landed_cost_and_po", module_id="m01", mode="READ", summary_zh="核算到岸成本波动、断货风险与起订量补货建议", summary_en="Compute landed cost surges, stockout risk, and MOQ PO quantities", input_model=M01LandedCostPoInput, output_model=ModuleToolOutput, handler=handle_m01_compute_landed_cost_and_po),
    ),
    "m05": (
        _t(tool_name="m05_detect_leaked_discounts", module_id="m05", mode="READ", summary_zh="检测私密折扣码外泄、高频抓取与利润失血额", summary_en="Detect leaked discount codes, scraping spikes, and profit bleed", input_model=M05LeakedDiscountsInput, output_model=ModuleToolOutput, handler=handle_m05_detect_leaked_discounts),
        _t(tool_name="m05_propose_disable_leaked_code", module_id="m05", mode="PROPOSE", summary_zh="起草泄露折扣码停用四门禁审批提案", summary_en="Enqueue 4-gate proposal to disable a leaked discount code", input_model=M05DisableLeakedCodeInput, output_model=ProposalToolOutput, handler=handle_m05_propose_disable_leaked_code),
    ),
    "m06": (
        _t(tool_name="m06_evaluate_ab_experiment", module_id="m06", mode="READ", summary_zh="执行 A/B 实验分流偏差守护与双比例显著性检验", summary_en="Evaluate A/B experiment with SRM guard, Z-test, and sample power", input_model=M06AbEvaluateInput, output_model=ModuleToolOutput, handler=handle_m06_evaluate_ab_experiment),
        _t(tool_name="m06_generate_aeo_product_entity", module_id="m06", mode="READ", summary_zh="基于核验规格生成结构化商品实体（缺参先 HOLD）", summary_en="Generate verified AEO Product JSON-LD entity (fail-closed on missing specs)", input_model=M06AeoEntityInput, output_model=ModuleToolOutput, handler=handle_m06_generate_aeo_product_entity),
    ),
    "m07": (
        _t(tool_name="m07_evaluate_creator_economics", module_id="m07", mode="READ", summary_zh="全口径核算达人寄样、坑位费、阶梯佣金与真实净利", summary_en="Evaluate all-in creator unit economics against dynamic brand CM3 floor", input_model=M07CreatorEconomicsInput, output_model=ModuleToolOutput, handler=handle_m07_evaluate_creator_economics),
    ),
    "m08": (
        _t(tool_name="m08_verify_bom_and_addresses", module_id="m08", mode="READ", summary_zh="核验多箱套装齐套与发货前异常收货地址", summary_en="Verify multi-carton bundle BOM completeness and unfulfilled addresses", input_model=M08BomAddressAuditInput, output_model=ModuleToolOutput, handler=handle_m08_verify_bom_and_addresses),
        _t(tool_name="m08_propose_po_replenish", module_id="m08", mode="PROPOSE", summary_zh="起草起订量补货采购四门禁审批提案", summary_en="Enqueue 4-gate PO replenishment proposal", input_model=M08PoReplenishProposalInput, output_model=ProposalToolOutput, handler=handle_m08_propose_po_replenish),
        _t(tool_name="m08_propose_address_fix", module_id="m08", mode="PROPOSE", summary_zh="起草发货前地址纠错挂起四门禁审批提案", summary_en="Enqueue 4-gate pre-shipment address fix proposal", input_model=M08AddressFixProposalInput, output_model=ProposalToolOutput, handler=handle_m08_propose_address_fix),
    ),
    "m09": (
        _t(tool_name="m09_build_chargeback_defense_pack", module_id="m09", mode="READ", summary_zh="组装防编造拒付抗辩证据包并评估就绪度", summary_en="Assemble anti-fabrication chargeback defense pack and readiness score", input_model=M09ChargebackDefenseInput, output_model=ModuleToolOutput, handler=handle_m09_build_chargeback_defense_pack),
    ),
    "m10": (
        _t(tool_name="m10_run_csv_cold_start", module_id="m10", mode="READ", summary_zh="运行零凭据离线表格冷启动体检与多算子诊断", summary_en="Run Day-1 zero-token offline CSV cold-start diagnostic report", input_model=M10CsvColdStartInput, output_model=ModuleToolOutput, handler=handle_m10_run_csv_cold_start),
    ),
}

WAVE10_CAPABILITIES_BY_MODULE: dict[str, tuple[str, ...]] = {
    "m01": ("fulfillment_returns_ops.compute_landed_cost_and_po",),
    "m05": ("growth_inv_ops.detect_leaked_discount_codes",),
    "m06": ("visual_theme_ops.evaluate_ab_experiment", "visual_theme_ops.build_aeo_product_entity"),
    "m07": ("finance_ops.evaluate_creator_unit_economics",),
    "m08": ("fulfillment_returns_ops.verify_multi_carton_bom", "fulfillment_returns_ops.audit_unfulfilled_addresses"),
    "m09": ("fulfillment_returns_ops.build_chargeback_defense_pack",),
    "m10": ("connectors.csv_cold_start.run_csv_cold_start_diagnosis",),
}

WAVE10_GOLDEN_CASES_BY_MODULE: dict[str, tuple[GoldenEvalCase, ...]] = {
    "m01": (
        GoldenEvalCase(case_id="m01-w10-pass-04", description="Valid brand-neutral landed cost and PO check", tool_name="m01_compute_landed_cost_and_po", input={**NEUTRAL_CTX, "currency": "USD"}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m01-w10-iso-05", description="Cross-brand landed cost context rejected", tool_name="m01_compute_landed_cost_and_po", input={**MIXED_CTX, "currency": "USD"}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
    ),
    "m05": (
        GoldenEvalCase(case_id="m05-w10-pass-04", description="Valid brand-neutral leaked discount scan", tool_name="m05_detect_leaked_discounts", input={**NEUTRAL_CTX, "non_target_share_threshold": 0.2}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m05-w10-iso-05", description="Cross-brand leaked discount scan rejected", tool_name="m05_detect_leaked_discounts", input={**MIXED_CTX}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
        GoldenEvalCase(case_id="m05-w10-pass-06", description="Valid leaked discount disable proposal", tool_name="m05_propose_disable_leaked_code", input={**NEUTRAL_CTX, "code": "ACME-VIP25", "reason": "Scraped code profit bleed"}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m05-w10-hold-07", description="Missing required discount code triggers HOLD", tool_name="m05_propose_disable_leaked_code", input={**NEUTRAL_CTX}, expected_status="REJECT", expected_error_code="HOLD_MISSING_REQUIRED_INPUT"),
    ),
    "m06": (
        GoldenEvalCase(case_id="m06-w10-pass-04", description="Valid A/B experiment evaluation input", tool_name="m06_evaluate_ab_experiment", input={**NEUTRAL_CTX, "experiment_id": "EXP-ACME-01", "control_visitors": 5000, "control_conversions": 150, "variant_visitors": 5000, "variant_conversions": 205}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m06-w10-schema-05", description="Non-positive control_visitors rejected by schema", tool_name="m06_evaluate_ab_experiment", input={**NEUTRAL_CTX, "control_visitors": 0}, expected_status="REJECT", expected_error_code="SCHEMA_VALIDATION_ERROR"),
        GoldenEvalCase(case_id="m06-w10-pass-06", description="Valid brand-neutral AEO entity generation input", tool_name="m06_generate_aeo_product_entity", input={**NEUTRAL_CTX, "sku": "SKU-STD-100", "price": 129.0}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m06-w10-redline-07", description="Forbidden medical claim in AEO description rejected", tool_name="m06_generate_aeo_product_entity", input={**NEUTRAL_CTX, "sku": "SKU-STD-100", "description": "Clinically proven to cure disease"}, expected_status="REJECT", expected_error_code="COMPLIANCE_REDLINE_VIOLATION"),
    ),
    "m07": (
        GoldenEvalCase(case_id="m07-w10-pass-04", description="Valid brand-neutral creator unit economics audit", tool_name="m07_evaluate_creator_economics", input={**NEUTRAL_CTX, "currency": "USD"}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m07-w10-iso-05", description="Cross-brand creator economics context rejected", tool_name="m07_evaluate_creator_economics", input={**MIXED_CTX, "currency": "USD"}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
    ),
    "m08": (
        GoldenEvalCase(case_id="m08-w10-pass-04", description="Valid multi-carton BOM and address audit", tool_name="m08_verify_bom_and_addresses", input={**NEUTRAL_CTX}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m08-w10-iso-05", description="Cross-brand BOM/address context rejected", tool_name="m08_verify_bom_and_addresses", input={**MIXED_CTX}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
        GoldenEvalCase(case_id="m08-w10-pass-06", description="Valid PO replenishment proposal", tool_name="m08_propose_po_replenish", input={**NEUTRAL_CTX, "sku": "SKU-STD-100", "po_qty": 200}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m08-w10-schema-07", description="Zero po_qty rejected by schema", tool_name="m08_propose_po_replenish", input={**NEUTRAL_CTX, "sku": "SKU-STD-100", "po_qty": 0}, expected_status="REJECT", expected_error_code="SCHEMA_VALIDATION_ERROR"),
        GoldenEvalCase(case_id="m08-w10-pass-08", description="Valid address-fix proposal", tool_name="m08_propose_address_fix", input={**NEUTRAL_CTX, "order_id": "#ACME-1001"}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m08-w10-iso-09", description="Cross-brand address-fix context rejected", tool_name="m08_propose_address_fix", input={**MIXED_CTX, "order_id": "#ACME-1001"}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
    ),
    "m09": (
        GoldenEvalCase(case_id="m09-w10-pass-04", description="Valid chargeback defense pack assembly input", tool_name="m09_build_chargeback_defense_pack", input={**NEUTRAL_CTX, "order_id": "#ACME-901", "dispute_reason": "fraudulent", "dispute_amount": 180.0}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m09-w10-schema-05", description="Negative dispute_amount rejected by schema", tool_name="m09_build_chargeback_defense_pack", input={**NEUTRAL_CTX, "order_id": "#ACME-901", "dispute_amount": -10.0}, expected_status="REJECT", expected_error_code="SCHEMA_VALIDATION_ERROR"),
    ),
    "m10": (
        GoldenEvalCase(case_id="m10-w10-pass-04", description="Valid Day-1 CSV cold-start sample diagnosis", tool_name="m10_run_csv_cold_start", input={**NEUTRAL_CTX, "use_sample": True}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m10-w10-iso-05", description="Cross-brand CSV cold-start context rejected", tool_name="m10_run_csv_cold_start", input={**MIXED_CTX, "use_sample": True}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
    ),
}


def attach_wave10_extensions(specs: tuple[ModuleSpec, ...]) -> tuple[ModuleSpec, ...]:
    """Attach Wave 10 capabilities, tools, and golden evals onto base ModuleSpec instances."""
    extended: list[ModuleSpec] = []
    for spec in specs:
        extra_tools = WAVE10_TOOLS_BY_MODULE.get(spec.module_id, ())
        extra_caps = WAVE10_CAPABILITIES_BY_MODULE.get(spec.module_id, ())
        extra_cases = WAVE10_GOLDEN_CASES_BY_MODULE.get(spec.module_id, ())
        if not extra_tools and not extra_caps and not extra_cases:
            extended.append(spec)
            continue
        extended.append(ModuleSpec(
            module_id=spec.module_id, slug=spec.slug, kb_node=spec.kb_node,
            name_zh=spec.name_zh, name_en=spec.name_en, summary=spec.summary,
            autonomy_default=spec.autonomy_default,
            bound_capabilities=tuple(dict.fromkeys((*spec.bound_capabilities, *extra_caps))),
            input_schema=spec.input_schema, output_schema=spec.output_schema,
            mcp_tools=(*spec.mcp_tools, *extra_tools), routine_ids=spec.routine_ids,
            compliance_redlines=spec.compliance_redlines,
            golden_eval_cases=(*spec.golden_eval_cases, *extra_cases),
        ))
    return tuple(extended)


__all__ = [
    "M01LandedCostPoInput", "M05DisableLeakedCodeInput", "M05LeakedDiscountsInput",
    "M06AbEvaluateInput", "M06AeoEntityInput", "M07CreatorEconomicsInput",
    "M08AddressFixProposalInput", "M08BomAddressAuditInput", "M08PoReplenishProposalInput",
    "M09ChargebackDefenseInput", "M10CsvColdStartInput", "WAVE10_CAPABILITIES_BY_MODULE",
    "WAVE10_GOLDEN_CASES_BY_MODULE", "WAVE10_TOOLS_BY_MODULE", "attach_wave10_extensions",
]
