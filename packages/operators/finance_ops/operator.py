"""财务算子：CM1/CM2/CM3 毛利瀑布、促销叠加仿真与双渠道回款对账。"""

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
    CmWaterfallInput,
    FullFinanceReconciliationInput,
    PaymentReconciliationInput,
    PromoStackingInput,
    compute_cm_waterfall,
    reconcile_dual_payments,
    simulate_promo_stacking,
)

_SUPPORTED_OPERATIONS = (
    "cm_waterfall",
    "promo_stacking",
    "payment_reconciliation",
    "full_reconciliation",
)


def _assert_isolation(ctx: OperatorContext, tenant_id: str, store_id: str, label: str) -> None:
    if tenant_id != ctx.tenant_id or store_id != ctx.store_id:
        raise ContractViolationError(
            f"Isolation context mismatch between OperatorContext and {label}"
        )


class FinanceOpsOperator(DeterministicOperator):
    """核验贡献毛利瀑布、促销叠加底线护栏与多渠道回款对账。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.finance_ops.guardrail",
        domain="finance_ops",
        description="CM1/CM2/CM3 核算与价格护栏底线校验（默认只读预演）。",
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
        if not isinstance(payload, dict):
            raise ContractViolationError("FinanceOpsOperator payload must be a mapping")
        operation = payload.get("operation")
        if operation not in _SUPPORTED_OPERATIONS:
            raise ContractViolationError(
                f"Invalid finance_ops operation {operation!r}; expected one of {_SUPPORTED_OPERATIONS}"
            )
        body = {k: v for k, v in payload.items() if k != "operation"}
        reg = get_default_pack_registry()
        brand_pack = reg.find_brand_pack(ctx.brand_id) if ctx.brand_id else None
        if brand_pack is None:
            found = reg.resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
            brand_pack = found[0] if found is not None else None

        if operation == "cm_waterfall":
            req = validate_operator_input(CmWaterfallInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "CmWaterfallInput")
            result = compute_cm_waterfall(
                req,
                brand_pack=None if "cm3_floor_pct" in body else brand_pack,
            )
            status = "PASS" if result.is_above_floor else "BLOCKED"
            out_payload = result.model_dump(mode="json")
        elif operation == "promo_stacking":
            req = validate_operator_input(PromoStackingInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "PromoStackingInput")
            result = simulate_promo_stacking(
                req,
                brand_pack=None if "cm3_floor_pct" in body else brand_pack,
            )
            status = "PASS" if result.passed else "BLOCKED"
            out_payload = result.model_dump(mode="json")
        elif operation == "payment_reconciliation":
            req = validate_operator_input(PaymentReconciliationInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "PaymentReconciliationInput")
            result = reconcile_dual_payments(req)
            status = "PASS" if result.reconciled else "BLOCKED"
            out_payload = result.model_dump(mode="json")
        else:
            req = validate_operator_input(FullFinanceReconciliationInput, body)
            _assert_isolation(ctx, req.tenant_id, req.store_id, "FullFinanceReconciliationInput")
            _assert_isolation(ctx, req.waterfall.tenant_id, req.waterfall.store_id, "waterfall")
            raw_wf = body.get("waterfall")
            wf_explicit = isinstance(raw_wf, dict) and "cm3_floor_pct" in raw_wf
            wf = compute_cm_waterfall(req.waterfall, brand_pack=None if wf_explicit else brand_pack)
            promo_res = None
            recon_res = None
            ok = wf.is_above_floor
            if req.promo_stacking is not None:
                _assert_isolation(
                    ctx, req.promo_stacking.tenant_id, req.promo_stacking.store_id, "promo_stacking"
                )
                raw_pr = body.get("promo_stacking")
                pr_explicit = isinstance(raw_pr, dict) and "cm3_floor_pct" in raw_pr
                promo_res = simulate_promo_stacking(
                    req.promo_stacking,
                    brand_pack=None if pr_explicit else brand_pack,
                )
                ok = ok and promo_res.passed
            if req.reconciliation is not None:
                _assert_isolation(
                    ctx, req.reconciliation.tenant_id, req.reconciliation.store_id, "reconciliation"
                )
                recon_res = reconcile_dual_payments(req.reconciliation)
                ok = ok and recon_res.reconciled
            status = "PASS" if ok else "BLOCKED"
            out_payload = {
                "waterfall": wf.model_dump(mode="json"),
                "promo_stacking": promo_res.model_dump(mode="json") if promo_res is not None else None,
                "reconciliation": recon_res.model_dump(mode="json") if recon_res is not None else None,
                "overall_passed": ok,
            }

        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload=out_payload,
        )
