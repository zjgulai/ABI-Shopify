"""metrics_registry/metrics_v1.yaml 的纯字典/Pydantic 只读查询层（零动态 SQL）。"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError
else:
    from base import ContractViolationError

from .models import MetricCategoryId

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[3] / "metrics_registry" / "metrics_v1.yaml"
EXPECTED_METRIC_COUNT = 30


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class StoreGuardrailOverride(_StrictModel):
    guardrail_floor: float | None = None
    guardrail_floor_ratio: float | None = None
    guardrail_ceiling: float | None = None
    action_on_breach: str | None = None


class MetricDefinition(_StrictModel):
    metric_id: str = Field(min_length=1)
    category: MetricCategoryId
    label: str = Field(min_length=1)
    plain_label: str = Field(min_length=1)
    description: str = Field(min_length=1)
    formula: str = Field(min_length=1)
    ratio_formula: str | None = None
    unit: str = Field(min_length=1)
    required_evidence_grade: tuple[str, ...] = Field(min_length=1)
    guardrail_floor: float | None = None
    guardrail_floor_ratio: float | None = None
    guardrail_ceiling: float | None = None
    benchmark_guardrails: dict[str, StoreGuardrailOverride] = Field(default_factory=dict)


class MetricsRegistryV1(_StrictModel):
    schema_version: str = Field(min_length=1)
    required_isolation_keys: tuple[str, ...] = Field(min_length=2)
    benchmark_profile: dict[str, Any]
    denominator_conservation: dict[str, Any]
    evidence_grades: dict[str, Any]
    metrics: dict[str, MetricDefinition]

    @model_validator(mode="after")
    def _validate_registry(self) -> MetricsRegistryV1:
        for req_key in ("tenant_id", "store_id"):
            if req_key not in self.required_isolation_keys:
                raise ValueError(f"required_isolation_keys must include '{req_key}'")
        if len(self.metrics) != EXPECTED_METRIC_COUNT:
            raise ValueError(
                f"metrics_v1 registry must contain exact {EXPECTED_METRIC_COUNT} metrics, got {len(self.metrics)}"
            )
        return self


class GuardrailEvaluation(_StrictModel):
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    metric_id: str = Field(min_length=1)
    value: float
    passed: bool
    status: Literal["PASS", "BREACH_FLOOR", "BREACH_CEILING", "NO_GUARDRAIL"]
    floor: float | None = None
    ceiling: float | None = None
    delta: float | None = None
    action_on_breach: str | None = None


def _require_isolation_context(tenant_id: str, store_id: str) -> tuple[str, str]:
    clean_tenant = tenant_id.strip() if isinstance(tenant_id, str) else ""
    clean_store = store_id.strip() if isinstance(store_id, str) else ""
    if not clean_tenant or not clean_store:
        raise ContractViolationError(
            "Both tenant_id and store_id must be non-blank strings for metrics registry queries"
        )
    return clean_tenant, clean_store


def _validate_numeric_value(value: int | float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractViolationError(f"Metric value must be a real number, got {type(value).__name__}")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ContractViolationError(f"Metric value must be finite, got {value!r}")
    return numeric


def load_metrics_v1(registry_path: str | Path | None = None) -> MetricsRegistryV1:
    """加载并严格校验 metrics_registry/metrics_v1.yaml。"""
    target = Path(registry_path) if registry_path is not None else DEFAULT_REGISTRY_PATH
    if not target.is_file():
        raise FileNotFoundError(f"Metrics registry file not found: {target}")
    raw = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ContractViolationError(f"Metrics registry root must be a YAML mapping: {target}")

    raw_metrics = raw.get("metrics")
    if not isinstance(raw_metrics, dict):
        raise ContractViolationError("Metrics registry 'metrics' field must be a mapping")

    parsed_metrics: dict[str, MetricDefinition] = {}
    for metric_id, spec in raw_metrics.items():
        if not isinstance(spec, dict):
            raise ContractViolationError(f"Metric spec for '{metric_id}' must be a mapping")
        payload = {**spec, "metric_id": str(metric_id)}
        parsed_metrics[str(metric_id)] = MetricDefinition.model_validate(payload)

    try:
        return MetricsRegistryV1.model_validate({**raw, "metrics": parsed_metrics})
    except Exception as exc:
        if isinstance(exc, ContractViolationError):
            raise
        raise ContractViolationError(f"Invalid metrics registry schema: {exc}") from exc


def list_metrics(
    *,
    tenant_id: str,
    store_id: str,
    category: MetricCategoryId | None = None,
    registry_path: str | Path | None = None,
) -> tuple[MetricDefinition, ...]:
    """在显式租户/店铺隔离上下文下枚举标准指标。"""
    _require_isolation_context(tenant_id, store_id)
    registry = load_metrics_v1(registry_path)
    items = tuple(registry.metrics.values())
    if category is None:
        return items
    return tuple(item for item in items if item.category == category)


def query_metric(
    metric_id: str,
    *,
    tenant_id: str,
    store_id: str,
    registry_path: str | Path | None = None,
) -> MetricDefinition:
    """在显式租户/店铺隔离上下文下查询单个标准指标。"""
    _require_isolation_context(tenant_id, store_id)
    clean_id = metric_id.strip() if isinstance(metric_id, str) else ""
    if not clean_id:
        raise ContractViolationError("metric_id must be a non-blank string")
    registry = load_metrics_v1(registry_path)
    if clean_id not in registry.metrics:
        raise ContractViolationError(f"Unknown metric_id '{clean_id}' in metrics_v1 registry")
    return registry.metrics[clean_id]


def evaluate_guardrail(
    metric_id: str,
    value: int | float,
    *,
    tenant_id: str,
    store_id: str,
    registry_path: str | Path | None = None,
) -> GuardrailEvaluation:
    """依据标准指标护栏与店铺级覆盖阈值执行 fail-closed 判定。"""
    clean_tenant, clean_store = _require_isolation_context(tenant_id, store_id)
    numeric = _validate_numeric_value(value)
    metric = query_metric(
        metric_id,
        tenant_id=clean_tenant,
        store_id=clean_store,
        registry_path=registry_path,
    )

    override = metric.benchmark_guardrails.get(clean_store)
    floor = (
        override.guardrail_floor
        if override and override.guardrail_floor is not None
        else override.guardrail_floor_ratio
        if override and override.guardrail_floor_ratio is not None
        else metric.guardrail_floor
        if metric.guardrail_floor is not None
        else metric.guardrail_floor_ratio
    )
    ceiling = (
        override.guardrail_ceiling
        if override and override.guardrail_ceiling is not None
        else metric.guardrail_ceiling
    )
    action_on_breach = override.action_on_breach if override else None

    if floor is None and ceiling is None:
        return GuardrailEvaluation(
            tenant_id=clean_tenant,
            store_id=clean_store,
            metric_id=metric.metric_id,
            value=numeric,
            passed=True,
            status="NO_GUARDRAIL",
            floor=None,
            ceiling=None,
            delta=None,
            action_on_breach=None,
        )

    if floor is not None and numeric < floor:
        return GuardrailEvaluation(
            tenant_id=clean_tenant,
            store_id=clean_store,
            metric_id=metric.metric_id,
            value=numeric,
            passed=False,
            status="BREACH_FLOOR",
            floor=floor,
            ceiling=ceiling,
            delta=round(numeric - floor, 6),
            action_on_breach=action_on_breach or "BLOCK_FLOOR_BREACH",
        )

    if ceiling is not None and numeric > ceiling:
        return GuardrailEvaluation(
            tenant_id=clean_tenant,
            store_id=clean_store,
            metric_id=metric.metric_id,
            value=numeric,
            passed=False,
            status="BREACH_CEILING",
            floor=floor,
            ceiling=ceiling,
            delta=round(numeric - ceiling, 6),
            action_on_breach=action_on_breach or "BLOCK_CEILING_BREACH",
        )

    reference_delta: float | None = None
    if floor is not None:
        reference_delta = round(numeric - floor, 6)
    elif ceiling is not None:
        reference_delta = round(ceiling - numeric, 6)

    return GuardrailEvaluation(
        tenant_id=clean_tenant,
        store_id=clean_store,
        metric_id=metric.metric_id,
        value=numeric,
        passed=True,
        status="PASS",
        floor=floor,
        ceiling=ceiling,
        delta=reference_delta,
        action_on_breach=None,
    )
