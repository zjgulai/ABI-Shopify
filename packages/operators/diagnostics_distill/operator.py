"""Momcozy 蒸馏诊断与标准指标护栏确定性算子。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

if __package__ and "." in __package__:
    from ..base import (
        ContractViolationError,
        DeterministicOperator,
        OperatorContext,
        OperatorDescriptor,
        OperatorResult,
        validate_operator_input,
    )
else:
    from base import (
        ContractViolationError,
        DeterministicOperator,
        OperatorContext,
        OperatorDescriptor,
        OperatorResult,
        validate_operator_input,
    )

from .loader import load_momcozy_diagnostic_bundle
from .models import MetricCategoryId
from .registry_query import evaluate_guardrail, list_metrics, query_metric


class DiagnosticsDistillInput(BaseModel):
    """DiagnosticsDistillOperator 严格输入契约。"""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    action: Literal["load_bundle", "list_metrics", "query_metric", "evaluate_guardrail"] = "load_bundle"
    tenant_id: str | None = None
    store_id: str | None = None
    brand_id: str = Field(default="brd_momcozy", min_length=1)
    audit_data_dir: str | None = None
    registry_path: str | None = None
    category: MetricCategoryId | None = None
    metric_id: str | None = None
    value: float | int | None = None


class DiagnosticsDistillOperator(DeterministicOperator):
    """提供 10 视图诊断蒸馏包与 30 项标准指标护栏的确定性只读算子。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.diagnostics_distill.bundle_and_metrics",
        domain="diagnostics_distill",
        description="Momcozy 10 视图诊断蒸馏与 30 项指标注册表护栏核验（纯离线确定性只读）。",
        default_autonomy_level="L1",
        read_only=True,
    )

    def describe(self) -> OperatorDescriptor:
        return self._DESCRIPTOR

    def execute(
        self,
        context: OperatorContext,
        payload: dict[str, Any],
    ) -> OperatorResult:
        ctx = validate_operator_input(OperatorContext, context)
        req = validate_operator_input(DiagnosticsDistillInput, payload)

        if req.tenant_id is not None and req.tenant_id != ctx.tenant_id:
            raise ContractViolationError("tenant_id mismatch between OperatorContext and payload")
        if req.store_id is not None and req.store_id != ctx.store_id:
            raise ContractViolationError("store_id mismatch between OperatorContext and payload")

        if req.action == "load_bundle":
            bundle = load_momcozy_diagnostic_bundle(
                ctx.tenant_id,
                ctx.store_id,
                audit_data_dir=req.audit_data_dir,
                brand_id=ctx.brand_id or req.brand_id,
            )
            return OperatorResult(
                operator_id=self._DESCRIPTOR.operator_id,
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                status="PASS",
                dry_run=ctx.dry_run,
                payload=bundle.model_dump(mode="json"),
            )

        if req.action == "list_metrics":
            items = list_metrics(
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                category=req.category,
                registry_path=req.registry_path,
            )
            return OperatorResult(
                operator_id=self._DESCRIPTOR.operator_id,
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                status="PASS",
                dry_run=ctx.dry_run,
                payload={"count": len(items), "metrics": [m.model_dump(mode="json") for m in items]},
            )

        if req.action == "query_metric":
            if not req.metric_id:
                raise ContractViolationError("query_metric requires non-blank metric_id")
            metric = query_metric(
                req.metric_id,
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                registry_path=req.registry_path,
            )
            return OperatorResult(
                operator_id=self._DESCRIPTOR.operator_id,
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                status="PASS",
                dry_run=ctx.dry_run,
                payload=metric.model_dump(mode="json"),
            )

        if req.metric_id is None or req.value is None:
            raise ContractViolationError("evaluate_guardrail requires both metric_id and value")
        evaluation = evaluate_guardrail(
            req.metric_id,
            req.value,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            registry_path=req.registry_path,
        )
        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status="PASS" if evaluation.passed else "BLOCKED",
            dry_run=ctx.dry_run,
            payload=evaluation.model_dump(mode="json"),
        )
