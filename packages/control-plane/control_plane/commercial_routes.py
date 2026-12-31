"""Wave 10 控制面 8 条商业盲区与 Day-1 离线冷启动 FastAPI 路由注册器。"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from packages.operators.base import ContractViolationError

from .commercial_blindspots_service import CommercialBlindspotsService
from .context import require_tenant_store_context
from .repository import ControlPlaneError, ControlPlaneRepository


class CsvDiagnoseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    use_sample: bool = False
    orders_csv: str | None = None
    products_csv: str | None = None
    ads_csv: str | None = None
    reviews_csv: str | None = None
    brand_id: str | None = None


class DisableLeakedCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str = Field(min_length=1)
    reason: str = Field(default="")
    actor_id: str = Field(default="ops_lead", min_length=1)


class AddressFixProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    order_id: str = Field(min_length=1)
    suggested_address: str | None = None
    actor_id: str = Field(default="ops_lead", min_length=1)


class PoReplenishProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sku: str = Field(min_length=1)
    po_qty: int | None = Field(default=None, ge=1)
    actor_id: str = Field(default="ops_lead", min_length=1)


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
    except ControlPlaneError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def build_commercial_router(
    *,
    repo: ControlPlaneRepository,
    service: CommercialBlindspotsService,
) -> APIRouter:
    router = APIRouter()

    @router.post("/api/v2/launchpad/csv-diagnose")
    async def launchpad_csv_diagnose(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        req: CsvDiagnoseRequest = _validate_model(CsvDiagnoseRequest, raw_obj)
        return _execute(lambda: service.run_csv_diagnose(ctx, req.model_dump()))

    @router.get("/api/v2/growth/commercial-leaks")
    async def growth_commercial_leaks() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _execute(lambda: service.get_commercial_leaks(ctx, repo))

    @router.post("/api/v2/growth/proposals/disable-leaked-code", status_code=201)
    async def growth_disable_leaked_code(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        req: DisableLeakedCodeRequest = _validate_model(DisableLeakedCodeRequest, raw_obj)
        return _execute(
            lambda: service.propose_disable_leaked_code(
                ctx,
                repo,
                code=req.code,
                reason=req.reason,
                actor_id=req.actor_id,
            )
        )

    @router.get("/api/v2/fulfillment/supply-defense")
    async def fulfillment_supply_defense() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        return _execute(lambda: service.get_supply_defense(ctx, repo))

    @router.post("/api/v2/fulfillment/proposals/address-fix", status_code=201)
    async def fulfillment_address_fix(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        req: AddressFixProposalRequest = _validate_model(AddressFixProposalRequest, raw_obj)
        return _execute(
            lambda: service.propose_address_fix(
                ctx,
                repo,
                order_id=req.order_id,
                suggested_address=req.suggested_address,
                actor_id=req.actor_id,
            )
        )

    @router.post("/api/v2/fulfillment/proposals/po-replenish", status_code=201)
    async def fulfillment_po_replenish(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        req: PoReplenishProposalRequest = _validate_model(PoReplenishProposalRequest, raw_obj)
        return _execute(
            lambda: service.propose_po_replenish(
                ctx,
                repo,
                sku=req.sku,
                po_qty=req.po_qty,
                actor_id=req.actor_id,
            )
        )

    @router.post("/api/v2/cro/ab-evaluate")
    async def cro_ab_evaluate(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        return _execute(lambda: service.evaluate_ab(ctx, raw_obj))

    @router.post("/api/v2/cro/aeo-entity")
    async def cro_aeo_entity(request: Request) -> dict[str, Any]:
        ctx = require_tenant_store_context()
        raw_obj = await _read_json_object(request)
        return _execute(lambda: service.generate_aeo_entity(ctx, raw_obj))

    return router


def register_commercial_routes(
    application: FastAPI,
    *,
    repo: ControlPlaneRepository,
    service: CommercialBlindspotsService,
) -> None:
    application.include_router(build_commercial_router(repo=repo, service=service))


__all__ = ["build_commercial_router", "register_commercial_routes"]
