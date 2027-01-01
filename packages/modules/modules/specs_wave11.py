"""Wave 11 narrow MCP tool specs (4 READ tools) and brand-neutral golden eval extensions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import Field

from control_plane.intelligence_service import IntelligenceService

from .contracts import (
    MIXED_CTX,
    NEUTRAL_CTX,
    GoldenEvalCase,
    ModularContextInput,
    ModuleExecutionRuntime,
    ModuleSpec,
    ModuleToolOutput,
    ModuleToolSpec,
    build_tool_spec,
)


class M90ControlledCopyDraftInput(ModularContextInput):
    sku: str | None = None
    module_id: str = Field(default="m03", pattern=r"^m(?:0[0-9]|10|9[0-2])$")
    target_field: str = Field(default="pdp_headline", min_length=1)
    locale: Literal["en-US", "de-DE", "fr-FR", "zh-CN"] = "en-US"
    autonomy_level: Literal["L0", "L1", "L2", "L3"] = "L2"
    verified_facts: list[dict[str, Any]] | None = None
    use_store_verified_defaults: bool = True
    brief: str = ""
    max_tokens: int = Field(default=512, ge=1, le=8192)
    daily_budget_usd: float | None = Field(default=None, ge=0.0)
    proposal_id: str | None = None
    candidate_copy_override: str | None = None


class M90TraceSummaryInput(ModularContextInput):
    limit: int = Field(default=20, ge=1, le=100)


class M92EmpiricalQueryInput(ModularContextInput):
    module_id: str | None = Field(default=None, pattern=r"^m(?:0[0-9]|10|9[0-2])$")


class M92OverrideEvalExportInput(ModularContextInput):
    module_id: str | None = Field(default=None, pattern=r"^m(?:0[0-9]|10|9[0-2])$")


def handle_m90_run_controlled_copy_draft(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    svc = IntelligenceService()
    facts = args.get("verified_facts") if "verified_facts" in args else None
    http_status, body = svc.draft_copy(
        ctx, rt.repo,
        sku=str(args["sku"]).strip() if args.get("sku") else None,
        module_id=str(args.get("module_id") or "m03").strip(),
        target_field=str(args.get("target_field") or "pdp_headline").strip(),
        locale=str(args.get("locale") or "en-US").strip(),
        autonomy_level=str(args.get("autonomy_level") or "L2").strip(),
        verified_facts=list(facts) if isinstance(facts, list) else None,
        use_store_verified_defaults=bool(args.get("use_store_verified_defaults", True)),
        brief=str(args.get("brief") or ""),
        max_tokens=int(args.get("max_tokens") or 512),
        daily_budget_usd=float(args["daily_budget_usd"]) if args.get("daily_budget_usd") is not None else None,
        proposal_id=str(args["proposal_id"]).strip() if args.get("proposal_id") else None,
        candidate_copy_override=str(args["candidate_copy_override"]) if args.get("candidate_copy_override") is not None else None,
    )
    return {"status": body["guardrail_verdict"], "http_status": http_status, "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, **body}


def handle_m90_get_intelligence_trace_summary(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    ov = IntelligenceService().get_overview(ctx, rt.repo)
    limit = max(1, min(100, int(args.get("limit") or 20)))
    return {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, **ov, "recent_traces": ov["recent_traces"][:limit]}


def handle_m92_query_empirical_knowledge(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    ov = IntelligenceService().get_overview(ctx, rt.repo)
    mod = str(args["module_id"]).strip() if args.get("module_id") else None
    emp = [e for e in ov["empirical_entries"] if not mod or e.get("module_id") == mod]
    ovr = [e for e in ov["override_rules"] if not mod or e.get("module_id") == mod]
    return {
        "status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
        "brand_id": ov["context"]["brand_id"], "module_id": mod,
        "empirical_entries": emp, "override_rules": ovr, "total_learned_count": len(emp) + len(ovr),
    }


def handle_m92_export_override_eval_pack(ctx: Any, args: Mapping[str, Any], rt: ModuleExecutionRuntime) -> dict[str, Any]:
    mod = str(args["module_id"]).strip() if args.get("module_id") else None
    pack = IntelligenceService().export_override_eval_pack(ctx, rt.repo, module_id=mod)
    return {"status": "OK", "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, **pack}


_t = build_tool_spec

WAVE11_TOOLS_BY_MODULE: dict[str, tuple[ModuleToolSpec, ...]] = {
    "m90": (
        _t(tool_name="m90_run_controlled_copy_draft", module_id="m90", mode="READ", summary_zh="运行四护栏受控文案起草并记录调用轨迹", summary_en="Run 4-guardrail controlled copy draft with trace logging", input_model=M90ControlledCopyDraftInput, output_model=ModuleToolOutput, handler=handle_m90_run_controlled_copy_draft),
        _t(tool_name="m90_get_intelligence_trace_summary", module_id="m90", mode="READ", summary_zh="查询本店智能调用轨迹、采纳率与预算耗用", summary_en="Get store AI trace summary, acceptance rate, and budget spend", input_model=M90TraceSummaryInput, output_model=ModuleToolOutput, handler=handle_m90_get_intelligence_trace_summary),
    ),
    "m92": (
        _t(tool_name="m92_query_empirical_knowledge", module_id="m92", mode="READ", summary_zh="检索本店实测有效经验与人工打回规矩", summary_en="Query store empirical SOP lessons and human override rules", input_model=M92EmpiricalQueryInput, output_model=ModuleToolOutput, handler=handle_m92_query_empirical_knowledge),
        _t(tool_name="m92_export_override_eval_pack", module_id="m92", mode="READ", summary_zh="按品牌导出人工打回归因回归评测用例包", summary_en="Export brand-scoped human override regression eval pack", input_model=M92OverrideEvalExportInput, output_model=ModuleToolOutput, handler=handle_m92_export_override_eval_pack),
    ),
}

WAVE11_CAPABILITIES_BY_MODULE: dict[str, tuple[str, ...]] = {
    "m90": ("ai_runtime.ControlledInferenceRuntime", "control_plane.intelligence_service.IntelligenceService"),
    "m92": ("ai_runtime.evolution.distill_empirical_entry", "ai_runtime.evolution.export_override_eval_cases"),
}

WAVE11_GOLDEN_CASES_BY_MODULE: dict[str, tuple[GoldenEvalCase, ...]] = {
    "m90": (
        GoldenEvalCase(case_id="m90-w11-pass-04", description="Valid controlled copy draft with store defaults", tool_name="m90_run_controlled_copy_draft", input={**NEUTRAL_CTX, "module_id": "m03", "locale": "en-US", "use_store_verified_defaults": True}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m90-w11-redline-05", description="Forbidden medical claim in candidate_copy_override rejected", tool_name="m90_run_controlled_copy_draft", input={**NEUTRAL_CTX, "candidate_copy_override": "Clinically proven to cure disease"}, expected_status="REJECT", expected_error_code="COMPLIANCE_REDLINE_VIOLATION"),
        GoldenEvalCase(case_id="m90-w11-iso-06", description="Cross-brand controlled draft context rejected", tool_name="m90_run_controlled_copy_draft", input={**MIXED_CTX}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
        GoldenEvalCase(case_id="m90-w11-pass-07", description="Valid intelligence trace summary query", tool_name="m90_get_intelligence_trace_summary", input={**NEUTRAL_CTX, "limit": 10}, expected_status="PASS", expected_error_code=None),
    ),
    "m92": (
        GoldenEvalCase(case_id="m92-w11-pass-04", description="Valid brand-neutral empirical knowledge query", tool_name="m92_query_empirical_knowledge", input={**NEUTRAL_CTX}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m92-w11-iso-05", description="Cross-brand empirical knowledge query rejected", tool_name="m92_query_empirical_knowledge", input={**MIXED_CTX}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
        GoldenEvalCase(case_id="m92-w11-pass-06", description="Valid override regression eval pack export", tool_name="m92_export_override_eval_pack", input={**NEUTRAL_CTX}, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id="m92-w11-iso-07", description="Cross-brand override eval export rejected", tool_name="m92_export_override_eval_pack", input={**MIXED_CTX}, expected_status="REJECT", expected_error_code="CONTEXT_ISOLATION_VIOLATION"),
    ),
}


def attach_wave11_extensions(specs: tuple[ModuleSpec, ...]) -> tuple[ModuleSpec, ...]:
    """Attach Wave 11 capabilities, tools, and golden evals onto ModuleSpec instances."""
    extended: list[ModuleSpec] = []
    for spec in specs:
        extra_tools = WAVE11_TOOLS_BY_MODULE.get(spec.module_id, ())
        extra_caps = WAVE11_CAPABILITIES_BY_MODULE.get(spec.module_id, ())
        extra_cases = WAVE11_GOLDEN_CASES_BY_MODULE.get(spec.module_id, ())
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
    "M90ControlledCopyDraftInput", "M90TraceSummaryInput", "M92EmpiricalQueryInput",
    "M92OverrideEvalExportInput", "WAVE11_CAPABILITIES_BY_MODULE",
    "WAVE11_GOLDEN_CASES_BY_MODULE", "WAVE11_TOOLS_BY_MODULE", "attach_wave11_extensions",
]
