"""FastAPI 控制面应用入口（Wave 2-4：多站点、驾驶舱、审批 WAL、开站、巡检、履约、复购与 SOP 治理）。"""

from __future__ import annotations

import json
import os
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .catalog_growth_service import CatalogGrowthService
from .commercial_blindspots_service import CommercialBlindspotsService
from .commercial_routes import register_commercial_routes
from .context import require_tenant_store_context
from .intelligence_routes import register_intelligence_routes
from .intelligence_service import IntelligenceService
from .lifecycle_service import LifecycleService
from .middleware import TenantStoreContextMiddleware
from .rbac import (
    RbacGuard, RbacOperatorMiddleware, RbacRepositoryProxy,
    SodForbiddenError, resolve_audit_actor_id,
)
from .repository import ControlPlaneError, ControlPlaneRepository, create_repository
from .webhook_ingress import register_webhook_routes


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


_AD_ACTION_ALIAS_MAP: dict[str, Literal["PAUSE", "CUT_30", "SCALE_UP"]] = {
    "pause": "PAUSE",
    "PAUSE": "PAUSE",
    "reduce": "CUT_30",
    "CUT_30": "CUT_30",
    "scale": "SCALE_UP",
    "SCALE_UP": "SCALE_UP",
}


class AdActionProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    campaign_id: str | None = None
    ad_group_id: str | None = None
    action_override: Literal["PAUSE", "CUT_30", "SCALE_UP"] | None = None
    action: Literal["pause", "reduce", "scale", "PAUSE", "CUT_30", "SCALE_UP"] | None = None
    reason: str = Field(default="")
    actor_id: str | None = None

    @model_validator(mode="after")
    def _normalize_aliases(self) -> AdActionProposalRequest:
        resolved_id = (self.campaign_id or "").strip() or (self.ad_group_id or "").strip()
        if not resolved_id:
            raise ValueError("campaign_id or ad_group_id must be a non-empty string")
        if self.campaign_id and self.ad_group_id and self.campaign_id != self.ad_group_id:
            raise ValueError("campaign_id and ad_group_id conflict")
        self.campaign_id = resolved_id
        if self.action is not None:
            mapped = _AD_ACTION_ALIAS_MAP[self.action]
            if self.action_override is not None and self.action_override != mapped:
                raise ValueError("action and action_override conflict")
            self.action_override = mapped
        return self


class VocRewriteProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    cluster_id: str = Field(min_length=1)
    custom_after_copy: str | None = None


class LaunchpadModeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mode: Literal["new_store", "migration"]


class RoutineToggleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    enabled: bool | None = None


class RoutineDryRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sample_payload: dict[str, Any] | None = None


class ReverifyTickRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    advance_hours: float = Field(default=0.0, ge=0.0)
    observations: dict[str, dict[str, Any]] | None = None


class OrderActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: str = Field(min_length=1)
    note: str = Field(default="")


class RetentionActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action_key: str = Field(min_length=1)
    title: str | None = None
    note: str = Field(default="")


class StrategyMediaPackageDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sku: str | None = None
    core_selling_point: str | None = None
    selling_points: list[str] | None = None
    target_price: float | None = Field(default=None, gt=0.0)
    coupon_discount_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    video_durations_sec: list[float] | None = None
    video_scripts: list[str] | None = None
    actor_id: str | None = None


class L3AutoExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    idempotency_key: str = Field(min_length=1)
    action_type: str = Field(min_length=1)
    proposal_id: str | None = None
    entity_gid: str = Field(default="gid://shopify/Order/98421", min_length=1)
    title: str | None = None
    dry_run_diff: dict[str, Any] | None = None
    gate_results: list[dict[str, Any]] | None = None
    evidences: list[dict[str, Any]] | None = None
    before_snapshot: dict[str, Any] | None = None
    after_snapshot: dict[str, Any] | None = None
    cm3_impact: dict[str, Any] | None = None
    actor_id: str = Field(default="routine_l3_guard", min_length=1)


async def _parse_json_object_body(request: Request) -> dict[str, Any]:
    raw_bytes = await request.body()
    if not raw_bytes or not raw_bytes.strip():
        raise HTTPException(status_code=400, detail="Request body must be a JSON object")
    try:
        parsed = json.loads(raw_bytes)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Malformed JSON request body") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object")
    return parsed


