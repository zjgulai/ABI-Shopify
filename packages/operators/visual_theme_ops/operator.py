"""视觉主题算子：商品主图 PNG 解码校验与 Liquid/HTML 双轨评分实现。"""

from __future__ import annotations

from typing import Any

if __package__ and "." in __package__:
    from ..base import (
        DeterministicOperator,
        OperatorContext,
        OperatorDescriptor,
        OperatorResult,
        validate_operator_input,
    )
else:
    from base import (
        DeterministicOperator,
        OperatorContext,
        OperatorDescriptor,
        OperatorResult,
        validate_operator_input,
    )

from .engine import (
    AuditProductImageAction,
    AuditThemeAction,
    VisualThemeActionEnvelope,
    audit_product_image,
    audit_theme_and_storefront,
)


class VisualThemeOpsOperator(DeterministicOperator):
    """巡检商品主图比例、边缘纯白度与主题区块/SEO/AEO/GEO 规范。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.visual_theme_ops.audit",
        domain="visual_theme_ops",
        description="商品视觉资产纯 stdlib PNG 巡检与主题双轨只读评分。",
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
        envelope = validate_operator_input(VisualThemeActionEnvelope, payload)
        req = envelope.request

        if isinstance(req, AuditProductImageAction):
            data = req.model_dump(exclude={"action"})
            audit_out = audit_product_image(data)
            status = "PASS" if audit_out.passed else "BLOCKED"
            result_data = audit_out.model_dump(mode="json")
        elif isinstance(req, AuditThemeAction):
            data = req.model_dump(exclude={"action"})
            theme_out = audit_theme_and_storefront(data)
            status = "PASS" if not theme_out.findings else "FINDINGS"
            result_data = theme_out.model_dump(mode="json")
        else:  # pragma: no cover - defensive exhaustiveness guard
            raise ValueError(f"Unsupported visual_theme_ops action: {req!r}")

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload={"action": req.action, "result": result_data},
        )
