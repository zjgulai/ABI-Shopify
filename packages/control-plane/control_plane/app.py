"""FastAPI 控制面应用入口（Wave 2：驾驶舱、提案审批、WAL 与补偿回滚）。"""

from __future__ import annotations

import os
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .catalog_growth_service import CatalogGrowthService
from .context import require_tenant_store_context
from .middleware import TenantStoreContextMiddleware
from .repository import (
    ControlPlaneError,
    ControlPlaneRepository,
    create_repository,
)


class ApproveProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    idempotency_key: str = Field(min_length=1)
    actor_id: str = Field(default="ops_lead", min_length=1)
    comment: str = Field(default="")


class RejectProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mode: Literal["REJECT", "RETURN_FOR_REWRITE"]
    comment: str = Field(default="")
    actor_id: str = Field(default="ops_lead", min_length=1)


class RollbackMutationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    idempotency_key: str = Field(min_length=1)
    actor_id: str = Field(default="ops_lead", min_length=1)
    reason: str = Field(default="")


class MergeRecipeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    recipe_id: str | None = None


class DraftProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    supplied_specs: dict[str, Any] | None = None
    verified_spec_source: dict[str, Any] | None = None
    title: str | None = None
    description: str | None = None
    price: float | None = Field(default=None, ge=0.0)
    inventory_quantity: int | None = Field(default=None, ge=0)


class AdActionProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    campaign_id: str = Field(min_length=1)
    action_override: Literal["PAUSE", "CUT_30", "SCALE_UP"] | None = None
    reason: str = Field(default="")


class VocRewriteProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    cluster_id: str = Field(min_length=1)
    custom_after_copy: str | None = None


def create_app(
    *,
    repository: ControlPlaneRepository | None = None,
    database_url: str | None = None,
    catalog_growth_service: CatalogGrowthService | None = None,
) -> FastAPI:
    repo = repository or create_repository(database_url or os.getenv("DATABASE_URL"))
    cg_service = catalog_growth_service or CatalogGrowthService()
    application = FastAPI(
        title="ABI-Shopify Control Plane",
        version="2.0.0-alpha.3",
    )
    application.state.repository = repo
    application.state.catalog_growth_service = cg_service
    application.add_middleware(TenantStoreContextMiddleware)

    def _run_repo(fn: Any) -> Any:
        try:
            return fn()
        except ControlPlaneError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    @application.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "abi-shopify-control-plane",
            "rls_isolation": "fail-closed",
        }

    @application.get("/api/v2/context")
    async def read_context() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return {
            **ctx.model_dump(),
            "pg_rls_settings": ctx.pg_rls_settings(),
        }

    @application.get("/api/v2/cockpit/overview")
    async def cockpit_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: repo.get_cockpit_overview(ctx))

    @application.get("/api/v2/proposals")
    async def list_proposals(
        status: str | None = Query(default=None),
        autonomy_level: str | None = Query(default=None),
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        items = _run_repo(
            lambda: repo.list_proposals(ctx, status=status, autonomy_level=autonomy_level)
        )
        return {"items": items, "total": len(items)}

    @application.get("/api/v2/proposals/{proposal_id}")
    async def get_proposal(proposal_id: str) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: repo.get_proposal(ctx, proposal_id))

    @application.post("/api/v2/proposals/{proposal_id}/approve")
    async def approve_proposal(
        proposal_id: str,
        payload: ApproveProposalRequest,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(
            lambda: repo.approve_proposal(
                ctx,
                proposal_id,
                idempotency_key=payload.idempotency_key,
                actor_id=payload.actor_id,
                comment=payload.comment,
            )
        )

    @application.post("/api/v2/proposals/{proposal_id}/reject")
    async def reject_proposal(
        proposal_id: str,
        payload: RejectProposalRequest,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(
            lambda: repo.reject_proposal(
                ctx,
                proposal_id,
                mode=payload.mode,
                comment=payload.comment,
                actor_id=payload.actor_id,
            )
        )

    @application.get("/api/v2/ledger")
    async def list_ledger(
        proposal_id: str | None = Query(default=None),
        verify_status: str | None = Query(default=None),
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        items = _run_repo(
            lambda: repo.list_ledger(ctx, proposal_id=proposal_id, verify_status=verify_status)
        )
        return {"items": items, "total": len(items)}

    @application.post("/api/v2/ledger/{mutation_id}/rollback")
    async def rollback_mutation(
        mutation_id: str,
        payload: RollbackMutationRequest,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(
            lambda: repo.rollback_mutation(
                ctx,
                mutation_id,
                idempotency_key=payload.idempotency_key,
                actor_id=payload.actor_id,
                reason=payload.reason,
            )
        )

    @application.get("/api/v2/catalog/overview")
    async def catalog_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: cg_service.get_catalog_overview(ctx, repo))

    @application.post("/api/v2/catalog/recipes/merge")
    async def catalog_merge_recipe(
        payload: MergeRecipeRequest | None = None,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        recipe_id = payload.recipe_id if payload is not None else None
        return _run_repo(lambda: cg_service.merge_attribute_recipe(ctx, repo, recipe_id=recipe_id))

    @application.post("/api/v2/catalog/recipes/revert")
    async def catalog_revert_recipe() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: cg_service.revert_attribute_recipe(ctx, repo))

    @application.post("/api/v2/catalog/products/{sku}/draft-proposal")
    async def catalog_create_draft_proposal(
        sku: str,
        payload: DraftProposalRequest | None = None,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        overrides = payload.model_dump(exclude_none=True) if payload is not None else None
        return _run_repo(
            lambda: cg_service.create_product_draft_proposal(ctx, repo, sku, overrides=overrides)
        )

    @application.get("/api/v2/growth/overview")
    async def growth_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: cg_service.get_growth_overview(ctx, repo))

    @application.post("/api/v2/growth/proposals/ad-action")
    async def growth_ad_action_proposal(
        payload: AdActionProposalRequest,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(
            lambda: cg_service.create_ad_action_proposal(
                ctx,
                repo,
                campaign_id=payload.campaign_id,
                action_override=payload.action_override,
                reason=payload.reason,
            )
        )

    @application.post("/api/v2/growth/proposals/voc-rewrite")
    async def growth_voc_rewrite_proposal(
        payload: VocRewriteProposalRequest,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(
            lambda: cg_service.create_voc_rewrite_proposal(
                ctx,
                repo,
                cluster_id=payload.cluster_id,
                custom_after_copy=payload.custom_after_copy,
            )
        )

    return application


app = create_app()