async def _parse_idempotency_body(request: Request, model_cls: type[BaseModel]) -> Any:
    raw_obj = await _parse_json_object_body(request)
    idem = raw_obj.get("idempotency_key")
    if not isinstance(idem, str) or not idem.strip():
        raise HTTPException(
            status_code=400,
            detail="idempotency_key must be a non-blank string",
        )
    try:
        return model_cls.model_validate(raw_obj)
    except ValidationError as exc:
        first_msg = exc.errors()[0].get("msg", "Invalid payload") if exc.errors() else "Invalid payload"
        raise HTTPException(status_code=400, detail=f"Invalid request payload: {first_msg}") from exc


def create_app(
    *,
    repository: ControlPlaneRepository | None = None,
    database_url: str | None = None,
    catalog_growth_service: CatalogGrowthService | None = None,
    lifecycle_service: LifecycleService | None = None,
    commercial_service: CommercialBlindspotsService | None = None,
    intelligence_service: IntelligenceService | None = None,
    webhook_secret: str | None = None,
    enforce_strict_rbac: bool | None = None,
    redis_url: str | None = None,
) -> FastAPI:
    raw_repo = repository or create_repository(database_url or os.getenv("DATABASE_URL"))
    rbac_guard = RbacGuard()
    repo: Any = RbacRepositoryProxy(raw_repo, rbac_guard)
    cg_service = catalog_growth_service or CatalogGrowthService()
    lc_service = lifecycle_service or LifecycleService()
    cm_service = commercial_service or CommercialBlindspotsService()
    in_service = intelligence_service or IntelligenceService()
    application = FastAPI(
        title="ABI-Shopify Control Plane",
        version="2.0.0-rc3",
    )
    application.state.repository = repo
    application.state.rbac_guard = rbac_guard
    application.state.catalog_growth_service = cg_service
    application.state.lifecycle_service = lc_service
    application.state.commercial_blindspots_service = cm_service
    application.state.intelligence_service = in_service
    application.add_middleware(RbacOperatorMiddleware, guard=rbac_guard, enforce_strict_rbac=enforce_strict_rbac)
    application.add_middleware(TenantStoreContextMiddleware)
    register_commercial_routes(application, repo=repo, service=cm_service)
    register_intelligence_routes(application, repo=repo, service=in_service)
    register_webhook_routes(
        application, repo=repo, lifecycle_service=lc_service,
        webhook_secret=webhook_secret, redis_url=redis_url,
    )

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

    @application.get("/api/v2/packs")
    async def list_packs() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.list_packs(ctx))

    @application.get("/api/v2/modules/catalog")
    async def modules_catalog(
        include_schemas: bool = Query(default=True),
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()

        def _build() -> dict[str, Any]:
            from modules.registry import get_default_module_registry
            from packages.operators.pack_registry import get_default_pack_registry

            resolved = get_default_pack_registry().resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
            brand_id = resolved[0].brand_id if resolved is not None else ctx.brand_id
            vertical_id = resolved[1].vertical_id if resolved is not None else None
            cm3_floor_pct = float(resolved[0].cm3_floor_pct) if resolved is not None else None
            routines_ov = lc_service.get_routines_overview(ctx, repo)
            enabled_ids = [
                r["routine_id"] for r in routines_ov.get("routines", []) if r.get("enabled")
            ]
            return get_default_module_registry().build_catalog_payload(
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                brand_id=brand_id,
                vertical_id=vertical_id,
                cm3_floor_pct=cm3_floor_pct,
                enabled_routine_ids=enabled_ids,
                include_schemas=include_schemas,
            )

        return _run_repo(_build)

    @application.post("/api/v2/onboarding/recommend")
    async def onboarding_recommend(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _parse_json_object_body(request)
        return _run_repo(lambda: lc_service.recommend_onboarding(ctx, raw_obj))

    @application.post("/api/v2/onboarding/apply")
    async def onboarding_apply(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _parse_json_object_body(request)
        return _run_repo(lambda: lc_service.apply_onboarding(ctx, repo, raw_obj))

    @application.get("/api/v2/stores")
    async def list_stores() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.get_stores_overview(ctx, repo))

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

    @application.post("/api/v2/proposals/l3-auto-execute")
    async def l3_auto_execute_proposal(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        payload: L3AutoExecuteRequest = await _parse_idempotency_body(request, L3AutoExecuteRequest)
        actor_id = resolve_audit_actor_id(payload.actor_id)

        def _exec_l3() -> dict[str, Any]:
            result = repo.l3_auto_execute(
                ctx, idempotency_key=payload.idempotency_key, action_type=payload.action_type,
                proposal_id=payload.proposal_id, entity_gid=payload.entity_gid, title=payload.title,
                dry_run_diff=payload.dry_run_diff, gate_results=payload.gate_results,
                evidences=payload.evidences, before_snapshot=payload.before_snapshot,
                after_snapshot=payload.after_snapshot, cm3_impact=payload.cm3_impact, actor_id=actor_id,
            )
            rbac_guard.record_audit(
                ctx, action="L3_AUTO_EXECUTE", decision="ALLOWED", method="POST",
                path="/api/v2/proposals/l3-auto-execute", required_role="ADMIN",
                actor_id=actor_id, proposal_id=payload.proposal_id,
            )
            return result

        return _run_repo(_exec_l3)

    @application.post("/api/v2/proposals/{proposal_id}/approve")
    async def approve_proposal(proposal_id: str, request: Request) -> Any:
        ctx = require_tenant_store_context()
        payload: ApproveProposalRequest = await _parse_idempotency_body(request, ApproveProposalRequest)
        actor_id = resolve_audit_actor_id(payload.actor_id)
        try:
            _run_repo(lambda: rbac_guard.enforce_sod_on_approve(ctx, repo, proposal_id))
        except SodForbiddenError as exc:
            return JSONResponse(status_code=403, content={"detail": exc.detail, "error_code": exc.error_code})

        def _approve() -> dict[str, Any]:
            result = repo.approve_proposal(
                ctx, proposal_id, idempotency_key=payload.idempotency_key,
                actor_id=actor_id, comment=payload.comment,
            )
            rbac_guard.record_audit(
                ctx, action="APPROVE_PROPOSAL", decision="ALLOWED", method="POST",
                path=f"/api/v2/proposals/{proposal_id}/approve", required_role="APPROVER",
                actor_id=actor_id, proposal_id=proposal_id,
            )
            return result

        return _run_repo(_approve)

    @application.post("/api/v2/proposals/{proposal_id}/reject")
    async def reject_proposal(proposal_id: str, payload: RejectProposalRequest) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        actor_id = resolve_audit_actor_id(payload.actor_id)

        def _reject_and_record() -> dict[str, Any]:
            result = repo.reject_proposal(
                ctx, proposal_id, mode=payload.mode, comment=payload.comment, actor_id=actor_id,
            )
            result["intelligence_override"] = in_service.record_human_override_from_reject(
                ctx, repo, proposal=result["proposal"], mode=payload.mode,
                comment=payload.comment, actor_id=actor_id,
            )
            rbac_guard.record_audit(
                ctx, action="REJECT_PROPOSAL", decision="ALLOWED", method="POST",
                path=f"/api/v2/proposals/{proposal_id}/reject", required_role="APPROVER",
                actor_id=actor_id, proposal_id=proposal_id,
            )
            return result

        return _run_repo(_reject_and_record)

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
    async def rollback_mutation(mutation_id: str, request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        payload: RollbackMutationRequest = await _parse_idempotency_body(request, RollbackMutationRequest)
        actor_id = resolve_audit_actor_id(payload.actor_id)

        def _rollback() -> dict[str, Any]:
            result = repo.rollback_mutation(
                ctx, mutation_id, idempotency_key=payload.idempotency_key,
                actor_id=actor_id, reason=payload.reason,
            )
            rbac_guard.record_audit(
                ctx, action="ROLLBACK_MUTATION", decision="ALLOWED", method="POST",
                path=f"/api/v2/ledger/{mutation_id}/rollback", required_role="APPROVER",
                actor_id=actor_id, proposal_id=mutation_id,
            )
            return result

        return _run_repo(_rollback)

    @application.get("/api/v2/catalog/overview")
    async def catalog_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: cg_service.get_catalog_overview(ctx, repo))

    @application.get("/api/v2/catalog/strategy-media")
    async def catalog_strategy_media() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: cg_service.get_strategy_media_overview(ctx, repo))

    @application.post("/api/v2/catalog/strategy-media/package-draft")
    async def catalog_strategy_media_package_draft(
        payload: StrategyMediaPackageDraftRequest | None = None,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        overrides = payload.model_dump(exclude_none=True) if payload is not None else None
        return _run_repo(
            lambda: cg_service.create_strategy_media_package_draft(ctx, repo, overrides=overrides)
        )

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
                campaign_id=payload.campaign_id or "",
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

    @application.get("/api/v2/finance/reconciliation")
    async def finance_reconciliation(
        period: str = Query(default="month"),
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.get_finance_reconciliation(ctx, period=period))

    @application.get("/api/v2/launchpad/state")
    async def launchpad_state() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.get_launchpad_state(ctx, repo))

    @application.post("/api/v2/launchpad/mode")
    async def launchpad_mode(payload: LaunchpadModeRequest) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.set_launchpad_mode(ctx, repo, payload.mode))

    @application.post("/api/v2/launchpad/run-step5-e2e")
    async def launchpad_run_step5_e2e() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.run_step5_e2e(ctx, repo))

    @application.post("/api/v2/launchpad/complete")
    async def launchpad_complete() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.complete_launchpad(ctx, repo))

    @application.get("/api/v2/routines/overview")
    async def routines_overview(
        tier: str | None = Query(default=None),
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.get_routines_overview(ctx, repo, tier=tier))

    @application.post("/api/v2/routines/reverify/tick")
    async def routines_reverify_tick(
        payload: ReverifyTickRequest | None = None,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        req = payload or ReverifyTickRequest()
        return _run_repo(
            lambda: lc_service.run_reverify_tick(
                ctx,
                repo,
                advance_hours=req.advance_hours,
                observations=req.observations,
            )
        )

    @application.post("/api/v2/routines/{routine_id}/toggle")
    async def routines_toggle(
        routine_id: str,
        payload: RoutineToggleRequest | None = None,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        enabled = payload.enabled if payload is not None else None
        return _run_repo(lambda: lc_service.toggle_routine(ctx, routine_id, enabled=enabled))

    @application.post("/api/v2/routines/{routine_id}/dry-run")
    async def routines_dry_run(
        routine_id: str,
        payload: RoutineDryRunRequest | None = None,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        sample = payload.sample_payload if payload is not None else None
        return _run_repo(
            lambda: lc_service.dry_run_routine(ctx, repo, routine_id, sample_payload=sample)
        )

    @application.get("/api/v2/fulfillment/overview")
    async def fulfillment_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.get_fulfillment_overview(ctx))

    @application.post("/api/v2/fulfillment/orders/{order_id}/action")
    async def fulfillment_order_action(
        order_id: str,
        payload: OrderActionRequest,
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(
            lambda: lc_service.apply_order_action(
                ctx,
                order_id,
                action=payload.action,
                note=payload.note,
            )
        )

    @application.post("/api/v2/fulfillment/clearance/{sku}/propose")
    async def fulfillment_clearance_propose(sku: str) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.propose_clearance(ctx, repo, sku))

    @application.post("/api/v2/fulfillment/returns/{category}/route")
    async def fulfillment_returns_route(category: str) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.route_return_category(ctx, repo, category))

    @application.get("/api/v2/retention/overview")
    async def retention_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.get_retention_overview(ctx))

    @application.post("/api/v2/retention/actions")
    async def retention_actions(payload: RetentionActionRequest) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(
            lambda: lc_service.create_retention_action_proposal(
                ctx,
                repo,
                action_key=payload.action_key,
                title=payload.title,
                note=payload.note,
            )
        )

    @application.get("/api/v2/governance/overview")
    async def governance_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.get_governance_overview(ctx, repo))

    @application.post("/api/v2/governance/exceptions")
    async def governance_create_exception(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _parse_json_object_body(request)
        return _run_repo(lambda: lc_service.create_governance_exception(ctx, repo, raw_obj))

    @application.post("/api/v2/governance/sync-sources")
    async def governance_sync_sources() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.sync_governance_sources(ctx))

    @application.get("/api/v2/governance/sop-search")
    async def governance_sop_search(
        q: str = Query(default=""),
        group: str | None = Query(default=None),
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _run_repo(lambda: lc_service.search_governance_sop(ctx, q=q, group=group))

    @application.get("/api/v2/governance/rbac-audit")
    async def governance_rbac_audit() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        items = rbac_guard.list_audit(ctx)
        return {"context": ctx.model_dump(), "total": len(items), "items": items}

    return application


app = create_app()
