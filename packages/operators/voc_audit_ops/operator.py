"""VOC 审计算子：客户声音与退货归因证据聚合占位实现。"""

from __future__ import annotations

from typing import Any

from ..base import (
    DeterministicOperator,
    OperatorContext,
    OperatorDescriptor,
    OperatorResult,
)


class VocAuditOpsOperator(DeterministicOperator):
    """聚合评论、客服与退货证据以支撑缺陷定位与复核。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.voc_audit_ops.evidence",
        domain="voc_audit_ops",
        description="VOC 反馈与退货归因证据只读聚合审计。",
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
