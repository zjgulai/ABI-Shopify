"""Strict Pydantic v2 contracts, security boundaries, and R>E>M gate for Wave 9 modules."""

from __future__ import annotations

import hashlib
import sys
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator


def _ensure_module_paths() -> Path:
    repo_root = Path(__file__).resolve().parents[3]
    for sub in ("", "packages/control-plane", "packages/operators", "packages/sandbox",
                "packages/orchestrator", "packages/connectors", "packages/modules"):
        candidate = (repo_root / sub) if sub else repo_root
        if candidate.exists() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))
    return repo_root


REPO_ROOT = _ensure_module_paths()

from packages.operators.base import ContractViolationError  # noqa: E402
from schemas.contracts.core import AutonomyLevel, EvidenceGrade, EvidenceRef, GateCode, GateResult  # noqa: E402

FORBIDDEN_MODULE_TOOLS: frozenset[str] = frozenset({
    "delete_product", "publish_product", "create_refund", "modify_payment_gateway",
    "publish_theme", "update_ledger", "write_orders", "bulk_delete_variants",
})
ALLOWED_TOOL_MODES: frozenset[str] = frozenset({"READ", "PROPOSE"})
MODULE_ID_PATTERN = r"^m(?:0[0-9]|10|9[0-2])$"
_EVIDENCE_PRIORITY = {EvidenceGrade.R: 3, EvidenceGrade.E: 2, EvidenceGrade.M: 1}
NEUTRAL_CTX: dict[str, str] = {"tenant_id": "tnt_acme_demo", "store_id": "str_acme_us", "brand_id": "acme-neutral-demo"}
MIXED_CTX: dict[str, str] = {"tenant_id": "tnt_acme_demo", "store_id": "str_other_eu", "brand_id": "beta-other-brand"}


class SecurityPolicyError(ContractViolationError):
    """Fail-closed error raised on forbidden tools, DIRECT_WRITE, or privilege breaches."""


class _StrictModuleModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


def _reraise_security_error(exc: ValidationError) -> None:
    for err in exc.errors():
        ctx = err.get("ctx")
        if isinstance(ctx, dict) and isinstance(ctx.get("error"), SecurityPolicyError):
            raise ctx["error"] from exc


def _non_blank_tuple(values: tuple[str, ...], field_name: str) -> tuple[str, ...]:
    cleaned = tuple(v.strip() for v in values)
    if any(not v for v in cleaned):
        raise ValueError(f"{field_name} entries must not be blank")
    return cleaned


class ContextInput(_StrictModuleModel):
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str | None = Field(default=None, min_length=1)

class ModularContextInput(_StrictModuleModel):
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)

class ModuleToolOutput(_StrictModuleModel):
    status: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)

class ProposalToolOutput(_StrictModuleModel):
    status: str = Field(min_length=1)
    proposal_id: str = Field(min_length=1)
    proposal: dict[str, Any]
    pending_count: int = Field(ge=0)
    detail: dict[str, Any] = Field(default_factory=dict)


class ComplianceRedlines(_StrictModuleModel):
    hold_conditions: tuple[str, ...] = Field(min_length=1)
    native_locale_requirements: tuple[str, ...] = Field(min_length=1)
    privilege_boundaries: tuple[str, ...] = Field(min_length=1)
    @field_validator("hold_conditions", "native_locale_requirements", "privilege_boundaries")
    @classmethod
    def _validate_items(cls, value: tuple[str, ...], info: Any) -> tuple[str, ...]:
        return _non_blank_tuple(value, str(info.field_name))

class GoldenEvalCase(_StrictModuleModel):
    case_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    tool_name: str = Field(min_length=1)
    input: dict[str, Any]
    expected_status: Literal["PASS", "REJECT"]
    expected_error_code: str | None = None
    @model_validator(mode="after")
    def _validate_error_code(self) -> GoldenEvalCase:
        if self.expected_status == "REJECT" and (not self.expected_error_code or not self.expected_error_code.strip()):
            raise ValueError("REJECT golden case requires a non-blank expected_error_code")
        if self.expected_status == "PASS" and self.expected_error_code is not None:
            raise ValueError("PASS golden case must set expected_error_code=None")
        return self

