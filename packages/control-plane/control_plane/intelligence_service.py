"""Wave 11 controlled AI intelligence & empirical self-evolution control-plane service."""

from __future__ import annotations

import copy
import hashlib
import re
import sys
import uuid
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any


def _ensure_intelligence_paths() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    for sub in ("", "packages/operators", "packages/orchestrator"):
        cand = (repo_root / sub) if sub else repo_root
        if cand.exists() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))


_ensure_intelligence_paths()

from orchestrator.models import (  # noqa: E402
    DenominatorAuditRecord,
    ReverifyObservation,
    ReverifyWaitpointItem,
)
from orchestrator.reverify import DelayReverifyEngine  # noqa: E402
from packages.operators.ai_runtime import (  # noqa: E402
    ControlledDraftRequest,
    ControlledInferenceRuntime,
    EmpiricalEntryRecord,
    distill_human_override_entry,
    export_override_eval_cases,
)
from packages.operators.pack_registry import (  # noqa: E402
    PackAffiliationError,
    get_default_pack_registry,
)
from schemas.contracts import AutonomyLevel  # noqa: E402

from .context import RequestTenantStoreContext  # noqa: E402
from .intelligence_store import DEFAULT_INTELLIGENCE_STORE, IntelligenceStore  # noqa: E402
from .repository import ControlPlaneRepository  # noqa: E402

_MODULE_ID_RE = re.compile(r"^m(?:0[0-9]|10|9[0-2])$")
_DAILY_BUDGET_DEFAULT = Decimal("25.00")
_MONTHLY_BUDGET_DEFAULT = Decimal("750.00")
_FOUR_DP, _SIX_DP, _TWO_DP = Decimal("0.0001"), Decimal("0.000001"), Decimal("0.01")

_VERDICT_LABELS_ZH: dict[str, str] = {
    "PASSED": "已通过质检",
    "HOLD_MISSING_EVIDENCE": "依据不足已暂停",
    "BLOCKED_BUDGET_CAP": "超出预算上限已拦截",
    "BLOCKED_NATIVE_QUALITY": "表述生硬或命中禁词已拦截",
    "DOWNGRADED_PURE_M": "纯推演已降级为人工确认",
}
_OVERRIDE_LABELS_ZH: dict[str, str] = {
    "NONE": "未人工改写",
    "APPROVED": "已采纳",
    "RETURNED_FOR_REWRITE": "已打回重写",
    "REJECTED": "已驳回",
}
_MODULE_LABELS_ZH: dict[str, str] = {
    "m00": "开站接入", "m01": "定价与成本", "m02": "建站与迁移", "m03": "商品与页面",
    "m04": "素材与脚本", "m05": "投放与折扣", "m06": "转化与实测", "m07": "财务与利润",
    "m08": "履约与退货", "m09": "复购与留存", "m10": "日常巡检", "m90": "智能起草质检",
    "m91": "风控与合规", "m92": "经验与知识沉淀",
}


def _money_float(val: Decimal, quant: Decimal = _SIX_DP) -> float:
    return float(val.quantize(quant, rounding=ROUND_HALF_UP))


def _fmt_cost_usd(val: Any) -> str:
    dec = Decimal(str(val or "0"))
    return f"${dec:.6f}" if Decimal("0") < dec < _FOUR_DP else f"${dec:.4f}"


