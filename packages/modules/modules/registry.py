"""14-node closed-loop ModuleRegistry with fail-closed invariant validation."""

from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from orchestrator.registry import ROUTINE_BY_ID
from packages.operators.base import ContractViolationError

from .contracts import (
    ALLOWED_TOOL_MODES,
    FORBIDDEN_MODULE_TOOLS,
    ModuleSpec,
    ModuleToolSpec,
    SecurityPolicyError,
)
from .specs_back import build_back_module_specs
from .specs_front import build_front_module_specs

EXPECTED_MODULE_IDS: tuple[str, ...] = (
    "m00", "m01", "m02", "m03", "m04", "m05", "m06",
    "m07", "m08", "m09", "m10", "m90", "m91", "m92",
)


class ModuleRegistry:
    """In-memory registry enforcing 14-module, 14-KB-node, 24-routine, and zero-forbidden invariants."""

    def __init__(self, specs: Iterable[ModuleSpec] = (), *, validate_complete: bool = False) -> None:
        self._modules: dict[str, ModuleSpec] = {}
        self._kb_nodes: dict[str, str] = {}
        self._tools: dict[str, ModuleToolSpec] = {}
        self._routines: dict[str, str] = {}
        for spec in specs:
            self.register(spec)
        if validate_complete:
            self.validate_completeness()

    def register(self, spec: ModuleSpec | dict[str, Any]) -> ModuleSpec:
        resolved = spec if isinstance(spec, ModuleSpec) else ModuleSpec.model_validate(spec)
        if resolved.module_id in self._modules:
            raise ContractViolationError(f"Duplicate module_id: '{resolved.module_id}'")
        if resolved.kb_node in self._kb_nodes:
            raise ContractViolationError(
                f"Duplicate kb_node '{resolved.kb_node}' already owned by '{self._kb_nodes[resolved.kb_node]}'"
            )
        for tool in resolved.mcp_tools:
            if tool.tool_name in FORBIDDEN_MODULE_TOOLS:
                raise SecurityPolicyError(f"Forbidden tool '{tool.tool_name}' cannot be registered")
            if tool.mode not in ALLOWED_TOOL_MODES:
                raise SecurityPolicyError(f"Forbidden tool mode '{tool.mode}' for '{tool.tool_name}'")
            if tool.tool_name in self._tools:
                raise ContractViolationError(
                    f"Duplicate tool_name '{tool.tool_name}' already owned by '{self._tools[tool.tool_name].module_id}'"
                )
        for rid in resolved.routine_ids:
            if rid not in ROUTINE_BY_ID:
                raise ContractViolationError(f"Module '{resolved.module_id}' references unknown routine_id '{rid}'")
            if rid in self._routines:
                raise ContractViolationError(
                    f"Routine '{rid}' mapped to both '{self._routines[rid]}' and '{resolved.module_id}'"
                )

        self._modules[resolved.module_id] = resolved
        self._kb_nodes[resolved.kb_node] = resolved.module_id
        for tool in resolved.mcp_tools:
            self._tools[tool.tool_name] = tool
        for rid in resolved.routine_ids:
            self._routines[rid] = resolved.module_id
        return resolved

    def validate_completeness(self) -> None:
        if len(self._modules) != 14 or tuple(sorted(self._modules)) != EXPECTED_MODULE_IDS:
            raise ContractViolationError(
                f"Registry must contain exact 14 modules {EXPECTED_MODULE_IDS}, got {tuple(sorted(self._modules))}"
            )
        if len(self._kb_nodes) != 14:
            raise ContractViolationError(f"Expected 14 unique kb_nodes, got {len(self._kb_nodes)}")
        expected_routines = set(ROUTINE_BY_ID.keys())
        covered_routines = set(self._routines.keys())
        if covered_routines != expected_routines:
            missing = sorted(expected_routines - covered_routines)
            extra = sorted(covered_routines - expected_routines)
            raise ContractViolationError(f"24-routine coverage mismatch: missing={missing}, extra={extra}")

    def get(self, module_id: str) -> ModuleSpec:
        cleaned = module_id.strip().lower() if isinstance(module_id, str) else ""
        if cleaned not in self._modules:
            raise KeyError(f"Unknown module_id: {module_id!r}")
        return self._modules[cleaned]

    def list_modules(self) -> tuple[ModuleSpec, ...]:
        return tuple(self._modules[mid] for mid in sorted(self._modules))

    def get_tool(self, tool_name: str) -> ModuleToolSpec:
        cleaned = tool_name.strip() if isinstance(tool_name, str) else ""
        if cleaned not in self._tools:
            raise KeyError(f"Unknown module tool: {tool_name!r}")
        return self._tools[cleaned]

    def list_tools(
        self,
        *,
        module_ids: Iterable[str] | None = None,
        mode: str | None = None,
    ) -> tuple[ModuleToolSpec, ...]:
        if module_ids is None:
            selected = self.list_modules()
        else:
            selected = tuple(self.get(mid) for mid in module_ids)
        tools: list[ModuleToolSpec] = []
        for mod in selected:
            for tool in mod.mcp_tools:
                if mode is None or tool.mode == mode:
                    tools.append(tool)
        return tuple(tools)

    def build_catalog_payload(
        self,
        *,
        tenant_id: str,
        store_id: str,
        brand_id: str | None = None,
        vertical_id: str | None = None,
        cm3_floor_pct: float | None = None,
        enabled_routine_ids: Iterable[str] | None = None,
        include_schemas: bool = True,
    ) -> dict[str, Any]:
        enabled_set = (
            {str(rid).strip().upper() for rid in enabled_routine_ids}
            if enabled_routine_ids is not None
            else set(self._routines.keys())
        )
        modules_out: list[dict[str, Any]] = []
        total_read = 0
        total_propose = 0
        total_enabled_routines = 0

        for spec in self.list_modules():
            mod_read = sum(1 for t in spec.mcp_tools if t.mode == "READ")
            mod_propose = sum(1 for t in spec.mcp_tools if t.mode == "PROPOSE")
            total_read += mod_read
            total_propose += mod_propose
            mod_enabled = [rid for rid in spec.routine_ids if rid in enabled_set]
            total_enabled_routines += len(mod_enabled)
            status = "ACTIVE" if (not spec.routine_ids or len(mod_enabled) > 0) else "STANDBY"
            tool_entries = []
            for t in spec.mcp_tools:
                t_item: dict[str, Any] = {
                    "tool_name": t.tool_name,
                    "mode": t.mode,
                    "summary_zh": t.summary_zh,
                    "summary_en": t.summary_en,
                    "handler_name": t.handler_name,
                }
                if include_schemas:
                    t_item["input_schema"] = t.input_schema
                    t_item["output_schema"] = t.output_schema
                tool_entries.append(t_item)

            entry: dict[str, Any] = {
                "module_id": spec.module_id,
                "slug": spec.slug,
                "kb_node": spec.kb_node,
                "name_zh": spec.name_zh,
                "name_en": spec.name_en,
                "summary": spec.summary,
                "status": status,
                "autonomy_default": spec.autonomy_default.value,
                "bound_capabilities": list(spec.bound_capabilities),
                "routine_ids": list(spec.routine_ids),
                "routine_count": len(spec.routine_ids),
                "enabled_routine_ids": mod_enabled,
                "enabled_routine_count": len(mod_enabled),
                "tool_count": len(spec.mcp_tools),
                "read_tool_count": mod_read,
                "propose_tool_count": mod_propose,
                "mcp_tools": tool_entries,
                "compliance_redlines": spec.compliance_redlines.model_dump(mode="json"),
                "golden_eval_count": len(spec.golden_eval_cases),
            }
            if include_schemas:
                entry["input_schema"] = spec.input_schema
                entry["output_schema"] = spec.output_schema
            modules_out.append(entry)

        return {
            "context": {
                "tenant_id": tenant_id,
                "store_id": store_id,
                "brand_id": brand_id,
                "vertical_id": vertical_id,
                "cm3_floor_pct": cm3_floor_pct,
            },
            "module_count": len(modules_out),
            "tool_count": total_read + total_propose,
            "read_tool_count": total_read,
            "propose_tool_count": total_propose,
            "routine_count": len(self._routines),
            "enabled_routine_count": total_enabled_routines,
            "forbidden_tools": sorted(FORBIDDEN_MODULE_TOOLS),
            "modules": modules_out,
        }


@lru_cache(maxsize=1)
def get_default_module_registry() -> ModuleRegistry:
    """Return the validated singleton 14-module registry covering all 14 KB nodes and 24 routines."""
    specs = (*build_front_module_specs(), *build_back_module_specs())
    return ModuleRegistry(specs=specs, validate_complete=True)


MODULE_SPECS: tuple[ModuleSpec, ...] = get_default_module_registry().list_modules()
MODULE_IDS: tuple[str, ...] = tuple(spec.module_id for spec in MODULE_SPECS)

__all__ = [
    "EXPECTED_MODULE_IDS",
    "MODULE_IDS",
    "MODULE_SPECS",
    "ModuleRegistry",
    "get_default_module_registry",
]
