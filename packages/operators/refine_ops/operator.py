"""精修算子：分面统计、双轨聚类、可逆配方与离线跨品类类目对齐实现。"""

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
    ApplyRecipeAction,
    ClusterValuesAction,
    FacetSummaryAction,
    ReconcileTaxonomyAction,
    RefineActionEnvelope,
    RevertRecipeAction,
    apply_recipe,
    cluster_values,
    facet_summary,
    reconcile_taxonomy,
    revert_recipe,
)


class RefineOpsOperator(DeterministicOperator):
    """执行确定性商品数据精修、聚类、可逆配方与类目对齐。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.refine_ops.catalog_draft",
        domain="refine_ops",
        description="商品分面统计、双轨值聚类、可逆清洗配方与离线跨品类类目对齐。",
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
        envelope = validate_operator_input(RefineActionEnvelope, payload)
        req = envelope.request

        if isinstance(req, FacetSummaryAction):
            result_data = facet_summary({"rows": req.rows, "fields": req.fields}).model_dump(mode="json")
        elif isinstance(req, ClusterValuesAction):
            result_data = cluster_values(
                {
                    "values": req.values,
                    "method": req.method,
                    "ngram_size": req.ngram_size,
                    "radius": req.radius,
                }
            ).model_dump(mode="json")
        elif isinstance(req, ApplyRecipeAction):
            result_data = apply_recipe(req.rows, req.recipe).model_dump(mode="json")
        elif isinstance(req, RevertRecipeAction):
            result_data = {"restored_rows": revert_recipe(req.bundle)}
        elif isinstance(req, ReconcileTaxonomyAction):
            result_data = reconcile_taxonomy(
                {"queries": req.queries, "min_confidence": req.min_confidence}
            ).model_dump(mode="json")
        else:  # pragma: no cover - defensive exhaustiveness guard
            raise ValueError(f"Unsupported refine_ops action: {req!r}")

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status="COMPLETED",
            dry_run=ctx.dry_run,
            payload={"action": req.action, "result": result_data},
        )
