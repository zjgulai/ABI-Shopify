"""ABI-Shopify OS 确定性领域算子包入口。"""

from .base import (
    DeterministicOperator,
    OperatorContext,
    OperatorDescriptor,
    OperatorResult,
)

OPERATOR_DOMAINS = (
    "finance_ops",
    "refine_ops",
    "compliance_ops",
    "visual_theme_ops",
    "growth_inv_ops",
    "voc_audit_ops",
)

__all__ = [
    "OPERATOR_DOMAINS",
    "DeterministicOperator",
    "OperatorContext",
    "OperatorDescriptor",
    "OperatorResult",
]
