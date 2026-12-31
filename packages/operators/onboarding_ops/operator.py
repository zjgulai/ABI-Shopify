"""三问智能画像启用器算子封装（op.onboarding_ops.smart_installer）。"""

from __future__ import annotations

from collections.abc import Mapping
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

from .engine import OnboardingProfileInput, compute_onboarding_activation_plan


class SmartOnboardingOperator(DeterministicOperator):
    """根据三问画像与品牌包确定性编排 24 项巡检启停与 L3 护栏。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.onboarding_ops.smart_installer",
        domain="onboarding_ops",
        description="三问智能画像启用器：按店铺阶段、经营模式与自动化偏好编排 24 项常驻巡检与 L3 护栏。",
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
        if not isinstance(payload, Mapping):
            raise ContractViolationError(
                f"SmartOnboardingOperator expects a mapping payload, got {type(payload).__name__}"
            )
        merged = dict(payload)
        if "tenant_id" in merged and merged["tenant_id"] is not None:
            if str(merged["tenant_id"]).strip() != ctx.tenant_id:
                raise ContractViolationError(
                    "Isolation context mismatch: payload tenant_id does not match OperatorContext"
                )
        else:
            merged["tenant_id"] = ctx.tenant_id

        if "store_id" in merged and merged["store_id"] is not None:
            if str(merged["store_id"]).strip() != ctx.store_id:
                raise ContractViolationError(
                    "Isolation context mismatch: payload store_id does not match OperatorContext"
                )
        else:
            merged["store_id"] = ctx.store_id

        if "brand_id" not in merged and ctx.brand_id is not None:
            merged["brand_id"] = ctx.brand_id

        profile = validate_operator_input(OnboardingProfileInput, merged)
        registry = get_default_pack_registry()
        brand_pack, _vertical_pack, _store_spec = registry.validate_affiliation(
            ctx.tenant_id,
            ctx.store_id,
            profile.brand_id,
            strict_brand_header=bool(profile.brand_id),
        )
        plan = compute_onboarding_activation_plan(profile, brand_pack=brand_pack)
        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status="PLANNED",
            dry_run=ctx.dry_run,
            payload=plan.model_dump(mode="json"),
        )


__all__ = ["SmartOnboardingOperator"]
