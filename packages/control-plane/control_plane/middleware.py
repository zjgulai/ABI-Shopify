"""纯 ASGI 多品牌 × 多租户 × 多店铺隔离中间件（Fail-Closed）。"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from pydantic import ValidationError

from .context import (
    RequestTenantStoreContext,
    normalize_store_id,
    reset_tenant_store_context,
    set_tenant_store_context,
)
from packages.operators.pack_registry import PackAffiliationError, get_default_pack_registry

MISSING_CONTEXT_DETAIL = "Missing required tenant_id or store_id isolation context"
INVALID_CONTEXT_DETAIL = "Invalid tenant_id or store_id isolation context"

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def _extract_headers(scope: Scope) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for raw_name, raw_value in scope.get("headers") or ():
        name = raw_name.decode("latin-1").lower()
        parsed[name] = raw_value.decode("latin-1").strip()
    return parsed


async def _send_json_error(send: Send, status_code: int, detail: str) -> None:
    body = json.dumps({"detail": detail}, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class TenantStoreContextMiddleware:
    """除显式豁免健康检查与外部 Webhook 入口路径外，所有 HTTP 请求必须携带非空隔离头并通过归属核验。"""

    def __init__(
        self,
        app: ASGIApp,
        *,
        exempt_paths: tuple[str, ...] = ("/healthz", "/api/v2/webhooks/shopify"),
    ) -> None:
        self.app = app
        self.exempt_paths = frozenset(exempt_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http" or scope.get("path") in self.exempt_paths:
            await self.app(scope, receive, send)
            return

        headers = _extract_headers(scope)
        tenant_id = headers.get("x-tenant-id", "")
        store_id = headers.get("x-store-id", "")
        if not tenant_id or not store_id:
            await _send_json_error(send, 400, MISSING_CONTEXT_DETAIL)
            return

        brand_id = headers.get("x-brand-id") or None
        myshopify_domain = headers.get("x-myshopify-domain") or None

        try:
            brand_pack, _vertical_pack, store_spec = get_default_pack_registry().validate_affiliation(
                tenant_id,
                store_id,
                brand_id,
                strict_brand_header=bool(brand_id),
            )
        except PackAffiliationError as exc:
            await _send_json_error(send, 403, str(exc))
            return

        normalized_store_id = (
            store_spec.store_id if store_spec is not None else normalize_store_id(tenant_id, store_id)
        )
        resolved_brand_id = brand_id or (brand_pack.brand_id if brand_pack is not None else None)

        try:
            ctx = RequestTenantStoreContext(
                tenant_id=tenant_id,
                store_id=normalized_store_id,
                brand_id=resolved_brand_id,
                myshopify_domain=myshopify_domain,
            )
        except ValidationError:
            await _send_json_error(send, 400, INVALID_CONTEXT_DETAIL)
            return

        token = set_tenant_store_context(ctx)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_tenant_store_context(token)
