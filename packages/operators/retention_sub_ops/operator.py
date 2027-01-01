"""复购、订阅与跨品类生命周期运营算子封装。"""

from __future__ import annotations

from typing import Any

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

from .engine import (
    FullRetentionLifecycleInput,
    MaternalCohortInput,
    RetentionFlowAuditInput,
    audit_retention_flows_and_upsell,
    segment_maternal_cohorts,
)

_SUPPORTED_OPERATIONS = (
    "segment_cohorts",
    "audit_flows",
    "full_lifecycle",
)


def _assert_isolation(ctx: OperatorContext, tenant_id: str, store_id: str, label: str) -> None:
    if tenant_id != ctx.tenant_id or store_id != ctx.store_id:
        raise ContractViolationError(
            f"Isolation context mismatch between OperatorContext and {label}"
        )


class RetentionSubOpsOperator(DeterministicOperator):
    """跨品类人群分层召回、防流失订阅与自动化邮件流/加购诊断算子。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.retention_sub_ops.lifecycle",
        domain="retention_sub_ops",
        description="按行业包周期模板执行耗材换新分群（自动排除退订客户）、订阅跳过预警与邮件流/加购审计。",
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
        if not isinstance(payload, dict):
            raise ContractViolationError("RetentionSubOpsOperator payload must be a mapping")
        operation = payload.get("operation")
        if operation not in _SUPPORTED_OPERATIONS:
            raise ContractViolationError(
                f"Invalid retention_sub_ops operation {operation!r}; expected one of {_SUPPORTED_OPERATIONS}"
            )
        body = {k: v for k, v in payload.items() if k != "operation"}

        if operation == "segment_cohorts":
            req = validate_operator_input(MaternalCohortInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "MaternalCohortInput")
            res = segment_maternal_cohorts(req)
            status = "SEGMENTED"
            out = res.model_dump(mode="json")
        elif operation == "audit_flows":
            req = validate_operator_input(RetentionFlowAuditInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "RetentionFlowAuditInput")
            res = audit_retention_flows_and_upsell(req)
            status = "PROPOSALS_READY" if res.optimization_proposals else "HEALTHY"
            out = res.model_dump(mode="json")
        else:
            req = validate_operator_input(FullRetentionLifecycleInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "FullRetentionLifecycleInput")
            out = {}
            if req.cohorts is not None:
                _assert_isolation(ctx, req.cohorts.tenant_id, req.cohorts.store_id, "cohorts")
                out["cohorts"] = segment_maternal_cohorts(req.cohorts).model_dump(mode="json")
            if req.flow_audit is not None:
                _assert_isolation(ctx, req.flow_audit.tenant_id, req.flow_audit.store_id, "flow_audit")
                out["flow_audit"] = audit_retention_flows_and_upsell(req.flow_audit).model_dump(mode="json")
            status = "LIFECYCLE_READY"

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload=out,
        )
