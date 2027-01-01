"""Shopify Webhook HMAC dual-lock ingress, RESP2/memory idempotent dedup, and isolated DLQ."""

from __future__ import annotations

import base64
import copy
import hashlib
import hmac
import json
import os
import socket
import ssl
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from typing import Any, Protocol

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from packages.operators.pack_registry import PackAffiliationError, get_default_pack_registry

from .context import (
    RequestTenantStoreContext,
    require_tenant_store_context,
    reset_tenant_store_context,
    set_tenant_store_context,
)
from .lifecycle_service import LifecycleService
from .repository import ControlPlaneRepository, NotFoundError

SHOPIFY_TOPIC_TO_ROUTINE: dict[str, str] = {
    "products/update": "RT-01",
    "orders/create": "RT-02",
    "inventory_levels/update": "RT-03",
    "themes/update": "RT-04",
}

_MAX_DLQ_PER_STORE = 500
_MAX_PREVIEW_CHARS = 512


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class WebhookDedupStore(Protocol):
    """Idempotent webhook claim store returning (is_new, backend_name)."""

    def claim(self, key: str, ttl_seconds: int = 86400) -> tuple[bool, str]: ...


class InMemoryWebhookDedupStore:
    """Thread-safe in-memory webhook dedup store with monotonic TTL expiry."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._entries: dict[str, float] = {}

    def claim(self, key: str, ttl_seconds: int = 86400) -> tuple[bool, str]:
        ttl = max(1, int(ttl_seconds))
        now = time.monotonic()
        with self._lock:
            for expired_key in [k for k, exp in self._entries.items() if exp <= now]:
                self._entries.pop(expired_key, None)
            if key in self._entries:
                return (False, "memory")
            self._entries[key] = now + ttl
            return (True, "memory")


def _encode_resp_command(*parts: str) -> bytes:
    chunks = [f"*{len(parts)}\r\n".encode("ascii")]
    for part in parts:
        raw = part.encode("utf-8")
        chunks.append(f"${len(raw)}\r\n".encode("ascii") + raw + b"\r\n")
    return b"".join(chunks)


def _read_resp_reply(stream: Any) -> tuple[str, str | None]:
    line = stream.readline()
    if not line:
        raise OSError("Unexpected EOF from Redis socket")
    prefix = chr(line[0])
    payload = line[1:].rstrip(b"\r\n").decode("utf-8", errors="replace")
    if prefix in {"+", "-", ":"}:
        return (prefix, payload)
    if prefix == "$":
        length = int(payload)
        if length < 0:
            return ("$", None)
        data = stream.read(length + 2)
        if len(data) < length:
            raise OSError("Truncated Redis bulk reply")
        return ("$", data[:length].decode("utf-8", errors="replace"))
    raise OSError(f"Unsupported RESP2 reply prefix: {prefix!r}")


class RedisRespWebhookDedupStore:
    """Pure-stdlib Redis RESP2 NX EX dedup store with seamless memory fallback."""

    def __init__(
        self,
        redis_url: str = "",
        fallback: InMemoryWebhookDedupStore | None = None,
        timeout_sec: float = 2.0,
    ) -> None:
        self._redis_url = (redis_url or "").strip()
        self._fallback = fallback or InMemoryWebhookDedupStore()
        self._timeout_sec = max(0.1, float(timeout_sec))

    def _parse_redis_url(self) -> tuple[str, int, str | None, str | None, int, bool]:
        parsed = urllib.parse.urlsplit(self._redis_url)
        scheme = (parsed.scheme or "").lower()
        if scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("Invalid Redis URL")
        host, port = parsed.hostname, parsed.port or 6379
        username = urllib.parse.unquote(parsed.username) if parsed.username else None
        password = urllib.parse.unquote(parsed.password) if parsed.password else None
        path_seg = (parsed.path or "").lstrip("/").split("/")[0]
        db = int(path_seg) if path_seg else 0
        if db < 0:
            raise ValueError("Redis DB index must be >= 0")
        return (host, port, username, password, db, scheme == "rediss")

    def _claim_via_redis(self, key: str, ttl_seconds: int) -> tuple[bool, str]:
        host, port, username, password, db, use_tls = self._parse_redis_url()
        sock = socket.create_connection((host, port), timeout=self._timeout_sec)
        sock.settimeout(self._timeout_sec)
        if use_tls:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        with sock, sock.makefile("rb") as reader:
            if password is not None:
                auth_parts = ("AUTH", username, password) if username else ("AUTH", password)
                sock.sendall(_encode_resp_command(*auth_parts))
                kind, msg = _read_resp_reply(reader)
                if kind == "-":
                    raise OSError(f"Redis AUTH failed: {msg}")
            if db > 0:
                sock.sendall(_encode_resp_command("SELECT", str(db)))
                kind, msg = _read_resp_reply(reader)
                if kind == "-":
                    raise OSError(f"Redis SELECT failed: {msg}")
            sock.sendall(_encode_resp_command("SET", key, "1", "NX", "EX", str(ttl_seconds)))
            kind, val = _read_resp_reply(reader)
            if kind == "+" and val == "OK":
                return (True, "redis")
            if kind == "$" and val is None:
                return (False, "redis")
            raise OSError(f"Unexpected Redis SET reply: {kind}{val}")

    def claim(self, key: str, ttl_seconds: int = 86400) -> tuple[bool, str]:
        ttl = max(1, int(ttl_seconds))
        if not self._redis_url:
            return self._fallback.claim(key, ttl_seconds=ttl)
        try:
            return self._claim_via_redis(key, ttl)
        except (OSError, ValueError, TimeoutError):
            return self._fallback.claim(key, ttl_seconds=ttl)


class WebhookDlqStore:
    """Tenant+store strictly isolated DLQ store so webhook events are never dropped."""

    def __init__(self, max_per_store: int = _MAX_DLQ_PER_STORE) -> None:
        self._lock = threading.RLock()
        self._max_per_store = max(1, int(max_per_store))
        self._buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}

    def enqueue(
        self, ctx: RequestTenantStoreContext, *, reason: str, error_detail: str,
        raw_body: bytes, webhook_id: str, topic: str,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "dlq_id": f"DLQ-{uuid.uuid4().hex[:10].upper()}",
            "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
            "brand_id": ctx.brand_id, "myshopify_domain": ctx.myshopify_domain,
            "webhook_id": webhook_id or None, "topic": topic or None,
            "reason": reason, "error_detail": error_detail,
            "payload_preview": raw_body.decode("utf-8", errors="replace")[:_MAX_PREVIEW_CHARS],
            "payload_sha256": hashlib.sha256(raw_body).hexdigest(),
            "received_at": _utc_now_iso(),
        }
        key = (ctx.tenant_id, ctx.store_id)
        with self._lock:
            bucket = self._buckets.setdefault(key, [])
            bucket.append(copy.deepcopy(entry))
            if len(bucket) > self._max_per_store:
                del bucket[: len(bucket) - self._max_per_store]
        return entry

    def list_entries(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._buckets.get((ctx.tenant_id, ctx.store_id), []))


def _resolve_registered_shop(shop_domain: str) -> RequestTenantStoreContext | None:
    target = shop_domain.strip().lower()
    if not target:
        return None
    for brand_pack in get_default_pack_registry().list_brand_packs():
        for store_spec in brand_pack.stores:
            if store_spec.myshopify_domain.lower() == target:
                return RequestTenantStoreContext(
                    tenant_id=brand_pack.tenant_id, store_id=store_spec.store_id,
                    brand_id=brand_pack.brand_id, myshopify_domain=store_spec.myshopify_domain,
                )
    return None


def _hmac_invalid_response() -> JSONResponse:
    return JSONResponse(status_code=401, content={
        "detail": "WEBHOOK_HMAC_INVALID: missing or invalid HMAC signature",
        "error_code": "WEBHOOK_HMAC_INVALID",
    })


def _enqueue_and_dlq_response(
    dlq: WebhookDlqStore, ctx: RequestTenantStoreContext, *,
    reason: str, error_detail: str, raw_body: bytes, webhook_id: str, topic: str,
) -> JSONResponse:
    entry = dlq.enqueue(
        ctx, reason=reason, error_detail=error_detail,
        raw_body=raw_body, webhook_id=webhook_id, topic=topic,
    )
    return JSONResponse(status_code=202, content={
        "ok": False, "status": "QUEUED_TO_DLQ", "dlq_queued": True,
        "duplicate_ignored": False, "sentinel_triggered": False, "reason": reason,
        "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": ctx.brand_id,
        "dlq_entry": entry,
    })


def register_webhook_routes(
    application: FastAPI,
    *,
    repo: ControlPlaneRepository,
    lifecycle_service: LifecycleService,
    webhook_secret: str | None = None,
    redis_url: str | None = None,
    dedup_store: WebhookDedupStore | None = None,
    dlq_store: WebhookDlqStore | None = None,
) -> tuple[WebhookDedupStore, WebhookDlqStore]:
    """Mount Shopify webhook ingress and tenant+store isolated DLQ inspection routes."""
    resolved_redis = redis_url if redis_url is not None else os.getenv("REDIS_URL", "")
    active_dedup: WebhookDedupStore = dedup_store or RedisRespWebhookDedupStore(resolved_redis)
    active_dlq = dlq_store or WebhookDlqStore()
    application.state.webhook_dedup_store = active_dedup
    application.state.webhook_dlq_store = active_dlq

    router = APIRouter()

    @router.post("/api/v2/webhooks/shopify")
    async def shopify_webhook_ingress(request: Request) -> JSONResponse:
        raw_body = await request.body()
        secret = (
            webhook_secret if webhook_secret is not None else os.getenv("SHOPIFY_WEBHOOK_SECRET", "")
        ).strip()
        provided_hmac = (request.headers.get("x-shopify-hmac-sha256") or "").strip()
        if not secret or not provided_hmac:
            return _hmac_invalid_response()
        expected_hmac = base64.b64encode(
            hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
        ).decode("ascii")
        if not hmac.compare_digest(
            expected_hmac.encode("ascii"), provided_hmac.encode("utf-8", errors="ignore"),
        ):
            return _hmac_invalid_response()

        shop_domain = (request.headers.get("x-shopify-shop-domain") or "").strip().lower()
        ctx = _resolve_registered_shop(shop_domain)
        if ctx is None:
            return JSONResponse(status_code=403, content={
                "detail": "WEBHOOK_DOMAIN_FORBIDDEN: unregistered Shopify domain",
                "error_code": "WEBHOOK_DOMAIN_FORBIDDEN",
            })

        topic = (request.headers.get("x-shopify-topic") or "").strip().lower()
        webhook_id = (request.headers.get("x-shopify-webhook-id") or "").strip()
        backend = "none"
        if webhook_id:
            is_new, backend = active_dedup.claim(f"abi:wh:{ctx.tenant_id}:{ctx.store_id}:{webhook_id}")
            if not is_new:
                return JSONResponse(status_code=200, content={
                    "ok": True, "status": "DUPLICATE_IGNORED", "duplicate_ignored": True,
                    "sentinel_triggered": False, "dlq_queued": False, "webhook_id": webhook_id,
                    "topic": topic, "routine_id": None, "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id, "brand_id": ctx.brand_id, "dedup_backend": backend,
                })

        try:
            parsed_obj = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return _enqueue_and_dlq_response(
                active_dlq, ctx, reason="MALFORMED_JSON", error_detail=f"Malformed JSON payload: {exc}",
                raw_body=raw_body, webhook_id=webhook_id, topic=topic,
            )

        if not isinstance(parsed_obj, dict):
            return _enqueue_and_dlq_response(
                active_dlq, ctx, reason="MALFORMED_JSON",
                error_detail="Webhook JSON payload must be a JSON object",
                raw_body=raw_body, webhook_id=webhook_id, topic=topic,
            )

        routine_id = SHOPIFY_TOPIC_TO_ROUTINE.get(topic)
        if not routine_id:
            return _enqueue_and_dlq_response(
                active_dlq, ctx, reason="UNSUPPORTED_TOPIC",
                error_detail=f"Unsupported Shopify webhook topic: {topic or '<missing>'}",
                raw_body=raw_body, webhook_id=webhook_id, topic=topic,
            )

        token = set_tenant_store_context(ctx)
        try:
            try:
                sentinel_res = lifecycle_service.dry_run_routine(
                    ctx, repo, routine_id, sample_payload=parsed_obj,
                )
            except NotFoundError as exc:
                if "invalid sample payload" not in str(exc).lower():
                    raise
                sentinel_res = lifecycle_service.dry_run_routine(
                    ctx, repo, routine_id, sample_payload=None,
                )
        except Exception as exc:  # noqa: BLE001
            return _enqueue_and_dlq_response(
                active_dlq, ctx, reason="SENTINEL_EXECUTION_ERROR",
                error_detail=f"Sentinel {routine_id} execution error: {exc}",
                raw_body=raw_body, webhook_id=webhook_id, topic=topic,
            )
        finally:
            reset_tenant_store_context(token)

        return JSONResponse(status_code=200, content={
            "ok": True, "status": "ROUTED_TO_SENTINEL", "duplicate_ignored": False,
            "dlq_queued": False, "sentinel_triggered": True, "webhook_id": webhook_id,
            "topic": topic, "routine_id": routine_id, "tenant_id": ctx.tenant_id,
            "store_id": ctx.store_id, "brand_id": ctx.brand_id, "dedup_backend": backend,
            "sentinel_result": sentinel_res,
        })

    @router.get("/api/v2/webhooks/dlq")
    async def list_webhook_dlq() -> dict[str, Any]:
        ctx = require_tenant_store_context()
        try:
            get_default_pack_registry().validate_affiliation(
                ctx.tenant_id, ctx.store_id, ctx.brand_id, strict_brand_header=bool(ctx.brand_id),
            )
        except PackAffiliationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        items = active_dlq.list_entries(ctx)
        return {"context": ctx.model_dump(), "total": len(items), "items": items}

    application.include_router(router)
    return (active_dedup, active_dlq)


__all__ = [
    "InMemoryWebhookDedupStore", "RedisRespWebhookDedupStore", "SHOPIFY_TOPIC_TO_ROUTINE",
    "WebhookDedupStore", "WebhookDlqStore", "register_webhook_routes",
]
