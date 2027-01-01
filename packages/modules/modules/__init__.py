"""ABI-Shopify OS v2 Wave 9 14-node standard closed-loop module layer (m00-m92)."""

from __future__ import annotations

from .contracts import (
    AICallTrace,
    ALLOWED_TOOL_MODES,
    ComplianceRedlines,
    ContextInput,
    EvidenceGateDecision,
    EvidenceGateRequest,
    FORBIDDEN_MODULE_TOOLS,
    GoldenEvalCase,
    ModularContextInput,
    ModuleExecutionRuntime,
    ModuleSpec,
    ModuleToolOutput,
    ModuleToolSpec,
    ProposalToolOutput,
    SecurityPolicyError,
    build_tool_spec,
    enqueue_module_proposal,
    evaluate_rem_evidence_gate,
)
from .registry import (
    EXPECTED_MODULE_IDS,
    MODULE_IDS,
    MODULE_SPECS,
    ModuleRegistry,
    get_default_module_registry,
)
from .specs_wave10 import (
    WAVE10_CAPABILITIES_BY_MODULE,
    WAVE10_GOLDEN_CASES_BY_MODULE,
    WAVE10_TOOLS_BY_MODULE,
    attach_wave10_extensions,
)

__all__ = [
    "AICallTrace",
    "ALLOWED_TOOL_MODES",
    "ComplianceRedlines",
    "ContextInput",
    "EXPECTED_MODULE_IDS",
    "EvidenceGateDecision",
    "EvidenceGateRequest",
    "FORBIDDEN_MODULE_TOOLS",
    "GoldenEvalCase",
    "MODULE_IDS",
    "MODULE_SPECS",
    "ModularContextInput",
    "ModuleExecutionRuntime",
    "ModuleRegistry",
    "ModuleSpec",
    "ModuleToolOutput",
    "ModuleToolSpec",
    "ProposalToolOutput",
    "SecurityPolicyError",
    "WAVE10_CAPABILITIES_BY_MODULE",
    "WAVE10_GOLDEN_CASES_BY_MODULE",
    "WAVE10_TOOLS_BY_MODULE",
    "attach_wave10_extensions",
    "build_tool_spec",
    "enqueue_module_proposal",
    "evaluate_rem_evidence_gate",
    "get_default_module_registry",
]
