"""SOP 目录与合规依据只读算子封装。"""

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
    from ..pack_registry import get_default_pack_registry
else:
    from base import (
        DeterministicOperator,
        OperatorContext,
        OperatorDescriptor,
        OperatorResult,
        validate_operator_input,
    )
    from pack_registry import get_default_pack_registry

from .loader import load_kb_sop_inventory, search_sop_and_compliance_basis
from .models import SopCatalogQueryInput


class SopCatalogOperator(DeterministicOperator):
    """只读盘点 14 个 KB 节点与 13 项 Loop A–M 资产并支持关键词检索。"""

    _DESCRIPTOR = OperatorDescriptor(
        operator_id="op.sop_catalog.inventory",
        domain="sop_catalog",
        description="只读盘点 14 个 KB 节点（73 md）、Loop A–M 13 项资产与 265 条合规依据。",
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
        req = validate_operator_input(SopCatalogQueryInput, payload)
        reg = get_default_pack_registry()
        brand_pack = reg.find_brand_pack(ctx.brand_id) if ctx.brand_id else None
        if brand_pack is None:
            found = reg.resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
            brand_pack = found[0] if found is not None else None
        inventory = load_kb_sop_inventory(repo_root=req.repo_root, brand_pack=brand_pack)
        if req.action == "search":
            data = search_sop_and_compliance_basis(
                inventory,
                query=req.query,
                group=req.group,
            )
            status = "SEARCH_OK"
        else:
            data = inventory.model_dump(mode="json")
            status = "INVENTORY_OK"
        return OperatorResult(
            operator_id=self._DESCRIPTOR.operator_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            status=status,
            dry_run=ctx.dry_run,
            payload=data,
        )
