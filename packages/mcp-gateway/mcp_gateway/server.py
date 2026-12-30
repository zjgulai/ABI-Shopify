"""Narrow 6-tool MCP gateway wired one-way to control-plane services.

Security boundaries:
- Exposes EXACTLY 6 allowlisted tools (``ALLOWED_MCP_TOOLS``).
- Hard-blocks 6 forbidden high-risk tools (``FORBIDDEN_MCP_TOOLS``) and any
  unknown tool on both registration and invocation, recording an audit event.
- Every call requires non-blank ``tenant_id`` and ``store_id`` (Fail-Closed).
- Control plane MUST NOT import ``mcp`` or ``mcp_gateway``.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from control_plane.catalog_growth_service import CatalogGrowthService
from control_plane.context import RequestTenantStoreContext
from control_plane.lifecycle_service import LifecycleService
from control_plane.repository import ControlPlaneRepository, InMemoryControlPlaneRepository

ALLOWED_MCP_TOOLS: frozenset[str] = frozenset(
    {
        "get_cockpit_overview",
        "list_pending_proposals",
        "search_sop_and_compliance",
        "propose_draft_product",
        "propose_ad_action",
        "propose_voc_rewrite",
    }
)

FORBIDDEN_MCP_TOOLS: frozenset[str] = frozenset(
    {
        "delete_product",
        "publish_product",
        "create_refund",
        "modify_payment_gateway",
        "publish_theme",
        "update_ledger",
    }
)


class McpGatewayError(ValueError):
    """Base error raised by the narrow MCP gateway."""


class McpForbiddenToolError(McpGatewayError):
    """Raised whenever a forbidden or unknown tool is registered or invoked."""


class McpIsolationError(McpGatewayError):
    """Raised whenever tenant_id or store_id isolation context is missing or invalid."""


class McpAuditEvent(BaseModel):
    """Immutable audit record emitted for every gateway allow/block decision."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp: str
    tool_name: str
    outcome: Literal["ALLOWED", "BLOCKED_FORBIDDEN", "BLOCKED_UNKNOWN", "BLOCKED_ISOLATION"]
    tenant_id: str | None = None
    store_id: str | None = None
    reason: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_non_blank(args: Mapping[str, Any], field_name: str) -> str | None:
    raw = args.get(field_name)
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned or None


