"""合规算子：准入与广告宣称硬规则（R 级）确定性核验实现。"""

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
    from ..pack_registry import get_default_pack_registry
else:
    from base import (
        ContractViolationError,
        DeterministicOperator,
        OperatorContext,
        OperatorDescriptor,
        OperatorResult,
        validate_operator_input,
    )
    from pack_registry import get_default_pack_registry

from .engine import ComplianceProductInput, audit_product_compliance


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
        ctx = validate_operator_input(OperatorContext, context)
        product = validate_operator_input(ComplianceProductInput, payload)
        if product.tenant_id != ctx.tenant_id or product.store_id != ctx.store_id:
            raise ContractViolationError(
                "Isolation context mismatch between OperatorContext and ComplianceProductInput"
            )
        reg = get_default_pack_registry()
        brand_pack = reg.find_brand_pack(ctx.brand_id) if ctx.brand_id else None
        audit = audit_product_compliance(payload, brand_pack=brand_pack)
        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status="PASS" if audit.passed else "BLOCKED",
            dry_run=ctx.dry_run,
            payload=audit.model_dump(mode="json"),
        )
