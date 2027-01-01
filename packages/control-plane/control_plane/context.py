"""请求级租户与店铺隔离上下文（ContextVar + PG RLS 会话参数映射）。"""

from __future__ import annotations

import re
import sys
from contextvars import ContextVar, Token
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _ensure_pack_registry_path() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    for candidate in (
        repo_root,
        repo_root / "packages" / "operators",
        repo_root / "packages" / "modules",
    ):
        text = str(candidate)
        if candidate.exists() and text not in sys.path:
            sys.path.insert(0, text)


_ensure_pack_registry_path()

from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402

_MYSHOPIFY_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]*\.myshopify\.com$")


def normalize_store_id(tenant_id: str, store_id: str) -> str:
    """Delegate store slug normalization to PackRegistry (strictly scoped to owning tenant)."""
    return get_default_pack_registry().normalize_store_slug(tenant_id, store_id)


class RequestTenantStoreContext(BaseModel):
    """每次控制面请求必须携带的最小隔离上下文。"""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str | None = None
    myshopify_domain: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalize_store_alias(cls, data: object) -> object:
        if isinstance(data, dict):
            raw_tenant = data.get("tenant_id")
            raw_store = data.get("store_id")
            if isinstance(raw_tenant, str) and isinstance(raw_store, str):
                normalized = normalize_store_id(raw_tenant, raw_store)
                if normalized != raw_store.strip():
                    updated = dict(data)
                    updated["store_id"] = normalized
                    return updated
        return data

    @field_validator("brand_id")
    @classmethod
    def _validate_brand_id(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("brand_id must not be blank when provided")
        return value

    @field_validator("myshopify_domain")
    @classmethod
    def _validate_myshopify_domain(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _MYSHOPIFY_DOMAIN_RE.match(value):
            raise ValueError("myshopify_domain must match ^[a-z0-9][a-z0-9-]*\\.myshopify\\.com$")
        return value

    def pg_rls_settings(self) -> dict[str, str]:
        """返回供 PostgreSQL SET LOCAL / set_config 使用的 RLS 会话键值。"""
        return {
            "app.tenant_id": self.tenant_id,
            "app.store_id": self.store_id,
        }


_TENANT_STORE_CONTEXT: ContextVar[RequestTenantStoreContext | None] = ContextVar(
    "abi_tenant_store_context",
    default=None,
)


def get_tenant_store_context() -> RequestTenantStoreContext | None:
    return _TENANT_STORE_CONTEXT.get()


def require_tenant_store_context() -> RequestTenantStoreContext:
    ctx = _TENANT_STORE_CONTEXT.get()
    if ctx is None:
        raise LookupError("Missing required tenant_id or store_id isolation context")
    return ctx


def set_tenant_store_context(
    context: RequestTenantStoreContext,
) -> Token[RequestTenantStoreContext | None]:
    return _TENANT_STORE_CONTEXT.set(context)


def reset_tenant_store_context(token: Token[RequestTenantStoreContext | None]) -> None:
    _TENANT_STORE_CONTEXT.reset(token)
