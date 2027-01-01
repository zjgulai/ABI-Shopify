"""受控推理运行时：预算/令牌熔断、证据分级门禁、品牌先例注入与母语后置质检。"""

from __future__ import annotations

import sys
import uuid
from collections.abc import Mapping
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from schemas.contracts.core import AutonomyLevel  # noqa: E402

if __package__ and "." in __package__:
    from ..base import validate_operator_input
else:
    from base import validate_operator_input

from .evolution import (
    EmpiricalEntryRecord,
    clean_optional_str,
    extract_avoid_terms_from_entries,
    utc_iso,
)
from .native_copy_guard import inspect_native_copy
from .providers import (
    ModelCallRequest,
    ModelProviderAdapter,
    OfflineDeterministicProvider,
    extract_fact_anchor,
    extract_fact_source,
    parse_finite_decimal,
    parse_strict_int,
)

_COST_QUANT = Decimal("0.000001")
_MODULE_PATTERN = r"^m(?:0[0-9]|10|9[0-2])$"
_SHARED_COPY_MODULES = frozenset({"m03", "m06", "m90"})

GuardrailVerdict = Literal[
    "PASSED", "HOLD_MISSING_EVIDENCE", "BLOCKED_BUDGET_CAP",
    "BLOCKED_NATIVE_QUALITY", "DOWNGRADED_PURE_M",
]
HumanOverrideStatus = Literal["NONE", "APPROVED", "RETURNED_FOR_REWRITE", "REJECTED"]


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class RuntimeTraceRecord(_StrictModel):
    """Table 10 ai_call_traces 对应的不可删除推理审计轨迹契约。"""

    trace_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)
    run_id: str | None = None
    waitpoint_id: str | None = None
    proposal_id: str | None = None
    module_id: str = Field(pattern=_MODULE_PATTERN)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    prompt_version: str = Field(default="2.11.0", min_length=1)
    locale: str = Field(default="en-US", min_length=2)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: Decimal = Field(default=Decimal("0.000000"), ge=Decimal("0"))
    latency_ms: int = Field(default=0, ge=0)
    evidence_grades: tuple[str, ...] = ()
    cited_empirical_ids: tuple[str, ...] = ()
    guardrail_verdict: GuardrailVerdict
    human_override_status: HumanOverrideStatus = "NONE"
    human_override_reason: str = ""
    created_at: str = Field(min_length=1)

    @field_validator("run_id", "waitpoint_id", "proposal_id", mode="before")
    @classmethod
    def _val_opt_ids(cls, value: Any) -> str | None:
        return clean_optional_str(value)

    @field_validator("input_tokens", "output_tokens", "latency_ms", mode="before")
    @classmethod
    def _val_ints(cls, value: Any, info: Any) -> int:
        return parse_strict_int(value, str(info.field_name))

    @field_validator("cost_usd", mode="before")
    @classmethod
    def _val_cost(cls, value: Any) -> Decimal:
        return parse_finite_decimal(value, "cost_usd").quantize(_COST_QUANT, rounding=ROUND_HALF_UP)

    def to_storage_dict(self) -> dict[str, Any]:
        """导出与 PG16 Table 10 列名严格一致的 JSON 安全字典。"""
        return {
            "trace_id": self.trace_id, "tenant_id": self.tenant_id, "store_id": self.store_id,
            "brand_id": self.brand_id, "run_id": self.run_id, "waitpoint_id": self.waitpoint_id,
            "proposal_id": self.proposal_id, "module_id": self.module_id, "provider": self.provider,
            "model": self.model, "prompt_version": self.prompt_version, "locale": self.locale,
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
            "cost_usd": f"{self.cost_usd:.6f}", "latency_ms": self.latency_ms,
            "evidence_grades_json": list(self.evidence_grades),
            "cited_empirical_ids_json": list(self.cited_empirical_ids),
            "guardrail_verdict": self.guardrail_verdict,
            "human_override_status": self.human_override_status,
            "human_override_reason": self.human_override_reason,
            "created_at": self.created_at,
        }

    @classmethod
    def from_storage_dict(cls, raw: Mapping[str, Any]) -> RuntimeTraceRecord:
        data = dict(raw)
        for src, dst in (("evidence_grades_json", "evidence_grades"), ("cited_empirical_ids_json", "cited_empirical_ids")):
            if src in data and dst not in data:
                data[dst] = tuple(data.pop(src) or ())
            else:
                data.pop(src, None)
        return cls.model_validate(data)


