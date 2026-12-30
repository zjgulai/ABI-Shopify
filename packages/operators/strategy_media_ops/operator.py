"""Screen 14 确定性选品策略与视觉视频工厂算子封装。"""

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
    AnalyzeValleyAction,
    BuildLaunchPackAction,
    BuildPricingMatrixAction,
    StrategyMediaActionEnvelope,
    ValidateVideoAction,
    analyze_price_band_valleys,
    build_launch_media_pack,
    build_strategy_and_pricing_matrix,
    validate_video_storyboard_and_timing,
)


class StrategyMediaOperator(DeterministicOperator):
    """执行价格带洼地、单卖点与 4 角色毛利矩阵、9 主图实审与 3×15s 短视频分镜校验。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.strategy_media_ops.factory",
        domain="strategy_media_ops",
        description="价格带洼地测算、单卖点收敛、4 角色券后毛利矩阵与 9 主图 + 3×15s 视频打包草稿校验。",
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
        ctx = validate_operator_input(OperatorContext, context)
        envelope = validate_operator_input(StrategyMediaActionEnvelope, payload)
        req = envelope.request

        if isinstance(req, AnalyzeValleyAction):
            result_model = analyze_price_band_valleys(req.model_dump(exclude={"action"}))
            status = "VALLEY_OK"
        elif isinstance(req, BuildPricingMatrixAction):
            result_model = build_strategy_and_pricing_matrix(req.model_dump(exclude={"action"}))
            status = "BLOCKED" if result_model.any_below_floor else "MATRIX_OK"
        elif isinstance(req, ValidateVideoAction):
            result_model = validate_video_storyboard_and_timing(req.model_dump(exclude={"action"}))
            status = "PASS" if result_model.passed else "BLOCKED"
        elif isinstance(req, BuildLaunchPackAction):
            result_model = build_launch_media_pack(req.model_dump(exclude={"action"}))
            status = "DRAFT_PACK_READY"
        else:  # pragma: no cover - defensive exhaustiveness guard
            raise ValueError(f"Unsupported strategy_media_ops action: {req!r}")

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload={"action": req.action, "result": result_model.model_dump(mode="json")},
        )
