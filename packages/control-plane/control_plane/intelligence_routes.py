"""Wave 11 controlled AI intelligence & empirical learning FastAPI routes."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from packages.operators.base import ContractViolationError

from .context import require_tenant_store_context
from .intelligence_service import IntelligenceService
from .repository import ControlPlaneError, ControlPlaneRepository


class DraftCopyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sku: str | None = None
    module_id: str = Field(default="m03", pattern=r"^m(?:0[0-9]|10|9[0-2])$")
    target_field: str = Field(default="pdp_headline", min_length=1)
    locale: Literal["en-US", "de-DE", "fr-FR", "zh-CN"] = "en-US"
    autonomy_level: Literal["L0", "L1", "L2", "L3"] = "L2"
    verified_facts: list[dict[str, Any]] | None = None
    use_store_verified_defaults: bool = False
    brief: str = ""
    max_tokens: int = Field(default=512, ge=1, le=100000)
    daily_budget_usd: float | None = Field(default=None, ge=0.0)
    proposal_id: str | None = None
    candidate_copy_override: str | None = None


class ReverifyLearnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    proposal_id: str = Field(default="PROP-EXP-001", min_length=1)
    mutation_id: str | None = None
    module_id: str = Field(default="m06", pattern=r"^m(?:0[0-9]|10|9[0-2])$")
    sku: str | None = None
    title: str | None = None
    window: Literal["48h", "7d"] = "48h"
    cvr_delta_pct: float = 0.0
    return_rate_delta_pct: float = 0.0
    page_error_count: int = Field(default=0, ge=0)
    estimated_saving_usd: float = Field(default=0.0, ge=0.0)
    notes_plain: str = ""
    ab_experiment: dict[str, Any]
    actionable_rule: str | None = None
    avoid_rule: str | None = None


async def _read_json_object(request: Request) -> dict[str, Any]:
    raw_bytes = await request.body()
    if not raw_bytes or not raw_bytes.strip():
        raise HTTPException(status_code=400, detail="请求体不能为空，请传入 JSON 对象。")
    try:
        parsed = json.loads(raw_bytes)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="请求体 JSON 格式错误，请检查后重试。") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=400, detail="请求体必须为 JSON 对象。")
    return parsed


def _validate_model(model_cls: type[BaseModel], raw_obj: dict[str, Any]) -> Any:
    try:
        return model_cls.model_validate(raw_obj)
    except ValidationError as exc:
        first_msg = exc.errors()[0].get("msg", "参数校验失败") if exc.errors() else "参数校验失败"
        raise HTTPException(status_code=400, detail=f"请求参数不合法：{first_msg}") from exc


def _execute(fn: Any) -> Any:
    try:
        return fn()
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ContractViolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ControlPlaneError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def build_intelligence_router(
    *,
    repo: ControlPlaneRepository,
    service: IntelligenceService,
) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v2/intelligence/overview")
    async def intelligence_overview() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _execute(lambda: service.get_overview(ctx, repo))

    @router.post("/api/v2/intelligence/draft-copy")
    async def intelligence_draft_copy(request: Request) -> JSONResponse:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        req: DraftCopyRequest = _validate_model(DraftCopyRequest, raw_obj)
        status_code, body = _execute(
            lambda: service.draft_copy(
                ctx,
                repo,
                sku=req.sku,
                module_id=req.module_id,
                target_field=req.target_field,
                locale=req.locale,
                autonomy_level=req.autonomy_level,
                verified_facts=req.verified_facts,
                use_store_verified_defaults=req.use_store_verified_defaults,
                brief=req.brief,
                max_tokens=req.max_tokens,
                daily_budget_usd=req.daily_budget_usd,
                proposal_id=req.proposal_id,
                candidate_copy_override=req.candidate_copy_override,
            )
        )
        return JSONResponse(status_code=status_code, content=body)

    @router.post("/api/v2/intelligence/reverify-learn")
    async def intelligence_reverify_learn(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        req: ReverifyLearnRequest = _validate_model(ReverifyLearnRequest, raw_obj)
        return _execute(lambda: service.reverify_and_learn(ctx, repo, req.model_dump()))

    @router.get("/api/v2/intelligence/eval-export")
    async def intelligence_eval_export(
        module_id: str | None = Query(default=None),
    ) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _execute(lambda: service.export_override_eval_pack(ctx, repo, module_id=module_id))

    return router


def register_intelligence_routes(
    application: FastAPI,
    *,
    repo: ControlPlaneRepository,
    service: IntelligenceService,
) -> None:
    application.include_router(build_intelligence_router(repo=repo, service=service))


__all__ = ["build_intelligence_router", "register_intelligence_routes"]