class NarrowMcpGateway:
    """Fail-closed 6-tool gateway delegating strictly one-way to control-plane services."""

    def __init__(
        self,
        *,
        repo: ControlPlaneRepository | None = None,
        catalog_growth: CatalogGrowthService | None = None,
        lifecycle: LifecycleService | None = None,
        extra_tool_names: Iterable[str] | None = None,
    ) -> None:
        self._repo: ControlPlaneRepository = repo or InMemoryControlPlaneRepository()
        self._catalog_growth: CatalogGrowthService = catalog_growth or CatalogGrowthService()
        self._lifecycle: LifecycleService = lifecycle or LifecycleService()
        self._lock = threading.Lock()
        self._audit_events: list[McpAuditEvent] = []
        self._handlers: dict[str, Callable[[RequestTenantStoreContext, Mapping[str, Any]], dict[str, Any]]] = {
            "get_cockpit_overview": self._handle_get_cockpit_overview,
            "list_pending_proposals": self._handle_list_pending_proposals,
            "search_sop_and_compliance": self._handle_search_sop_and_compliance,
            "propose_draft_product": self._handle_propose_draft_product,
            "propose_ad_action": self._handle_propose_ad_action,
            "propose_voc_rewrite": self._handle_propose_voc_rewrite,
        }
        if extra_tool_names is not None:
            for candidate in extra_tool_names:
                self._assert_tool_allowed(candidate, action="register")

    def _record_audit(
        self,
        *,
        tool_name: str,
        outcome: Literal["ALLOWED", "BLOCKED_FORBIDDEN", "BLOCKED_UNKNOWN", "BLOCKED_ISOLATION"],
        tenant_id: str | None,
        store_id: str | None,
        reason: str,
    ) -> None:
        event = McpAuditEvent(
            timestamp=_utc_now_iso(),
            tool_name=str(tool_name),
            outcome=outcome,
            tenant_id=tenant_id,
            store_id=store_id,
            reason=reason,
        )
        with self._lock:
            self._audit_events.append(event)

    def _assert_tool_allowed(
        self,
        tool_name: str,
        *,
        action: str,
        tenant_id: str | None = None,
        store_id: str | None = None,
    ) -> None:
        if tool_name in FORBIDDEN_MCP_TOOLS:
            reason = f"Forbidden high-risk tool blocked on {action}: {tool_name}"
            self._record_audit(
                tool_name=tool_name,
                outcome="BLOCKED_FORBIDDEN",
                tenant_id=tenant_id,
                store_id=store_id,
                reason=reason,
            )
            raise McpForbiddenToolError(reason)
        if tool_name not in ALLOWED_MCP_TOOLS:
            reason = f"Unknown tool blocked on {action}: {tool_name}"
            self._record_audit(
                tool_name=tool_name,
                outcome="BLOCKED_UNKNOWN",
                tenant_id=tenant_id,
                store_id=store_id,
                reason=reason,
            )
            raise McpForbiddenToolError(reason)

    def register_tool(
        self,
        tool_name: str,
        handler: Callable[[RequestTenantStoreContext, Mapping[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        """Allow overriding one of the 6 allowlisted handlers; block everything else."""
        self._assert_tool_allowed(tool_name, action="register")
        if handler is not None:
            self._handlers[tool_name] = handler

    def list_tools(self) -> list[str]:
        return sorted(ALLOWED_MCP_TOOLS)

    @property
    def audit_events(self) -> list[McpAuditEvent]:
        with self._lock:
            return list(self._audit_events)

    def get_audit_log(self) -> list[dict[str, Any]]:
        return [event.model_dump() for event in self.audit_events]

    def call_tool(self, tool_name: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        args = dict(arguments or {})
        raw_tenant = _extract_non_blank(args, "tenant_id")
        raw_store = _extract_non_blank(args, "store_id")

        self._assert_tool_allowed(
            tool_name,
            action="call",
            tenant_id=raw_tenant,
            store_id=raw_store,
        )

        if not raw_tenant or not raw_store:
            reason = "tenant_id and store_id must both be non-blank strings"
            self._record_audit(
                tool_name=tool_name,
                outcome="BLOCKED_ISOLATION",
                tenant_id=raw_tenant,
                store_id=raw_store,
                reason=reason,
            )
            raise McpIsolationError(reason)

        try:
            ctx = RequestTenantStoreContext(tenant_id=raw_tenant, store_id=raw_store)
        except ValidationError as exc:
            reason = f"Invalid tenant/store isolation context: {exc}"
            self._record_audit(
                tool_name=tool_name,
                outcome="BLOCKED_ISOLATION",
                tenant_id=raw_tenant,
                store_id=raw_store,
                reason=reason,
            )
            raise McpIsolationError(reason) from exc

        handler = self._handlers[tool_name]
        result = handler(ctx, args)
        self._record_audit(
            tool_name=tool_name,
            outcome="ALLOWED",
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            reason="Executed allowlisted MCP tool",
        )
        return result

    def _handle_get_cockpit_overview(
        self,
        ctx: RequestTenantStoreContext,
        args: Mapping[str, Any],
    ) -> dict[str, Any]:
        return dict(self._repo.get_cockpit_overview(ctx))

    def _handle_list_pending_proposals(
        self,
        ctx: RequestTenantStoreContext,
        args: Mapping[str, Any],
    ) -> dict[str, Any]:
        status = _extract_non_blank(args, "status") or "WAITING_APPROVAL"
        autonomy_level = _extract_non_blank(args, "autonomy_level")
        proposals = self._repo.list_proposals(ctx, status=status, autonomy_level=autonomy_level)
        return {
            "tenant_id": ctx.tenant_id,
            "store_id": ctx.store_id,
            "status_filter": status,
            "count": len(proposals),
            "proposals": proposals,
        }

    def _handle_search_sop_and_compliance(
        self,
        ctx: RequestTenantStoreContext,
        args: Mapping[str, Any],
    ) -> dict[str, Any]:
        q = str(args.get("q") or "")
        group = _extract_non_blank(args, "group")
        result = dict(self._lifecycle.search_governance_sop(q=q, group=group))
        result.setdefault("tenant_id", ctx.tenant_id)
        result.setdefault("store_id", ctx.store_id)
        return result

    def _handle_propose_draft_product(
        self,
        ctx: RequestTenantStoreContext,
        args: Mapping[str, Any],
    ) -> dict[str, Any]:
        sku = _extract_non_blank(args, "sku")
        if not sku:
            raise McpGatewayError("propose_draft_product requires non-blank 'sku'")
        overrides = args.get("overrides")
        if overrides is not None and not isinstance(overrides, dict):
            raise McpGatewayError("overrides must be a JSON object when provided")
        return dict(
            self._catalog_growth.create_product_draft_proposal(
                ctx,
                self._repo,
                sku=sku,
                overrides=overrides,
            )
        )

    def _handle_propose_ad_action(
        self,
        ctx: RequestTenantStoreContext,
        args: Mapping[str, Any],
    ) -> dict[str, Any]:
        campaign_id = _extract_non_blank(args, "campaign_id")
        if not campaign_id:
            raise McpGatewayError("propose_ad_action requires non-blank 'campaign_id'")
        action_override = _extract_non_blank(args, "action_override")
        reason = str(args.get("reason") or "")
        return dict(
            self._catalog_growth.create_ad_action_proposal(
                ctx,
                self._repo,
                campaign_id=campaign_id,
                action_override=action_override,  # type: ignore[arg-type]
                reason=reason,
            )
        )

    def _handle_propose_voc_rewrite(
        self,
        ctx: RequestTenantStoreContext,
        args: Mapping[str, Any],
    ) -> dict[str, Any]:
        cluster_id = _extract_non_blank(args, "cluster_id")
        if not cluster_id:
            raise McpGatewayError("propose_voc_rewrite requires non-blank 'cluster_id'")
        custom_after_copy = args.get("custom_after_copy")
        if custom_after_copy is not None and not isinstance(custom_after_copy, str):
            raise McpGatewayError("custom_after_copy must be a string when provided")
        return dict(
            self._catalog_growth.create_voc_rewrite_proposal(
                ctx,
                self._repo,
                cluster_id=cluster_id,
                custom_after_copy=custom_after_copy,
            )
        )


def build_fastmcp_server(
    gateway: NarrowMcpGateway | None = None,
    *,
    name: str = "abi-shopify-narrow-mcp",
) -> Any:
    """Build a FastMCP server exposing the exact 6 narrow tools (one-way delegation)."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError("Optional 'mcp' package is not installed in this environment") from exc

    gw = gateway or NarrowMcpGateway()
    server = FastMCP(name=name)

    @server.tool(name="get_cockpit_overview")
    def get_cockpit_overview(tenant_id: str, store_id: str) -> dict[str, Any]:
        return gw.call_tool("get_cockpit_overview", {"tenant_id": tenant_id, "store_id": store_id})

    @server.tool(name="list_pending_proposals")
    def list_pending_proposals(
        tenant_id: str,
        store_id: str,
        status: str = "WAITING_APPROVAL",
        autonomy_level: str | None = None,
    ) -> dict[str, Any]:
        return gw.call_tool(
            "list_pending_proposals",
            {
                "tenant_id": tenant_id,
                "store_id": store_id,
                "status": status,
                "autonomy_level": autonomy_level,
            },
        )

    @server.tool(name="search_sop_and_compliance")
    def search_sop_and_compliance(
        tenant_id: str,
        store_id: str,
        q: str = "",
        group: str | None = None,
    ) -> dict[str, Any]:
        return gw.call_tool(
            "search_sop_and_compliance",
            {"tenant_id": tenant_id, "store_id": store_id, "q": q, "group": group},
        )

    @server.tool(name="propose_draft_product")
    def propose_draft_product(
        tenant_id: str,
        store_id: str,
        sku: str,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return gw.call_tool(
            "propose_draft_product",
            {"tenant_id": tenant_id, "store_id": store_id, "sku": sku, "overrides": overrides},
        )

    @server.tool(name="propose_ad_action")
    def propose_ad_action(
        tenant_id: str,
        store_id: str,
        campaign_id: str,
        action_override: str | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        return gw.call_tool(
            "propose_ad_action",
            {
                "tenant_id": tenant_id,
                "store_id": store_id,
                "campaign_id": campaign_id,
                "action_override": action_override,
                "reason": reason,
            },
        )

    @server.tool(name="propose_voc_rewrite")
    def propose_voc_rewrite(
        tenant_id: str,
        store_id: str,
        cluster_id: str,
        custom_after_copy: str | None = None,
    ) -> dict[str, Any]:
        return gw.call_tool(
            "propose_voc_rewrite",
            {
                "tenant_id": tenant_id,
                "store_id": store_id,
                "cluster_id": cluster_id,
                "custom_after_copy": custom_after_copy,
            },
        )

    return server


__all__ = [
    "ALLOWED_MCP_TOOLS",
    "FORBIDDEN_MCP_TOOLS",
    "McpAuditEvent",
    "McpForbiddenToolError",
    "McpGatewayError",
    "McpIsolationError",
    "NarrowMcpGateway",
    "build_fastmcp_server",
]
