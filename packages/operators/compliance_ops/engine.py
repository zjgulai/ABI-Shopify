"""合规硬规则算子引擎：市场资质、医疗宣称、商标侵权、溯源反幻觉、128KB 与 4D 字段豁免。"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry

METAFIELD_MAX_BYTES = 131_072  # 128 KiB UTF-8 byte ceiling


def _load_default_profile() -> tuple[
    dict[str, tuple[str, ...]],
    tuple[str, ...],
    tuple[str, ...],
]:
    reg = get_default_pack_registry()
    vp = reg.get_vertical_pack("maternal-baby")
    trademarks: list[str] = []
    for bp in reg.list_brand_packs():
        if bp.vertical_id == vp.vertical_id:
            for brand in bp.competitor_trademarks:
                if brand not in trademarks:
                    trademarks.append(brand)
                parts = brand.split()
                if len(parts) == 2 and parts[1].lower() == "baby" and parts[0] not in trademarks:
                    trademarks.append(parts[0])
    return (
        dict(vp.compliance_profile.market_required_certs),
        tuple(vp.compliance_profile.required_specs),
        tuple(trademarks),
    )


MARKET_REQUIRED_CERTS, DEFAULT_REQUIRED_SPECS, DEFAULT_COMPETITOR_TRADEMARKS = (
    _load_default_profile()
)

_GENERIC_MEDICAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "clinically_proven_to_cure",
        re.compile(r"\bclinically\s+proven\s+to\s+cure\b", re.IGNORECASE),
    ),
    (
        "fda_approved_treatment",
        re.compile(r"\bfda[-\s]+approved\s+(?:treatment|cure|drug|therapy)\b", re.IGNORECASE),
    ),
    (
        "cure_medical_condition",
        re.compile(
            r"\bcure(?:s|d|ing)?\s+(?:infection|allergy|eczema|asthma|disease)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "diagnose_medical_condition",
        re.compile(r"\bdiagnos(?:e|es|ed|ing)\s+(?:disease|condition|infection)\b", re.IGNORECASE),
    ),
)


def _compile_forbidden_term(term: str) -> re.Pattern[str]:
    cleaned = term.strip()
    if re.search(r"[\u4e00-\u9fff]", cleaned):
        return re.compile(r"\s*".join(re.escape(p) for p in cleaned.split()))
    parts: list[str] = []
    for tok in cleaned.split():
        low = tok.lower()
        if low == "cure":
            parts.append(r"cure(?:s|d|ing)?")
        elif low == "prevent":
            parts.append(r"prevent(?:s|ed|ing)?")
        elif low == "treat":
            parts.append(r"treat(?:s|ed|ing)?")
        elif low == "kill":
            parts.append(r"kill(?:s|ed|ing)?")
        elif low == "treatment":
            parts.append(r"(?:treatment|cure|drug|therapy)")
        else:
            parts.append(re.escape(tok))
    expr = r"[-\s]+".join(parts)
    prefix = r"\b" if cleaned and cleaned[0].isalnum() else ""
    suffix = r"\b" if cleaned and cleaned[-1].isalnum() else ""
    return re.compile(f"{prefix}{expr}{suffix}", re.IGNORECASE)


def _build_claim_patterns(forbidden_terms: tuple[str, ...]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    compiled: list[tuple[str, re.Pattern[str]]] = [
        (term, _compile_forbidden_term(term))
        for term in forbidden_terms
        if term.strip()
    ]
    compiled.extend(_GENERIC_MEDICAL_PATTERNS)
    return tuple(compiled)


def _build_compat_prefix_re(prefixes: tuple[str, ...]) -> re.Pattern[str]:
    cleaned = [r"\s+".join(re.escape(w) for w in p.strip().split()) for p in prefixes if p.strip()]
    if not cleaned:
        cleaned = [r"compatible\s+with", r"fits", r"works\s+with"]
    return re.compile(rf"(?:{'|'.join(cleaned)})\s+(?:the\s+)?$", re.IGNORECASE)


_ALLOWED_COMPATIBILITY_PREFIX_RE = _build_compat_prefix_re(
    ("compatible with", "fits", "works with")
)

_EXPLICIT_TRADEMARK_CLAIM_BEFORE_RE = re.compile(
    r"\b(?:official|genuine|original|authentic|authorized|made\s+by|better\s+than|"
    r"stronger\s+than|beats|outperforms|replaces|identical\s+to|same\s+as|"
    r"dupe\s+for|knockoff\s+of|certified\s+by)\s+(?:the\s+)?$",
    re.IGNORECASE,
)

_EXPLICIT_TRADEMARK_CLAIM_AFTER_RE = re.compile(
    r"^[-\s]+(?:killer|replica|clone|equivalent|official|genuine|original|grade|quality)\b",
    re.IGNORECASE,
)


def _is_wildcard(value: str) -> bool:
    stripped = value.strip()
    return stripped == "*" or stripped.casefold() == "all"


def _ensure_aware_utc(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _parse_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be numeric, not bool")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field_name} must be a valid finite decimal number") from exc
    if not dec.is_finite():
        raise ValueError(f"{field_name} must be finite")
    return dec


def _values_equal_strict(left: Any, right: Any) -> bool:
    """严格值比较：区分 bool 与数字、区分字符串与数字、统一 Decimal 精确比较。"""
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float, Decimal)) and isinstance(right, (int, float, Decimal)):
        try:
            return Decimal(str(left)) == Decimal(str(right))
        except InvalidOperation:
            return False
    if isinstance(left, str) and isinstance(right, str):
        return left.strip() == right.strip()
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _values_equal_strict(a, b) for a, b in zip(left, right)
        )
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            _values_equal_strict(left[k], right[k]) for k in left
        )
    return bool(left == right)


def _is_missing_or_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False


def _metafield_utf8_byte_length(value: Any) -> int:
    if isinstance(value, str):
        return len(value.encode("utf-8"))
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractViolationError(f"Metafield value is not JSON-serializable: {exc}") from exc
    return len(encoded)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class CertificationRecord(_StrictModel):
    """商品目标市场合规资质记录。"""

    cert_type: str = Field(min_length=1)
    certificate_id: str = Field(min_length=1)
    expires_at: datetime
    market: str | None = None
    issuer: str | None = None

    @field_validator("cert_type")
    @classmethod
    def _normalize_cert_type(cls, value: str) -> str:
        return value.upper()

    @field_validator("market")
    @classmethod
    def _normalize_market(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value:
            raise ValueError("market must not be blank when provided")
        return value.upper()

    @field_validator("issuer")
    @classmethod
    def _validate_issuer(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("issuer must not be blank when provided")
        return value

    @field_validator("expires_at")
    @classmethod
    def _validate_expires_at(cls, value: datetime) -> datetime:
        return _ensure_aware_utc(value, "expires_at")


class MetafieldItem(_StrictModel):
    """Shopify JSON Metafield 条目。"""

    namespace: str = Field(min_length=1)
    key: str = Field(min_length=1)
    value: Any
    value_type: str = Field(default="json", min_length=1)

    @field_validator("value")
    @classmethod
    def _validate_json_serializable(cls, value: Any) -> Any:
        _metafield_utf8_byte_length(value)
        return value


class ScopedFieldException(_StrictModel):
    """4D 字段级有限期合规豁免规则（禁止通配符）。"""

    exception_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    entity_selector: dict[str, Any]
    rule_code: str = Field(min_length=1)
    target_field: str = Field(min_length=1)
    reason_code: str = Field(min_length=1)
    approved_by: str = Field(min_length=1)
    expires_at: datetime
    revoked_at: datetime | None = None

    @field_validator("entity_selector")
    @classmethod
    def _validate_selector(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("entity_selector must be non-empty")
        for key, item in value.items():
            if not isinstance(key, str) or not key.strip() or _is_wildcard(key):
                raise ValueError(f"Invalid entity_selector key: {key!r}")
            if isinstance(item, str) and (not item.strip() or _is_wildcard(item)):
                raise ValueError(f"Wildcard or blank entity_selector value for '{key}' is forbidden")
            if item is None:
                raise ValueError(f"entity_selector value for '{key}' must not be None")
        return value

    @field_validator("rule_code", "target_field")
    @classmethod
    def _forbid_wildcard(cls, value: str, info: Any) -> str:
        if _is_wildcard(value):
            raise ValueError(f"{info.field_name} cannot be wildcard '*' or 'all'")
        return value

    @field_validator("expires_at")
    @classmethod
    def _validate_expires_at(cls, value: datetime) -> datetime:
        return _ensure_aware_utc(value, "expires_at")

    @field_validator("revoked_at")
    @classmethod
    def _validate_revoked_at(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_aware_utc(value, "revoked_at")


class ComplianceProductInput(_StrictModel):
    """合规核验严格输入契约（禁止多余未知字段与静默猜测）。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    product_type: str = Field(min_length=1)
    title: str = Field(min_length=1)
    price: Decimal
    inventory_quantity: int
    target_markets: tuple[str, ...] = Field(min_length=1)
    certifications: list[CertificationRecord]
    specs: dict[str, Any]
    verified_spec_source: dict[str, Any]
    reference_time: datetime
    description: str = ""
    body_html: str | None = None
    entity_gid: str | None = None
    metafields: list[MetafieldItem] = Field(default_factory=list)
    required_specs: tuple[str, ...] = DEFAULT_REQUIRED_SPECS
    competitor_trademarks: tuple[str, ...] = DEFAULT_COMPETITOR_TRADEMARKS
    exceptions: list[ScopedFieldException] = Field(default_factory=list)

    @field_validator("price", mode="before")
    @classmethod
    def _validate_price(cls, value: Any) -> Decimal:
        return _parse_decimal(value, "price")

    @field_validator("inventory_quantity", mode="before")
    @classmethod
    def _validate_inventory_quantity(cls, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("inventory_quantity must be an integer (not bool or float)")
        return value

    @field_validator("target_markets")
    @classmethod
    def _normalize_markets(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        normalized: list[str] = []
        for market in value:
            cleaned = market.strip().upper()
            if not cleaned:
                raise ValueError("target_markets entries must not be blank")
            if cleaned not in normalized:
                normalized.append(cleaned)
        return tuple(normalized)

    @field_validator("required_specs")
    @classmethod
    def _validate_required_specs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned: list[str] = []
        for key in value:
            item = key.strip()
            if not item:
                raise ValueError("required_specs entries must not be blank")
            if item not in cleaned:
                cleaned.append(item)
        return tuple(cleaned)

    @field_validator("competitor_trademarks")
    @classmethod
    def _validate_trademarks(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned: list[str] = []
        for brand in value:
            item = brand.strip()
            if not item:
                raise ValueError("competitor_trademarks entries must not be blank")
            if item not in cleaned:
                cleaned.append(item)
        return tuple(cleaned)

    @field_validator("entity_gid")
    @classmethod
    def _validate_entity_gid(cls, value: str | None) -> str | None:
        if value is not None:
            if not value.startswith("gid://shopify/") or len(value) <= len("gid://shopify/"):
                raise ValueError("entity_gid must start with 'gid://shopify/'")
        return value

    @field_validator("reference_time")
    @classmethod
    def _validate_reference_time(cls, value: datetime) -> datetime:
        return _ensure_aware_utc(value, "reference_time")

    @model_validator(mode="after")
    def _validate_body_html_not_blank_only(self) -> ComplianceProductInput:
        if self.body_html is not None and not self.body_html.strip():
            raise ValueError("body_html must not be blank whitespace when provided")
        return self


class ComplianceViolation(_StrictModel):
    """单条确定性合规违例或已豁免违例记录。"""

    rule_code: str = Field(min_length=1)
    severity: Literal["BLOCKING", "WAIVED"]
    target_field: str = Field(min_length=1)
    message: str = Field(min_length=1)
    actual_value: Any = None
    expected_value: Any = None
    market: str | None = None
    matched_term: str | None = None
    exception_id: str | None = None


class ComplianceAuditOutput(_StrictModel):
    """合规审核确定性输出。"""

    tenant_id: str
    store_id: str
    sku: str
    passed: bool
    blocking_violations: list[ComplianceViolation]
    waived_violations: list[ComplianceViolation]
    checked_markets: tuple[str, ...]
    checked_specs: tuple[str, ...]
    metafield_byte_sizes: dict[str, int]
    reference_time: datetime


def resolve_field_exception(
    tenant_id: str,
    store_id: str,
    entity_attrs: dict[str, Any],
    rule_code: str,
    target_field: str,
    exceptions: list[ScopedFieldException],
    reference_time: datetime,
) -> ScopedFieldException | None:
    """严格 4D 字段级豁免匹配：(store_id, entity_selector, rule_code, target_field) + tenant_id + 未过期。"""
    if not tenant_id.strip() or not store_id.strip():
        raise ContractViolationError("tenant_id and store_id must be non-blank")
    if _is_wildcard(rule_code) or _is_wildcard(target_field):
        raise ContractViolationError("Wildcard rule_code or target_field is strictly prohibited")
    if not rule_code.strip() or not target_field.strip():
        raise ContractViolationError("rule_code and target_field must be non-blank")
    if not isinstance(entity_attrs, dict):
        raise ContractViolationError("entity_attrs must be a dict")
    if reference_time.tzinfo is None or reference_time.utcoffset() is None:
        raise ContractViolationError("reference_time must be timezone-aware")

    ref_utc = reference_time.astimezone(timezone.utc)
    validated_exceptions = [
        validate_operator_input(ScopedFieldException, exc) for exc in exceptions
    ]

    matches: list[ScopedFieldException] = []
    for exc in validated_exceptions:
        if exc.tenant_id != tenant_id or exc.store_id != store_id:
            continue
        if exc.rule_code != rule_code or exc.target_field != target_field:
            continue
        if exc.expires_at <= ref_utc:
            continue
        if exc.revoked_at is not None and exc.revoked_at <= ref_utc:
            continue
        if all(
            key in entity_attrs and _values_equal_strict(entity_attrs[key], expected)
            for key, expected in exc.entity_selector.items()
        ):
            matches.append(exc)

    if not matches:
        return None
    matches.sort(key=lambda item: item.exception_id)
    return matches[0]


def _scan_trademark_infringement(
    text: str,
    competitor_trademarks: tuple[str, ...],
    compat_prefix_re: re.Pattern[str] = _ALLOWED_COMPATIBILITY_PREFIX_RE,
) -> list[str]:
    """检测竞品商标作为宣称/来源/对比误用的片段（允许纯兼容性表述）。"""
    hits: list[str] = []
    for brand in competitor_trademarks:
        brand_re = re.compile(rf"(?<!\w){re.escape(brand)}(?!\w)", re.IGNORECASE)
        for match in brand_re.finditer(text):
            prefix = text[: match.start()]
            suffix = text[match.end() :]
            explicit_claim = bool(
                _EXPLICIT_TRADEMARK_CLAIM_BEFORE_RE.search(prefix)
                or _EXPLICIT_TRADEMARK_CLAIM_AFTER_RE.search(suffix)
            )
            neutral_compat = bool(compat_prefix_re.search(prefix))
            if explicit_claim or not neutral_compat:
                hits.append(match.group(0))
                break
    return hits


def _record_violation(
    *,
    product: ComplianceProductInput,
    entity_attrs: dict[str, Any],
    rule_code: str,
    target_field: str,
    message: str,
    actual_value: Any = None,
    expected_value: Any = None,
    market: str | None = None,
    matched_term: str | None = None,
    blocking: list[ComplianceViolation],
    waived: list[ComplianceViolation],
) -> None:
    matched_exc = resolve_field_exception(
        tenant_id=product.tenant_id,
        store_id=product.store_id,
        entity_attrs=entity_attrs,
        rule_code=rule_code,
        target_field=target_field,
        exceptions=product.exceptions,
        reference_time=product.reference_time,
    )
    if matched_exc is not None:
        waived.append(
            ComplianceViolation(
                rule_code=rule_code,
                severity="WAIVED",
                target_field=target_field,
                message=message,
                actual_value=actual_value,
                expected_value=expected_value,
                market=market,
                matched_term=matched_term,
                exception_id=matched_exc.exception_id,
            )
        )
    else:
        blocking.append(
            ComplianceViolation(
                rule_code=rule_code,
                severity="BLOCKING",
                target_field=target_field,
                message=message,
                actual_value=actual_value,
                expected_value=expected_value,
                market=market,
                matched_term=matched_term,
            )
        )


def _check_certifications(
    product: ComplianceProductInput,
    entity_attrs: dict[str, Any],
    blocking: list[ComplianceViolation],
    waived: list[ComplianceViolation],
    market_required_certs: dict[str, tuple[str, ...]] = MARKET_REQUIRED_CERTS,
) -> None:
    ref_utc = product.reference_time
    reported_expired_ids: set[tuple[str, str]] = set()

    for market in product.target_markets:
        for req_cert in market_required_certs.get(market, ()):
            matching = [
                cert
                for cert in product.certifications
                if cert.cert_type == req_cert and (cert.market is None or cert.market == market)
            ]
            target_field = f"certifications.{req_cert}"
            if not matching:
                _record_violation(
                    product=product,
                    entity_attrs=entity_attrs,
                    rule_code=f"CERT_{req_cert}_MISSING",
                    target_field=target_field,
                    message=f"Market '{market}' requires valid '{req_cert}' certification.",
                    expected_value=req_cert,
                    market=market,
                    blocking=blocking,
                    waived=waived,
                )
                continue
            valid = [cert for cert in matching if cert.expires_at > ref_utc]
            if not valid:
                latest = max(matching, key=lambda item: item.expires_at)
                reported_expired_ids.add((latest.cert_type, latest.certificate_id))
                _record_violation(
                    product=product,
                    entity_attrs=entity_attrs,
                    rule_code="CERT_EXPIRED",
                    target_field=target_field,
                    message=f"Certification '{req_cert}' ({latest.certificate_id}) expired at {latest.expires_at.isoformat()}.",
                    actual_value=latest.expires_at.isoformat(),
                    expected_value=f"> {ref_utc.isoformat()}",
                    market=market,
                    blocking=blocking,
                    waived=waived,
                )

    for cert in product.certifications:
        key = (cert.cert_type, cert.certificate_id)
        if cert.expires_at <= ref_utc and key not in reported_expired_ids:
            reported_expired_ids.add(key)
            _record_violation(
                product=product,
                entity_attrs=entity_attrs,
                rule_code="CERT_EXPIRED",
                target_field=f"certifications.{cert.cert_type}",
                message=f"Certification '{cert.cert_type}' ({cert.certificate_id}) expired at {cert.expires_at.isoformat()}.",
                actual_value=cert.expires_at.isoformat(),
                expected_value=f"> {ref_utc.isoformat()}",
                market=cert.market,
                blocking=blocking,
                waived=waived,
            )


def _check_claims(
    product: ComplianceProductInput,
    entity_attrs: dict[str, Any],
    blocking: list[ComplianceViolation],
    waived: list[ComplianceViolation],
    *,
    claim_patterns: tuple[tuple[str, re.Pattern[str]], ...],
    compat_prefix_re: re.Pattern[str] = _ALLOWED_COMPATIBILITY_PREFIX_RE,
) -> None:
    copy_fields: list[tuple[str, str]] = [("title", product.title)]
    if product.description:
        copy_fields.append(("description", product.description))
    if product.body_html:
        copy_fields.append(("body_html", product.body_html))

    for field_name, text in copy_fields:
        seen_terms: set[str] = set()
        for _pattern_id, pattern in claim_patterns:
            match = pattern.search(text)
            if match:
                matched_text = match.group(0)
                if matched_text.casefold() in seen_terms:
                    continue
                seen_terms.add(matched_text.casefold())
                _record_violation(
                    product=product,
                    entity_attrs=entity_attrs,
                    rule_code="MEDICAL_CLAIM_PROHIBITED",
                    target_field=field_name,
                    message=f"Prohibited medical or exaggerated claim detected in {field_name}: '{matched_text}'.",
                    actual_value=matched_text,
                    matched_term=matched_text,
                    blocking=blocking,
                    waived=waived,
                )
        for brand_hit in _scan_trademark_infringement(
            text,
            product.competitor_trademarks,
            compat_prefix_re=compat_prefix_re,
        ):
            _record_violation(
                product=product,
                entity_attrs=entity_attrs,
                rule_code="TRADEMARK_INFRINGEMENT_CLAIM",
                target_field=field_name,
                message=f"Potential competitor trademark misuse detected in {field_name}: '{brand_hit}'.",
                actual_value=brand_hit,
                matched_term=brand_hit,
                blocking=blocking,
                waived=waived,
            )


def _check_specs_provenance(
    product: ComplianceProductInput,
    entity_attrs: dict[str, Any],
    blocking: list[ComplianceViolation],
    waived: list[ComplianceViolation],
) -> None:
    for spec_key in product.required_specs:
        target_field = f"specs.{spec_key}"
        in_specs = spec_key in product.specs and not _is_missing_or_blank(product.specs[spec_key])
        in_source = (
            spec_key in product.verified_spec_source
            and not _is_missing_or_blank(product.verified_spec_source[spec_key])
        )
        if not in_specs:
            _record_violation(
                product=product,
                entity_attrs=entity_attrs,
                rule_code="SPEC_REQUIRED_MISSING",
                target_field=target_field,
                message=f"Required spec '{spec_key}' is missing or blank.",
                actual_value=product.specs.get(spec_key),
                expected_value="non-blank value matching verified_spec_source",
                blocking=blocking,
                waived=waived,
            )
            continue
        if not in_source:
            _record_violation(
                product=product,
                entity_attrs=entity_attrs,
                rule_code="SPEC_PROVENANCE_MISMATCH",
                target_field=target_field,
                message=f"Required spec '{spec_key}' has no verified provenance entry.",
                actual_value=product.specs[spec_key],
                expected_value="<missing in verified_spec_source>",
                blocking=blocking,
                waived=waived,
            )
            continue
        if not _values_equal_strict(product.specs[spec_key], product.verified_spec_source[spec_key]):
            _record_violation(
                product=product,
                entity_attrs=entity_attrs,
                rule_code="SPEC_PROVENANCE_MISMATCH",
                target_field=target_field,
                message=(
                    f"Spec '{spec_key}' value {product.specs[spec_key]!r} mismatches "
                    f"verified source {product.verified_spec_source[spec_key]!r}."
                ),
                actual_value=product.specs[spec_key],
                expected_value=product.verified_spec_source[spec_key],
                blocking=blocking,
                waived=waived,
            )

    # 额外检查非必填但同时出现在 specs 与 verified_spec_source 的字段，防幻觉篡改
    for spec_key in sorted(product.specs.keys()):
        if spec_key in product.required_specs:
            continue
        if spec_key in product.verified_spec_source and not _values_equal_strict(
            product.specs[spec_key], product.verified_spec_source[spec_key]
        ):
            _record_violation(
                product=product,
                entity_attrs=entity_attrs,
                rule_code="SPEC_PROVENANCE_MISMATCH",
                target_field=f"specs.{spec_key}",
                message=(
                    f"Spec '{spec_key}' value {product.specs[spec_key]!r} mismatches "
                    f"verified source {product.verified_spec_source[spec_key]!r}."
                ),
                actual_value=product.specs[spec_key],
                expected_value=product.verified_spec_source[spec_key],
                blocking=blocking,
                waived=waived,
            )


def _check_price_and_inventory(
    product: ComplianceProductInput,
    entity_attrs: dict[str, Any],
    blocking: list[ComplianceViolation],
    waived: list[ComplianceViolation],
) -> None:
    if product.price <= Decimal("0"):
        _record_violation(
            product=product,
            entity_attrs=entity_attrs,
            rule_code="PRICE_NON_POSITIVE",
            target_field="price",
            message=f"Product price must be > 0, got {product.price}.",
            actual_value=str(product.price),
            expected_value="> 0",
            blocking=blocking,
            waived=waived,
        )
    if product.inventory_quantity < 0:
        _record_violation(
            product=product,
            entity_attrs=entity_attrs,
            rule_code="INVENTORY_NEGATIVE",
            target_field="inventory_quantity",
            message=f"Inventory quantity cannot be negative, got {product.inventory_quantity}.",
            actual_value=product.inventory_quantity,
            expected_value=">= 0",
            blocking=blocking,
            waived=waived,
        )


def _check_metafields(
    product: ComplianceProductInput,
    entity_attrs: dict[str, Any],
    blocking: list[ComplianceViolation],
    waived: list[ComplianceViolation],
) -> dict[str, int]:
    byte_sizes: dict[str, int] = {}
    for item in product.metafields:
        full_key = f"{item.namespace}.{item.key}"
        byte_len = _metafield_utf8_byte_length(item.value)
        byte_sizes[full_key] = byte_len
        if byte_len > METAFIELD_MAX_BYTES:
            _record_violation(
                product=product,
                entity_attrs=entity_attrs,
                rule_code="METAFIELD_128KB_EXCEEDED",
                target_field=f"metafields.{full_key}",
                message=(
                    f"Metafield '{full_key}' UTF-8 size {byte_len} bytes exceeds "
                    f"Shopify ceiling {METAFIELD_MAX_BYTES} bytes."
                ),
                actual_value=byte_len,
                expected_value=f"<= {METAFIELD_MAX_BYTES}",
                blocking=blocking,
                waived=waived,
            )
    return byte_sizes


def _resolve_compliance_packs(
    *,
    vertical_pack: Any | None,
    brand_pack: Any | None,
    tenant_id: str,
    store_id: str,
) -> tuple[Any | None, Any]:
    reg = get_default_pack_registry()
    resolved_brand = brand_pack
    resolved_vertical = vertical_pack
    if isinstance(resolved_brand, str):
        try:
            resolved_brand = reg.get_brand_pack(resolved_brand)
        except KeyError as exc:
            raise ContractViolationError(f"Unknown brand_pack: {brand_pack!r}") from exc
    if isinstance(resolved_vertical, str):
        try:
            resolved_vertical = reg.get_vertical_pack(resolved_vertical)
        except KeyError as exc:
            raise ContractViolationError(f"Unknown vertical_pack: {vertical_pack!r}") from exc
    if resolved_brand is None and resolved_vertical is None:
        found = reg.resolve_by_tenant_store(tenant_id, store_id)
        if found is not None:
            resolved_brand, resolved_vertical, _ = found
    if resolved_vertical is None and resolved_brand is not None:
        resolved_vertical = reg.get_vertical_pack(resolved_brand.vertical_id)
    if resolved_vertical is None:
        resolved_vertical = reg.get_vertical_pack("maternal-baby")
    return resolved_brand, resolved_vertical


def audit_product_compliance(
    raw_input: ComplianceProductInput | dict[str, Any],
    *,
    vertical_pack: Any | None = None,
    brand_pack: Any | None = None,
) -> ComplianceAuditOutput:
    """执行跨行业商品确定性合规门禁审核（支持按 VerticalPack/BrandPack 动态注入规则）。"""
    explicit_specs = (
        isinstance(raw_input, dict) and "required_specs" in raw_input
    ) or isinstance(raw_input, ComplianceProductInput)
    explicit_trademarks = (
        isinstance(raw_input, dict) and "competitor_trademarks" in raw_input
    ) or isinstance(raw_input, ComplianceProductInput)

    product = validate_operator_input(ComplianceProductInput, raw_input)
    resolved_brand, resolved_vertical = _resolve_compliance_packs(
        vertical_pack=vertical_pack,
        brand_pack=brand_pack,
        tenant_id=product.tenant_id,
        store_id=product.store_id,
    )
    profile = resolved_vertical.compliance_profile

    updates: dict[str, Any] = {}
    if not explicit_specs or (vertical_pack is not None and not isinstance(raw_input, dict)):
        if not explicit_specs:
            updates["required_specs"] = tuple(profile.required_specs)
    if not explicit_trademarks and resolved_brand is not None:
        tm_list = list(resolved_brand.competitor_trademarks)
        for brand in list(tm_list):
            parts = brand.split()
            if len(parts) == 2 and parts[1].lower() == "baby" and parts[0] not in tm_list:
                tm_list.append(parts[0])
        if tm_list:
            updates["competitor_trademarks"] = tuple(tm_list)
    if updates:
        product = product.model_copy(update=updates)

    entity_attrs: dict[str, Any] = {
        "sku": product.sku,
        "product_type": product.product_type,
        "tenant_id": product.tenant_id,
        "store_id": product.store_id,
    }
    if product.entity_gid is not None:
        entity_attrs["entity_gid"] = product.entity_gid

    blocking: list[ComplianceViolation] = []
    waived: list[ComplianceViolation] = []

    claim_patterns = _build_claim_patterns(tuple(profile.forbidden_claim_terms))
    compat_prefix_re = _build_compat_prefix_re(tuple(profile.neutral_compatibility_prefixes))

    _check_certifications(
        product,
        entity_attrs,
        blocking,
        waived,
        market_required_certs=dict(profile.market_required_certs),
    )
    _check_claims(
        product,
        entity_attrs,
        blocking,
        waived,
        claim_patterns=claim_patterns,
        compat_prefix_re=compat_prefix_re,
    )
    _check_specs_provenance(product, entity_attrs, blocking, waived)
    _check_price_and_inventory(product, entity_attrs, blocking, waived)
    metafield_byte_sizes = _check_metafields(product, entity_attrs, blocking, waived)

    return ComplianceAuditOutput(
        tenant_id=product.tenant_id,
        store_id=product.store_id,
        sku=product.sku,
        passed=len(blocking) == 0,
        blocking_violations=blocking,
        waived_violations=waived,
        checked_markets=product.target_markets,
        checked_specs=product.required_specs,
        metafield_byte_sizes=metafield_byte_sizes,
        reference_time=product.reference_time,
    )
