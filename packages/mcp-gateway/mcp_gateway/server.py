"""14-domain selectively mountable narrow MCP gateway wired one-way to modules & control-plane.

Security boundaries:
- Mounts all 14 standard closed-loop modules (m00-m10, m90-m92) by default, or any
  validated subset via ``enabled_modules`` (e.g. ``["m03", "m05"]``).
- Preserves all 6 Wave 5 tool names & typed signatures (``LEGACY_WAVE5_MCP_TOOLS``).
- Hard-blocks all 8 high-risk forbidden tools (``FORBIDDEN_MCP_TOOLS``), ``DIRECT_WRITE``
  execution mode, and unknown tools on both registration and invocation with audit trail.
- Enforces fail-closed ``(tenant_id, store_id, brand_id)`` isolation via ``PackRegistry``.
- Core packages (``control-plane``, ``operators``, ``modules``) MUST NOT import ``mcp``
  or ``mcp_gateway``.
"""

from __future__ import annotations

import inspect
import sys
import threading
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError


def _ensure_workspace_paths() -> Path:
    repo_root = Path(__file__).resolve().parents[3]
    for sub in ("", "packages/control-plane", "packages/operators", "packages/sandbox",
                "packages/orchestrator", "packages/connectors", "packages/modules", "packages/mcp-gateway"):
        candidate = (repo_root / sub) if sub else repo_root
        if candidate.exists() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))
    return repo_root


_ensure_workspace_paths()

from control_plane.catalog_growth_service import CatalogGrowthService  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.lifecycle_service import LifecycleService  # noqa: E402
from control_plane.repository import ControlPlaneRepository, InMemoryControlPlaneRepository  # noqa: E402
from modules.contracts import (  # noqa: E402
    ALLOWED_TOOL_MODES, FORBIDDEN_MODULE_TOOLS, ModuleExecutionRuntime,
    ModuleSpec, ModuleToolSpec, SecurityPolicyError,
)
from modules.registry import ModuleRegistry, get_default_module_registry  # noqa: E402
from packages.operators.pack_registry import PackAffiliationError, PackRegistry, get_default_pack_registry  # noqa: E402

FORBIDDEN_MCP_TOOLS: frozenset[str] = frozenset({
    "delete_product", "publish_product", "create_refund", "modify_payment_gateway",
    "publish_theme", "update_ledger", "write_orders", "bulk_delete_variants",
})
if FORBIDDEN_MCP_TOOLS != FORBIDDEN_MODULE_TOOLS:
    raise RuntimeError("FORBIDDEN_MCP_TOOLS must match modules.contracts.FORBIDDEN_MODULE_TOOLS")

LEGACY_WAVE5_MCP_TOOLS: frozenset[str] = frozenset({
    "get_cockpit_overview", "list_pending_proposals", "search_sop_and_compliance",
    "propose_draft_product", "propose_ad_action", "propose_voc_rewrite",
})
ALLOWED_MCP_TOOLS: frozenset[str] = frozenset(tool.tool_name for tool in get_default_module_registry().list_tools())
AuditOutcome = Literal["ALLOWED", "BLOCKED_FORBIDDEN", "BLOCKED_UNKNOWN", "BLOCKED_ISOLATION", "BLOCKED_MODULE_DISABLED"]


class McpGatewayError(ValueError):
    """Base error raised by the narrow MCP gateway."""


class McpForbiddenToolError(McpGatewayError, SecurityPolicyError):
    """Raised whenever a forbidden/unknown tool or DIRECT_WRITE mode is attempted."""


class McpIsolationError(McpGatewayError):
    """Raised whenever (tenant_id, store_id, brand_id) isolation context is missing or invalid."""


