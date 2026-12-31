"""增长与库存算子：广告真实净利分级与 5 步转化漏斗定位实现。"""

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

from .engine import (
    EvaluateAdCampaignsAction,
    GrowthInvActionEnvelope,
    LocalizeConversionDropAction,
    evaluate_ad_campaigns,
    localize_conversion_drop,
)


class GrowthInvOpsOperator(DeterministicOperator):
    """评估广告真实净利、断货风险分级与 5 步成交漏斗下滑定位。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.growth_inv_ops.health",
        domain="growth_inv_ops",
        description="广告组真实净利/断货风险分级与 5 步漏斗下滑主因定位（只读评估）。",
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
        envelope = validate_operator_input(GrowthInvActionEnvelope, payload)
        req = envelope.request

        if req.tenant_id != ctx.tenant_id or req.store_id != ctx.store_id:
            raise ContractViolationError(
                "Isolation context mismatch between OperatorContext and growth_inv_ops payload"
            )

        if isinstance(req, EvaluateAdCampaignsAction):
            raw_req = payload.get("request") if isinstance(payload, dict) else None
            has_explicit_floor = isinstance(raw_req, dict) and "margin_floor_ratio" in raw_req
            reg = get_default_pack_registry()
            brand_pack = reg.find_brand_pack(ctx.brand_id) if ctx.brand_id else None
            if brand_pack is None:
                found = reg.resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
                brand_pack = found[0] if found is not None else None
            result_model = evaluate_ad_campaigns(
                req.model_dump(exclude={"action"}),
                brand_pack=None if has_explicit_floor else brand_pack,
            )
            status = "ACTION_REQUIRED" if (result_model.p0_count or result_model.p1_count) else "PASS"
        elif isinstance(req, LocalizeConversionDropAction):
            result_model = localize_conversion_drop(req.model_dump(exclude={"action"}))
            status = "LOCALIZED" if result_model.sole_root_cause_step is not None else "PASS"
        else:  # pragma: no cover - defensive exhaustiveness guard
            raise ValueError(f"Unsupported growth_inv_ops action: {req!r}")

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload={"action": req.action, "result": result_model.model_dump(mode="json")},
        )
