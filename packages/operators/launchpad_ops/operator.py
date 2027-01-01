"""开站与迁移向导确定性算子封装。"""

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
    LaunchpadStateInput,
    LaunchpadStep5Input,
    RedirectBatchInput,
    complete_launchpad_handoff,
    evaluate_launchpad_state,
    run_launchpad_step5_e2e,
    validate_redirect_rules_301,
)

_SUPPORTED_OPERATIONS = (
    "validate_redirects",
    "evaluate_state",
    "run_step5_e2e",
    "complete_handoff",
)


def _assert_isolation(ctx: OperatorContext, tenant_id: str, store_id: str, label: str) -> None:
    if tenant_id != ctx.tenant_id or store_id != ctx.store_id:
        raise ContractViolationError(
            f"Isolation context mismatch between OperatorContext and {label}"
        )


class LaunchpadOpsOperator(DeterministicOperator):
    """6 步开站与老站迁移向导算子（支持 301 审计与第 5 步真实结账回放）。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.launchpad_ops.wizard",
        domain="launchpad_ops",
        description="6 步建站与老站迁移硬门禁校验（含 Liquid、合规、301 与下单压测）。",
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
            raise ContractViolationError("LaunchpadOpsOperator payload must be a mapping")
        operation = payload.get("operation")
        if operation not in _SUPPORTED_OPERATIONS:
            raise ContractViolationError(
                f"Invalid launchpad_ops operation {operation!r}; expected one of {_SUPPORTED_OPERATIONS}"
            )
        body = {k: v for k, v in payload.items() if k != "operation"}

        if operation == "validate_redirects":
            req = validate_operator_input(RedirectBatchInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "RedirectBatchInput")
            result = validate_redirect_rules_301(req)
            status = "PASS" if result.passed else "BLOCKED"
            out_payload = result.model_dump(mode="json")
        elif operation == "evaluate_state":
            req = validate_operator_input(LaunchpadStateInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "LaunchpadStateInput")
            result = evaluate_launchpad_state(req)
            status = "UNLOCKED" if result.step6_unlocked else "PROVISIONING"
            out_payload = result.model_dump(mode="json")
        elif operation == "run_step5_e2e":
            req = validate_operator_input(LaunchpadStep5Input, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "LaunchpadStep5Input")
            result = run_launchpad_step5_e2e(req)
            status = "PASS" if result.passed else "BLOCKED"
            out_payload = result.model_dump(mode="json")
        else:
            req = validate_operator_input(LaunchpadStateInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "LaunchpadStateInput")
            result = complete_launchpad_handoff(req)
            status = "LIVE_READY" if result.unlocked else "LOCKED"
            out_payload = result.model_dump(mode="json")

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload=out_payload,
        )
