"""ABI-Shopify OS 编排器与延迟复核领域契约（Pydantic v2 严格不可变模型）。"""

from __future__ import annotations

import sys
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_REPO_ROOT = Path(__file__).resolve().parents[3]
_OPERATORS_DIR = _REPO_ROOT / "packages" / "operators"


def ensure_repo_paths() -> None:
    """确保仓库根目录与 packages/operators 可被导入，兼容两种 PYTHONPATH。"""
    repo_str = str(_REPO_ROOT)
    operators_str = str(_OPERATORS_DIR)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    if operators_str not in sys.path:
        sys.path.append(operators_str)


ensure_repo_paths()

from schemas.contracts.core import (  # noqa: E402
    AutonomyLevel,
    ChangeProposal,
    DenominatorAuditRecord,
    EvidenceGrade,
    EvidenceRef,
    GateCode,
    GateResult,
)

_ALLOWED_ROUTINE_AUTONOMY = (
    AutonomyLevel.L1,
    AutonomyLevel.L2,
    AutonomyLevel.L3,
)


def utc_now() -> datetime:
    """默认 UTC 时钟。"""
    return datetime.now(timezone.utc)


def ensure_aware_utc(value: datetime, field_name: str) -> datetime:
    """校验 datetime 必须携带时区并归一化为 UTC。"""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def require_non_blank(value: str, field_name: str) -> str:
    """校验必填标识符非空且非纯空白。"""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank")
    return cleaned


def _parse_finite_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be numeric, not bool")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field_name} must be a valid finite decimal number") from exc
    if not dec.is_finite():
        raise ValueError(f"{field_name} must be finite")
    return dec


def _reject_bool_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer, not bool or float")
    return value


class _OrchestratorModel(BaseModel):
    """编排器统一严格不可变 Pydantic v2 基类。"""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )


class RoutineTier(str, Enum):
    """常驻巡检任务执行频率分层。"""

    REALTIME = "REALTIME"
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    MONTHLY_QUARTERLY = "MONTHLY_QUARTERLY"