class McpAuditEvent(BaseModel):
    """Immutable audit record emitted for every gateway allow/block decision."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp: str
    tool_name: str
    outcome: AuditOutcome
    tenant_id: str | None = None
    store_id: str | None = None
    brand_id: str | None = None
    module_id: str | None = None
    reason: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_non_blank(args: Mapping[str, Any], field_name: str) -> str | None:
    raw = args.get(field_name)
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned or None


def _normalize_mode(mode: Any) -> str | None:
    return mode.strip() if isinstance(mode, str) else None


def _copy_arg_value(value: Any) -> Any:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, list):
        return list(value)
    return value


def _invoke_custom_handler(
    handler: Callable[..., dict[str, Any]],
    ctx: RequestTenantStoreContext,
    args: Mapping[str, Any],
    runtime: ModuleExecutionRuntime,
) -> dict[str, Any]:
    params = list(inspect.signature(handler).parameters.values())
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    pos_kinds = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    if has_varargs or sum(1 for p in params if p.kind in pos_kinds) >= 3:
        return dict(handler(ctx, args, runtime))
    return dict(handler(ctx, args))


def _resolve_enabled_modules(
    enabled_modules: Iterable[str] | None,
    all_module_ids: tuple[str, ...],
) -> tuple[str, ...]:
    if enabled_modules is None:
        return all_module_ids
    valid_set = frozenset(all_module_ids)
    if isinstance(enabled_modules, str):
        cleaned = enabled_modules.strip()
        raw_items = list(all_module_ids) if cleaned.lower() == "all" else [p.strip().lower() for p in cleaned.split(",")]
    else:
        raw_items = [item.strip().lower() if isinstance(item, str) else "" for item in enabled_modules]

    selected_set: set[str] = set()
    for candidate in raw_items:
        if not candidate or candidate not in valid_set:
            raise McpGatewayError(
                f"Unknown module_id in enabled_modules: {candidate!r}; expected subset of {all_module_ids}"
            )
        selected_set.add(candidate)
    return tuple(mid for mid in all_module_ids if mid in selected_set)


class NarrowMcpGateway:
    """Fail-closed 14-domain selectively mountable MCP gateway."""

    def __init__(
        self,
        enabled_modules: Iterable[str] | None = None,
        *,
        repo: ControlPlaneRepository | None = None,
        catalog_growth: CatalogGrowthService | None = None,
        lifecycle: LifecycleService | None = None,
        module_registry: ModuleRegistry | None = None,
        pack_registry: PackRegistry | None = None,
        extra_tool_names: Iterable[str] | None = None,
    ) -> None:
        self._module_registry: ModuleRegistry = module_registry or get_default_module_registry()
        self._pack_registry: PackRegistry = pack_registry or get_default_pack_registry()
        self._repo: ControlPlaneRepository = repo or InMemoryControlPlaneRepository()
        self._catalog_growth: CatalogGrowthService = catalog_growth or CatalogGrowthService()
        self._lifecycle: LifecycleService = lifecycle or LifecycleService()
        self._runtime = ModuleExecutionRuntime(
            repo=self._repo,
            catalog_growth=self._catalog_growth,
            lifecycle=self._lifecycle,
            pack_registry=self._pack_registry,
        )
        self._lock = threading.Lock()
        self._audit_events: list[McpAuditEvent] = []
        self._custom_handlers: dict[str, Callable[..., dict[str, Any]]] = {}

        all_modules = self._module_registry.list_modules()
        all_module_ids = tuple(spec.module_id for spec in all_modules)
        self._enabled_modules: tuple[str, ...] = _resolve_enabled_modules(enabled_modules, all_module_ids)
        self._enabled_module_set: frozenset[str] = frozenset(self._enabled_modules)
        self._all_tool_specs: dict[str, ModuleToolSpec] = {}
        self._mounted_tool_specs: dict[str, ModuleToolSpec] = {}

        for spec in all_modules:
            for tool in spec.mcp_tools:
                if tool.tool_name in FORBIDDEN_MCP_TOOLS or tool.mode not in ALLOWED_TOOL_MODES:
                    raise McpForbiddenToolError(f"Registry contains forbidden tool or mode: {tool.tool_name} ({tool.mode})")
                self._all_tool_specs[tool.tool_name] = tool
                if spec.module_id in self._enabled_module_set:
                    self._mounted_tool_specs[tool.tool_name] = tool

        if extra_tool_names is not None:
            for candidate in extra_tool_names:
                self._assert_tool_known_and_safe(candidate, action="register")

    def _record_audit(
        self, *, tool_name: str, outcome: AuditOutcome, tenant_id: str | None,
        store_id: str | None, reason: str, brand_id: str | None = None, module_id: str | None = None,
    ) -> None:
        event = McpAuditEvent(
            timestamp=_utc_now_iso(), tool_name=str(tool_name), outcome=outcome,
            tenant_id=tenant_id, store_id=store_id, brand_id=brand_id, module_id=module_id, reason=reason,
        )
        with self._lock:
            self._audit_events.append(event)

    def _reject_forbidden(
        self, tool_name: str, reason: str, *,
        outcome: Literal["BLOCKED_FORBIDDEN", "BLOCKED_UNKNOWN"] = "BLOCKED_FORBIDDEN",
        tenant_id: str | None = None, store_id: str | None = None,
        brand_id: str | None = None, module_id: str | None = None,
    ) -> McpForbiddenToolError:
        self._record_audit(
            tool_name=tool_name, outcome=outcome, tenant_id=tenant_id, store_id=store_id,
            brand_id=brand_id, module_id=module_id, reason=reason,
        )
        return McpForbiddenToolError(reason)

    def _assert_tool_known_and_safe(
        self, tool_name: str, *, action: str,
        tenant_id: str | None = None, store_id: str | None = None, brand_id: str | None = None,
    ) -> ModuleToolSpec:
        if tool_name in FORBIDDEN_MCP_TOOLS:
            raise self._reject_forbidden(
                tool_name, f"Forbidden high-risk tool blocked on {action}: {tool_name}",
                outcome="BLOCKED_FORBIDDEN", tenant_id=tenant_id, store_id=store_id, brand_id=brand_id,
            )
        spec = self._all_tool_specs.get(tool_name)
        if spec is None:
            raise self._reject_forbidden(
                tool_name, f"Unknown tool blocked on {action}: {tool_name}",
                outcome="BLOCKED_UNKNOWN", tenant_id=tenant_id, store_id=store_id, brand_id=brand_id,
            )
        return spec

    def register_tool(
        self,
        tool_name: str,
        handler: Callable[..., dict[str, Any]] | None = None,
        *,
        mode: str = "READ",
    ) -> None:
        """Override a known allowlisted tool handler; reject forbidden tools and DIRECT_WRITE."""
        if tool_name in FORBIDDEN_MCP_TOOLS:
            raise self._reject_forbidden(tool_name, f"Forbidden high-risk tool blocked on register: {tool_name}")
        norm_mode = _normalize_mode(mode)
        if norm_mode == "DIRECT_WRITE" or norm_mode not in ALLOWED_TOOL_MODES:
            raise self._reject_forbidden(
                tool_name,
                f"Forbidden execution mode {mode!r} blocked on register for tool '{tool_name}'; only READ/PROPOSE allowed",
            )
        self._assert_tool_known_and_safe(tool_name, action="register")
        if handler is not None:
            if not callable(handler):
                raise McpGatewayError(f"Handler for tool '{tool_name}' must be callable")
            self._custom_handlers[tool_name] = handler

    def register_module_spec(self, spec_or_dict: ModuleSpec | Mapping[str, Any]) -> ModuleSpec:
        """Validate and register a ModuleSpec while blocking forbidden tools and DIRECT_WRITE."""
        if isinstance(spec_or_dict, Mapping):
            raw_mod_id = spec_or_dict.get("module_id")
            mod_id_str = str(raw_mod_id) if isinstance(raw_mod_id, str) else None
            raw_tools = spec_or_dict.get("mcp_tools")
            if isinstance(raw_tools, (list, tuple)):
                for raw_tool in raw_tools:
                    t_name = str(raw_tool.get("tool_name") if isinstance(raw_tool, Mapping) else getattr(raw_tool, "tool_name", "")) or "<unknown>"
                    t_mode = raw_tool.get("mode") if isinstance(raw_tool, Mapping) else getattr(raw_tool, "mode", None)
                    if t_name in FORBIDDEN_MCP_TOOLS:
                        raise self._reject_forbidden(t_name, f"Forbidden high-risk tool blocked on module register: {t_name}", module_id=mod_id_str)
                    norm_mode = _normalize_mode(t_mode)
                    if norm_mode == "DIRECT_WRITE" or norm_mode not in ALLOWED_TOOL_MODES:
                        raise self._reject_forbidden(
                            t_name,
                            f"Forbidden execution mode {t_mode!r} blocked on module register for tool '{t_name}'; only READ/PROPOSE allowed",
                            module_id=mod_id_str,
                        )

        try:
            resolved = spec_or_dict if isinstance(spec_or_dict, ModuleSpec) else ModuleSpec.model_validate(dict(spec_or_dict))
        except SecurityPolicyError as exc:
            raise self._reject_forbidden("<module_spec>", str(exc)) from exc

        for tool in resolved.mcp_tools:
            if tool.tool_name in FORBIDDEN_MCP_TOOLS or tool.mode not in ALLOWED_TOOL_MODES:
                raise self._reject_forbidden(
                    tool.tool_name,
                    f"Forbidden tool/mode in ModuleSpec '{resolved.module_id}': {tool.tool_name}",
                    module_id=resolved.module_id,
                )

        for tool in resolved.mcp_tools:
            self._all_tool_specs[tool.tool_name] = tool
            if resolved.module_id in self._enabled_module_set:
                self._mounted_tool_specs[tool.tool_name] = tool
        return resolved

    def list_tools(self) -> list[str]:
        """Return sorted tool names currently mounted by enabled_modules."""
        return sorted(self._mounted_tool_specs.keys())

    def list_mounted_modules(self) -> tuple[str, ...]:
        """Return canonical tuple of currently mounted module IDs."""
        return self._enabled_modules

    def list_tool_specs(self) -> tuple[ModuleToolSpec, ...]:
        """Return mounted ModuleToolSpec objects sorted by tool_name."""
        return tuple(self._mounted_tool_specs[name] for name in sorted(self._mounted_tool_specs))

    @property
    def audit_events(self) -> list[McpAuditEvent]:
        with self._lock:
            return list(self._audit_events)

    def get_audit_log(self) -> list[dict[str, Any]]:
        return [event.model_dump() for event in self.audit_events]

    def _reject_isolation(
        self,
        *,
        tool_name: str,
        module_id: str,
        tenant_id: str | None,
        store_id: str | None,
        brand_id: str | None,
        reason: str,
    ) -> McpIsolationError:
        self._record_audit(
            tool_name=tool_name, outcome="BLOCKED_ISOLATION", tenant_id=tenant_id,
            store_id=store_id, brand_id=brand_id, module_id=module_id, reason=reason,
        )
        return McpIsolationError(reason)

    def _resolve_isolated_context(
        self,
        tool_spec: ModuleToolSpec,
        args: Mapping[str, Any],
    ) -> RequestTenantStoreContext:
        tool_name, module_id = tool_spec.tool_name, tool_spec.module_id
        raw_tenant = _extract_non_blank(args, "tenant_id")
        raw_store = _extract_non_blank(args, "store_id")
        raw_brand_value = args.get("brand_id")
        raw_brand = _extract_non_blank(args, "brand_id")
        is_legacy = tool_name in LEGACY_WAVE5_MCP_TOOLS
        iso = {"tool_name": tool_name, "module_id": module_id, "tenant_id": raw_tenant, "store_id": raw_store, "brand_id": raw_brand}

        if not raw_tenant or not raw_store:
            raise self._reject_isolation(**iso, reason="tenant_id and store_id must both be non-blank strings")
        if not is_legacy:
            if not raw_brand:
                raise self._reject_isolation(**iso, reason=f"Modular tool '{tool_name}' requires non-blank 'tenant_id', 'store_id', and 'brand_id'")
        elif raw_brand_value is not None and not raw_brand:
            raise self._reject_isolation(**iso, reason="brand_id must be a non-blank string when provided")

        strict_brand = (not is_legacy) or (raw_brand is not None)
        try:
            brand_pack, vertical_pack, store_spec = self._pack_registry.validate_affiliation(
                raw_tenant, raw_store, raw_brand, strict_brand_header=strict_brand,
            )
        except PackAffiliationError as exc:
            raise self._reject_isolation(**iso, reason=str(exc)) from exc

        if brand_pack is None or vertical_pack is None or store_spec is None:
            raise self._reject_isolation(
                **iso,
                reason=f"Unregistered tenant/store/brand context: tenant_id={raw_tenant!r}, store_id={raw_store!r}, brand_id={raw_brand!r}",
            )

        try:
            return RequestTenantStoreContext(
                tenant_id=raw_tenant,
                store_id=store_spec.store_id,
                brand_id=brand_pack.brand_id,
                myshopify_domain=store_spec.myshopify_domain,
            )
        except ValidationError as exc:
            raise self._reject_isolation(**iso, reason=f"Invalid tenant/store/brand isolation context: {exc}") from exc

    def call_tool(
        self,
        tool_name: str,
        arguments: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        args = dict(arguments or {})
        raw_tenant = _extract_non_blank(args, "tenant_id")
        raw_store = _extract_non_blank(args, "store_id")
        raw_brand = _extract_non_blank(args, "brand_id")

        # 1) Forbidden tool & 2) Unknown tool
        tool_spec = self._assert_tool_known_and_safe(
            tool_name, action="call", tenant_id=raw_tenant, store_id=raw_store, brand_id=raw_brand,
        )

        # 3) Known tool whose owning module is NOT mounted
        if tool_spec.module_id not in self._enabled_module_set:
            owning_mod = tool_spec.module_id
            reason = f"MODULE_NOT_ENABLED: module '{owning_mod}' is not enabled"
            self._record_audit(
                tool_name=tool_name, outcome="BLOCKED_MODULE_DISABLED", tenant_id=raw_tenant,
                store_id=raw_store, brand_id=raw_brand, module_id=owning_mod, reason=reason,
            )
            return {
                "ok": False,
                "status": "REJECTED",
                "error_code": "MODULE_NOT_ENABLED",
                "module_id": owning_mod,
                "tool_name": tool_name,
                "enabled_modules": list(self._enabled_modules),
                "reason": reason,
            }

        # 4) Strict (tenant_id, store_id, brand_id) isolation via PackRegistry
        ctx = self._resolve_isolated_context(tool_spec, args)

        # 5) Delegate to module tool handler and record ALLOWED audit event
        try:
            custom_handler = self._custom_handlers.get(tool_name)
            if custom_handler is not None:
                result = _invoke_custom_handler(custom_handler, ctx, args, self._runtime)
            else:
                result = dict(tool_spec.handler(ctx, args, self._runtime))
        except SecurityPolicyError as exc:
            self._record_audit(
                tool_name=tool_name, outcome="BLOCKED_FORBIDDEN", tenant_id=ctx.tenant_id,
                store_id=ctx.store_id, brand_id=ctx.brand_id, module_id=tool_spec.module_id, reason=str(exc),
            )
            if isinstance(exc, McpForbiddenToolError):
                raise
            raise McpForbiddenToolError(str(exc)) from exc

        self._record_audit(
            tool_name=tool_name, outcome="ALLOWED", tenant_id=ctx.tenant_id,
            store_id=ctx.store_id, brand_id=ctx.brand_id, module_id=tool_spec.module_id,
            reason=f"Executed allowlisted {tool_spec.mode} tool ({tool_spec.module_id})",
        )
        return result


def _make_modular_tool_wrapper(gw: NarrowMcpGateway, tool_spec: ModuleToolSpec) -> Callable[..., dict[str, Any]]:
    """Build a typed FastMCP callable matching tool_spec.input_model fields."""
    tool_name = tool_spec.tool_name

    def _wrapper(**kwargs: Any) -> dict[str, Any]:
        return gw.call_tool(tool_name, {k: _copy_arg_value(v) for k, v in kwargs.items()})

    params: list[inspect.Parameter] = []
    annotations: dict[str, Any] = {"return": dict[str, Any]}
    for field_name, field_info in tool_spec.input_model.model_fields.items():
        field_type = field_info.annotation if field_info.annotation is not None else Any
        if field_info.is_required():
            annotations[field_name] = field_type
            params.append(inspect.Parameter(field_name, inspect.Parameter.KEYWORD_ONLY, annotation=field_type))
        else:
            if field_info.default_factory is not None:
                default_val, ann_type = None, field_type | None
            else:
                default_val, ann_type = field_info.default, field_type
            annotations[field_name] = ann_type
            params.append(inspect.Parameter(field_name, inspect.Parameter.KEYWORD_ONLY, default=default_val, annotation=ann_type))

    _wrapper.__name__ = tool_name
    _wrapper.__doc__ = f"[{tool_spec.module_id} | {tool_spec.mode}] {tool_spec.summary_en}"
    _wrapper.__annotations__ = annotations
    _wrapper.__signature__ = inspect.Signature(parameters=params, return_annotation=dict[str, Any])  # type: ignore[attr-defined]
    return _wrapper


def build_fastmcp_server(
    gateway: NarrowMcpGateway | None = None,
    *,
    enabled_modules: Iterable[str] | None = None,
    name: str = "abi-shopify-narrow-mcp",
) -> Any:
    """Build a FastMCP server exposing ONLY gw.list_tools() (selectively mountable)."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError("Optional 'mcp' package is not installed in this environment") from exc

    if gateway is None:
        gw = NarrowMcpGateway(enabled_modules=enabled_modules)
    elif enabled_modules is not None:
        gw = NarrowMcpGateway(
            enabled_modules=enabled_modules,
            repo=gateway._repo,
            catalog_growth=gateway._catalog_growth,
            lifecycle=gateway._lifecycle,
            module_registry=gateway._module_registry,
            pack_registry=gateway._pack_registry,
        )
    else:
        gw = gateway

    server = FastMCP(name=name)
    mounted_specs = {spec.tool_name: spec for spec in gw.list_tool_specs()}

    def _legacy_payload(base: dict[str, Any], brand_id: str | None) -> dict[str, Any]:
        return {**base, "brand_id": brand_id} if brand_id is not None else base

    if "get_cockpit_overview" in mounted_specs:
        @server.tool(name="get_cockpit_overview", description=mounted_specs["get_cockpit_overview"].summary_en)
        def get_cockpit_overview(tenant_id: str, store_id: str, brand_id: str | None = None) -> dict[str, Any]:
            return gw.call_tool("get_cockpit_overview", _legacy_payload({"tenant_id": tenant_id, "store_id": store_id}, brand_id))

    if "list_pending_proposals" in mounted_specs:
        @server.tool(name="list_pending_proposals", description=mounted_specs["list_pending_proposals"].summary_en)
        def list_pending_proposals(tenant_id: str, store_id: str, status: str = "WAITING_APPROVAL", autonomy_level: str | None = None, brand_id: str | None = None) -> dict[str, Any]:
            return gw.call_tool("list_pending_proposals", _legacy_payload({"tenant_id": tenant_id, "store_id": store_id, "status": status, "autonomy_level": autonomy_level}, brand_id))

    if "search_sop_and_compliance" in mounted_specs:
        @server.tool(name="search_sop_and_compliance", description=mounted_specs["search_sop_and_compliance"].summary_en)
        def search_sop_and_compliance(tenant_id: str, store_id: str, q: str = "", group: str | None = None, brand_id: str | None = None) -> dict[str, Any]:
            return gw.call_tool("search_sop_and_compliance", _legacy_payload({"tenant_id": tenant_id, "store_id": store_id, "q": q, "group": group}, brand_id))

    if "propose_draft_product" in mounted_specs:
        @server.tool(name="propose_draft_product", description=mounted_specs["propose_draft_product"].summary_en)
        def propose_draft_product(tenant_id: str, store_id: str, sku: str, overrides: dict[str, Any] | None = None, brand_id: str | None = None) -> dict[str, Any]:
            return gw.call_tool("propose_draft_product", _legacy_payload({"tenant_id": tenant_id, "store_id": store_id, "sku": sku, "overrides": overrides}, brand_id))

    if "propose_ad_action" in mounted_specs:
        @server.tool(name="propose_ad_action", description=mounted_specs["propose_ad_action"].summary_en)
        def propose_ad_action(tenant_id: str, store_id: str, campaign_id: str, action_override: str | None = None, reason: str = "", brand_id: str | None = None) -> dict[str, Any]:
            return gw.call_tool("propose_ad_action", _legacy_payload({"tenant_id": tenant_id, "store_id": store_id, "campaign_id": campaign_id, "action_override": action_override, "reason": reason}, brand_id))

    if "propose_voc_rewrite" in mounted_specs:
        @server.tool(name="propose_voc_rewrite", description=mounted_specs["propose_voc_rewrite"].summary_en)
        def propose_voc_rewrite(tenant_id: str, store_id: str, cluster_id: str, custom_after_copy: str | None = None, brand_id: str | None = None) -> dict[str, Any]:
            return gw.call_tool("propose_voc_rewrite", _legacy_payload({"tenant_id": tenant_id, "store_id": store_id, "cluster_id": cluster_id, "custom_after_copy": custom_after_copy}, brand_id))

    for tool_name in gw.list_tools():
        if tool_name in LEGACY_WAVE5_MCP_TOOLS:
            continue
        spec = mounted_specs[tool_name]
        server.add_tool(_make_modular_tool_wrapper(gw, spec), name=tool_name, description=f"[{spec.module_id} | {spec.mode}] {spec.summary_en}")

    return server


__all__ = [
    "ALLOWED_MCP_TOOLS", "AuditOutcome", "FORBIDDEN_MCP_TOOLS", "LEGACY_WAVE5_MCP_TOOLS",
    "McpAuditEvent", "McpForbiddenToolError", "McpGatewayError", "McpIsolationError",
    "NarrowMcpGateway", "SecurityPolicyError", "build_fastmcp_server",
]
