"""ABI-Shopify OS 14 域按需挂载窄口 MCP 协议网关（READ/PROPOSE 契约 + 单向解耦）。"""

from .server import (
    ALLOWED_MCP_TOOLS,
    FORBIDDEN_MCP_TOOLS,
    LEGACY_WAVE5_MCP_TOOLS,
    AuditOutcome,
    McpAuditEvent,
    McpForbiddenToolError,
    McpGatewayError,
    McpIsolationError,
    NarrowMcpGateway,
    SecurityPolicyError,
    build_fastmcp_server,
)

__version__ = "2.0.0-alpha.3"
__all__ = [
    "ALLOWED_MCP_TOOLS",
    "AuditOutcome",
    "FORBIDDEN_MCP_TOOLS",
    "LEGACY_WAVE5_MCP_TOOLS",
    "McpAuditEvent",
    "McpForbiddenToolError",
    "McpGatewayError",
    "McpIsolationError",
    "NarrowMcpGateway",
    "SecurityPolicyError",
    "__version__",
    "build_fastmcp_server",
]