class ModuleToolSpec(_StrictModuleModel):
    tool_name: str = Field(min_length=1)
    module_id: str = Field(pattern=MODULE_ID_PATTERN)
    mode: Literal["READ", "PROPOSE"]
    summary_zh: str = Field(min_length=1)
    summary_en: str = Field(min_length=1)
    input_model: Any = Field(exclude=True, repr=False)
    output_model: Any = Field(exclude=True, repr=False)
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    handler_name: str = Field(min_length=1)
    handler: Any = Field(exclude=True, repr=False)
    def __init__(self, **data: Any) -> None:
        try:
            super().__init__(**data)
        except ValidationError as exc:
            _reraise_security_error(exc)
            raise
    @classmethod
    def model_validate(cls, obj: Any, **kwargs: Any) -> ModuleToolSpec:
        try:
            return super().model_validate(obj, **kwargs)
        except ValidationError as exc:
            _reraise_security_error(exc)
            raise
    @field_validator("mode", mode="before")
    @classmethod
    def _enforce_safe_mode(cls, value: Any) -> str:
        raw = value.strip() if isinstance(value, str) else value
        if raw == "DIRECT_WRITE" or raw not in ALLOWED_TOOL_MODES:
            raise SecurityPolicyError(f"Forbidden execution mode {value!r}; only READ/PROPOSE allowed")
        return str(raw)
    @model_validator(mode="after")
    def _enforce_security(self) -> ModuleToolSpec:
        if self.tool_name in FORBIDDEN_MODULE_TOOLS:
            raise SecurityPolicyError(f"Forbidden high-risk tool '{self.tool_name}' blocked")
        if not callable(self.handler) or not self.input_schema or not self.output_schema:
            raise ValueError(f"Tool '{self.tool_name}' requires callable handler and non-empty schemas")
        return self


class ModuleSpec(_StrictModuleModel):
    module_id: str = Field(pattern=MODULE_ID_PATTERN)
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    kb_node: str = Field(pattern=r"^[0-9]{2}-.+$")
    name_zh: str = Field(min_length=1)
    name_en: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    autonomy_default: AutonomyLevel
    bound_capabilities: tuple[str, ...] = Field(min_length=1)
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    mcp_tools: tuple[ModuleToolSpec, ...] = Field(min_length=1)
    routine_ids: tuple[str, ...] = ()
    compliance_redlines: ComplianceRedlines
    golden_eval_cases: tuple[GoldenEvalCase, ...] = Field(min_length=3)

    @field_validator("bound_capabilities")
    @classmethod
    def _validate_caps(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _non_blank_tuple(value, "bound_capabilities")

    @model_validator(mode="after")
    def _validate_integrity(self) -> ModuleSpec:
        if not self.input_schema or not self.output_schema:
            raise ValueError(f"Module '{self.module_id}' requires non-empty JSON schemas")
        tool_names = [t.tool_name for t in self.mcp_tools]
        if len(tool_names) != len(set(tool_names)) or any(t.module_id != self.module_id for t in self.mcp_tools):
            raise ValueError(f"Invalid tool bindings in module '{self.module_id}'")
        tool_set = set(tool_names)
        case_ids = [c.case_id for c in self.golden_eval_cases]
        if len(case_ids) != len(set(case_ids)) or any(c.tool_name not in tool_set for c in self.golden_eval_cases):
            raise ValueError(f"Invalid golden_eval_cases in module '{self.module_id}'")
        if not any(c.expected_status == "PASS" for c in self.golden_eval_cases):
            raise ValueError(f"Module '{self.module_id}' requires >=1 PASS golden case")
        rejects = {c.expected_error_code for c in self.golden_eval_cases if c.expected_status == "REJECT"}
        if "HOLD_MISSING_REQUIRED_INPUT" not in rejects:
            raise ValueError(f"Module '{self.module_id}' requires HOLD_MISSING_REQUIRED_INPUT case")
        if not rejects.intersection({"COMPLIANCE_REDLINE_VIOLATION", "CONTEXT_ISOLATION_VIOLATION"}):
            raise ValueError(f"Module '{self.module_id}' requires redline or isolation REJECT case")
        return self


@dataclass
class ModuleExecutionRuntime:
    """Protocol-agnostic runtime container passed to module handlers (zero mcp imports)."""

    repo: Any
    catalog_growth: Any
    lifecycle: Any
    pack_registry: Any

    def resolve_pack(self, ctx: Any) -> tuple[Any, Any, Any]:
        found = self.pack_registry.resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
        if found is not None:
            return found
        brand_id = getattr(ctx, "brand_id", None)
        if brand_id:
            bp = self.pack_registry.get_brand_pack(brand_id)
            return bp, self.pack_registry.get_vertical_pack(bp.vertical_id), bp.store_by_id(ctx.store_id) or bp.stores[0]
        bp = self.pack_registry.list_brand_packs()[0]
        return bp, self.pack_registry.get_vertical_pack(bp.vertical_id), bp.stores[0]


class AICallTrace(_StrictModuleModel):
    trace_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)
    module_id: str = Field(pattern=MODULE_ID_PATTERN)
    provider: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    latency_ms: int = Field(ge=0)
    estimated_cost_usd: Decimal = Field(ge=Decimal("0"))
    evidence_grades: tuple[EvidenceGrade, ...] = ()
    fallback_triggered: bool = False
    decision_status: Literal["PASS", "HOLD", "FALLBACK_DETERMINISTIC", "REJECT"]
    created_at_iso: str = Field(min_length=1)

    @field_validator("input_tokens", "output_tokens", "latency_ms", mode="before")
    @classmethod
    def _reject_bool_ints(cls, value: Any, info: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{info.field_name} must be an integer")
        return value

    @field_validator("estimated_cost_usd", mode="before")
    @classmethod
    def _validate_cost(cls, value: Any) -> Decimal:
        if isinstance(value, bool):
            raise ValueError("estimated_cost_usd must be numeric")
        try:
            dec = value if isinstance(value, Decimal) else Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError(f"Invalid estimated_cost_usd: {value!r}") from exc
        if not dec.is_finite() or dec < Decimal("0"):
            raise ValueError("estimated_cost_usd must be finite and >= 0")
        return dec


class EvidenceGateRequest(_StrictModuleModel):
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)
    module_id: str = Field(pattern=MODULE_ID_PATTERN)
    autonomy_level: AutonomyLevel
    evidences: tuple[EvidenceRef, ...] = ()
    gate_results: tuple[GateResult, ...] = ()