class ControlledDraftRequest(_StrictModel):
    """受控文案起草请求契约（携带租户/店铺/品牌、核验事实与预算上限）。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)
    module_id: str = Field(default="m03", pattern=_MODULE_PATTERN)
    sku: str = Field(default="SKU-CORE-01", min_length=1)
    target_field: str = Field(default="pdp_headline", min_length=1)
    locale: Literal["en-US", "de-DE", "fr-FR", "zh-CN"] = "en-US"
    autonomy_level: AutonomyLevel = AutonomyLevel.L2
    verified_facts: tuple[dict[str, Any], ...] = ()
    brief: str = ""
    max_tokens: int = Field(default=512, ge=1)
    single_call_max_tokens_cap: int = Field(default=2048, ge=1)
    daily_budget_usd: Decimal = Field(default=Decimal("25.00"), ge=Decimal("0"))
    spent_today_usd: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    prior_empirical_entries: tuple[EmpiricalEntryRecord, ...] = ()
    run_id: str | None = None
    waitpoint_id: str | None = None
    proposal_id: str | None = None
    candidate_copy_override: str | None = None

    @field_validator("autonomy_level", mode="before")
    @classmethod
    def _val_autonomy(cls, value: Any) -> AutonomyLevel:
        return value if isinstance(value, AutonomyLevel) else AutonomyLevel(str(value).strip().upper())

    @field_validator("max_tokens", "single_call_max_tokens_cap", mode="before")
    @classmethod
    def _val_token_ints(cls, value: Any, info: Any) -> int:
        return parse_strict_int(value, str(info.field_name))

    @field_validator("daily_budget_usd", "spent_today_usd", mode="before")
    @classmethod
    def _val_budget_dec(cls, value: Any, info: Any) -> Decimal:
        return parse_finite_decimal(value, str(info.field_name))

    @field_validator("prior_empirical_entries", mode="before")
    @classmethod
    def _val_entries(cls, value: Any) -> tuple[EmpiricalEntryRecord, ...]:
        if not value:
            return ()
        return tuple(
            item if isinstance(item, EmpiricalEntryRecord) else EmpiricalEntryRecord.from_storage_dict(item)
            for item in value
        )

    @field_validator("run_id", "waitpoint_id", "proposal_id", "candidate_copy_override", mode="before")
    @classmethod
    def _val_opt_fields(cls, value: Any) -> str | None:
        return clean_optional_str(value)


class ControlledDraftResult(_StrictModel):
    """受控文案起草输出契约（始终附带完整审计轨迹与可读解释）。"""

    ok: bool
    guardrail_verdict: GuardrailVerdict
    effective_autonomy_level: str = Field(min_length=2)
    draft_copy: str | None = None
    cited_fact_sources: tuple[str, ...] = ()
    cited_empirical_ids: tuple[str, ...] = ()
    applied_rules_summary: tuple[str, ...] = ()
    native_quality_issues: tuple[dict[str, Any], ...] = ()
    message_plain: str = Field(min_length=1)
    trace: RuntimeTraceRecord


class ControlledInferenceRuntime:
    """严格按 4 层护栏顺序执行的受控推理运行时（零越权、零幻觉、强隔离）。"""

    def __init__(self, provider: ModelProviderAdapter | None = None, *, prompt_version: str = "2.11.0") -> None:
        self._provider: ModelProviderAdapter = provider or OfflineDeterministicProvider()
        self._prompt_version = prompt_version.strip() or "2.11.0"

    def _build_trace(
        self, req: ControlledDraftRequest, *, verdict: GuardrailVerdict, evidence_grades: tuple[str, ...],
        cited_empirical_ids: tuple[str, ...] = (), input_tokens: int = 0, output_tokens: int = 0,
        cost_usd: Decimal = Decimal("0.000000"), latency_ms: int = 0,
        provider: str | None = None, model: str | None = None,
    ) -> RuntimeTraceRecord:
        return RuntimeTraceRecord(
            trace_id=f"TRC-{uuid.uuid4().hex[:12].upper()}",
            tenant_id=req.tenant_id, store_id=req.store_id, brand_id=req.brand_id,
            run_id=req.run_id, waitpoint_id=req.waitpoint_id, proposal_id=req.proposal_id,
            module_id=req.module_id, provider=provider or self._provider.provider_name,
            model=model or self._provider.default_model, prompt_version=self._prompt_version,
            locale=req.locale, input_tokens=input_tokens, output_tokens=output_tokens,
            cost_usd=cost_usd, latency_ms=latency_ms, evidence_grades=evidence_grades,
            cited_empirical_ids=cited_empirical_ids, guardrail_verdict=verdict, created_at=utc_iso(),
        )

    def _reject(
        self, req: ControlledDraftRequest, *, verdict: GuardrailVerdict, message_plain: str,
        evidence_grades: tuple[str, ...], fact_sources: tuple[str, ...] = (), effective_level: str | None = None,
    ) -> ControlledDraftResult:
        trace = self._build_trace(req, verdict=verdict, evidence_grades=evidence_grades)
        return ControlledDraftResult(
            ok=False, guardrail_verdict=verdict, effective_autonomy_level=effective_level or req.autonomy_level.value,
            draft_copy=None, cited_fact_sources=fact_sources, message_plain=message_plain, trace=trace,
        )

    def _filter_precedents(self, req: ControlledDraftRequest) -> tuple[EmpiricalEntryRecord, ...]:
        matched: list[EmpiricalEntryRecord] = []
        for entry in req.prior_empirical_entries:
            if entry.tenant_id != req.tenant_id or entry.store_id != req.store_id or entry.brand_id != req.brand_id:
                continue
            shared_copy = entry.module_id in _SHARED_COPY_MODULES and req.module_id in _SHARED_COPY_MODULES
            if entry.module_id == req.module_id or "store-wide" in entry.tags or shared_copy:
                matched.append(entry)
        return tuple(matched)

    def draft_copy(
        self, raw_request: ControlledDraftRequest | Mapping[str, Any], *, vertical_pack: Any | None = None
    ) -> ControlledDraftResult:
        """按 预算门禁 -> 事实与分级门禁 -> 隔离先例注入 -> 模型推理 -> 母语/事实回绑校验 顺序执行。"""
        req = validate_operator_input(ControlledDraftRequest, raw_request)
        valid_facts, fact_anchors, fact_sources, grades_seen = [], [], [], []
        for idx, fact in enumerate(req.verified_facts):
            if not (anchor := extract_fact_anchor(fact)):
                continue
            valid_facts.append(dict(fact))
            fact_anchors.append(anchor)
            if (src := extract_fact_source(fact, idx)) not in fact_sources:
                fact_sources.append(src)
            if (grade := str(fact.get("grade") or fact.get("evidence_grade") or "R").strip().upper()) and grade not in grades_seen:
                grades_seen.append(grade)
        evidence_grades, sources_tuple = tuple(grades_seen), tuple(fact_sources)

        # Guardrail 1: Budget & token cap (0 provider calls)
        token_cap = min(req.single_call_max_tokens_cap, 8192)
        if req.max_tokens > token_cap:
            return self._reject(
                req, verdict="BLOCKED_BUDGET_CAP", evidence_grades=evidence_grades, fact_sources=sources_tuple,
                message_plain=f"单次请求上限 {req.max_tokens} 超出熔断阈值 {token_cap}，已拦截调用。",
            )
        probe_req = ModelCallRequest(
            tenant_id=req.tenant_id, store_id=req.store_id, brand_id=req.brand_id,
            module_id=req.module_id, locale=req.locale, prompt_version=self._prompt_version,
            system_instruction="Verified commerce drafting guardrail probe.",
            user_prompt=f"SKU={req.sku} field={req.target_field} brief={req.brief} facts={len(valid_facts)}",
            max_tokens=req.max_tokens,
        )
        est_cost = self._provider.estimate_request_cost(probe_req)
        if req.spent_today_usd >= req.daily_budget_usd or req.spent_today_usd + est_cost > req.daily_budget_usd:
            return self._reject(
                req, verdict="BLOCKED_BUDGET_CAP", evidence_grades=evidence_grades, fact_sources=sources_tuple,
                message_plain=f"当日已消耗 ${req.spent_today_usd:.4f}，预计超日预算上限 ${req.daily_budget_usd:.2f}，已熔断。",
            )

        # Guardrail 2: Missing evidence & pure-M downgrade (0 provider calls)
        if not valid_facts:
            return self._reject(
                req, verdict="HOLD_MISSING_EVIDENCE", evidence_grades=(),
                message_plain="缺少已核验商品事实依据，已暂停起草，请先补充店铺核验参数。",
            )
        if req.autonomy_level == AutonomyLevel.L3 and set(evidence_grades) == {"M"}:
            return self._reject(
                req, verdict="DOWNGRADED_PURE_M", evidence_grades=evidence_grades, fact_sources=sources_tuple,
                effective_level=AutonomyLevel.L1.value,
                message_plain="当前仅含 M 级外部推断依据（缺少 R/E 实测事实），已强制降级为 L1 并暂停生成。",
            )

        # Guardrail 4: Tenant/Store/Brand isolated precedent injection
        precedents = self._filter_precedents(req)
        cited_ids = tuple(e.entry_id for e in precedents)
        actionable_rules = [e.actionable_rule for e in precedents if e.actionable_rule.strip()]
        avoid_rules = [e.avoid_rule for e in precedents if e.avoid_rule.strip()]
        avoid_terms = extract_avoid_terms_from_entries(precedents)
        applied_summary = tuple(f"[{e.entry_type}] {e.title_zh}" for e in precedents)

        prompt_lines = [f"SKU: {req.sku}", f"Field: {req.target_field}", f"Facts: {'; '.join(fact_anchors)}"]
        if req.brief:
            prompt_lines.append(f"Brief: {req.brief}")
        if actionable_rules:
            prompt_lines.append("Apply rules: " + " | ".join(actionable_rules))
        if avoid_rules:
            prompt_lines.append("Avoid rules: " + " | ".join(avoid_rules))
        metadata: dict[str, Any] = {
            "sku": req.sku, "target_field": req.target_field, "verified_facts": valid_facts,
            "actionable_rules": actionable_rules, "avoid_rules": avoid_rules,
            "avoid_terms": list(avoid_terms), "brief": req.brief,
        }
        if req.candidate_copy_override is not None:
            metadata["candidate_copy_override"] = req.candidate_copy_override

        response = self._provider.generate(
            ModelCallRequest(
                tenant_id=req.tenant_id, store_id=req.store_id, brand_id=req.brand_id,
                module_id=req.module_id, locale=req.locale, prompt_version=self._prompt_version,
                system_instruction=(
                    f"Write native {req.locale} storefront copy for '{req.target_field}'. "
                    "Preserve all verified fact values verbatim and avoid all rejected terms."
                ),
                user_prompt="\n".join(prompt_lines), max_tokens=req.max_tokens, metadata=metadata,
            )
        )

        # Guardrail 3: Post-inference fact-binding + native quality & store boundary check
        lower_out = response.output_text.lower()
        issues: list[dict[str, Any]] = [
            {
                "code": "MISSING_FACT_BINDING", "locale": req.locale, "matched_text": anchor,
                "suggestion_plain": f"候选文案未引用核验事实「{anchor}」，已拦截防漂移。",
            }
            for anchor in fact_anchors if anchor.lower() not in lower_out
        ]
        native_check = inspect_native_copy(
            response.output_text, locale=req.locale, vertical_pack=vertical_pack, extra_forbidden_terms=avoid_terms
        )
        issues.extend(item.model_dump(mode="json") for item in native_check.issues)
        verdict: GuardrailVerdict = "BLOCKED_NATIVE_QUALITY" if issues else "PASSED"
        trace = self._build_trace(
            req, verdict=verdict, evidence_grades=evidence_grades, cited_empirical_ids=cited_ids,
            input_tokens=response.input_tokens, output_tokens=response.output_tokens,
            cost_usd=response.cost_usd, latency_ms=response.latency_ms,
            provider=response.provider, model=response.model,
        )
        return ControlledDraftResult(
            ok=not issues, guardrail_verdict=verdict, effective_autonomy_level=req.autonomy_level.value,
            draft_copy=None if issues else response.output_text, cited_fact_sources=sources_tuple,
            cited_empirical_ids=cited_ids, applied_rules_summary=applied_summary,
            native_quality_issues=tuple(issues),
            message_plain=(
                f"文案后置质检拦截（共 {len(issues)} 项问题），未放行展示。"
                if issues else "已通过全部受控护栏与母语质量校验，可提交人工审批预览。"
            ),
            trace=trace,
        )


__all__ = [
    "ControlledDraftRequest", "ControlledDraftResult", "ControlledInferenceRuntime",
    "GuardrailVerdict", "HumanOverrideStatus", "RuntimeTraceRecord",
]
