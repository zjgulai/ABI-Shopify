"""PostgreSQL 16 connection helpers, binary discovery, hashing, and fail-closed RLS transactions."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

PG16_BINARY_CANDIDATES = (
    Path("/opt/homebrew/opt/postgresql@16/bin"),
    Path("/usr/lib/postgresql/16/bin"),
)


def find_pg16_binary(name: str) -> str:
    """Locate a PostgreSQL 16 binary, preferring explicit PG16 installation paths."""
    if not name or "/" in name or "\\" in name:
        raise ValueError(f"Invalid binary name: {name!r}")
    for directory in PG16_BINARY_CANDIDATES:
        candidate = directory / name
        if candidate.is_file() and candidate.stat().st_mode & 0o111:
            return str(candidate)
    resolved = shutil.which(name)
    if resolved:
        return resolved
    raise FileNotFoundError(
        f"PostgreSQL 16 binary '{name}' not found in {[str(p) for p in PG16_BINARY_CANDIDATES]} or PATH"
    )


def connect_pg(database_url: str) -> Any:
    """Open a PostgreSQL connection, preferring psycopg (v3) and falling back to psycopg2."""
    if not isinstance(database_url, str) or not database_url.strip():
        raise ValueError("database_url must be a non-blank string")
    try:
        import psycopg  # type: ignore[import-not-found]
    except ImportError:
        import psycopg2  # type: ignore[import-untyped]

        return psycopg2.connect(database_url)
    return psycopg.connect(database_url)


def canonical_state_hash(snapshot: Mapping[str, Any]) -> str:
    """Compute SHA-256 hex digest of canonical sorted compact JSON."""
    payload = json.dumps(
        snapshot,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def extract_tenant_store_ids(store_ctx: Any) -> tuple[str, str]:
    """Extract and validate non-blank (tenant_id, store_id) from a context object or mapping."""
    if isinstance(store_ctx, Mapping):
        raw_tenant = store_ctx.get("tenant_id")
        raw_store = store_ctx.get("store_id")
    else:
        raw_tenant = getattr(store_ctx, "tenant_id", None)
        raw_store = getattr(store_ctx, "store_id", None)

    tenant_id = raw_tenant.strip() if isinstance(raw_tenant, str) else ""
    store_id = raw_store.strip() if isinstance(raw_store, str) else ""
    if not tenant_id or not store_id:
        raise ValueError("Fail-closed RLS requires non-blank tenant_id and store_id")
    return tenant_id, store_id


def _apply_local_rls_context(cur: Any, tenant_id: str, store_id: str) -> None:
    """Bind transaction-local app.tenant_id and app.store_id (NEVER session-level SET)."""
    module_name = type(cur).__module__
    if module_name.startswith("psycopg2"):
        cur.execute("SET LOCAL app.tenant_id = %s", (tenant_id,))
        cur.execute("SET LOCAL app.store_id = %s", (store_id,))
    else:
        # psycopg3 extended protocol disallows bind params on SET LOCAL;
        # set_config(..., true) has identical transaction-local semantics.
        cur.execute(
            "SELECT set_config('app.tenant_id', %s, true), set_config('app.store_id', %s, true)",
            (tenant_id, store_id),
        )


@contextmanager
def tenant_store_transaction(conn: Any, store_ctx: Any) -> Iterator[Any]:
    """Execute work inside a transaction bound to transaction-local RLS context.

    Commits cleanly on normal exit and rolls back on exception so pooled connections
    never retain stale app.tenant_id / app.store_id settings.
    """
    tenant_id, store_id = extract_tenant_store_ids(store_ctx)
    is_autocommit = bool(getattr(conn, "autocommit", False))

    with conn.cursor() as cur:
        if is_autocommit:
            cur.execute("BEGIN")
        try:
            _apply_local_rls_context(cur, tenant_id, store_id)
            yield cur
        except Exception:
            if is_autocommit:
                cur.execute("ROLLBACK")
            else:
                conn.rollback()
            raise
        else:
            if is_autocommit:
                cur.execute("COMMIT")
            else:
                conn.commit()
