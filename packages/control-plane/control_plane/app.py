"""FastAPI 控制面应用入口（Wave 2：驾驶舱、提案审批、WAL 与补偿回滚）。"""

from __future__ import annotations

import os
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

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


def create_app(
    *,
    repository: ControlPlaneRepository | None = None,
    database_url: str | None = None,
) -> FastAPI:
    repo = repository or create_repository(database_url or os.getenv("DATABASE_URL"))
    application = FastAPI(
        title="ABI-Shopify Control Plane",
        version="2.0.0-alpha.2",
    )
    application.state.repository = repo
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

    return application


app = create_app()
