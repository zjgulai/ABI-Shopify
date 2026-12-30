"""ABI-Shopify OS 确定性领域算子包入口。"""

from .base import (
    ContractViolationError,
    DeterministicOperator,
    OperatorContext,
    OperatorDescriptor,
    OperatorResult,
    validate_operator_input,
)

OPERATOR_DOMAINS = (
    "finance_ops",
    "refine_ops",
    "compliance_ops",
    "visual_theme_ops",
    "growth_inv_ops",
    "voc_audit_ops",
    "strategy_media_ops",
)

__all__ = [
    "OPERATOR_DOMAINS",
    "ContractViolationError",
    "DeterministicOperator",
    "OperatorContext",
    "OperatorDescriptor",
    "OperatorResult",
    "validate_operator_input",
]
