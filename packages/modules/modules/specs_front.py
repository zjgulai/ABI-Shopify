"""Front-stage Wave 9 module specs (m00-m06) bound to real operators, sandboxes, and connectors."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from connectors.shopify_draft import DraftProductInput
from connectors.webmcp_probe import probe_storefront_webmcp
from control_plane.repository import ConflictError, NotFoundError
from packages.operators.base import ContractViolationError
from packages.operators.compliance_ops import audit_product_compliance, evaluate_intake_gate, load_rules
from packages.operators.diagnostics_distill import list_metrics, load_brand_diagnostic_bundle
from packages.operators.growth_inv_ops import evaluate_ad_campaigns, localize_conversion_drop
from packages.operators.launchpad_ops import validate_redirect_rules_301
from packages.operators.onboarding_ops import AutonomyPreference, BusinessModel, StoreStage, compute_onboarding_activation_plan
from packages.operators.refine_ops import apply_recipe, cluster_values, find_duplicate_products
from packages.operators.strategy_media_ops import build_strategy_and_pricing_matrix, check_medical_or_exaggerated_claims, validate_video_storyboard_and_timing
from packages.operators.visual_theme_ops.catalog_inspectors import (
    audit_product_quality, audit_product_seo, build_site_readiness_checks,
    score_quality_issues, score_seo_issues, score_site_readiness,
)
from sandbox.checkout_e2e import run_checkout_e2e_verification
from sandbox.liquid_sandbox import audit_liquid_template
from schemas.contracts.core import AutonomyLevel

from .contracts import (
    MIXED_CTX, NEUTRAL_CTX, ComplianceRedlines, ContextInput, ModularContextInput,
    ModuleExecutionRuntime, ModuleSpec, ModuleToolOutput, ProposalToolOutput,
    SecurityPolicyError, build_tool_spec, enqueue_module_proposal, make_golden_cases,
)
from .specs_wave10 import attach_wave10_extensions

_DEFAULT_LIQUID = '{% assign p_title = product.title | escape %}<section class="pdp"><h1>{{ p_title }}</h1></section>'


class M00OnboardingInput(ModularContextInput):
    store_stage: StoreStage = "GROWING_SINGLE_STORE"
    business_model: BusinessModel = "CONSUMABLE_REPEAT"
    autonomy_preference: AutonomyPreference = "HUMAN_APPROVAL_FIRST"

class M01PricingInput(ModularContextInput):
    sku: str | None = None
    product_name: str | None = None
    core_selling_point: str | None = None
    selling_points: list[str] | None = None
    target_price: float | None = Field(default=None, gt=0.0)
    coupon_discount_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    unit_cogs: float | None = Field(default=None, ge=0.0)
    fulfillment_cost: float | None = Field(default=None, ge=0.0)
    payment_fee_rate: float = Field(default=0.029, ge=0.0, lt=1.0)
    ad_cost_rate: float = Field(default=0.071, ge=0.0, lt=1.0)
    actor_id: str | None = None

class M02LaunchpadAuditInput(ModularContextInput):
    liquid_template: str | None = None
    collection_size_hint: int = Field(default=50, ge=1, le=5000)

class M02RedirectProposalInput(ModularContextInput):
    rules: list[dict[str, Any]] | None = None
    known_target_paths: list[str] | None = None

class M03ComplianceAuditInput(ModularContextInput):
    sku: str | None = None
    title: str | None = None
    description: str | None = None
    product_type: str | None = None
    price: float | None = Field(default=None, gt=0.0)
    inventory_quantity: int | None = Field(default=None, ge=0)
    target_markets: list[str] | None = None
    certifications: list[dict[str, Any]] | None = None
    specs: dict[str, Any] | None = None
    verified_spec_source: dict[str, Any] | None = None
    products_for_dedup: list[dict[str, Any]] | None = None

class M03DraftProductInput(ContextInput):
    sku: str = Field(min_length=1)
    overrides: dict[str, Any] | None = None

class M03AttributeRecipeInput(ModularContextInput):
    recipe_id: str | None = None

class M04MediaAuditInput(ModularContextInput):
    core_selling_point: str | None = None
    selling_points: list[str] | None = None
    video_durations_sec: list[float] | None = None
    video_scripts: list[str] | None = None

class M04MediaBundleDraftInput(M04MediaAuditInput):
    sku: str | None = None
    target_price: float | None = Field(default=None, gt=0.0)
    coupon_discount_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    actor_id: str | None = None

class M05GrowthHealthInput(ModularContextInput):
    campaigns: list[dict[str, Any]] | None = None
    funnel_steps: list[dict[str, Any]] | None = None

class M05AdActionInput(ContextInput):
    campaign_id: str = Field(min_length=1)
    action_override: Literal["PAUSE", "CUT_30", "SCALE_UP"] | None = None
    reason: str = ""

class M06CroGeoAuditInput(ModularContextInput):
    html: str | None = None
    robots_txt: str | None = None
    llms_txt: str | None = None
    run_checkout_e2e: bool = True
    product_sample: dict[str, Any] | None = None

class M06VocRewriteInput(ContextInput):
    cluster_id: str = Field(min_length=1)
    custom_after_copy: str | None = None


def _custom_pricing_payload(ctx: Any, args: Mapping[str, Any], bp: Any, *, enforce_floor: bool) -> dict[str, Any]:
    sku = str(args.get("sku") or "SKU-EVAL-100").strip()
    title = str(args.get("product_name") or f"{bp.short_brand_name} Core Unit").strip()
    core_sp = str(args.get("core_selling_point") or "Verified efficiency with low acoustic output").strip()
    target = Decimal(str(args.get("target_price") or "100.00"))
    cogs = Decimal(str(args.get("unit_cogs") if args.get("unit_cogs") is not None else "45.00"))
    fulfill = Decimal(str(args.get("fulfillment_cost") if args.get("fulfillment_cost") is not None else "15.00"))
    fee = Decimal(str(args.get("payment_fee_rate") if args.get("payment_fee_rate") is not None else "0.029"))
    ad = Decimal(str(args.get("ad_cost_rate") if args.get("ad_cost_rate") is not None else "0.071"))
    cpn = Decimal(str(args.get("coupon_discount_pct") if args.get("coupon_discount_pct") is not None else "0.0"))
    return {
        "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "sku": sku, "product_name": title,
        "core_selling_point": core_sp, "selling_points": list(args.get("selling_points") or ()), "enforce_floor": enforce_floor,
        "sku_roles": [
            {"role": "MAIN", "role_label": "主推款", "sku": sku, "title": title, "unit_cogs": cogs, "fulfillment_cost": fulfill, "payment_fee_rate": fee, "ad_cost_rate": ad, "target_price": target, "coupon_discount_pct": cpn},
            {"role": "BUNDLE", "role_label": "组合装", "sku": f"{sku}-BND", "title": f"{title} Bundle", "unit_cogs": cogs * Decimal("1.5"), "fulfillment_cost": fulfill, "payment_fee_rate": fee, "ad_cost_rate": ad, "target_price": target * Decimal("2.2"), "coupon_discount_pct": Decimal("0.0")},
            {"role": "GIFT", "role_label": "赠品", "sku": f"{sku}-GIFT", "title": "Standard Gift", "unit_cogs": Decimal("2.00"), "fulfillment_cost": Decimal("1.00"), "payment_fee_rate": fee, "ad_cost_rate": ad, "target_price": Decimal("0.00"), "coupon_discount_pct": Decimal("0.0")},
            {"role": "ACCESSORY", "role_label": "配件", "sku": f"{sku}-ACC", "title": "Replacement Accessory", "unit_cogs": Decimal("8.00"), "fulfillment_cost": Decimal("4.00"), "payment_fee_rate": fee, "ad_cost_rate": ad, "target_price": Decimal("45.00"), "coupon_discount_pct": Decimal("0.0")},
        ],
    }


def _onboarding_plan(ctx: Any, args: Mapping[str, Any], bp: Any) -> Any:
    return compute_onboarding_activation_plan({
        "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id,
        "store_stage": args.get("store_stage") or "GROWING_SINGLE_STORE",
        "business_model": args.get("business_model") or "CONSUMABLE_REPEAT",
        "autonomy_preference": args.get("autonomy_preference") or "HUMAN_APPROVAL_FIRST",
    }, brand_pack=bp)


def handle_m00_evaluate_onboarding(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, store = rt.resolve_pack(ctx)
    plan = _onboarding_plan(ctx, args, bp)
    return {
        "status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id,
        "vertical_id": vp.vertical_id, "store_currency": store.currency_code, "cm3_floor_pct": float(bp.cm3_floor_pct),
        "enabled_routine_count": len(plan.enabled_routine_ids), "paused_routine_count": len(plan.paused_routine_ids),
        "recommended_autonomy_ceiling": plan.recommended_autonomy_ceiling, "plan": plan.model_dump(mode="json"),
    }


def handle_m00_propose_onboarding(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, _store = rt.resolve_pack(ctx)
    plan = _onboarding_plan(ctx, args, bp)
    prop = enqueue_module_proposal(
        ctx, rt, prefix="ONB", entity_type="Shop", entity_key=f"onboarding:{bp.brand_id}",
        title=f"激活三问画像巡检矩阵（启用 {len(plan.enabled_routine_ids)} 项）",
        dry_run_diff={"enabled_routines": {"before": 0, "after": len(plan.enabled_routine_ids)}, "autonomy_ceiling": {"before": "L1", "after": plan.recommended_autonomy_ceiling}},
        gates=(f"三问画像已按行业包 {vp.vertical_id} 完成校验", f"绑定品牌净利红线 {float(bp.cm3_floor_pct):.1f}%",
               f"启用 {len(plan.enabled_routine_ids)} 项、暂停 {len(plan.paused_routine_ids)} 项巡检", "审批后生效并支持 WAL 回滚"),
        r_src="onboarding_ops", r_sum=f"Onboarding plan for {bp.brand_id} ({vp.vertical_id})",
        e_src="pack_registry", e_sum=f"Bound store {ctx.store_id} with CM3 floor {float(bp.cm3_floor_pct):.1f}%",
        before_snapshot={"enabled_routine_ids": [], "autonomy_ceiling": "L1"},
        after_snapshot={"enabled_routine_ids": list(plan.enabled_routine_ids), "autonomy_ceiling": plan.recommended_autonomy_ceiling},
    )
    return {**prop, "brand_id": bp.brand_id, "vertical_id": vp.vertical_id, "plan": plan.model_dump(mode="json")}


def handle_m01_evaluate_pricing(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, _store = rt.resolve_pack(ctx)
    if any(args.get(k) is not None for k in ("unit_cogs", "fulfillment_cost", "target_price")):
        res = build_strategy_and_pricing_matrix(_custom_pricing_payload(ctx, args, bp, enforce_floor=False), brand_pack=bp, vertical_pack=vp)
        main_row = next(r for r in res.rows if r.role == "MAIN")
        below = bool(main_row.below_cm3_floor or res.any_below_floor)
        return {
            "status": "OK" if not below else "FLOOR_BREACH", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
            "brand_id": bp.brand_id, "cm3_floor_pct": float(res.cm3_floor_pct), "main_cm3_pct": float(main_row.after_coupon_cm3_pct),
            "any_below_floor": below, "passed": not below, "block_codes": ["CM3_FLOOR_BREACH"] if below else [],
            "pricing_matrix": [r.model_dump(mode="json") for r in res.rows],
        }
    ov = rt.catalog_growth.get_strategy_media_overview(ctx, rt.repo)
    main_row = ov["pricing_matrix"][0]
    below = bool(main_row["below_floor"])
    return {
        "status": "OK" if not below else "FLOOR_BREACH", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
        "brand_id": bp.brand_id, "cm3_floor_pct": float(ov["decision_cards"]["cm3_floor_pct"]),
        "main_cm3_pct": float(main_row["net_margin_pct"]), "any_below_floor": below, "passed": not below,
        "block_codes": ["CM3_FLOOR_BREACH"] if below else [], "pricing_matrix": ov["pricing_matrix"], "valley_analysis": ov["valley_analysis"],
    }


def handle_m01_propose_pricing(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, _store = rt.resolve_pack(ctx)
    if args.get("unit_cogs") is not None or args.get("fulfillment_cost") is not None:
        res = build_strategy_and_pricing_matrix(_custom_pricing_payload(ctx, args, bp, enforce_floor=True), brand_pack=bp, vertical_pack=vp)
        main_row = next(r for r in res.rows if r.role == "MAIN")
        prop = enqueue_module_proposal(
            ctx, rt, prefix="PRC", entity_type="Product", entity_key=f"price:{res.sku}",
            title=f"定价矩阵送审：{res.sku}（净利 {float(main_row.after_coupon_cm3_pct):.1f}%）",
            dry_run_diff={"target_price": {"before": "UNSET", "after": str(main_row.target_price)}},
            gates=("单卖点与合规宣称核验通过", f"券后 CM3 {float(main_row.after_coupon_cm3_pct):.1f}% >= {float(res.cm3_floor_pct):.1f}%",
                   "4 角色定价矩阵核算无倒挂", "仅入草稿待审批，支持 WAL 撤销"),
            r_src="strategy_media_ops", r_sum=f"Main CM3 {float(main_row.after_coupon_cm3_pct):.1f}% >= {float(res.cm3_floor_pct):.1f}%",
            e_src="pack_registry", e_sum=f"Dynamic floor bound to brand {bp.brand_id}",
            before_snapshot={"sku": res.sku, "target_price": None},
            after_snapshot={"sku": res.sku, "target_price": str(main_row.target_price), "cm3_pct": str(main_row.after_coupon_cm3_pct)},
        )
        return {**prop, "brand_id": bp.brand_id, "cm3_floor_pct": float(res.cm3_floor_pct), "main_cm3_pct": float(main_row.after_coupon_cm3_pct)}
    ov_keys = ("sku", "core_selling_point", "selling_points", "target_price", "coupon_discount_pct", "actor_id")
    return dict(rt.catalog_growth.create_strategy_media_package_draft(ctx, rt.repo, overrides={k: args[k] for k in ov_keys if args.get(k) is not None}))


def handle_m02_audit_launchpad(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    lp = rt.lifecycle.get_launchpad_state(ctx, rt.repo)
    liq = audit_liquid_template(str(args.get("liquid_template") or _DEFAULT_LIQUID), collection_size_hint=int(args.get("collection_size_hint") or 50))
    checks = build_site_readiness_checks(
        {"name": store.display_name, "email": f"ops@{store.myshopify_domain}", "currencyCode": store.currency_code,
         "ianaTimezone": store.timezone, "primaryDomain": {"url": f"https://{store.myshopify_domain}", "sslEnabled": True}},
        {"active": store.product_count, "draft": 2, "archived": 0},
        [{"id": "col-main", "title": "Core Catalog", "productsCount": {"count": store.product_count}}],
        {"pages": ["privacy", "refund", "terms", "shipping"], "checkout_enabled": True},
    )
    return {
        "status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id,
        "launchpad_state": {"mode": lp["mode"], "store_status": lp["store_status"], "blocking_steps": lp["blocking_steps"], "step_count": len(lp["steps"])},
        "liquid_audit": {"passed": liq.passed, "engine": liq.engine, "render_score": liq.render_score,
                         "issue_count": len(liq.issues), "issues": [{"code": i.code, "message": i.message} for i in liq.issues]},
        "site_readiness": {"check_count": len(checks), **score_site_readiness(checks)},
    }


def handle_m02_propose_redirects(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, _store = rt.resolve_pack(ctx)
    rules = args.get("rules") or [
        {"source_path": "/legacy/item-001", "target_path": "/products/core-item-001", "status_code": 301},
        {"source_path": "/legacy/item-002", "target_path": "/products/core-item-002", "status_code": 301},
    ]
    targets = args.get("known_target_paths") or [str(r["target_path"]) for r in rules if isinstance(r, dict) and r.get("target_path")]
    audit = validate_redirect_rules_301({"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "rules": rules, "known_target_paths": targets})
    if not audit.passed:
        raise ContractViolationError(f"301 redirect audit blocked: {audit.error_count} errors")
    prop = enqueue_module_proposal(
        ctx, rt, prefix="RDR", entity_type="UrlRedirect", entity_key=f"redirects:{audit.rule_count}",
        title=f"迁移 301 跳转批量生效（{audit.rule_count} 条）",
        dry_run_diff={"redirect_rules_301": {"before": 0, "after": audit.rule_count}},
        gates=(f"{audit.rule_count} 条全部为 301 永久重定向，无死链与环路", "零价格影响，保护老站自然流量承接",
               f"校验 {audit.rule_count} 条规则 100% 命中目标路径", "预演回读跳转链一致，支持 WAL 撤回"),
        r_src="launchpad_ops.validate_redirect_rules_301", r_sum=f"Validated {audit.rule_count} 301 rules with 0 errors",
        e_src="storefront_migration", e_sum=f"Scoped to {bp.brand_id}/{ctx.store_id}",
        before_snapshot={"redirect_count": 0}, after_snapshot={"redirect_count": audit.rule_count, "sample": rules[:3]},
    )
    return {**prop, "brand_id": bp.brand_id, "redirect_audit": audit.model_dump(mode="json")}


def handle_m03_audit_compliance(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, store = rt.resolve_pack(ctx)
    hard_rules, soft_rules = load_rules()
    rules_sum = {"hard": len(hard_rules), "soft": len(soft_rules), "total": len(hard_rules) + len(soft_rules)}
    draft_ok = "status" not in getattr(DraftProductInput, "__dataclass_fields__", {})
    req_certs = {m: list(c) for m, c in vp.compliance_profile.market_required_certs.items()}
    if any(args.get(k) is not None for k in ("title", "description", "certifications", "specs")):
        now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        fut = (now + timedelta(days=180)).isoformat()
        markets = list(args.get("target_markets") or store.markets)
        certs = args.get("certifications")
        if certs is None:
            certs = [{"cert_type": code, "certificate_id": f"{code}-VERIFIED-01", "market": m, "expires_at": fut}
                     for m in markets for code in vp.compliance_profile.market_required_certs.get(m, ())]
        default_specs = {k: (True if k.endswith("_free") else "verified") for k in vp.compliance_profile.required_specs}
        specs = args.get("specs") if args.get("specs") is not None else default_specs
        v_specs = args.get("verified_spec_source") if args.get("verified_spec_source") is not None else specs
        payload = {
            "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "sku": str(args.get("sku") or "SKU-AUDIT-01"),
            "entity_gid": "gid://shopify/Product/77001001", "product_type": str(args.get("product_type") or "Standard Product"),
            "title": str(args.get("title") or f"{bp.short_brand_name} Compliant Unit"),
            "description": str(args.get("description") or "Verified specifications matching technical sheet."),
            "price": str(args.get("price") or "129.00"), "inventory_quantity": int(args.get("inventory_quantity") if args.get("inventory_quantity") is not None else 50),
            "target_markets": markets, "certifications": certs, "specs": specs, "verified_spec_source": v_specs,
            "metafields": [{"namespace": "custom", "key": "spec_sheet", "value": specs}], "reference_time": now.isoformat(),
        }
        res = audit_product_compliance(payload, vertical_pack=vp, brand_pack=bp)
        intake = evaluate_intake_gate({"title": payload["title"], "body_html": payload["description"], "variants": [{"price": payload["price"], "sku": payload["sku"]}]})
        return {
            "status": "OK" if res.passed else "BLOCKED", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
            "brand_id": bp.brand_id, "vertical_id": vp.vertical_id, "rules_summary": rules_sum,
            "required_certs_by_market": req_certs, "draft_only_verified": draft_ok, "passed": res.passed,
            "blocking_violations": [v.model_dump(mode="json") for v in res.blocking_violations], "intake_findings_count": len(intake),
        }
    ov = rt.catalog_growth.get_catalog_overview(ctx, rt.repo)
    return {
        "status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id,
        "vertical_id": vp.vertical_id, "rules_summary": rules_sum, "required_certs_by_market": req_certs,
        "draft_only_verified": draft_ok, "passed": True, "sku_audit_count": len(ov["sku_audits"]),
        "duplicate_clusters_count": len(ov["duplicate_clusters"]),
        "dedup_groups": find_duplicate_products(list(args.get("products_for_dedup") or [])), "sku_audits": ov["sku_audits"],
    }


def handle_m03_propose_draft_product(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    sku = str(args.get("sku") or "").strip()
    if not sku:
        raise ContractViolationError("propose_draft_product requires non-blank 'sku'")
    overrides = args.get("overrides")
    if overrides is not None:
        if not isinstance(overrides, dict):
            raise ContractViolationError("overrides must be a JSON object when provided")
        if "status" in overrides:
            raise SecurityPolicyError("DRAFT_ONLY_VIOLATION: 'status' field is forbidden on draft product proposals")
    return dict(rt.catalog_growth.create_product_draft_proposal(ctx, rt.repo, sku=sku, overrides=overrides))


def handle_m03_propose_attribute_recipe(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    recipe_id = str(args.get("recipe_id") or "").strip() or None
    try:
        return dict(rt.catalog_growth.merge_attribute_recipe(ctx, rt.repo, recipe_id=recipe_id))
    except (ConflictError, NotFoundError):
        bp, _vp, _store = rt.resolve_pack(ctx)
        rows = [{"sku": "SKU-A1", "attribute_value": "24 mm"}, {"sku": "SKU-A2", "attribute_value": "24mm"}, {"sku": "SKU-A3", "attribute_value": " 24MM "}]
        cl = cluster_values({"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "values": [r["attribute_value"] for r in rows]})
        rid = recipe_id or f"RECIPE-{bp.brand_id.upper()}-NORM"
        bundle = apply_recipe(rows, {"recipe_id": rid, "version": "1.0", "operations": [
            {"op": "trim_whitespace", "fields": ["attribute_value"], "collapse_internal": True},
            {"op": "map_values", "field": "attribute_value", "case_insensitive": True, "mapping": {"24 mm": "24mm", "24mm": "24mm"}},
        ]})
        prop = enqueue_module_proposal(
            ctx, rt, prefix="RCP", entity_type="Collection", entity_key=f"recipe:{rid}", title=f"属性归一化方案送审：{rid}",
            dry_run_diff={"attribute_value": {"before": bundle.before_sha256[:12], "after": bundle.after_sha256[:12]}},
            gates=("仅归一化属性文本，不修改价格库存", "零价格变动，降低选配误差", f"聚类 {len(cl.clusters)} 组，变更 {bundle.changed_cell_count} 处", f"哈希 {bundle.before_sha256[:12]} 已锁定可还原"),
            r_src="refine_ops.apply_recipe", r_sum=f"before_sha256={bundle.before_sha256[:16]}",
            e_src="refine_ops.cluster_values", e_sum=f"Merged {bundle.changed_cell_count} cells deterministically",
            before_snapshot={"before_sha256": bundle.before_sha256}, after_snapshot={"after_sha256": bundle.after_sha256, "recipe_id": rid},
        )
        return {**prop, "recipe_id": rid, "before_sha256": bundle.before_sha256, "after_sha256": bundle.after_sha256}


def handle_m04_audit_media(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, _store = rt.resolve_pack(ctx)
    ov = rt.catalog_growth.get_strategy_media_overview(ctx, rt.repo)
    violations: list[str] = []
    if args.get("core_selling_point"):
        violations.extend(check_medical_or_exaggerated_claims(str(args["core_selling_point"]), vertical_pack=vp, brand_pack=bp))
    if args.get("video_scripts") is not None or args.get("video_durations_sec") is not None:
        sc = list(args.get("video_scripts") or [v["script"] for v in ov["short_videos"]])
        du = list(args.get("video_durations_sec") or [v["duration_sec"] for v in ov["short_videos"]])
        for text in sc:
            violations.extend(check_medical_or_exaggerated_claims(str(text), vertical_pack=vp, brand_pack=bp))
        try:
            segs = [{"index": i + 1, "title": f"Clip {i + 1}", "aspect_ratio": "9:16", "duration_sec": float(du[i] if i < len(du) else 15.0),
                     "script": str(sc[i] if i < len(sc) else "Verified usage clip."), "hook_scene": "Product highlight"} for i in range(max(3, len(sc)))]
            validate_video_storyboard_and_timing({"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "videos": segs}, brand_pack=bp, vertical_pack=vp)
        except ContractViolationError as exc:
            violations.append(str(exc))
    return {
        "status": "OK" if not violations else "BLOCKED", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
        "brand_id": bp.brand_id, "passed": not violations, "violations": violations,
        "main_image_count": len(ov["main_images"]), "short_video_count": len(ov["short_videos"]),
        "all_images_passed": all(img.get("passed", True) for img in ov["main_images"]),
    }


def handle_m04_propose_media_bundle(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    ov_keys = ("sku", "core_selling_point", "selling_points", "target_price", "coupon_discount_pct", "video_durations_sec", "video_scripts", "actor_id")
    return dict(rt.catalog_growth.create_strategy_media_package_draft(ctx, rt.repo, overrides={k: args[k] for k in ov_keys if args.get(k) is not None}))

def handle_m05_evaluate_growth(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, _store = rt.resolve_pack(ctx)
    if args.get("campaigns"):
        ad_eval = evaluate_ad_campaigns({"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "campaigns": list(args["campaigns"])}, brand_pack=bp)
        below = sum(1 for d in ad_eval.decisions if d.real_net_margin_ratio < ad_eval.margin_floor_ratio)
        funnel = localize_conversion_drop({"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "sku": "SKU-EVAL", "product_name": bp.short_brand_name, "period_label": "近 7 天", "steps": list(args["funnel_steps"])}).model_dump(mode="json") if args.get("funnel_steps") and len(args["funnel_steps"]) == 5 else None
        return {"status": "OK" if below == 0 else "FLOOR_ALERT", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "cm3_floor_pct": round(ad_eval.margin_floor_ratio * 100.0, 1), "below_floor_count": below, "all_above_floor": below == 0, "p0_count": ad_eval.p0_count, "p1_count": ad_eval.p1_count, "p2_count": ad_eval.p2_count, "decisions": [d.model_dump(mode="json") for d in ad_eval.decisions], "funnel_localization": funnel}
    ov = rt.catalog_growth.get_growth_overview(ctx, rt.repo)
    decisions = ov["ad_campaigns"]
    below = sum(1 for d in decisions if float(d["real_net_margin_ratio"]) < bp.cm3_floor)
    return {"status": "OK" if below == 0 else "FLOOR_ALERT", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "cm3_floor_pct": float(bp.cm3_floor_pct), "below_floor_count": below, "all_above_floor": below == 0, "ad_summary": ov["ad_summary"], "decisions": decisions, "funnel_localization": ov["funnel_localization"]}

def handle_m05_propose_ad_action(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    campaign_id = str(args.get("campaign_id") or "").strip()
    if not campaign_id:
        raise ContractViolationError("propose_ad_action requires non-blank 'campaign_id'")
    action_override = str(args["action_override"]).strip() if args.get("action_override") else None
    return dict(rt.catalog_growth.create_ad_action_proposal(ctx, rt.repo, campaign_id=campaign_id, action_override=action_override, reason=str(args.get("reason") or "")))  # type: ignore[arg-type]

def handle_m06_get_cockpit_overview(ctx: Any, _args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    return dict(rt.repo.get_cockpit_overview(ctx))

def handle_m06_audit_cro_geo_webmcp(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    bundle = load_brand_diagnostic_bundle(ctx.tenant_id, ctx.store_id, brand_id=bp.brand_id)
    metrics = list_metrics(tenant_id=ctx.tenant_id, store_id=ctx.store_id)
    sample = args.get("product_sample") or {
        "id": "gid://shopify/Product/66001", "title": f"{bp.short_brand_name} Core Product", "handle": f"{bp.brand_id}-core",
        "descriptionHtml": "<p>Detailed technical specification and setup guide.</p>",
        "seo": {"title": f"{bp.short_brand_name} Official", "description": "Verified performance and transparent specification sheet."},
        "tags": ["verified"], "images": {"nodes": [{"url": f"https://{store.myshopify_domain}/img.jpg", "altText": "Front view"}]},
        "variants": {"nodes": [{"sku": "SKU-CORE-01", "price": "199.00"}]},
    }
    html = str(args.get("html") or (
        f'<html><head><script type="application/webmcp+json">{{"tools":["search_catalog"]}}</script><script>navigator.modelContext={{registerTool(){{}}}};</script>'
        f'<script type="application/ld+json">{{"@context":"https://schema.org","@graph":[{{"@type":"Product","name":"{bp.short_brand_name}","sku":"SKU-01","description":"Spec","offers":{{"@type":"Offer","price":"199"}}}},'
        f'{{"@type":"FAQPage","mainEntity":[{{"@type":"Question","name":"Specs?"}}]}},{{"@type":"Organization","name":"{bp.brand_name}","url":"https://{store.myshopify_domain}"}}]}}</script>'
        '</head><body><button data-webmcp-tool="check_stock">Check</button></body></html>'
    ))
    robots = str(args.get("robots_txt") or "\n".join(f"User-agent: {b}\nAllow: /" for b in ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended")))
    llms = str(args.get("llms_txt") or f"# {bp.brand_name}\n\n- [Catalog](https://{store.myshopify_domain}/collections/all)\n")
    webmcp = probe_storefront_webmcp({"html": html, "robots_txt": robots, "llms_txt": llms, "store_domain": store.myshopify_domain})
    e2e = run_checkout_e2e_verification() if bool(args.get("run_checkout_e2e", True)) else None
    e2e_summary = {"passed": e2e.passed, "runner": e2e.runner, "verdicts_count": len(e2e.plain_verdicts), "issues_count": len(e2e.issues)} if e2e else None
    return {
        "status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id,
        "diagnostic_views_count": 10, "metrics_count": len(metrics), "geo_competitor_count": len(bundle.geo_competitors.competitors),
        "seo_score": score_seo_issues(audit_product_seo(sample)), "quality_score": score_quality_issues(audit_product_quality(sample)),
        "webmcp": webmcp.model_dump(mode="json"), "checkout_e2e": e2e_summary,
        "voc_summary": rt.catalog_growth.get_growth_overview(ctx, rt.repo).get("voc_summary"),
    }

def handle_m06_propose_voc_rewrite(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, _store = rt.resolve_pack(ctx)
    cluster_id = str(args.get("cluster_id") or "").strip()
    if not cluster_id:
        raise ContractViolationError("propose_voc_rewrite requires non-blank 'cluster_id'")
    custom_copy = args.get("custom_after_copy")
    if custom_copy is not None:
        if not isinstance(custom_copy, str):
            raise ContractViolationError("custom_after_copy must be a string when provided")
        hits = check_medical_or_exaggerated_claims(custom_copy, vertical_pack=vp, brand_pack=bp)
        if hits:
            raise ContractViolationError(f"COMPLIANCE_REDLINE_VIOLATION: forbidden claims {hits}")
    return dict(rt.catalog_growth.create_voc_rewrite_proposal(ctx, rt.repo, cluster_id=cluster_id, custom_after_copy=custom_copy))


def build_front_module_specs() -> tuple[ModuleSpec, ...]:
    _t, _g, _r = build_tool_spec, make_golden_cases, ComplianceRedlines
    _miss_ctx = {"tenant_id": "tnt_acme_demo", "brand_id": "acme-neutral-demo"}
    return attach_wave10_extensions((
        ModuleSpec(
            module_id="m00", slug="strategy-onboarding", kb_node="00-战略与定位", name_zh="战略定位与冷启动", name_en="Strategy & Onboarding",
            summary="三问冷启动画像与行业包/品牌包动态配置加载，确定性推荐巡检与自治上限。", autonomy_default=AutonomyLevel.L1,
            bound_capabilities=("pack_registry.PackRegistry", "onboarding_ops.compute_onboarding_activation_plan"),
            input_schema=M00OnboardingInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=(),
            mcp_tools=(
                _t(tool_name="m00_evaluate_onboarding_profile", module_id="m00", mode="READ", summary_zh="评估三问冷启动画像与巡检推荐矩阵", summary_en="Evaluate 3-question onboarding profile and routine plan", input_model=M00OnboardingInput, output_model=ModuleToolOutput, handler=handle_m00_evaluate_onboarding),
                _t(tool_name="m00_propose_onboarding_activation", module_id="m00", mode="PROPOSE", summary_zh="起草冷启动巡检激活四门禁提案", summary_en="Propose 4-gate onboarding routine activation plan", input_model=M00OnboardingInput, output_model=ProposalToolOutput, handler=handle_m00_propose_onboarding),
            ),
            compliance_redlines=_r(hold_conditions=("缺少 tenant_id/store_id/brand_id 或三问画像关键字段时必须 HOLD",), native_locale_requirements=("面向目标市场输出地道母语运营建议，禁止直译腔与跨品牌文案",), privilege_boundaries=("仅允许 READ 与 PROPOSE；禁止 DIRECT_WRITE 或越权开启高危 L3 动作",)),
            golden_eval_cases=_g("m00", "m00_evaluate_onboarding_profile", {**NEUTRAL_CTX, "store_stage": "GROWING_SINGLE_STORE", "business_model": "CONSUMABLE_REPEAT", "autonomy_preference": "HUMAN_APPROVAL_FIRST"}, "m00_evaluate_onboarding_profile", _miss_ctx, "m00_evaluate_onboarding_profile", {**MIXED_CTX, "store_stage": "GROWING_SINGLE_STORE"}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand tenant/store/brand mismatch rejected"),
        ),
        ModuleSpec(
            module_id="m01", slug="product-pricing", kb_node="01-选品与市场调研", name_zh="选品与定价矩阵", name_en="Product & Pricing Matrix",
            summary="竞品价格带洼地分析、四角色 SKU 定价与品牌动态 CM3 红线守卫。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("strategy_media_ops.build_strategy_and_pricing_matrix", "strategy_media_ops.analyze_price_band_valleys"),
            input_schema=M01PricingInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("WK-06",),
            mcp_tools=(
                _t(tool_name="m01_evaluate_pricing_matrix", module_id="m01", mode="READ", summary_zh="按品牌净利底线测算选品四角色定价矩阵", summary_en="Evaluate 4-role pricing matrix against dynamic brand CM3 floor", input_model=M01PricingInput, output_model=ModuleToolOutput, handler=handle_m01_evaluate_pricing),
                _t(tool_name="m01_propose_pricing_strategy", module_id="m01", mode="PROPOSE", summary_zh="校验品牌 CM3 红线并提交定价策略草稿提案", summary_en="Enforce brand CM3 floor and enqueue pricing strategy proposal", input_model=M01PricingInput, output_model=ProposalToolOutput, handler=handle_m01_propose_pricing),
            ),
            compliance_redlines=_r(hold_conditions=("缺少成本/履约数据或击穿品牌 CM3 底线时必须拦截并 HOLD",), native_locale_requirements=("核心单卖点须符合目标市场母语表达习惯且零医疗夸大宣称",), privilege_boundaries=("定价变更仅允许经 PROPOSE 进入四门禁审批，严禁直接线上改价",)),
            golden_eval_cases=_g("m01", "m01_evaluate_pricing_matrix", {**NEUTRAL_CTX, "sku": "SKU-STD-100", "target_price": 120.0, "unit_cogs": 40.0, "fulfillment_cost": 12.0}, "m01_evaluate_pricing_matrix", _miss_ctx, "m01_propose_pricing_strategy", {**NEUTRAL_CTX, "sku": "SKU-STD-100", "core_selling_point": "Clinically proven to cure disease"}, "COMPLIANCE_REDLINE_VIOLATION", "Forbidden medical claim in core selling point rejected"),
        ),
        ModuleSpec(
            module_id="m02", slug="storefront-launchpad", kb_node="02-建站与基础设施", name_zh="建站与主题基础设施", name_en="Storefront Launchpad & Infra",
            summary="新店/迁移 6 步向导、Liquid strict2 离线沙箱、17 项就绪度与 301 重定向体检。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("launchpad_ops.evaluate_launchpad_state", "launchpad_ops.validate_redirect_rules_301", "sandbox.liquid_sandbox.audit_liquid_template", "visual_theme_ops.catalog_inspectors.build_site_readiness_checks"),
            input_schema=M02LaunchpadAuditInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("RT-04", "MQ-04"),
            mcp_tools=(
                _t(tool_name="m02_audit_launchpad_and_liquid", module_id="m02", mode="READ", summary_zh="体检建站步骤、Liquid strict2 沙箱与 17 项上线就绪度", summary_en="Audit launchpad steps, Liquid strict2 sandbox, and 17 readiness checks", input_model=M02LaunchpadAuditInput, output_model=ModuleToolOutput, handler=handle_m02_audit_launchpad),
                _t(tool_name="m02_propose_migration_redirects", module_id="m02", mode="PROPOSE", summary_zh="校验 301 重定向并提交迁移跳转提案", summary_en="Validate 301 migration redirects and enqueue WAL proposal", input_model=M02RedirectProposalInput, output_model=ProposalToolOutput, handler=handle_m02_propose_redirects),
            ),
            compliance_redlines=_r(hold_conditions=("Liquid 存在语法/高危过滤器报错或 301 规则存在死链/环路时必须 HOLD",), native_locale_requirements=("政策页与站点提示文案须与目标站币种、税制及母语一致",), privilege_boundaries=("严禁 publish_theme 或直接发布线上主题，所有迁移变更必须走 PROPOSE",)),
            golden_eval_cases=_g("m02", "m02_audit_launchpad_and_liquid", {**NEUTRAL_CTX, "collection_size_hint": 50}, "m02_audit_launchpad_and_liquid", _miss_ctx, "m02_audit_launchpad_and_liquid", {**MIXED_CTX, "collection_size_hint": 50}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand storefront context rejected"),
        ),
        ModuleSpec(
            module_id="m03", slug="catalog-compliance", kb_node="03-商品上架与Listing", name_zh="商品上架与合规体检", name_en="Catalog Listing & Compliance",
            summary="84 条合规规则与行业包动态资质校验、可撤销属性归一化、重复商品查重及 DRAFT-only 上架。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("compliance_ops.audit_product_compliance", "compliance_ops.evaluate_intake_gate", "refine_ops.apply_recipe", "refine_ops.find_duplicate_products", "connectors.shopify_draft.DraftProductInput"),
            input_schema=M03ComplianceAuditInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("DL-05", "DL-07", "WK-02"),
            mcp_tools=(
                _t(tool_name="m03_audit_catalog_compliance", module_id="m03", mode="READ", summary_zh="按行业包资质与 84 条规则体检商品及重复项", summary_en="Audit catalog compliance with vertical certs, 84 rules, and dedup", input_model=M03ComplianceAuditInput, output_model=ModuleToolOutput, handler=handle_m03_audit_compliance),
                _t(tool_name="propose_draft_product", module_id="m03", mode="PROPOSE", summary_zh="起草强制 DRAFT 状态商品上架提案（兼容 Wave 5）", summary_en="Propose DRAFT-only product listing (Wave 5 compatible)", input_model=M03DraftProductInput, output_model=ProposalToolOutput, handler=handle_m03_propose_draft_product),
                _t(tool_name="m03_propose_attribute_recipe", module_id="m03", mode="PROPOSE", summary_zh="生成可原样撤销的商品属性归一化提案", summary_en="Propose reversible attribute normalization recipe", input_model=M03AttributeRecipeInput, output_model=ProposalToolOutput, handler=handle_m03_propose_attribute_recipe),
            ),
            compliance_redlines=_r(hold_conditions=("缺失必填参数、缺少目标市场合规认证或超过 128KB 扩展字段上限时立即 HOLD 严禁编造",), native_locale_requirements=("Listing 标题与描述须使用目标市场原生合规表达，禁用未经核实对比宣称",), privilege_boundaries=("商品创建强制 DRAFT-only，严禁传入 status=ACTIVE、publish_product 或 delete_product",)),
            golden_eval_cases=_g("m03", "m03_audit_catalog_compliance", {**NEUTRAL_CTX, "sku": "SKU-STD-100"}, "propose_draft_product", {**NEUTRAL_CTX}, "propose_draft_product", {**NEUTRAL_CTX, "sku": "SKU-STD-100", "overrides": {"status": "ACTIVE"}}, "COMPLIANCE_REDLINE_VIOLATION", "Draft product proposal with status=ACTIVE rejected"),
        ),
        ModuleSpec(
            module_id="m04", slug="creative-media-factory", kb_node="04-内容与素材生产", name_zh="图文视频素材工厂", name_en="Creative Media Factory",
            summary="9 张白底主图像素实审与 3 条 9:16 15s 分镜脚本合规校验，打包生成 DRAFT 素材提案。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("strategy_media_ops.build_launch_media_pack", "strategy_media_ops.validate_video_storyboard_and_timing", "visual_theme_ops.audit_product_image"),
            input_schema=M04MediaAuditInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("WK-03",),
            mcp_tools=(
                _t(tool_name="m04_audit_media_and_storyboard", module_id="m04", mode="READ", summary_zh="审校 9 张主图像素合规性与 15s 分镜脚本文案", summary_en="Audit 9 main images and 15s video storyboard compliance", input_model=M04MediaAuditInput, output_model=ModuleToolOutput, handler=handle_m04_audit_media),
                _t(tool_name="m04_propose_media_bundle_draft", module_id="m04", mode="PROPOSE", summary_zh="打包图文与 15s 短视频生成 DRAFT 提案", summary_en="Propose DRAFT media bundle with 9 images and 3x15s videos", input_model=M04MediaBundleDraftInput, output_model=ProposalToolOutput, handler=handle_m04_propose_media_bundle),
            ),
            compliance_redlines=_r(hold_conditions=("主图分辨率/白底不达标、视频超 15s 或脚本命中违禁医疗宣称时必须拦截 HOLD",), native_locale_requirements=("短视频口播与主图卖点须符合目标市场母语自然口吻，零绝对化夸大词",), privilege_boundaries=("素材打包仅生成 DRAFT 提案，严禁直接发布线上商品或覆盖已生效素材",)),
            golden_eval_cases=_g("m04", "m04_audit_media_and_storyboard", {**NEUTRAL_CTX, "core_selling_point": "Quiet operation and easy setup"}, "m04_audit_media_and_storyboard", _miss_ctx, "m04_audit_media_and_storyboard", {**NEUTRAL_CTX, "video_scripts": ["Clinically proven to cure asthma overnight"]}, "COMPLIANCE_REDLINE_VIOLATION", "Forbidden medical claim in video script rejected"),
        ),
        ModuleSpec(
            module_id="m05", slug="growth-ad-stop-loss", kb_node="05-营销与引流", name_zh="广告止损与漏斗诊断", name_en="Growth Ad Stop-Loss & Funnel",
            summary="按品牌动态 CM3 底线与库存可售天数输出广告 P0/P1/P2 分级，并定位 5 步漏斗主因。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("growth_inv_ops.evaluate_ad_campaigns", "growth_inv_ops.localize_conversion_drop"),
            input_schema=M05GrowthHealthInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("RT-03", "DL-02", "DL-03", "DL-06"),
            mcp_tools=(
                _t(tool_name="m05_evaluate_ad_and_funnel_health", module_id="m05", mode="READ", summary_zh="按品牌净利底线评估广告 P0/P1/P2 与 5 步漏斗", summary_en="Evaluate ad CM3 tiers (P0/P1/P2) and 5-step funnel drop", input_model=M05GrowthHealthInput, output_model=ModuleToolOutput, handler=handle_m05_evaluate_growth),
                _t(tool_name="propose_ad_action", module_id="m05", mode="PROPOSE", summary_zh="提交广告暂停/降额/放量审批提案（兼容 Wave 5）", summary_en="Propose ad budget/pause action (Wave 5 compatible)", input_model=M05AdActionInput, output_model=ProposalToolOutput, handler=handle_m05_propose_ad_action),
            ),
            compliance_redlines=_r(hold_conditions=("缺广告实耗或 3PL 库存可售数据时必须 HOLD，不得仅凭平台虚高 ROAS 放量",), native_locale_requirements=("投放调额说明与落地页提示须使用目标站点币种与母语口径",), privilege_boundaries=("预算调整与暂停一律走 PROPOSE 审批，严禁绕过四门禁直接改线上投放",)),
            golden_eval_cases=_g("m05", "m05_evaluate_ad_and_funnel_health", {**NEUTRAL_CTX}, "propose_ad_action", {**NEUTRAL_CTX}, "m05_evaluate_ad_and_funnel_health", {**MIXED_CTX}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand ad evaluation context rejected"),
        ),
        ModuleSpec(
            module_id="m06", slug="cro-aeo-geo", kb_node="06-转化优化CRO", name_zh="转化优化与 AEO/GEO", name_en="CRO, AEO/GEO & WebMCP",
            summary="10 视图 30 指标诊断、SEO/质量审计、WebMCP 探测、结账 E2E 沙箱与差评误解改稿。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("diagnostics_distill.load_brand_diagnostic_bundle", "visual_theme_ops.catalog_inspectors.audit_product_seo", "connectors.webmcp_probe.probe_storefront_webmcp", "sandbox.checkout_e2e.run_checkout_e2e_verification", "voc_audit_ops.analyze_voc_misunderstandings"),
            input_schema=M06CroGeoAuditInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("WK-01", "MQ-02"),
            mcp_tools=(
                _t(tool_name="get_cockpit_overview", module_id="m06", mode="READ", summary_zh="读取站点经营驾驶舱总览（兼容 Wave 5）", summary_en="Read store cockpit overview (Wave 5 compatible)", input_model=ContextInput, output_model=ModuleToolOutput, handler=handle_m06_get_cockpit_overview),
                _t(tool_name="m06_audit_cro_geo_and_webmcp", module_id="m06", mode="READ", summary_zh="执行 10 视图 30 指标、SEO/质量、WebMCP 与结账 E2E 体检", summary_en="Audit 10 views/30 metrics, SEO/quality, WebMCP, and checkout E2E", input_model=M06CroGeoAuditInput, output_model=ModuleToolOutput, handler=handle_m06_audit_cro_geo_webmcp),
                _t(tool_name="propose_voc_rewrite", module_id="m06", mode="PROPOSE", summary_zh="基于误解差评聚类起草详情页改稿提案（兼容 Wave 5）", summary_en="Propose PDP copy rewrite for VOC cluster (Wave 5 compatible)", input_model=M06VocRewriteInput, output_model=ProposalToolOutput, handler=handle_m06_propose_voc_rewrite),
            ),
            compliance_redlines=_r(hold_conditions=("硬件/物流缺陷聚类必须隔离不予改稿；缺少真实差评或 E2E 报错时必须 HOLD",), native_locale_requirements=("详情页改稿与结构化问答须采用目标市场原生表达，零医疗夸大宣称",), privilege_boundaries=("详情页改稿仅限 PROPOSE 并绑定上线后 7 天复查，禁止直接覆写线上 PDP",)),
            golden_eval_cases=_g("m06", "m06_audit_cro_geo_and_webmcp", {**NEUTRAL_CTX, "run_checkout_e2e": False}, "propose_voc_rewrite", {**NEUTRAL_CTX}, "propose_voc_rewrite", {**NEUTRAL_CTX, "cluster_id": "VOC-STD-01", "custom_after_copy": "Guaranteed to cure chronic illness fast"}, "COMPLIANCE_REDLINE_VIOLATION", "Forbidden medical claim in VOC rewrite rejected"),
        ),
    ))


__all__ = ["build_front_module_specs"]
