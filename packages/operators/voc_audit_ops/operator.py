"""VOC 审计算子：差评误解识别、缺陷隔离与详情页改稿载荷生成实现。"""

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
    AnalyzeVocMisunderstandingsAction,
    VocAuditActionEnvelope,
    analyze_voc_misunderstandings,
)


class VocAuditOpsOperator(DeterministicOperator):
    """聚合近 14 日差评，隔离硬件缺陷并生成详情页误解改稿载荷。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.voc_audit_ops.evidence",
        domain="voc_audit_ops",
        description="VOC 差评误解识别、硬件缺陷隔离与详情页改稿建议只读审计。",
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
        envelope = validate_operator_input(VocAuditActionEnvelope, payload)
        req = envelope.request

        if req.tenant_id != ctx.tenant_id or req.store_id != ctx.store_id:
            raise ContractViolationError(
                "Isolation context mismatch between OperatorContext and voc_audit_ops payload"
            )

        if isinstance(req, AnalyzeVocMisunderstandingsAction):
            result_model = analyze_voc_misunderstandings(req.model_dump(exclude={"action"}))
            status = "REWRITE_CANDIDATES" if result_model.misunderstanding_clusters else "PASS"
        else:  # pragma: no cover - defensive exhaustiveness guard
            raise ValueError(f"Unsupported voc_audit_ops action: {req!r}")

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload={"action": req.action, "result": result_model.model_dump(mode="json")},
        )