def _format_lift_label(lift_pct: Any) -> str:
    if lift_pct is None or lift_pct == "":
        return "实测验证有效"
    dec = Decimal(str(lift_pct)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"实测转化 {'+' if dec > Decimal('0') else ''}{dec}%"


def _source_label_zh(entry: Mapping[str, Any]) -> str:
    if entry.get("source_proposal_id"):
        return f"来源单号 {entry['source_proposal_id']}"
    if entry.get("source_mutation_id"):
        return f"变更记录 {entry['source_mutation_id']}"
    return "本店实测闭环"


def _infer_module_id(proposal: Mapping[str, Any]) -> str:
    explicit = str(proposal.get("module_id") or "").strip()
    if _MODULE_ID_RE.match(explicit):
        return explicit
    pid = str(proposal.get("proposal_id") or "").upper()
    act = str(proposal.get("action_type") or "").upper()
    if any(k in pid or k in act for k in ("VOC", "CRO", "AB", "REWRITE")):
        return "m06"
    if any(k in pid or k in act for k in ("PROMO", "AD", "DLC")):
        return "m05"
    if any(k in pid or k in act for k in ("POR", "ADR", "RETURN")):
        return "m08"
    return "m03"


def _stable_gid(seed: str) -> str:
    return f"gid://shopify/Product/{int(hashlib.sha256(seed.encode('utf-8')).hexdigest()[:10], 16)}"


def _unique_proposal_id(repo: ControlPlaneRepository, ctx: RequestTenantStoreContext, base_id: str) -> str:
    existing = {p["proposal_id"] for p in repo.list_proposals(ctx)}
    return base_id if base_id not in existing else f"{base_id}-{uuid.uuid4().hex[:6].upper()}"


class IntelligenceService:
    """Orchestrates controlled AI copy drafting, trace telemetry, A/B learning, and override evals."""

    def __init__(
        self,
        *,
        store: IntelligenceStore | None = None,
        runtime: ControlledInferenceRuntime | None = None,
    ) -> None:
        self._store = store or DEFAULT_INTELLIGENCE_STORE
        self._runtime = runtime or ControlledInferenceRuntime()

    def _validate_and_resolve(self, ctx: RequestTenantStoreContext) -> tuple[Any | None, Any | None, Any | None]:
        try:
            return get_default_pack_registry().validate_affiliation(
                ctx.tenant_id, ctx.store_id, ctx.brand_id, strict_brand_header=bool(ctx.brand_id),
            )
        except PackAffiliationError as exc:
            raise PermissionError(str(exc)) from exc

    def _context_dict(self, ctx: RequestTenantStoreContext, bp: Any | None, vp: Any | None, store: Any | None) -> dict[str, Any]:
        return {
            "tenant_id": ctx.tenant_id,
            "store_id": store.store_id if store is not None else ctx.store_id,
            "brand_id": bp.brand_id if bp is not None else (ctx.brand_id or ctx.tenant_id),
            "brand_name": bp.brand_name if bp is not None else (ctx.brand_id or ctx.tenant_id),
            "vertical_id": vp.vertical_id if vp is not None else "general",
            "currency_code": store.currency_code if store is not None else "USD",
            "currency_symbol": store.currency_symbol if store is not None else "$",
            "market_code": store.market_code if store is not None else "US",
        }

    def _default_verified_facts(self, bp: Any | None, vp: Any | None, store: Any | None, sku: str) -> list[dict[str, Any]]:
        if bp is None or vp is None or store is None:
            return []
        src = f"pack://{bp.brand_id}/{store.store_id}/verified-spec-sheet"
        facts: list[dict[str, Any]] = [
            {"fact_id": "fact-sku", "name": "sku", "value": sku, "grade": "R", "source": src, "summary": f"{bp.short_brand_name} verified SKU {sku}"},
        ]
        for idx, spec_name in enumerate(vp.compliance_profile.required_specs[:3], start=1):
            val = "certified" if spec_name.endswith("_free") else "lab-verified"
            facts.append({"fact_id": f"fact-spec-{idx}", "name": spec_name, "value": val, "grade": "R", "source": src, "summary": f"{spec_name}: {val}"})
        certs = tuple(vp.compliance_profile.market_required_certs.get(store.market_code) or ())
        if certs:
            cert_val = ", ".join(certs[:2])
            facts.append({"fact_id": "fact-cert", "name": "market_certifications", "value": cert_val, "grade": "R", "source": src, "summary": f"{store.market_code} compliance: {cert_val}"})
        return facts

    def get_overview(self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository) -> dict[str, Any]:
        bp, vp, store = self._validate_and_resolve(ctx)
        traces = self._store.list_traces(repo, ctx, limit=50)
        entries = self._store.list_empirical_entries(repo, ctx)
        today_spent = self._store.get_spent_today_usd(repo, ctx)
        month_spent = self._store.get_spent_month_usd(repo, ctx)

        blocked_missing = sum(1 for t in traces if t["guardrail_verdict"] == "HOLD_MISSING_EVIDENCE")
        blocked_quality = sum(1 for t in traces if t["guardrail_verdict"] == "BLOCKED_NATIVE_QUALITY")
        blocked_budget = sum(1 for t in traces if t["guardrail_verdict"] == "BLOCKED_BUDGET_CAP")
        accepted = sum(
            1 for t in traces
            if t["guardrail_verdict"] == "PASSED"
            and t.get("human_override_status") not in ("REJECTED", "RETURNED_FOR_REWRITE")
        )
        acceptance_rate = round((accepted / len(traces)) * 100.0, 1) if traces else 0.0

        empirical_entries = [e for e in entries if e["entry_type"] == "E_EMPIRICAL_SOP"]
        override_rules = [e for e in entries if e["entry_type"] in ("HUMAN_OVERRIDE_EVAL", "AVOID_PATTERN")]
        human_override_count = sum(1 for e in entries if e["entry_type"] == "HUMAN_OVERRIDE_EVAL")
        avoid_pattern_count = sum(1 for e in entries if e["entry_type"] == "AVOID_PATTERN")

        proven_lessons = [
            {
                "lesson_id": e["entry_id"], "title_zh": e["title_zh"], "actionable_rule": e["actionable_rule"],
                "lift_label_zh": _format_lift_label(e.get("lift_pct")),
                "module_label_zh": _MODULE_LABELS_ZH.get(e["module_id"], "商品与页面"),
                "source_label_zh": _source_label_zh(e), "created_at": e["created_at"],
            }
            for e in empirical_entries
        ]
        remembered_boundaries = [
            {
                "rule_id": e["entry_id"], "title_zh": e["title_zh"],
                "boundary_rule_zh": e.get("avoid_rule") or e.get("actionable_rule") or e["title_zh"],
                "origin_label_zh": "人工打回沉淀" if e["entry_type"] == "HUMAN_OVERRIDE_EVAL" else "复核效果变差避坑",
                "source_label_zh": _source_label_zh(e), "created_at": e["created_at"],
            }
            for e in override_rules
        ]
        recent_records = [
            {
                "record_id": t["trace_id"],
                "module_label_zh": _MODULE_LABELS_ZH.get(t["module_id"], "通用运营"),
                "verdict_label_zh": _VERDICT_LABELS_ZH.get(t["guardrail_verdict"], t["guardrail_verdict"]),
                "override_label_zh": _OVERRIDE_LABELS_ZH.get(str(t.get("human_override_status") or "NONE"), "未人工改写"),
                "cost_display_usd": _fmt_cost_usd(t.get("cost_usd")),
                "referenced_lesson_count": len(t.get("cited_empirical_ids") or ()),
                "created_at": t["created_at"],
            }
            for t in traces[:12]
        ]

        return {
            "context": self._context_dict(ctx, bp, vp, store),
            "acceptance_rate_pct": acceptance_rate,
            "today_spent_usd": _money_float(today_spent, _SIX_DP),
            "daily_budget_usd": _money_float(_DAILY_BUDGET_DEFAULT, _TWO_DP),
            "month_spent_usd": _money_float(month_spent, _SIX_DP),
            "monthly_budget_usd": _money_float(_MONTHLY_BUDGET_DEFAULT, _TWO_DP),
            "blocked_missing_evidence_count": blocked_missing,
            "blocked_native_quality_count": blocked_quality,
            "blocked_budget_cap_count": blocked_budget,
            "empirical_sop_count": len(empirical_entries),
            "human_override_count": human_override_count,
            "avoid_pattern_count": avoid_pattern_count,
            "total_learned_count": len(entries),
            "empirical_entries": empirical_entries,
            "override_rules": override_rules,
            "recent_traces": traces,
            "proven_lessons": proven_lessons,
            "remembered_boundaries": remembered_boundaries,
            "recent_records": recent_records,
        }

    def draft_copy(
        self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, *,
        sku: str | None = None, module_id: str = "m03", target_field: str = "pdp_headline",
        locale: str = "en-US", autonomy_level: str = "L2", verified_facts: list[dict[str, Any]] | None = None,
        use_store_verified_defaults: bool = False, brief: str = "", max_tokens: int = 512,
        daily_budget_usd: float | None = None, proposal_id: str | None = None,
        candidate_copy_override: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        bp, vp, store = self._validate_and_resolve(ctx)
        brand_id = bp.brand_id if bp is not None else (ctx.brand_id or ctx.tenant_id)
        sm = (bp.demo_fixtures.get("strategy_media") or {}) if bp is not None else {}
        resolved_sku = str(sku or sm.get("hero_sku") or "SKU-CORE-01").strip() or "SKU-CORE-01"
        if verified_facts is None and use_store_verified_defaults:
            facts_list = self._default_verified_facts(bp, vp, store, resolved_sku)
        else:
            facts_list = [dict(f) for f in (verified_facts or [])]

        prior_entries = tuple(EmpiricalEntryRecord.model_validate(e) for e in self._store.list_empirical_entries(repo, ctx))
        spent_today = self._store.get_spent_today_usd(repo, ctx)
        budget = Decimal(str(daily_budget_usd)) if daily_budget_usd is not None else _DAILY_BUDGET_DEFAULT
        req = ControlledDraftRequest(
            tenant_id=ctx.tenant_id, store_id=ctx.store_id, brand_id=brand_id,
            module_id=module_id, sku=resolved_sku, target_field=target_field,
            locale=locale,  # type: ignore[arg-type]
            autonomy_level=AutonomyLevel(autonomy_level),
            verified_facts=tuple(facts_list), brief=brief, max_tokens=max_tokens,
            daily_budget_usd=budget, spent_today_usd=spent_today,
            prior_empirical_entries=prior_entries, proposal_id=proposal_id,
            candidate_copy_override=candidate_copy_override,
        )
        result = self._runtime.draft_copy(req, vertical_pack=vp)
        saved_trace = self._store.save_trace(repo, ctx, result.trace)

        verdict = result.guardrail_verdict
        http_status = 200 if verdict == "PASSED" else (429 if verdict == "BLOCKED_BUDGET_CAP" else 422)
        cited_ids = list(result.cited_empirical_ids)
        return http_status, {
            "ok": bool(result.ok),
            "guardrail_verdict": verdict,
            "verdict_label_zh": _VERDICT_LABELS_ZH.get(verdict, verdict),
            "effective_autonomy_level": result.effective_autonomy_level,
            "draft_copy": result.draft_copy,
            "cited_fact_sources": list(result.cited_fact_sources),
            "cited_empirical_ids": cited_ids,
            "referenced_lesson_ids": cited_ids,
            "applied_rules_summary": list(result.applied_rules_summary),
            "native_quality_issues": list(result.native_quality_issues),
            "message_plain": result.message_plain,
            "detail": result.message_plain,
            "cost_display_usd": _fmt_cost_usd(saved_trace["cost_usd"]),
            "trace": saved_trace,
        }

    def reverify_and_learn(
        self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        bp, vp, _store = self._validate_and_resolve(ctx)
        brand_id = bp.brand_id if bp is not None else (ctx.brand_id or ctx.tenant_id)
        vertical_id = vp.vertical_id if vp is not None else "general"
        raw_ab = dict(payload.get("ab_experiment") or {})
        if raw_ab.get("tenant_id") and str(raw_ab["tenant_id"]).strip() != ctx.tenant_id:
            raise PermissionError("Cross-tenant mismatch in reverify ab_experiment payload")
        if raw_ab.get("store_id") and str(raw_ab["store_id"]).strip() != ctx.store_id:
            raise PermissionError("Cross-store mismatch in reverify ab_experiment payload")

        proposal_id = str(payload.get("proposal_id") or f"PROP-REV-{uuid.uuid4().hex[:6].upper()}").strip()
        mutation_id = str(payload["mutation_id"]).strip() if payload.get("mutation_id") else None
        module_id = str(payload.get("module_id") or "m06").strip()
        sm = (bp.demo_fixtures.get("strategy_media") or {}) if bp is not None else {}
        sku = str(payload.get("sku") or sm.get("hero_sku") or "SKU-CORE-01").strip()
        title = str(payload.get("title") or f"{sku} 改版 48h/7d 效果复核").strip()
        ab_exp = {**raw_ab, "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "experiment_id": str(raw_ab.get("experiment_id") or f"EXP-{proposal_id}")}

        now = datetime.now(timezone.utc)
        wp_id = f"wp-learn-{uuid.uuid4().hex[:8]}"
        engine = DelayReverifyEngine(seed_default=False)
        engine.register_waitpoint(ReverifyWaitpointItem(
            waitpoint_id=wp_id, tenant_id=ctx.tenant_id, store_id=ctx.store_id,
            brand_id=brand_id, module_id=module_id, proposal_id=proposal_id, mutation_id=mutation_id,
            entity_gid=_stable_gid(f"{ctx.store_id}:{sku}:{proposal_id}"), sku=sku, title=title,
            window=str(payload.get("window") or "48h").strip(),  # type: ignore[arg-type]
            launched_at=now - timedelta(hours=50), expires_at=now - timedelta(hours=2),
            before_snapshot={"sku": sku, "variant": "control"},
            after_snapshot={"sku": sku, "variant": "treatment", "proposal_id": proposal_id},
        ))
        obs = ReverifyObservation(
            waitpoint_id=wp_id,
            cvr_delta_pct=Decimal(str(payload.get("cvr_delta_pct", 0.0))),
            return_rate_delta_pct=Decimal(str(payload.get("return_rate_delta_pct", 0.0))),
            page_error_count=int(payload.get("page_error_count", 0)),
            estimated_saving_usd=Decimal(str(payload.get("estimated_saving_usd", 0.0))),
            notes_plain=str(payload.get("notes_plain") or ""),
            ab_experiment=ab_exp,
            actionable_rule=payload.get("actionable_rule"),
            avoid_rule=payload.get("avoid_rule"),
        )
        tick = engine.evaluate_due_reverify_waitpoints(ctx.tenant_id, ctx.store_id, self._load_denominator(ctx, repo), observations={wp_id: obs})
        outcome = tick.outcomes[0] if tick.outcomes else None
        verdict = outcome.verdict if outcome is not None else "PENDING"
        ab_eval = outcome.ab_evaluation if outcome is not None else None
        raw_entry = outcome.empirical_entry if outcome is not None else None
        tick_dump = tick.model_dump(mode="json")

        if verdict == "HOLD_SRM_INVALID":
            return {"status": "HOLD_SRM_INVALID", "status_label_zh": "分流异常已暂停记功", "learned_entry": None, "rollback_proposal": None, "ab_evaluation": ab_eval, "tick_result": tick_dump}

        saved_entry: dict[str, Any] | None = None
        if raw_entry is not None:
            entry_dict = dict(raw_entry) if isinstance(raw_entry, Mapping) else raw_entry.model_dump(mode="json")
            entry_dict.setdefault("vertical_id", vertical_id)
            saved_entry = self._store.save_empirical_entry(repo, ctx, entry_dict)

        if verdict == "VERIFIED_SETTLED":
            return {"status": "LEARNED_E_EMPIRICAL_SOP", "status_label_zh": "已沉淀本店实测经验", "learned_entry": saved_entry, "rollback_proposal": None, "ab_evaluation": ab_eval, "tick_result": tick_dump}

        if verdict == "DEGRADED_ROLLBACK_QUEUED":
            rb_prop: dict[str, Any] | None = None
            if tick.rollback_proposals:
                rb_payload = copy.deepcopy(tick.rollback_proposals[0])
                rb_payload["proposal_id"] = _unique_proposal_id(repo, ctx, str(rb_payload.get("proposal_id") or f"PROP-RBK-{proposal_id}"))
                rb_prop = repo.create_proposal(ctx, rb_payload)
            return {"status": "LEARNED_AVOID_PATTERN", "status_label_zh": "效果变差已生成撤回并记住避坑", "learned_entry": saved_entry, "rollback_proposal": rb_prop, "ab_evaluation": ab_eval, "tick_result": tick_dump}

        return {"status": verdict, "status_label_zh": "样本未达显著继续观察", "learned_entry": saved_entry, "rollback_proposal": None, "ab_evaluation": ab_eval, "tick_result": tick_dump}

    def export_override_eval_pack(
        self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, *, module_id: str | None = None,
    ) -> dict[str, Any]:
        bp, vp, store = self._validate_and_resolve(ctx)
        brand_id = bp.brand_id if bp is not None else (ctx.brand_id or ctx.tenant_id)
        entries = self._store.list_empirical_entries(repo, ctx, module_id=module_id, entry_types=("HUMAN_OVERRIDE_EVAL",))
        cases = export_override_eval_cases(entries, brand_id=brand_id, module_id=module_id)
        return {"context": self._context_dict(ctx, bp, vp, store), "brand_id": brand_id, "module_id": module_id, "case_count": len(cases), "golden_cases": cases}

    def record_human_override_from_reject(
        self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository, *,
        proposal: Mapping[str, Any], mode: str, comment: str, actor_id: str = "ops_lead",
    ) -> dict[str, Any]:
        bp, vp, _store = self._validate_and_resolve(ctx)
        brand_id = bp.brand_id if bp is not None else (ctx.brand_id or ctx.tenant_id)
        vertical_id = vp.vertical_id if vp is not None else "general"
        proposal_id = str(proposal.get("proposal_id") or "").strip()
        proposal_title = str(proposal.get("title") or proposal_id).strip()
        override_status = "REJECTED" if mode == "REJECT" else "RETURNED_FOR_REWRITE"
        updated_trace_ids = self._store.update_traces_human_override(repo, ctx, proposal_id=proposal_id, status=override_status, reason=comment)
        entry = distill_human_override_entry(
            tenant_id=ctx.tenant_id, store_id=ctx.store_id, brand_id=brand_id,
            vertical_id=vertical_id, module_id=_infer_module_id(proposal),
            proposal_id=proposal_id, proposal_title=proposal_title,
            reject_mode=mode,  # type: ignore[arg-type]
            comment=comment,
            source_trace_id=updated_trace_ids[0] if updated_trace_ids else None,
        )
        saved = self._store.save_empirical_entry(repo, ctx, entry)
        return {
            "override_status": override_status, "actor_id": actor_id, "updated_trace_ids": updated_trace_ids,
            "learned_entry": saved, "rule_id": saved["entry_id"], "title_zh": saved["title_zh"], "avoid_rule": saved["avoid_rule"],
        }

    def _load_denominator(self, ctx: RequestTenantStoreContext, repo: ControlPlaneRepository) -> DenominatorAuditRecord:
        try:
            ov = repo.get_cockpit_overview(ctx)
            raw = ov.get("denominator_audit") if isinstance(ov, Mapping) else None
            if isinstance(raw, Mapping) and raw.get("tenant_id"):
                return DenominatorAuditRecord.model_validate({
                    "tenant_id": raw["tenant_id"], "store_id": raw["store_id"],
                    "audit_scope": raw.get("audit_scope", "catalog_governance"),
                    "baseline_count": raw["baseline_count"], "scope_excluded_count": raw["scope_excluded_count"],
                    "true_remediated_count": raw["true_remediated_count"], "newly_introduced_count": raw["newly_introduced_count"],
                    "current_open_count": raw["current_open_count"], "is_balanced": bool(raw.get("is_balanced", True)),
                })
        except Exception:
            pass
        return DenominatorAuditRecord(
            tenant_id=ctx.tenant_id, store_id=ctx.store_id, audit_scope="catalog_governance",
            baseline_count=10, scope_excluded_count=0, true_remediated_count=0,
            newly_introduced_count=0, current_open_count=10, is_balanced=True,
        )


__all__ = ["IntelligenceService"]
