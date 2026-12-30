"""ABI-Shopify OS 窄口 MCP 协议网关包入口（严格 6 工具白名单 + 单向解耦）。"""

from .server import (
    ALLOWED_MCP_TOOLS,
    FORBIDDEN_MCP_TOOLS,
    McpAuditEvent,
    McpForbiddenToolError,
    McpGatewayError,
    McpIsolationError,
    NarrowMcpGateway,
    build_fastmcp_server,
)

__version__ = "2.0.0-alpha.2"
__all__ = [
    "ALLOWED_MCP_TOOLS",
    "FORBIDDEN_MCP_TOOLS",
    "McpAuditEvent",
    "McpForbiddenToolError",
    "McpGatewayError",
    "McpIsolationError",
    "NarrowMcpGateway",
    "__version__",
    "build_fastmcp_server",
]
