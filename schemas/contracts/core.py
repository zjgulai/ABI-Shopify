"""Core Pydantic v2 domain contracts with native tenant_id/store_id isolation."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_MYSHOPIFY_DOMAIN_PATTERN = r"^[a-z0-9][a-z0-9-]*\.myshopify\.com$"
_SHOPIFY_GID_PREFIX = "gid://shopify/"


class AutonomyLevel(str, Enum):
    """Execution autonomy tiers for control-plane proposals."""

    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


class EvidenceGrade(str, Enum):
    """Evidence strength grades governing autonomous execution eligibility."""

    R = "R"
    E = "E"
    M = "M"


class GateCode(str, Enum):
    """Mandatory four-gate verification checklist for change proposals."""

    INTAKE_COMPLIANCE = "INTAKE_COMPLIANCE"
    FINANCE_BOUNDARY = "FINANCE_BOUNDARY"
    SANDBOX_DIFF = "SANDBOX_DIFF"
    E2E_READBACK = "E2E_READBACK"


class _ContractModel(BaseModel):
    """Shared strict immutable configuration for all v2 domain contracts."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )


class StoreContext(_ContractModel):
    """Immutable tenant/brand/store isolation identity."""

    tenant_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    myshopify_domain: str = Field(pattern=_MYSHOPIFY_DOMAIN_PATTERN)


class DenominatorAuditRecord(_ContractModel):
    """Balanced governance denominator ledger entry."""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    audit_scope: str = Field(default="catalog_governance", min_length=1)
    baseline_count: int = Field(ge=0)
    scope_excluded_count: int = Field(ge=0)
    true_remediated_count: int = Field(ge=0)
    newly_introduced_count: int = Field(ge=0)
    current_open_count: int = Field(ge=0)
    is_balanced: bool = True

    @model_validator(mode="after")
    def _enforce_conservation(self) -> DenominatorAuditRecord:
        expected = (
            self.baseline_count
            - self.scope_excluded_count
            - self.true_remediated_count
            + self.newly_introduced_count
        )
        if self.current_open_count != expected:
            raise ValueError(
                "Denominator conservation equation violated: "
                f"expected current_open_count={expected}, got {self.current_open_count}"
            )
        if not self.is_balanced:
            raise ValueError("DenominatorAuditRecord requires is_balanced=True")
        return self


class GateResult(_ContractModel):
    """Outcome of a single required governance gate."""

    gate_code: GateCode
    passed: bool
    detail: str = ""


class EvidenceRef(_ContractModel):
    """Reference to an evidence artifact backing a change proposal."""

    evidence_id: str = Field(min_length=1)
    grade: EvidenceGrade
    source: str = Field(min_length=1)
    summary: str = Field(min_length=1)


class ChangeProposal(_ContractModel):
    """Proposed Shopify mutation guarded by four gates and evidence grading."""

    proposal_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    entity_gid: str = Field(min_length=1)
    autonomy_level: AutonomyLevel
    dry_run_diff: dict[str, Any]
    gate_results: list[GateResult]
    evidences: list[EvidenceRef] = Field(min_length=1)

    @field_validator("entity_gid")
    @classmethod
    def _validate_entity_gid(cls, value: str) -> str:
        if not value.startswith(_SHOPIFY_GID_PREFIX) or len(value) <= len(_SHOPIFY_GID_PREFIX):
            raise ValueError(f"entity_gid must start with '{_SHOPIFY_GID_PREFIX}'")
        return value

    @field_validator("dry_run_diff")
    @classmethod
    def _validate_non_empty_diff(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("dry_run_diff must be non-empty")
        return value

    @field_validator("gate_results")
    @classmethod
    def _validate_four_unique_gates(cls, value: list[GateResult]) -> list[GateResult]:
        expected = set(GateCode)
        seen = [item.gate_code for item in value]
        if len(value) != len(expected) or len(set(seen)) != len(expected) or set(seen) != expected:
            raise ValueError(
                f"gate_results must contain exactly {len(expected)} unique gates covering all GateCode members"
            )
        return value

    @model_validator(mode="after")
    def _enforce_l3_evidence_and_gates(self) -> ChangeProposal:
        if self.autonomy_level == AutonomyLevel.L3:
            has_strong_evidence = any(
                evidence.grade in (EvidenceGrade.R, EvidenceGrade.E)
                for evidence in self.evidences
            )
            if not has_strong_evidence:
                raise ValueError(
                    "Pure M-grade evidence cannot request L3 autonomous execution"
                )
            failed_gates = [gate.gate_code.value for gate in self.gate_results if not gate.passed]
            if failed_gates:
                raise ValueError(
                    f"L3 autonomous execution requires all 4 gates to pass; failed: {', '.join(failed_gates)}"
                )
        return self


class FieldExceptionRule(_ContractModel):
    """Time-bounded, single-field exception rule scoped to tenant and store."""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    entity_selector: dict[str, Any]
    rule_code: str = Field(min_length=1)
    target_field: str = Field(min_length=1)
    reason_code: str = Field(min_length=1)
    approved_by: str = Field(min_length=1)
    expires_at: datetime

    @field_validator("entity_selector")
    @classmethod
    def _validate_non_empty_selector(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("entity_selector must be non-empty")
        return value

    @field_validator("target_field")
    @classmethod
    def _forbid_wildcard_target_field(cls, value: str) -> str:
        if value == "*" or value.casefold() == "all":
            raise ValueError("target_field cannot be wildcard '*' or 'all'")
        return value

    @field_validator("expires_at")
    @classmethod
    def _validate_future_aware_expiry(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("expires_at must be timezone-aware")
        if value.astimezone(timezone.utc) <= datetime.now(timezone.utc):
            raise ValueError("expires_at must be strictly in the future (UTC)")
        return value


__all__ = [
    "AutonomyLevel",
    "ChangeProposal",
    "DenominatorAuditRecord",
    "EvidenceGrade",
    "EvidenceRef",
    "FieldExceptionRule",
    "GateCode",
    "GateResult",
    "StoreContext",
]
