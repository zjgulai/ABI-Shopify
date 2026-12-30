"""FastAPI 控制面应用入口（Wave 1 最小可测骨架）。"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from .context import require_tenant_store_context
from .middleware import TenantStoreContextMiddleware


def create_app() -> FastAPI:
    application = FastAPI(
        title="ABI-Shopify Control Plane",
        version="2.0.0-alpha.1",
    )
    application.add_middleware(TenantStoreContextMiddleware)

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

    return application


app = create_app()
