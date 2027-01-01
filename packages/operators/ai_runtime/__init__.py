"""受控多模型推理运行时、母语文案质检与实验经验演进算子域。"""

from __future__ import annotations

from .evolution import (
    EmpiricalEntryRecord,
    distill_empirical_entry,
    distill_human_override_entry,
    evaluate_reverify_ab_and_distill,
    export_override_eval_cases,
    extract_avoid_terms_from_entries,
)
from .native_copy_guard import (
    NativeCopyCheckResult,
    NativeCopyIssue,
    inspect_native_copy,
)
from .providers import (
    DEFAULT_ALLOWED_EGRESS_HOSTS,
    AnthropicProvider,
    EgressBlockedError,
    GeminiProvider,
    HttpTransport,
    ModelCallRequest,
    ModelCallResponse,
    ModelProviderAdapter,
    OfflineDeterministicProvider,
    OfflineNetworkDisabledError,
    OpenAICompatibleProvider,
    load_egress_allowed_hosts,
)
from .runtime import (
    ControlledDraftRequest,
    ControlledDraftResult,
    ControlledInferenceRuntime,
    GuardrailVerdict,
    HumanOverrideStatus,
    RuntimeTraceRecord,
)

__all__ = [
    "AnthropicProvider",
    "ControlledDraftRequest",
    "ControlledDraftResult",
    "ControlledInferenceRuntime",
    "DEFAULT_ALLOWED_EGRESS_HOSTS",
    "EgressBlockedError",
    "EmpiricalEntryRecord",
    "GeminiProvider",
    "GuardrailVerdict",
    "HttpTransport",
    "HumanOverrideStatus",
    "ModelCallRequest",
    "ModelCallResponse",
    "ModelProviderAdapter",
    "NativeCopyCheckResult",
    "NativeCopyIssue",
    "OfflineDeterministicProvider",
    "OfflineNetworkDisabledError",
    "OpenAICompatibleProvider",
    "RuntimeTraceRecord",
    "distill_empirical_entry",
    "distill_human_override_entry",
    "evaluate_reverify_ab_and_distill",
    "export_override_eval_cases",
    "extract_avoid_terms_from_entries",
    "inspect_native_copy",
    "load_egress_allowed_hosts",
]
