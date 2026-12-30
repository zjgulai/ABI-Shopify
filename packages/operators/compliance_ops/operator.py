"""合规算子：准入与广告宣称硬规则（R 级）核验占位实现。"""

from __future__ import annotations

from typing import Any

from ..base import (
    DeterministicOperator,
    OperatorContext,
    OperatorDescriptor,
    OperatorResult,
)


class ComplianceOpsOperator(DeterministicOperator):
    """执行确定性合规与类目准入门禁核验。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.compliance_ops.rule_gate",
        domain="compliance_ops",
        description="商品准入、宣称合规与字段豁免时效核验。",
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
