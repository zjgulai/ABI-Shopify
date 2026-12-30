"""精修算子：商品标题、卖点与结构化属性草案生成占位实现。"""

from __future__ import annotations

from typing import Any

from ..base import (
    DeterministicOperator,
    OperatorContext,
    OperatorDescriptor,
    OperatorResult,
)


class RefineOpsOperator(DeterministicOperator):
    """生成商品内容修订草案（仅限 DRAFT / Dry-Run Diff）。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.refine_ops.catalog_draft",
        domain="refine_ops",
        description="商品标题、卖点与结构化属性修订预览草案生成。",
        default_autonomy_level="L2",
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