class EvidenceGateDecision(_StrictModuleModel):
    status: Literal["PASS", "HOLD", "REJECT"]
    error_code: str | None = None
    highest_grade: EvidenceGrade | None = None
    strong_evidence_count: int = Field(ge=0)
    model_only_evidence: bool
    gates_all_passed: bool
    reason: str = Field(min_length=1)


def evaluate_rem_evidence_gate(raw_request: EvidenceGateRequest | Mapping[str, Any]) -> EvidenceGateDecision:
    """Enforce R > E > M hierarchy: empty -> HOLD; L3 with only M -> REJECT; R/E + 4 gates -> PASS."""
    req = raw_request if isinstance(raw_request, EvidenceGateRequest) else EvidenceGateRequest.model_validate(dict(raw_request))
    expected = set(GateCode)
    gates_ok = len(req.gate_results) == len(expected) and {g.gate_code for g in req.gate_results} == expected and all(g.passed for g in req.gate_results)
    if not req.evidences:
        return EvidenceGateDecision(status="HOLD", error_code="HOLD_MISSING_EVIDENCE", highest_grade=None, strong_evidence_count=0, model_only_evidence=False, gates_all_passed=gates_ok, reason="Empty evidence triggers fail-closed HOLD")
    highest = max((ev.grade for ev in req.evidences), key=lambda g: _EVIDENCE_PRIORITY[g])
    strong = sum(1 for ev in req.evidences if ev.grade in (EvidenceGrade.R, EvidenceGrade.E))
    m_only = strong == 0
    def _dec(st: Literal["PASS", "HOLD", "REJECT"], code: str | None, reason: str) -> EvidenceGateDecision:
        return EvidenceGateDecision(status=st, error_code=code, highest_grade=highest, strong_evidence_count=strong, model_only_evidence=m_only, gates_all_passed=gates_ok, reason=reason)
    if req.autonomy_level == AutonomyLevel.L3:
        if m_only:
            return _dec("REJECT", "PURE_M_FORBIDDEN_FOR_L3", "L3 forbids pure M-grade evidence")
        if not gates_ok:
            return _dec("REJECT", "FOUR_GATES_NOT_PASSED", "L3 requires 4/4 passed governance gates")
        return _dec("PASS", None, f"L3 approved with {highest.value} and 4/4 gates")
    if req.autonomy_level == AutonomyLevel.L2 and m_only:
        return _dec("HOLD", "HOLD_WEAK_EVIDENCE_M_ONLY", "L2 requires R or E evidence")
    if req.gate_results and not gates_ok:
        return _dec("HOLD", "FOUR_GATES_INCOMPLETE", "Incomplete or failed governance gates")
    return _dec("PASS", None, f"Passed R>E>M gate ({highest.value})")

