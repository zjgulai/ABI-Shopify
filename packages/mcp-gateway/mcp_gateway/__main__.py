"""CLI entrypoint for ABI-Shopify OS selectively mountable narrow MCP gateway."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from typing import Any

from .server import (
    ALLOWED_MCP_TOOLS,
    FORBIDDEN_MCP_TOOLS,
    LEGACY_WAVE5_MCP_TOOLS,
    McpGatewayError,
    NarrowMcpGateway,
    build_fastmcp_server,
)


def _parse_modules_arg(raw: str | None) -> list[str] | None:
    text = (raw or "all").strip()
    if not text or text.lower() == "all":
        return None
    parts = [part.strip().lower() for part in text.split(",")]
    if any(not p for p in parts):
        raise McpGatewayError(f"Invalid --modules value: {raw!r}")
    return parts


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m mcp_gateway",
        description="ABI-Shopify OS 14-domain selectively mountable narrow MCP gateway.",
    )
    parser.add_argument(
        "--modules",
        default=os.environ.get("ABI_MCP_MODULES") or os.environ.get("MCP_ENABLED_MODULES") or "all",
        help=(
            "Comma-separated module IDs (e.g. m03,m05) or 'all' "
            "(default: env ABI_MCP_MODULES, MCP_ENABLED_MODULES, or all)."
        ),
    )
    parser.add_argument(
        "--list-tools-json",
        action="store_true",
        help="Print mounted modules and tool specs as JSON and exit 0.",
    )
    parser.add_argument(
        "--healthcheck",
        action="store_true",
        help="Verify all 14 modules load and 0 forbidden tools are exposed, print JSON and exit 0.",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Run healthcheck once, emit startup status JSON, and stay resident until SIGTERM/SIGINT.",
    )
    parser.add_argument(
        "--name",
        default="abi-shopify-narrow-mcp",
        help="FastMCP server name when launching stdio MCP server.",
    )
    return parser


def _list_tools_payload(gw: NarrowMcpGateway) -> dict[str, Any]:
    specs = gw.list_tool_specs()
    read_count = sum(1 for spec in specs if spec.mode == "READ")
    propose_count = sum(1 for spec in specs if spec.mode == "PROPOSE")
    return {
        "ok": True,
        "mounted_modules": list(gw.list_mounted_modules()),
        "module_count": len(gw.list_mounted_modules()),
        "tool_count": len(specs),
        "read_tool_count": read_count,
        "propose_tool_count": propose_count,
        "forbidden_tool_count": len(FORBIDDEN_MCP_TOOLS),
        "tool_names": gw.list_tools(),
        "tools": [
            {
                "tool_name": spec.tool_name,
                "module_id": spec.module_id,
                "mode": spec.mode,
                "summary_zh": spec.summary_zh,
                "summary_en": spec.summary_en,
            }
            for spec in specs
        ],
    }


def _healthcheck_payload(enabled_modules: list[str] | None) -> tuple[bool, dict[str, Any]]:
    full_gw = NarrowMcpGateway(enabled_modules=None)
    mounted_gw = full_gw if enabled_modules is None else NarrowMcpGateway(enabled_modules=enabled_modules)
    full_specs = full_gw.list_tool_specs()
    mounted_specs = mounted_gw.list_tool_specs()

    forbidden_exposed = sorted(set(mounted_gw.list_tools()).intersection(FORBIDDEN_MCP_TOOLS))
    invalid_modes = [spec.tool_name for spec in mounted_specs if spec.mode not in ("READ", "PROPOSE")]
    missing_legacy = sorted(LEGACY_WAVE5_MCP_TOOLS - set(ALLOWED_MCP_TOOLS))

    checks = {
        "fourteen_modules_loaded": len(full_gw.list_mounted_modules()) == 14,
        "zero_forbidden_tools_exposed": len(forbidden_exposed) == 0,
        "zero_direct_write_modes": len(invalid_modes) == 0,
        "legacy_wave5_tools_preserved": len(missing_legacy) == 0,
        "forbidden_blacklist_count_is_8": len(FORBIDDEN_MCP_TOOLS) == 8,
    }
    ok = all(checks.values())
    payload: dict[str, Any] = {
        "ok": ok,
        "status": "HEALTHY" if ok else "UNHEALTHY",
        "total_modules": len(full_gw.list_mounted_modules()),
        "mounted_modules": list(mounted_gw.list_mounted_modules()),
        "mounted_module_count": len(mounted_gw.list_mounted_modules()),
        "total_tools": len(full_specs),
        "mounted_tool_count": len(mounted_specs),
        "read_tool_count": sum(1 for spec in mounted_specs if spec.mode == "READ"),
        "propose_tool_count": sum(1 for spec in mounted_specs if spec.mode == "PROPOSE"),
        "forbidden_tool_count": len(FORBIDDEN_MCP_TOOLS),
        "forbidden_tools_exposed": len(forbidden_exposed),
        "checks": checks,
    }
    return ok, payload


def _run_daemon(enabled_modules: list[str] | None) -> int:
    try:
        ok, payload = _healthcheck_payload(enabled_modules)
    except Exception as exc:  # pragma: no cover - defensive CLI guard
        print(
            json.dumps({"ok": False, "status": "UNHEALTHY", "daemon": True, "error": str(exc)}, ensure_ascii=False),
            flush=True,
        )
        return 1

    daemon_payload = {**payload, "daemon": True}
    if not ok:
        print(json.dumps(daemon_payload, ensure_ascii=False), flush=True)
        return 1

    stop_event = threading.Event()

    def _handle_shutdown(_signum: int, _frame: Any) -> None:
        stop_event.set()

    prev_sigterm = signal.signal(signal.SIGTERM, _handle_shutdown)
    prev_sigint = signal.signal(signal.SIGINT, _handle_shutdown)
    try:
        print(json.dumps(daemon_payload, ensure_ascii=False), flush=True)
        while not stop_event.is_set():
            stop_event.wait(timeout=1.0)
    finally:
        signal.signal(signal.SIGTERM, prev_sigterm)
        signal.signal(signal.SIGINT, prev_sigint)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        enabled_modules = _parse_modules_arg(args.modules)
    except McpGatewayError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    if args.healthcheck:
        try:
            ok, payload = _healthcheck_payload(enabled_modules)
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            print(json.dumps({"ok": False, "status": "UNHEALTHY", "error": str(exc)}, ensure_ascii=False))
            return 1
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if ok else 1

    if args.daemon:
        return _run_daemon(enabled_modules)

    try:
        gw = NarrowMcpGateway(enabled_modules=enabled_modules)
    except McpGatewayError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    if args.list_tools_json:
        print(json.dumps(_list_tools_payload(gw), ensure_ascii=False, indent=2))
        return 0

    server = build_fastmcp_server(gw, name=args.name)
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
