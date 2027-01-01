"""ABI-Shopify OS 控制面公开入口（严格与外部协议网关解耦）。"""

from .app import app, create_app
from .context import (
    RequestTenantStoreContext,
    get_tenant_store_context,
    require_tenant_store_context,
    reset_tenant_store_context,
    set_tenant_store_context,
)
from .db import (
    canonical_state_hash,
    connect_pg,
    find_pg16_binary,
    tenant_store_transaction,
)
from .middleware import MISSING_CONTEXT_DETAIL, TenantStoreContextMiddleware
from .repository import (
    ConflictError,
    ContractRejectedError,
    ControlPlaneError,
    ControlPlaneRepository,
    InMemoryControlPlaneRepository,
    NotFoundError,
    PostgresControlPlaneRepository,
    create_repository,
)

__all__ = [
    "ConflictError",
    "ContractRejectedError",
    "ControlPlaneError",
    "ControlPlaneRepository",
    "InMemoryControlPlaneRepository",
    "MISSING_CONTEXT_DETAIL",
    "NotFoundError",
    "PostgresControlPlaneRepository",
    "RequestTenantStoreContext",
    "TenantStoreContextMiddleware",
    "app",
    "canonical_state_hash",
    "connect_pg",
    "create_app",
    "create_repository",
    "find_pg16_binary",
    "get_tenant_store_context",
    "require_tenant_store_context",
    "reset_tenant_store_context",
    "set_tenant_store_context",
    "tenant_store_transaction",
]
