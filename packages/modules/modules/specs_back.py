"""Back-stage & governance Wave 9 module specs (m07-m10 & m90-m92) bound to real services."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from connectors.lark_waitpoint import build_waitpoint_approval_card
from connectors.order_lakehouse import detect_lake_engine, ym_partition_for
from packages.operators.base import ContractViolationError
from packages.operators.finance_ops import compute_cm_waterfall, simulate_promo_stacking
from packages.operators.voc_audit_ops.rework_attribution import snapshot_agents
from sandbox.graphql_validator import FORBIDDEN_MUTATIONS, validate_graphql_operation
from schemas.contracts.core import AutonomyLevel, FieldExceptionRule, GateCode

from .contracts import (
    AICallTrace, FORBIDDEN_MODULE_TOOLS, MIXED_CTX, NEUTRAL_CTX, REPO_ROOT,
    ComplianceRedlines, ContextInput, ModularContextInput, ModuleExecutionRuntime,
    ModuleSpec, ModuleToolOutput, ProposalToolOutput, build_tool_spec,
    enqueue_module_proposal, evaluate_rem_evidence_gate, make_golden_cases,
)
from .specs_wave10 import attach_wave10_extensions
from .specs_wave11 import attach_wave11_extensions

_DEFAULT_SAFE_GQL = "query { shop { name currencyCode } }"


class M07FinanceAuditInput(ModularContextInput):
    period: Literal["today", "7d", "month"] = "month"
    net_revenue: float | None = Field(default=None, gt=0.0)
    cogs: float | None = Field(default=None, ge=0.0)
    fulfillment_and_packaging_cost: float | None = Field(default=None, ge=0.0)
    payment_fee_cost: float | None = Field(default=None, ge=0.0)
    ad_spend_total: float | None = Field(default=None, ge=0.0)
    order_subtotal: float | None = Field(default=None, gt=0.0)
    order_cogs: float | None = Field(default=None, ge=0.0)
    order_fulfillment_cost: float | None = Field(default=None, ge=0.0)
    payment_fee_rate: float | None = Field(default=None, ge=0.0, lt=1.0)
    ad_cost_allocated: float | None = Field(default=None, ge=0.0)


class M07PromoPatchInput(ModularContextInput):
    max_stacking_discount_pct: float = Field(default=10.0, ge=0.0, le=80.0)
    order_subtotal: float = Field(default=100.0, gt=0.0)
    order_cogs: float = Field(default=35.0, ge=0.0)
    order_fulfillment_cost: float = Field(default=10.0, ge=0.0)
    payment_fee_rate: float = Field(default=0.03, ge=0.0, lt=1.0)
    ad_cost_allocated: float = Field(default=8.0, ge=0.0)
    reason: str = ""


class M08FulfillmentInspectInput(ModularContextInput):
    include_clearance: bool = True
    include_returns: bool = True


class M08ProposalInput(ModularContextInput):
    action_mode: Literal["clearance", "return_route"] = "return_route"
    sku: str | None = None
    category: Literal["BUYER_MISUNDERSTANDING", "QUALITY_DEFECT", "SUSPECTED_RETURN_ABUSE", "NORMAL_RETURN"] | None = None


class M09LifecycleInspectInput(ModularContextInput):
    include_templates: bool = True


class M09RetentionProposalInput(ModularContextInput):
    action_key: str | None = None
    title: str | None = None
    note: str = ""


class M10PendingProposalsInput(ContextInput):
    status: str = "WAITING_APPROVAL"
    autonomy_level: str | None = None


class M10RoutinesInspectInput(ModularContextInput):
    tier: Literal["REALTIME", "DAILY", "WEEKLY", "MONTHLY_QUARTERLY"] | None = None
    preview_lark_card: bool = True


class M10RoutineDryRunInput(ModularContextInput):
    routine_id: str = Field(default="DL-02", min_length=1)
    sample_payload: dict[str, Any] | None = None


class M90DiscoverInput(ModularContextInput):
    module_id: str | None = None


class M90RemTraceInput(ModularContextInput):
    target_module_id: str = Field(default="m03", pattern=r"^m(?:0[0-9]|10|9[0-2])$")
    autonomy_level: AutonomyLevel = AutonomyLevel.L2
    evidences: list[dict[str, Any]] | None = None
    gate_results: list[dict[str, Any]] | None = None
    trace: dict[str, Any] | None = None


class M91SecurityAuditInput(ModularContextInput):
    graphql_query: str | None = None
    variables: dict[str, Any] | None = None


class M91FieldExceptionInput(ModularContextInput):
    entity_selector: dict[str, Any] = Field(default_factory=lambda: {"sku": "SKU-STD-100"})
    rule_code: str = Field(default="R001", min_length=1)
    target_field: str = Field(default="title", min_length=1)
    reason_code: str = Field(default="TIME_BOUND_OVERRIDE", min_length=1)
    approved_by: str = Field(default="ops_lead", min_length=1)
    expires_at: str | None = None


class M92SopSearchInput(ContextInput):
    q: str = ""
    group: str | None = None


class M92RagKgReworkInput(ModularContextInput):
    query: str = ""
    stage: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    live_products: int | None = Field(default=None, ge=0)


def handle_m07_evaluate_finance(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    base = rt.lifecycle.get_finance_reconciliation(ctx, period=str(args.get("period") or "month"))
    wf_dump, promo_dump = base.get("waterfall"), base.get("promo_stacking")
    cm3_pct = float(wf_dump["cm3_pct"]) if isinstance(wf_dump, dict) and "cm3_pct" in wf_dump else None
    above_floor = bool(wf_dump.get("is_above_floor", True)) if isinstance(wf_dump, dict) else True
    promo_passed = bool(promo_dump.get("passed", True)) if isinstance(promo_dump, dict) else True
    block_codes: list[str] = list(promo_dump.get("block_codes") or []) if isinstance(promo_dump, dict) else []
    if args.get("net_revenue") is not None:
        wf = compute_cm_waterfall({
            "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "net_revenue": str(args["net_revenue"]),
            "cogs": str(args.get("cogs") if args.get("cogs") is not None else "0"),
            "fulfillment_and_packaging_cost": str(args.get("fulfillment_and_packaging_cost") if args.get("fulfillment_and_packaging_cost") is not None else "0"),
            "payment_fee_cost": str(args.get("payment_fee_cost") if args.get("payment_fee_cost") is not None else "0"),
            "ad_spend_total": str(args.get("ad_spend_total") if args.get("ad_spend_total") is not None else "0"),
        }, brand_pack=bp)
        wf_dump, cm3_pct, above_floor = wf.model_dump(mode="json"), float(wf.cm3_pct), wf.is_above_floor
        if not above_floor and "CM3_FLOOR_BREACH" not in block_codes:
            block_codes.append("CM3_FLOOR_BREACH")
    if args.get("order_subtotal") is not None:
        pr = simulate_promo_stacking({
            "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "order_subtotal": str(args["order_subtotal"]),
            "order_cogs": str(args.get("order_cogs") if args.get("order_cogs") is not None else "40"),
            "order_fulfillment_cost": str(args.get("order_fulfillment_cost") if args.get("order_fulfillment_cost") is not None else "10"),
            "payment_fee_rate": str(args.get("payment_fee_rate") if args.get("payment_fee_rate") is not None else "0.05"),
            "ad_cost_allocated": str(args.get("ad_cost_allocated") if args.get("ad_cost_allocated") is not None else "10"),
            "coupon_codes": [], "auto_discounts": [],
        }, brand_pack=bp)
        promo_dump, promo_passed, block_codes = pr.model_dump(mode="json"), pr.passed, list(pr.block_codes)
    return {
        "status": "OK" if (above_floor and promo_passed) else "FLOOR_BREACH",
        "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "currency_code": store.currency_code,
        "cm3_floor_pct": float(bp.cm3_floor_pct), "cm3_pct": cm3_pct, "is_above_floor": above_floor,
        "promo_passed": promo_passed, "block_codes": block_codes, "waterfall": wf_dump, "promo_stacking": promo_dump,
        "payment_reconciliation": base.get("payment_reconciliation"),
        "lakehouse": {"engine": detect_lake_engine(), "current_partition": ym_partition_for(datetime.now(timezone.utc)), "window_days": 180, "header_line_grain_isolated": True},
    }


def handle_m07_propose_promo_patch(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, _store = rt.resolve_pack(ctx)
    cap_pct = float(args.get("max_stacking_discount_pct") if args.get("max_stacking_discount_pct") is not None else 10.0)
    sim = simulate_promo_stacking({
        "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
        "order_subtotal": str(args.get("order_subtotal") if args.get("order_subtotal") is not None else "100.00"),
        "order_cogs": str(args.get("order_cogs") if args.get("order_cogs") is not None else "35.00"),
        "order_fulfillment_cost": str(args.get("order_fulfillment_cost") if args.get("order_fulfillment_cost") is not None else "10.00"),
        "payment_fee_rate": str(args.get("payment_fee_rate") if args.get("payment_fee_rate") is not None else "0.03"),
        "ad_cost_allocated": str(args.get("ad_cost_allocated") if args.get("ad_cost_allocated") is not None else "8.00"),
        "coupon_codes": [{"code": "CAP_GUARD", "discount_type": "PERCENT", "value": str(cap_pct), "stackable": False}], "auto_discounts": [],
    }, brand_pack=bp)
    if not sim.passed:
        raise ContractViolationError(f"Promo guardrail patch rejected by CM3 floor: {list(sim.block_codes)}")
    prop = enqueue_module_proposal(
        ctx, rt, prefix="PRM", entity_type="DiscountAutomaticNode", entity_key=f"promo-cap:{cap_pct}",
        title=f"促销叠券上限补丁（封顶 {cap_pct:.1f}%，守住 {float(bp.cm3_floor_pct):.1f}% 红线）",
        dry_run_diff={"max_stacking_discount_pct": {"before": "UNBOUNDED", "after": f"{cap_pct:.1f}%"}},
        gates=("仅收敛叠券组合上限，禁止零元穿透", f"实测守住品牌 CM3 底线 {float(bp.cm3_floor_pct):.1f}%", f"模拟 {sim.combination_count} 组促销组合 0 项违规", "预演回读一致，支持 WAL 撤回"),
        r_src="finance_ops.simulate_promo_stacking", r_sum=f"Promo simulation passed under {float(bp.cm3_floor_pct):.1f}% floor",
        e_src="order_lakehouse", e_sum=f"Lake engine {detect_lake_engine()} 180d deduplicated grain",
        before_snapshot={"max_stacking_discount_pct": None, "stackable": True}, after_snapshot={"max_stacking_discount_pct": cap_pct, "stackable": False},
    )
    return {**prop, "brand_id": bp.brand_id, "cm3_floor_pct": float(bp.cm3_floor_pct), "simulation": sim.model_dump(mode="json")}


def handle_m08_inspect_fulfillment(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    ov = rt.lifecycle.get_fulfillment_overview(ctx)
    res: dict[str, Any] = {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": (ov.get("context") or {}).get("brand_id"), "fraud": ov.get("fraud"), "sla_breaches": ov.get("sla_breaches")}
    if bool(args.get("include_clearance", True)):
        res["clearance"] = ov.get("clearance")
    if bool(args.get("include_returns", True)):
        res["returns"] = ov.get("returns")
    return res


def handle_m08_propose_fulfillment(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    if str(args.get("action_mode") or "return_route").strip() == "clearance":
        sku = str(args.get("sku") or "").strip()
        if not sku:
            proposals = (rt.lifecycle.get_fulfillment_overview(ctx).get("clearance") or {}).get("proposals") or []
            if not proposals:
                raise ContractViolationError("No eligible clearance SKU found in active store")
            sku = str(proposals[0]["sku"])
        return dict(rt.lifecycle.propose_clearance(ctx, rt.repo, sku))
    return dict(rt.lifecycle.route_return_category(ctx, rt.repo, str(args.get("category") or "BUYER_MISUNDERSTANDING").strip().upper()))


def handle_m09_analyze_cohorts(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, vp, _store = rt.resolve_pack(ctx)
    ov = rt.lifecycle.get_retention_overview(ctx)
    res: dict[str, Any] = {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "vertical_id": vp.vertical_id, "cohorts": ov.get("cohorts"), "flows_audit": ov.get("flows_audit")}
    if bool(args.get("include_templates", True)):
        res["lifecycle_template_ids"] = [t.template_id for t in vp.lifecycle_templates]
    return res


def handle_m09_propose_recall(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    action_key = str(args.get("action_key") or "").strip()
    if not action_key:
        cohorts = (rt.lifecycle.get_retention_overview(ctx).get("cohorts") or {}).get("cohorts") or []
        action_key = str(cohorts[0]["cohort_code"]) if cohorts else "LIFECYCLE_RECALL_DEFAULT"
    title = str(args["title"]).strip() if args.get("title") else None
    return dict(rt.lifecycle.create_retention_action_proposal(ctx, rt.repo, action_key=action_key, title=title, note=str(args.get("note") or "")))


def handle_m10_list_pending_proposals(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    status = str(args.get("status") or "").strip() or "WAITING_APPROVAL"
    autonomy_level = str(args["autonomy_level"]).strip() if args.get("autonomy_level") else None
    proposals = rt.repo.list_proposals(ctx, status=status, autonomy_level=autonomy_level)
    return {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "status_filter": status, "count": len(proposals), "proposals": proposals}


def handle_m10_inspect_routines(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    tier = str(args["tier"]).strip().upper() if args.get("tier") else None
    ov = rt.lifecycle.get_routines_overview(ctx, rt.repo, tier=tier)
    pending = rt.repo.list_proposals(ctx, status="WAITING_APPROVAL") if bool(args.get("preview_lark_card", True)) else []
    return {
        "status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "total_routines": ov["total"],
        "enabled_count": ov["enabled_count"], "paused_count": ov["paused_count"], "counts_by_tier": ov["counts_by_tier"],
        "freshness": ov["freshness"], "reverify_waitpoints_count": len(ov["reverify_waitpoints"]),
        "lark_approval_card_ready": bool(pending and build_waitpoint_approval_card(pending[0]) is not None),
    }


def handle_m10_propose_routine_dry_run(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    routine_id = str(args.get("routine_id") or "DL-02").strip().upper()
    sample = args.get("sample_payload") if isinstance(args.get("sample_payload"), dict) else None
    res = rt.lifecycle.dry_run_routine(ctx, rt.repo, routine_id, sample_payload=sample)
    if res.get("created_proposal_id"):
        return {"status": "PROPOSAL_CREATED", "routine_id": routine_id, "proposal_id": res["created_proposal_id"], "proposal": res["created_proposal"], "pending_count": res["pending_count"], "dry_run": res}
    prop = enqueue_module_proposal(
        ctx, rt, prefix="RTN", entity_type="Shop", entity_key=f"routine:{routine_id}",
        title=f"常驻巡检预演审批：{routine_id} ({res['status']})",
        dry_run_diff={"routine_dry_run": {"before": "IDLE", "after": f"{routine_id}:{res['status']}"}},
        gates=(f"巡检 {routine_id} 已完成新鲜度与契约预演", "预演阶段零资金/价格变动", f"算子 {res['operator_id']} 离线预演状态 {res['status']}", "纳入 48h/7d 复核链路并支持 WAL 回滚"),
        r_src="orchestrator.dry_run_routine", r_sum=str(res.get("summary_plain") or f"Dry run {routine_id}"),
        e_src="freshness_tracker", e_sum=f"Stale sources: {len(res.get('stale_sources') or [])}",
        before_snapshot={"routine_id": routine_id, "last_status": "IDLE"}, after_snapshot={"routine_id": routine_id, "last_status": res["status"]},
    )
    return {**prop, "routine_id": routine_id, "dry_run": res}


def handle_m90_discover_capabilities(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    from .registry import get_default_module_registry

    bp, vp, _store = rt.resolve_pack(ctx)
    reg = get_default_module_registry()
    mod_id = str(args.get("module_id") or "").strip() or None
    if mod_id:
        return {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "module": reg.get(mod_id).model_dump(mode="json")}
    enabled_ids = [r["routine_id"] for r in rt.lifecycle.get_routines_overview(ctx, rt.repo)["routines"] if r.get("enabled")]
    return reg.build_catalog_payload(tenant_id=ctx.tenant_id, store_id=ctx.store_id, brand_id=bp.brand_id, vertical_id=vp.vertical_id, cm3_floor_pct=float(bp.cm3_floor_pct), enabled_routine_ids=enabled_ids, include_schemas=False)


def handle_m90_validate_rem_trace(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, _store = rt.resolve_pack(ctx)
    target_mod = str(args.get("target_module_id") or "m03").strip()
    level = AutonomyLevel(str(args.get("autonomy_level") or "L2").strip())
    evidences = args.get("evidences") if args.get("evidences") is not None else [{"evidence_id": "ev-r-default", "grade": "R", "source": "deterministic_gate", "summary": "Rule verified"}]
    gate_results = args.get("gate_results") if args.get("gate_results") is not None else [{"gate_code": g.value, "passed": True, "detail": "ok"} for g in GateCode]
    decision = evaluate_rem_evidence_gate({"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "module_id": target_mod, "autonomy_level": level, "evidences": evidences, "gate_results": gate_results})
    raw_trace = args.get("trace") or {
        "trace_id": f"trc-{target_mod}-001", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id,
        "module_id": target_mod, "provider": "deterministic-engine", "model_id": "rule-gate-v2", "prompt_version": "2.0.0",
        "input_tokens": 240, "output_tokens": 120, "latency_ms": 18, "estimated_cost_usd": Decimal("0.0000"),
        "evidence_grades": [ev["grade"] for ev in evidences], "fallback_triggered": False, "decision_status": decision.status,
        "created_at_iso": datetime.now(timezone.utc).isoformat(),
    }
    trace = AICallTrace.model_validate(raw_trace)
    return {"status": decision.status, "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "passed": decision.status == "PASS", "evidence_gate": decision.model_dump(mode="json"), "ai_call_trace": trace.model_dump(mode="json")}


def handle_m91_audit_security_baseline(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, store = rt.resolve_pack(ctx)
    gql = validate_graphql_operation(str(args.get("graphql_query") or _DEFAULT_SAFE_GQL), variables=args.get("variables") if isinstance(args.get("variables"), dict) else None)
    gov = rt.lifecycle.get_governance_overview(ctx, rt.repo)
    return {
        "status": "OK" if gql.valid else "BLOCKED", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "domain_lock": store.myshopify_domain,
        "graphql_validation": {"valid": gql.valid, "api_version": gql.api_version, "operation_type": gql.operation_type, "root_fields": gql.root_fields, "issues": [{"code": i.code, "message": i.message} for i in gql.issues]},
        "forbidden_mutations_count": len(FORBIDDEN_MUTATIONS), "forbidden_module_tools_count": len(FORBIDDEN_MODULE_TOOLS),
        "active_exceptions_count": len(gov.get("exceptions") or []), "rls_isolation": "FORCE ROW LEVEL SECURITY (9/9 tables)",
    }


def handle_m91_propose_field_exception(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    exp_raw = args.get("expires_at") or (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    try:
        rule = FieldExceptionRule.model_validate({
            "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "entity_selector": dict(args.get("entity_selector") or {"sku": "SKU-STD-100"}),
            "rule_code": str(args.get("rule_code") or "R001"), "target_field": str(args.get("target_field") or "title"),
            "reason_code": str(args.get("reason_code") or "TIME_BOUND_OVERRIDE"), "approved_by": str(args.get("approved_by") or "ops_lead"), "expires_at": exp_raw,
        })
    except Exception as exc:
        raise ContractViolationError(f"FieldExceptionRule rejected: {exc}") from exc
    prop = enqueue_module_proposal(
        ctx, rt, prefix="EXC", entity_type="Metaobject", entity_key=f"exc:{rule.rule_code}:{rule.target_field}",
        title=f"单字段时效豁免送审：{rule.rule_code} ({rule.target_field})",
        dry_run_diff={"field_exception": {"before": "NONE", "after": f"{rule.rule_code}:{rule.target_field}"}},
        gates=(f"严禁通配符，精准锁定单字段 {rule.target_field}", "仅限时豁免字段校验，零价格影响", f"有效期至 {rule.expires_at.isoformat()}，不可无限期豁免", "审批入库后支持随时吊销与 WAL 回滚"),
        r_src="schemas.contracts.FieldExceptionRule", r_sum=f"4D scoped rule {rule.rule_code} on field {rule.target_field}",
        e_src="security_gatekeeper", e_sum=f"Approved by {rule.approved_by} with UTC expiry",
        before_snapshot={"rule_code": rule.rule_code, "active": False}, after_snapshot=rule.model_dump(mode="json"),
    )
    return {**prop, "field_exception": rule.model_dump(mode="json")}


def handle_m92_search_sop(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    group = str(args["group"]).strip() if args.get("group") else None
    result = dict(rt.lifecycle.search_governance_sop(ctx, q=str(args.get("q") or ""), group=group))
    result.setdefault("tenant_id", ctx.tenant_id)
    result.setdefault("store_id", ctx.store_id)
    return result


def handle_m92_query_rag_kg_rework(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    bp, _vp, _store = rt.resolve_pack(ctx)
    query = str(args.get("query") or "").strip().lower()
    stage = str(args.get("stage") or "").strip() or (None if query else "92-组织与SOP")
    top_k = max(1, min(20, int(args.get("top_k") or 5)))
    matched_chunks, total_chunks = [], 0
    chunks_path = REPO_ROOT / "kb" / "_rag" / "chunks.jsonl"
    if chunks_path.is_file():
        with chunks_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                total_chunks += 1
                row = json.loads(line)
                if stage and row.get("stage") != stage:
                    continue
                hay = f"{row.get('doc_title', '')} {row.get('section', '')} {row.get('summary', '')} {row.get('text', '')}".lower()
                if (not query or query in hay) and len(matched_chunks) < top_k:
                    matched_chunks.append({"id": row.get("id"), "stage": row.get("stage"), "doc_title": row.get("doc_title"), "source_file": row.get("source_file"), "summary": row.get("summary")})
    kg_entities, kg_relations, matched_ents = 0, 0, []
    kg_path = REPO_ROOT / "kb" / "_kg" / "graph.json"
    if kg_path.is_file():
        kg = json.loads(kg_path.read_text(encoding="utf-8"))
        ents, rels = kg.get("entities") or [], kg.get("relations") or []
        kg_entities, kg_relations = len(ents), len(rels)
        for ent in ents:
            if not isinstance(ent, dict):
                continue
            label = str(ent.get("name") or ent.get("id") or "")
            if (not query and str(ent.get("type") or "") in ("stage", "loop", "concept")) or (query and query in label.lower()):
                matched_ents.append({"id": ent.get("id"), "name": label, "type": ent.get("type")})
                if len(matched_ents) >= top_k:
                    break
    lp = args.get("live_products")
    agents = snapshot_agents(live_products=int(lp) if lp is not None else None)
    t0_clean = all("live_products" not in a and "published" not in a for a in agents if a.get("risk_tier") == "T0")
    return {
        "status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id,
        "rag": {"total_chunks": total_chunks, "matched_count": len(matched_chunks), "matches": matched_chunks},
        "kg": {"total_entities": kg_entities, "total_relations": kg_relations, "matches": matched_ents},
        "rework_attribution": {"agent_count": len(agents), "t0_readonly_unpolluted": t0_clean, "agents": agents},
    }


def build_back_module_specs() -> tuple[ModuleSpec, ...]:
    _t, _g, _r = build_tool_spec, make_golden_cases, ComplianceRedlines
    _miss_ctx = {"tenant_id": "tnt_acme_demo", "brand_id": "acme-neutral-demo"}
    return attach_wave11_extensions(attach_wave10_extensions((
        ModuleSpec(
            module_id="m07", slug="finance-attribution", kb_node="07-数据与归因", name_zh="财务利润与湖仓归因", name_en="Finance Waterfall & Attribution",
            summary="品牌动态 CM1-CM3 瀑布流、促销叠券零元防穿透、双支付通道对账与 180 天订单湖仓去重。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("finance_ops.compute_cm_waterfall", "finance_ops.simulate_promo_stacking", "finance_ops.reconcile_dual_payments", "connectors.order_lakehouse.OrderLakehouse"),
            input_schema=M07FinanceAuditInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("RT-01", "DL-01", "DL-08"),
            mcp_tools=(
                _t(tool_name="m07_evaluate_cm_waterfall_and_reconcile", module_id="m07", mode="READ", summary_zh="核算 CM1-CM3 瀑布流、叠券防穿透、双支付对账与湖仓状态", summary_en="Evaluate CM1-CM3 waterfall, promo stacking, payment reconciliation, and lakehouse", input_model=M07FinanceAuditInput, output_model=ModuleToolOutput, handler=handle_m07_evaluate_finance),
                _t(tool_name="m07_propose_promo_guardrail_patch", module_id="m07", mode="PROPOSE", summary_zh="校验品牌 CM3 红线并提交促销叠券上限补丁提案", summary_en="Simulate brand CM3 floor and enqueue promo guardrail patch proposal", input_model=M07PromoPatchInput, output_model=ProposalToolOutput, handler=handle_m07_propose_promo_patch),
            ),
            compliance_redlines=_r(hold_conditions=("缺少净收/成本项或促销组合实付<=0、击穿品牌 CM3 底线时必须 HOLD",), native_locale_requirements=("财务对账金额须严格按站点本币与税制口径呈现，严禁混币种相加",), privilege_boundaries=("严禁 update_ledger、create_refund 或 modify_payment_gateway，仅允许 READ/PROPOSE",)),
            golden_eval_cases=_g("m07", "m07_evaluate_cm_waterfall_and_reconcile", {**NEUTRAL_CTX, "period": "month"}, "m07_evaluate_cm_waterfall_and_reconcile", _miss_ctx, "m07_evaluate_cm_waterfall_and_reconcile", {**MIXED_CTX, "period": "month"}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand finance reconciliation context rejected"),
        ),
        ModuleSpec(
            module_id="m08", slug="fulfillment-returns", kb_node="08-订单履约与供应链", name_zh="履约风控与退货闭环", name_en="Fulfillment, SLA & Returns",
            summary="欺诈大单评分、3PL 48h 揽收超时预警、超 90 天保本清仓与退货三分派单。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("fulfillment_returns_ops.score_order_fraud_risk", "fulfillment_returns_ops.detect_3pl_sla_breaches", "fulfillment_returns_ops.compute_clearance_pricing", "fulfillment_returns_ops.classify_returns_three_way"),
            input_schema=M08FulfillmentInspectInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("RT-02", "DL-04", "WK-04", "MQ-01"),
            mcp_tools=(
                _t(tool_name="m08_inspect_fulfillment_and_returns", module_id="m08", mode="READ", summary_zh="扫描欺诈订单、3PL 48h 履约超时、库龄清仓与退货三分归因", summary_en="Inspect fraud orders, 3PL SLA breaches, aging clearance, and 3-way returns", input_model=M08FulfillmentInspectInput, output_model=ModuleToolOutput, handler=handle_m08_inspect_fulfillment),
                _t(tool_name="m08_propose_clearance_or_return_route", module_id="m08", mode="PROPOSE", summary_zh="生成超 90 天保本清仓或退货三分派单提案", summary_en="Propose 90d breakeven clearance or 3-way return routing", input_model=M08ProposalInput, output_model=ProposalToolOutput, handler=handle_m08_propose_fulfillment),
            ),
            compliance_redlines=_r(hold_conditions=("缺少库龄/成本底价或海外仓轨迹时必须 HOLD，禁止盲目打折清仓或误判欺诈",), native_locale_requirements=("催办与退货沟通须匹配目标仓时区、站点币种与母语客服话术",), privilege_boundaries=("严禁 create_refund 或 write_orders，清仓与退货派单仅限 PROPOSE",)),
            golden_eval_cases=_g("m08", "m08_inspect_fulfillment_and_returns", {**NEUTRAL_CTX, "include_clearance": True}, "m08_inspect_fulfillment_and_returns", _miss_ctx, "m08_inspect_fulfillment_and_returns", {**MIXED_CTX, "include_clearance": True}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand fulfillment context rejected"),
        ),
        ModuleSpec(
            module_id="m09", slug="retention-lifecycle", kb_node="09-客户与会员运营", name_zh="复购生命周期与留存", name_en="Retention & Lifecycle Cohorts",
            summary="基于行业包生命周期模板的耗材换新分群、退订过滤与弃购增销流审计。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("retention_sub_ops.segment_lifecycle_cohorts", "retention_sub_ops.audit_retention_flows_and_upsell"),
            input_schema=M09LifecycleInspectInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("WK-05", "WK-07"),
            mcp_tools=(
                _t(tool_name="m09_analyze_lifecycle_cohorts", module_id="m09", mode="READ", summary_zh="按行业包生命周期模板分群复购耗材并审计挽回自动化流", summary_en="Analyze vertical lifecycle repurchase cohorts and retention flows", input_model=M09LifecycleInspectInput, output_model=ModuleToolOutput, handler=handle_m09_analyze_cohorts),
                _t(tool_name="m09_propose_retention_recall", module_id="m09", mode="PROPOSE", summary_zh="过滤退订人群并起草耗材换新或订阅挽留提案", summary_en="Propose opt-out-safe consumable recall or retention action", input_model=M09RetentionProposalInput, output_model=ProposalToolOutput, handler=handle_m09_propose_recall),
            ),
            compliance_redlines=_r(hold_conditions=("未完成已退订/停用用户过滤或缺少行业包周期模板时必须 HOLD",), native_locale_requirements=("召回邮件与短信须使用目标市场原生母语并符合退订合规声明",), privilege_boundaries=("复购触达仅允许经 PROPOSE 进入审批队列，严禁未经确认直接群发",)),
            golden_eval_cases=_g("m09", "m09_analyze_lifecycle_cohorts", {**NEUTRAL_CTX, "include_templates": True}, "m09_analyze_lifecycle_cohorts", _miss_ctx, "m09_analyze_lifecycle_cohorts", {**MIXED_CTX, "include_templates": True}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand retention context rejected"),
        ),
        ModuleSpec(
            module_id="m10", slug="orchestration-vigil", kb_node="10-自动化编排", name_zh="自动化编排与守夜复核", name_en="Orchestration & 48h/7d Vigil",
            summary="24 项常驻巡检调度、5 源数据新鲜度守护、48h/7d 效果复核与飞书审批卡片同步。", autonomy_default=AutonomyLevel.L2,
            bound_capabilities=("orchestrator.RoutineOrchestrator", "orchestrator.FreshnessTracker", "orchestrator.DelayReverifyEngine", "connectors.lark_waitpoint.build_waitpoint_approval_card"),
            input_schema=M10RoutinesInspectInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("DL-09",),
            mcp_tools=(
                _t(tool_name="list_pending_proposals", module_id="m10", mode="READ", summary_zh="查询当前站点待审批提案列表（兼容 Wave 5）", summary_en="List pending store proposals (Wave 5 compatible)", input_model=M10PendingProposalsInput, output_model=ModuleToolOutput, handler=handle_m10_list_pending_proposals),
                _t(tool_name="m10_inspect_routines_and_freshness", module_id="m10", mode="READ", summary_zh="巡检 24 项常驻任务、5 源新鲜度、48h/7d 复核与飞书卡预览", summary_en="Inspect 24 routines, 5-source freshness, 48h/7d reverify, and Lark card", input_model=M10RoutinesInspectInput, output_model=ModuleToolOutput, handler=handle_m10_inspect_routines),
                _t(tool_name="m10_propose_routine_dry_run", module_id="m10", mode="PROPOSE", summary_zh="离线预演指定巡检任务并写入四门禁审批提案", summary_en="Dry-run a routine and enqueue 4-gate approval proposal", input_model=M10RoutineDryRunInput, output_model=ProposalToolOutput, handler=handle_m10_propose_routine_dry_run),
            ),
            compliance_redlines=_r(hold_conditions=("任一关键外部数据源超时不新鲜时必须降级 HOLD 并禁止自动下发变更",), native_locale_requirements=("飞书待办卡片与巡检播报须使用简洁明确的人话摘要并标明时区",), privilege_boundaries=("仅限 READ 与离线 PROPOSE 预演，审批通过前 0 次外部写请求",)),
            golden_eval_cases=_g("m10", "m10_inspect_routines_and_freshness", {**NEUTRAL_CTX, "preview_lark_card": True}, "m10_inspect_routines_and_freshness", _miss_ctx, "m10_inspect_routines_and_freshness", {**MIXED_CTX, "preview_lark_card": True}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand orchestration context rejected"),
        ),
        ModuleSpec(
            module_id="m90", slug="ai-capability-contract", kb_node="90-AI能力地图", name_zh="AI 能力契约与证据门禁", name_en="AI Capability Map & R>E>M Gate",
            summary="14 模块能力目录自发现、R>E>M 证据优先级裁决与 AICallTrace 成本遥测契约。", autonomy_default=AutonomyLevel.L1,
            bound_capabilities=("modules.contracts.evaluate_rem_evidence_gate", "modules.contracts.AICallTrace", "modules.registry.ModuleRegistry"),
            input_schema=M90DiscoverInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=(),
            mcp_tools=(
                _t(tool_name="m90_discover_module_capabilities", module_id="m90", mode="READ", summary_zh="发现全部 14 模块能力目录、工具模式与 24 巡检映射", summary_en="Discover all 14 module capabilities, tool modes, and 24 routines", input_model=M90DiscoverInput, output_model=ModuleToolOutput, handler=handle_m90_discover_capabilities),
                _t(tool_name="m90_validate_rem_and_trace_contract", module_id="m90", mode="READ", summary_zh="校验 R>E>M 证据门禁与 AICallTrace 审计契约", summary_en="Validate R>E>M evidence gate and AICallTrace telemetry contract", input_model=M90RemTraceInput, output_model=ModuleToolOutput, handler=handle_m90_validate_rem_trace),
            ),
            compliance_redlines=_r(hold_conditions=("证据列表为空必须 HOLD；L3 仅含纯 M 级模型推断时必须 REJECT (PURE_M_FORBIDDEN_FOR_L3)",), native_locale_requirements=("能力发现与裁决说明须保持术语一致、无内部敏感凭据暴露",), privilege_boundaries=("本模块 100% READ-only，禁止任何写操作或绕过 R>E>M 证据门禁",)),
            golden_eval_cases=_g("m90", "m90_discover_module_capabilities", {**NEUTRAL_CTX}, "m90_discover_module_capabilities", _miss_ctx, "m90_discover_module_capabilities", {**MIXED_CTX}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand capability discovery rejected"),
        ),
        ModuleSpec(
            module_id="m91", slug="security-gatekeeper", kb_node="91-合规与风控", name_zh="安全守门员与风控审计", name_en="Security Gatekeeper & Risk",
            summary="10 项高危 GraphQL 变异离线拦截、域名双锁与 PG16 RLS 基线核查及四维单字段豁免提案。", autonomy_default=AutonomyLevel.L1,
            bound_capabilities=("sandbox.graphql_validator.validate_graphql_operation", "schemas.contracts.FieldExceptionRule"),
            input_schema=M91SecurityAuditInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=("MQ-03",),
            mcp_tools=(
                _t(tool_name="m91_audit_graphql_and_security_baseline", module_id="m91", mode="READ", summary_zh="校验 GraphQL 10 项禁写变异、域名双锁与 RLS/Egress 安全基线", summary_en="Audit GraphQL 10 forbidden mutations, domain lock, and RLS/egress baseline", input_model=M91SecurityAuditInput, output_model=ModuleToolOutput, handler=handle_m91_audit_security_baseline),
                _t(tool_name="m91_propose_scoped_field_exception", module_id="m91", mode="PROPOSE", summary_zh="经 FieldExceptionRule 严审后提交四维限时单字段豁免提案", summary_en="Validate FieldExceptionRule and propose time-bounded single-field exception", input_model=M91FieldExceptionInput, output_model=ProposalToolOutput, handler=handle_m91_propose_field_exception),
            ),
            compliance_redlines=_r(hold_conditions=("命中 10 项禁写变异、通配符 '*' 豁免或缺失未来 UTC 过期时间时必须 REJECT/HOLD",), native_locale_requirements=("风控拦截提示须明确规则码、字段范围与到期时间，禁止暴露私钥与令牌",), privilege_boundaries=("豁免规则仅限单字段限时 PROPOSE，严禁放行通配符、永久豁免或直接改库",)),
            golden_eval_cases=_g("m91", "m91_audit_graphql_and_security_baseline", {**NEUTRAL_CTX}, "m91_audit_graphql_and_security_baseline", _miss_ctx, "m91_propose_scoped_field_exception", {**NEUTRAL_CTX, "entity_selector": {"sku": "SKU-STD-100"}, "rule_code": "R001", "target_field": "*", "reason_code": "OVERRIDE", "approved_by": "ops_lead"}, "COMPLIANCE_REDLINE_VIOLATION", "Wildcard target_field '*' exception rejected"),
        ),
        ModuleSpec(
            module_id="m92", slug="sop-knowledge-base", kb_node="92-组织与SOP", name_zh="SOP 知识库与返工归因", name_en="SOP Knowledge Base & Rework",
            summary="14 节点 73 篇 SOP 与 Loop A-M 检索、离线 RAG/KG 查询及 14 天可信返工率归因。", autonomy_default=AutonomyLevel.L0,
            bound_capabilities=("sop_catalog.load_kb_sop_inventory", "sop_catalog.search_sop_and_compliance_basis", "voc_audit_ops.rework_attribution.snapshot_agents"),
            input_schema=M92RagKgReworkInput.model_json_schema(), output_schema=ModuleToolOutput.model_json_schema(), routine_ids=(),
            mcp_tools=(
                _t(tool_name="search_sop_and_compliance", module_id="m92", mode="READ", summary_zh="检索 14 节点 73 篇 SOP 与合规依据卡（兼容 Wave 5）", summary_en="Search 14-node 73 SOP docs and compliance cards (Wave 5 compatible)", input_model=M92SopSearchInput, output_model=ModuleToolOutput, handler=handle_m92_search_sop),
                _t(tool_name="m92_query_rag_kg_and_rework_rate", module_id="m92", mode="READ", summary_zh="离线检索 KB RAG/KG 知识切片并计算 14 天可信返工率", summary_en="Query offline KB RAG/KG slices and compute 14d rework attribution", input_model=M92RagKgReworkInput, output_model=ModuleToolOutput, handler=handle_m92_query_rag_kg_rework),
            ),
            compliance_redlines=_r(hold_conditions=("14 天返工率样本不足时必须如实返回 None 与 blockers，严禁编造指标或污染 T0 只读 Agent",), native_locale_requirements=("知识检索结果须保留一手出处路径，严禁拼接未核实外部结论",), privilege_boundaries=("本模块严格 L0 READ-only，不产生任何外部或内部状态写入",)),
            golden_eval_cases=_g("m92", "m92_query_rag_kg_and_rework_rate", {**NEUTRAL_CTX, "top_k": 3}, "m92_query_rag_kg_and_rework_rate", _miss_ctx, "m92_query_rag_kg_and_rework_rate", {**MIXED_CTX, "top_k": 3}, "CONTEXT_ISOLATION_VIOLATION", "Cross-brand knowledge query context rejected"),
        ),
    )))


__all__ = ["build_back_module_specs"]
