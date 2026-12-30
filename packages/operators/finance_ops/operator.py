"""财务算子：CM1/CM2/CM3 毛利边界校验占位实现。"""

from __future__ import annotations

from typing import Any

from ..base import (
    DeterministicOperator,
    OperatorContext,
    OperatorDescriptor,
    OperatorResult,
)


class FinanceOpsOperator(DeterministicOperator):
    """核验贡献毛利指标与店铺级 CM3 底线护栏。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.finance_ops.guardrail",
        domain="finance_ops",
        description="CM1/CM2/CM3 核算与价格护栏底线校验（默认只读预演）。",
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
        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=context.tenant_id,
            store_id=context.store_id,
            status="SKELETON_READY",
            dry_run=context.dry_run,
            payload={"domain": self._DESCRIPTOR.domain, "received_keys": sorted(payload.keys())},
        )
