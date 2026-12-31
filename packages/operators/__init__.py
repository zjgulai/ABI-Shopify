"""ABI-Shopify OS 确定性领域算子包入口。"""

from .base import (
    ContractViolationError,
    DeterministicOperator,
    OperatorContext,
    OperatorDescriptor,
    OperatorResult,
    validate_operator_input,
)
from . import onboarding_ops, pack_registry
from .onboarding_ops import (
    OnboardingActivationPlan,
    OnboardingProfileInput,
    SmartOnboardingOperator,
    compute_onboarding_activation_plan,
)
from .pack_registry import (
    PackAffiliationError,
    PackRegistry,
    get_default_pack_registry,
)

OPERATOR_DOMAINS = (
    "finance_ops",
    "refine_ops",
    "compliance_ops",
    "visual_theme_ops",
    "growth_inv_ops",
    "voc_audit_ops",
    "strategy_media_ops",
    "pack_registry",
    "onboarding_ops",
)

__all__ = [
    "OPERATOR_DOMAINS",
    "ContractViolationError",
    "DeterministicOperator",
    "OnboardingActivationPlan",
    "OnboardingProfileInput",
    "OperatorContext",
    "OperatorDescriptor",
    "OperatorResult",
    "PackAffiliationError",
    "PackRegistry",
    "SmartOnboardingOperator",
    "compute_onboarding_activation_plan",
    "get_default_pack_registry",
    "onboarding_ops",
    "pack_registry",
    "validate_operator_input",
]