def build_tool_spec(*, tool_name: str, module_id: str, mode: Literal["READ", "PROPOSE"], summary_zh: str, summary_en: str,
                    input_model: type[BaseModel], output_model: type[BaseModel],
                    handler: Callable[[Any, Mapping[str, Any], ModuleExecutionRuntime], dict[str, Any]]) -> ModuleToolSpec:
    return ModuleToolSpec(
        tool_name=tool_name, module_id=module_id, mode=mode, summary_zh=summary_zh, summary_en=summary_en,
        input_model=input_model, output_model=output_model, input_schema=input_model.model_json_schema(),
        output_schema=output_model.model_json_schema(), handler_name=handler.__name__, handler=handler,
    )

def make_golden_cases(prefix: str, pass_tool: str, pass_in: dict[str, Any], miss_tool: str, miss_in: dict[str, Any],
                      neg_tool: str, neg_in: dict[str, Any], neg_code: str, neg_desc: str) -> tuple[GoldenEvalCase, ...]:
    return (
        GoldenEvalCase(case_id=f"{prefix}-pass-01", description="Valid brand-neutral input", tool_name=pass_tool, input=pass_in, expected_status="PASS", expected_error_code=None),
        GoldenEvalCase(case_id=f"{prefix}-hold-02", description="Missing required input triggers HOLD", tool_name=miss_tool, input=miss_in, expected_status="REJECT", expected_error_code="HOLD_MISSING_REQUIRED_INPUT"),
        GoldenEvalCase(case_id=f"{prefix}-redline-03", description=neg_desc, tool_name=neg_tool, input=neg_in, expected_status="REJECT", expected_error_code=neg_code),
    )

def enqueue_module_proposal(
    ctx: Any, runtime: ModuleExecutionRuntime, *, prefix: str, entity_type: str, entity_key: str, title: str,
    dry_run_diff: Mapping[str, Any], gates: tuple[str, str, str, str] | Mapping[GateCode, str],
    r_src: str, r_sum: str, e_src: str, e_sum: str, before_snapshot: Mapping[str, Any], after_snapshot: Mapping[str, Any],
    cm3_impact: Mapping[str, Any] | None = None, autonomy_level: AutonomyLevel = AutonomyLevel.L2,
) -> dict[str, Any]:
    from orchestrator import build_four_gate_proposal_payload
    gate_map = gates if isinstance(gates, Mapping) else {GateCode.INTAKE_COMPLIANCE: gates[0], GateCode.FINANCE_BOUNDARY: gates[1], GateCode.SANDBOX_DIFF: gates[2], GateCode.E2E_READBACK: gates[3]}
    gid_num = int(hashlib.sha256(f"{ctx.store_id}:{entity_key}".encode("utf-8")).hexdigest()[:10], 16)
    pid = f"PROP-{prefix}-{uuid.uuid4().hex[:6].upper()}"
    evidences = [EvidenceRef(evidence_id=f"ev-r-{pid.lower()}", grade=EvidenceGrade.R, source=r_src, summary=r_sum),
                 EvidenceRef(evidence_id=f"ev-e-{pid.lower()}", grade=EvidenceGrade.E, source=e_src, summary=e_sum)]
    payload = build_four_gate_proposal_payload(
        tenant_id=ctx.tenant_id, store_id=ctx.store_id, entity_gid=f"gid://shopify/{entity_type}/{gid_num}",
        title=title, autonomy_level=autonomy_level, dry_run_diff=dry_run_diff, gate_details=gate_map,
        evidences=evidences, before_snapshot=before_snapshot, after_snapshot=after_snapshot,
        cm3_impact=cm3_impact, proposal_id=pid, created_at=datetime.now(timezone.utc),
    )
    created = runtime.repo.create_proposal(ctx, payload)
    return {"status": "PROPOSAL_CREATED", "proposal_id": created["proposal_id"], "proposal": created,
            "pending_count": len(runtime.repo.list_proposals(ctx, status="WAITING_APPROVAL"))}


__all__ = [
    "AICallTrace", "ALLOWED_TOOL_MODES", "ComplianceRedlines", "ContextInput", "EvidenceGateDecision",
    "EvidenceGateRequest", "FORBIDDEN_MODULE_TOOLS", "GoldenEvalCase", "MIXED_CTX", "ModularContextInput",
    "ModuleExecutionRuntime", "ModuleSpec", "ModuleToolOutput", "ModuleToolSpec", "NEUTRAL_CTX",
    "ProposalToolOutput", "REPO_ROOT", "SecurityPolicyError", "build_tool_spec",
    "enqueue_module_proposal", "evaluate_rem_evidence_gate", "make_golden_cases",
]
