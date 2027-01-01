"""订单履约、风控、清仓定价与退货三分流算子封装。"""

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
    ClearancePricingInput,
    FraudRiskBatchInput,
    FullFulfillmentCenterInput,
    ReturnClassificationInput,
    SlaBreachInput,
    classify_returns_three_way,
    compute_clearance_pricing,
    detect_3pl_sla_breaches,
    score_order_fraud_risk,
)

_SUPPORTED_OPERATIONS = (
    "fraud_risk",
    "sla_breaches",
    "clearance_pricing",
    "classify_returns",
    "full_center",
)


def _assert_isolation(ctx: OperatorContext, tenant_id: str, store_id: str, label: str) -> None:
    if tenant_id != ctx.tenant_id or store_id != ctx.store_id:
        raise ContractViolationError(
            f"Isolation context mismatch between OperatorContext and {label}"
        )


class FulfillmentReturnsOpsOperator(DeterministicOperator):
    """执行订单欺诈评分、3PL 超时预警、滞销保本清仓与退货三分流。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.fulfillment_returns_ops.center",
        domain="fulfillment_returns_ops",
        description="异常订单风控挂起、3PL 48 小时未揽收预警、超龄库存保本清仓与退货三分流。",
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
            raise ContractViolationError("FulfillmentReturnsOpsOperator payload must be a mapping")
        operation = payload.get("operation")
        if operation not in _SUPPORTED_OPERATIONS:
            raise ContractViolationError(
                f"Invalid fulfillment_returns_ops operation {operation!r}; expected one of {_SUPPORTED_OPERATIONS}"
            )
        body = {k: v for k, v in payload.items() if k != "operation"}

        if operation == "fraud_risk":
            req = validate_operator_input(FraudRiskBatchInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "FraudRiskBatchInput")
            res = score_order_fraud_risk(req)
            status = "HOLD_REQUIRED" if res.auto_hold_count > 0 else "PASS"
            out = res.model_dump(mode="json")
        elif operation == "sla_breaches":
            req = validate_operator_input(SlaBreachInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "SlaBreachInput")
            res = detect_3pl_sla_breaches(req)
            status = "BREACH_DETECTED" if res.breach_count > 0 else "PASS"
            out = res.model_dump(mode="json")
        elif operation == "clearance_pricing":
            req = validate_operator_input(ClearancePricingInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "ClearancePricingInput")
            res = compute_clearance_pricing(req)
            status = "PROPOSALS_READY" if res.eligible_count > 0 else "NO_ACTION"
            out = res.model_dump(mode="json")
        elif operation == "classify_returns":
            req = validate_operator_input(ReturnClassificationInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "ReturnClassificationInput")
            res = classify_returns_three_way(req)
            status = "CLASSIFIED"
            out = res.model_dump(mode="json")
        else:
            req = validate_operator_input(FullFulfillmentCenterInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "FullFulfillmentCenterInput")
            out = {}
            if req.fraud is not None:
                _assert_isolation(ctx, req.fraud.tenant_id, req.fraud.store_id, "fraud")
                out["fraud"] = score_order_fraud_risk(req.fraud).model_dump(mode="json")
            if req.sla is not None:
                _assert_isolation(ctx, req.sla.tenant_id, req.sla.store_id, "sla")
                out["sla"] = detect_3pl_sla_breaches(req.sla).model_dump(mode="json")
            if req.clearance is not None:
                _assert_isolation(ctx, req.clearance.tenant_id, req.clearance.store_id, "clearance")
                out["clearance"] = compute_clearance_pricing(req.clearance).model_dump(mode="json")
            if req.returns is not None:
                _assert_isolation(ctx, req.returns.tenant_id, req.returns.store_id, "returns")
                out["returns"] = classify_returns_three_way(req.returns).model_dump(mode="json")
            status = "CENTER_READY"

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload=out,
        )
