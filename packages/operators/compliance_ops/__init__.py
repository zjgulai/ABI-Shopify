"""合规硬规则算子域。"""

from .engine import (
    DEFAULT_COMPETITOR_TRADEMARKS,
    DEFAULT_REQUIRED_SPECS,
    MARKET_REQUIRED_CERTS,
    METAFIELD_MAX_BYTES,
    CertificationRecord,
    ComplianceAuditOutput,
    ComplianceProductInput,
    ComplianceViolation,
    MetafieldItem,
    ScopedFieldException,
    audit_product_compliance,
    resolve_field_exception,
)
from .operator import ComplianceOpsOperator

__all__ = [
    "DEFAULT_COMPETITOR_TRADEMARKS",
    "DEFAULT_REQUIRED_SPECS",
    "MARKET_REQUIRED_CERTS",
    "METAFIELD_MAX_BYTES",
    "CertificationRecord",
    "ComplianceAuditOutput",
    "ComplianceOpsOperator",
    "ComplianceProductInput",
    "ComplianceViolation",
    "MetafieldItem",
    "ScopedFieldException",
    "audit_product_compliance",
    "resolve_field_exception",
]