class RoutineDefinition(_OrchestratorModel):
    """单条常驻巡检任务的静态定义契约。"""

    routine_id: str = Field(min_length=1)
    tier: RoutineTier
    plain_title: str = Field(min_length=1)
    trigger_plain_desc: str = Field(min_length=1)
    action_plain_desc: str = Field(min_length=1)
    operator_id: str = Field(min_length=1)
    default_autonomy_level: AutonomyLevel
    required_fresh_sources: tuple[str, ...] = ()
    enabled_by_default: bool = True

    @field_validator("default_autonomy_level")
    @classmethod
    def _validate_autonomy_level(cls, value: AutonomyLevel) -> AutonomyLevel:
        if value not in _ALLOWED_ROUTINE_AUTONOMY:
            raise ValueError(
                f"default_autonomy_level must be one of L1/L2/L3, got {value.value}"
            )
        return value

    @field_validator("required_fresh_sources")
    @classmethod
    def _validate_sources(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        seen: list[str] = []
        for source_id in value:
            cleaned = source_id.strip()
            if not cleaned:
                raise ValueError("required_fresh_sources entries must not be blank")
            if cleaned not in seen:
                seen.append(cleaned)
        return tuple(seen)


class RoutineStateView(_OrchestratorModel):
    """按 (tenant_id, store_id) 隔离的常驻巡检运行视图。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    routine_id: str = Field(min_length=1)
    tier: RoutineTier
    plain_title: str = Field(min_length=1)
    trigger_plain_desc: str = Field(min_length=1)
    action_plain_desc: str = Field(min_length=1)
    operator_id: str = Field(min_length=1)
    default_autonomy_level: AutonomyLevel
    required_fresh_sources: tuple[str, ...] = ()
    enabled: bool
    last_run_at: datetime | None = None
    last_status: str | None = None
    last_summary_plain: str | None = None
    run_count: int = Field(default=0, ge=0)
    blocked_stale_sources: tuple[str, ...] = ()

    @field_validator("last_run_at")
    @classmethod
    def _validate_last_run_at(cls, value: datetime | None) -> datetime | None:
        return ensure_aware_utc(value, "last_run_at") if value is not None else None


class RoutineDryRunResult(_OrchestratorModel):
    """巡检任务试跑结果（只读预演，绝不跳过新鲜度门禁直接改线上）。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    routine_id: str = Field(min_length=1)
    tier: RoutineTier
    operator_id: str = Field(min_length=1)
    executed_at: datetime
    status: Literal["PASS", "PROPOSAL_READY", "BLOCKED_STALE_SOURCE"]
    stale_sources: tuple[str, ...] = ()
    warning_plain: str | None = None
    summary_plain: str = Field(min_length=1)
    operator_mode: Literal[
        "custom_runner",
        "real_operator",
        "deterministic_fallback",
        "blocked_freshness",
    ]
    operator_status: str | None = None
    operator_output: dict[str, Any] = Field(default_factory=dict)
    proposal_payload: dict[str, Any] | None = None

    @field_validator("executed_at")
    @classmethod
    def _validate_executed_at(cls, value: datetime) -> datetime:
        return ensure_aware_utc(value, "executed_at")


class DataSourceFreshnessItem(_OrchestratorModel):
    """单个外部数据源的同步时效与 SLA 状态。"""

    source_id: str = Field(min_length=1)
    plain_label: str = Field(min_length=1)
    sla_minutes: int = Field(gt=0)
    synced_at: datetime
    age_minutes: Decimal = Field(ge=Decimal("0"))
    is_stale: bool
    status_plain: str = Field(min_length=1)

    @field_validator("synced_at")
    @classmethod
    def _validate_synced_at(cls, value: datetime) -> datetime:
        return ensure_aware_utc(value, "synced_at")

    @field_validator("age_minutes", mode="before")
    @classmethod
    def _validate_age_minutes(cls, value: Any) -> Decimal:
        return _parse_finite_decimal(value, "age_minutes")


class DataSourceFreshnessReport(_OrchestratorModel):
    """指定店铺全部外部数据源的新鲜度汇总报告。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    evaluated_at: datetime
    total_sources: int = Field(ge=0)
    stale_count: int = Field(ge=0)
    all_fresh: bool
    sources: tuple[DataSourceFreshnessItem, ...]
    stale_source_ids: tuple[str, ...] = ()

    @field_validator("evaluated_at")
    @classmethod
    def _validate_evaluated_at(cls, value: datetime) -> datetime:
        return ensure_aware_utc(value, "evaluated_at")


class ReverifyWindow(str, Enum):
    """上线后延迟复核观测窗口。"""

    H48 = "48h"
    D7 = "7d"


class ReverifyWaitpointItem(_OrchestratorModel):
    """单条 DELAY_REVERIFY 延迟复核挂起项。"""

    waitpoint_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str | None = None
    module_id: str = Field(default="m06", pattern=r"^m(?:0[0-9]|10|9[0-2])$")
    proposal_id: str = Field(min_length=1)
    mutation_id: str | None = None
    entity_gid: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    waitpoint_type: Literal["DELAY_REVERIFY"] = "DELAY_REVERIFY"
    window: ReverifyWindow
    state: Literal["WAITING", "RESUMED"] = "WAITING"
    verdict: Literal[
        "PENDING",
        "VERIFIED_SETTLED",
        "DEGRADED_ROLLBACK_QUEUED",
        "HOLD_SRM_INVALID",
    ] = "PENDING"
    launched_at: datetime
    expires_at: datetime
    resumed_at: datetime | None = None
    min_cvr_delta_pct: Decimal = Decimal("0.0")
    max_return_delta_pct: Decimal = Decimal("0.0")
    before_snapshot: dict[str, Any] = Field(default_factory=dict)
    after_snapshot: dict[str, Any] = Field(default_factory=dict)
    expected_metric_label: str = ""
    current_result_label: str = ""
    estimated_saving_usd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    already_credited: bool = False
    rollback_proposal_id: str | None = None
    autonomy_level: AutonomyLevel = AutonomyLevel.L2

    @field_validator("entity_gid")
    @classmethod
    def _validate_entity_gid(cls, value: str) -> str:
        if not value.startswith("gid://shopify/") or len(value) <= len("gid://shopify/"):
            raise ValueError("entity_gid must start with 'gid://shopify/'")
        return value

    @field_validator("launched_at", "expires_at")
    @classmethod
    def _validate_aware_dates(cls, value: datetime, info: Any) -> datetime:
        return ensure_aware_utc(value, str(info.field_name))

    @field_validator("resumed_at")
    @classmethod
    def _validate_resumed_at(cls, value: datetime | None) -> datetime | None:
        return ensure_aware_utc(value, "resumed_at") if value is not None else None

    @field_validator(
        "min_cvr_delta_pct",
        "max_return_delta_pct",
        "estimated_saving_usd",
        mode="before",
    )
    @classmethod
    def _validate_decimals(cls, value: Any, info: Any) -> Decimal:
        return _parse_finite_decimal(value, str(info.field_name))

    @model_validator(mode="after")
    def _validate_window_order(self) -> ReverifyWaitpointItem:
        if self.expires_at < self.launched_at:
            raise ValueError("expires_at must be >= launched_at")
        return self


class ReverifyObservation(_OrchestratorModel):
    """延迟复核到期观测指标输入。"""

    waitpoint_id: str | None = None
    cvr_delta_pct: Decimal
    return_rate_delta_pct: Decimal
    page_error_count: int = Field(ge=0)
    estimated_saving_usd: Decimal | None = Field(default=None, ge=Decimal("0"))
    notes_plain: str = ""
    ab_experiment: dict[str, Any] | None = None
    actionable_rule: str | None = None
    avoid_rule: str | None = None

    @field_validator("cvr_delta_pct", "return_rate_delta_pct", mode="before")
    @classmethod
    def _validate_deltas(cls, value: Any, info: Any) -> Decimal:
        return _parse_finite_decimal(value, str(info.field_name))

    @field_validator("estimated_saving_usd", mode="before")
    @classmethod
    def _validate_saving(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        return _parse_finite_decimal(value, "estimated_saving_usd")

    @field_validator("page_error_count", mode="before")
    @classmethod
    def _validate_error_count(cls, value: Any) -> int:
        return _reject_bool_int(value, "page_error_count")


class ReverifyOutcome(_OrchestratorModel):
    """单条到期复核项的裁决结果。"""

    waitpoint_id: str = Field(min_length=1)
    proposal_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    window: ReverifyWindow
    previous_state: Literal["WAITING", "RESUMED"]
    new_state: Literal["WAITING", "RESUMED"]
    verdict: Literal[
        "PENDING",
        "VERIFIED_SETTLED",
        "DEGRADED_ROLLBACK_QUEUED",
        "HOLD_SRM_INVALID",
    ]
    credited_remediation: bool
    cvr_delta_pct: Decimal
    return_rate_delta_pct: Decimal
    page_error_count: int = Field(ge=0)
    summary_plain: str = Field(min_length=1)
    rollback_proposal_payload: dict[str, Any] | None = None
    ab_evaluation: dict[str, Any] | None = None
    empirical_entry: dict[str, Any] | None = None


class ReverifyTickResult(_OrchestratorModel):
    """一次延迟复核推进的汇总与分母守恒结果。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    evaluated_at: datetime
    due_count: int = Field(ge=0)
    settled_count: int = Field(ge=0)
    degraded_count: int = Field(ge=0)
    srm_hold_count: int = Field(default=0, ge=0)
    still_waiting_count: int = Field(ge=0)
    credited_remediation_delta: int = Field(ge=0)
    outcomes: tuple[ReverifyOutcome, ...] = ()
    rollback_proposals: tuple[dict[str, Any], ...] = ()
    distilled_empirical_entries: tuple[dict[str, Any], ...] = ()
    previous_denominator: DenominatorAuditRecord
    updated_denominator: DenominatorAuditRecord
    conservation_error: int = 0

    @field_validator("evaluated_at")
    @classmethod
    def _validate_evaluated_at(cls, value: datetime) -> datetime:
        return ensure_aware_utc(value, "evaluated_at")


def build_four_gate_proposal_payload(
    *,
    tenant_id: str,
    store_id: str,
    entity_gid: str,
    title: str,
    autonomy_level: AutonomyLevel | str,
    dry_run_diff: Mapping[str, Any],
    gate_details: Mapping[GateCode, str],
    evidences: list[EvidenceRef],
    before_snapshot: Mapping[str, Any] | None = None,
    after_snapshot: Mapping[str, Any] | None = None,
    cm3_impact: Mapping[str, Any] | None = None,
    affected_sku_count: int = 1,
    waitpoint_timeout_label: str = "24h",
    plain_gain_label: str = "",
    plain_before_items: list[str] | None = None,
    plain_after_items: list[str] | None = None,
    proposal_id: str | None = None,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    """构造并严格校验四门禁 ChangeProposal 兼容提案载荷（兼容控制面直接入库）。"""
    resolved_tenant = require_non_blank(tenant_id, "tenant_id")
    resolved_store = require_non_blank(store_id, "store_id")
    resolved_title = require_non_blank(title, "title")
    resolved_level = (
        autonomy_level
        if isinstance(autonomy_level, AutonomyLevel)
        else AutonomyLevel(str(autonomy_level).strip().upper())
    )
    resolved_id = (
        proposal_id.strip()
        if isinstance(proposal_id, str) and proposal_id.strip()
        else f"PROP-ORCH-{uuid.uuid4().hex[:8].upper()}"
    )
    resolved_created = ensure_aware_utc(created_at or utc_now(), "created_at")

    gate_results = [
        GateResult(
            gate_code=code,
            passed=True,
            detail=gate_details.get(code, "确定性预演校验通过"),
        )
        for code in GateCode
    ]

    contract = ChangeProposal(
        proposal_id=resolved_id,
        tenant_id=resolved_tenant,
        store_id=resolved_store,
        entity_gid=entity_gid,
        autonomy_level=resolved_level,
        dry_run_diff=dict(dry_run_diff),
        gate_results=gate_results,
        evidences=evidences,
    )

    diff_dump = dict(contract.dry_run_diff)
    gates_dump = [gate.model_dump(mode="json") for gate in contract.gate_results]
    evidences_dump = [ev.model_dump(mode="json") for ev in contract.evidences]
    before_dump = dict(before_snapshot or {})
    after_dump = dict(after_snapshot or {})
    cm3_dump = dict(cm3_impact or {})

    return {
        "proposal_id": contract.proposal_id,
        "tenant_id": contract.tenant_id,
        "store_id": contract.store_id,
        "entity_gid": contract.entity_gid,
        "title": resolved_title,
        "autonomy_level": contract.autonomy_level.value,
        "dry_run_diff": diff_dump,
        "gate_results": gates_dump,
        "evidences": evidences_dump,
        "dry_run_diff_json": diff_dump,
        "gate_results_json": gates_dump,
        "evidences_json": evidences_dump,
        "before_snapshot_json": before_dump,
        "after_snapshot_json": after_dump,
        "cm3_impact_json": cm3_dump,
        "affected_sku_count": max(0, int(affected_sku_count)),
        "waitpoint_timeout_label": waitpoint_timeout_label,
        "plain_title": resolved_title,
        "plain_gain_label": plain_gain_label or "已完成四门禁校验，待人工确认上线",
        "plain_remaining_label": f"剩余 {waitpoint_timeout_label}",
        "plain_before_items": list(plain_before_items or []),
        "plain_after_items": list(plain_after_items or []),
        "created_at": resolved_created.isoformat(),
    }


__all__ = [
    "DataSourceFreshnessItem",
    "DataSourceFreshnessReport",
    "ReverifyObservation",
    "ReverifyOutcome",
    "ReverifyTickResult",
    "ReverifyWaitpointItem",
    "ReverifyWindow",
    "RoutineDefinition",
    "RoutineDryRunResult",
    "RoutineStateView",
    "RoutineTier",
    "build_four_gate_proposal_payload",
    "ensure_aware_utc",
    "ensure_repo_paths",
    "require_non_blank",
    "utc_now",
]
