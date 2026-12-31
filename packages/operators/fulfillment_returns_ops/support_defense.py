"""发货前地址纠错与拒付抗辩证据包确定性算子（m08/m09）。"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

if __package__ and "." in __package__:
    from ..base import validate_operator_input
else:
    from base import validate_operator_input

_CENT = Decimal("0.01")

AddressIssueCode = Literal[
    "MISSING_UNIT_OR_APT",
    "MISSING_STREET_NUMBER",
    "POSTAL_COUNTRY_STATE_MISMATCH",
    "OVERSIZE_PO_BOX_BLOCKED",
]
ChargebackStatus = Literal["READY_TO_SUBMIT", "INCOMPLETE_HOLD"]

_PO_BOX_RE = re.compile(r"\b(?:p\.?\s*o\.?\s*box|post\s+office\s+box|pob|pmb|apo|fpo|dpo)\b", re.IGNORECASE)
_UNIT_RE = re.compile(
    r"(?:#\s*[A-Za-z0-9-]+|\b(?:apt|apartment|unit|ste|suite|fl|floor|bldg|rm|room|lot|trlr)\b\.?\s*[A-Za-z0-9-]+)",
    re.IGNORECASE,
)
_MULTI_UNIT_HINT_RE = re.compile(r"\b(?:apartments?|tower|plaza|condo(?:minium)?|residences?|suites?)\b", re.IGNORECASE)
_US_ZIP_RE = re.compile(r"^(\d{5})(?:-\d{4})?$")
_CA_POSTAL_RE = re.compile(r"^([ABCEGHJ-NPRSTVXY])\d[ABCEGHJ-NPRSTV-Z][ -]?\d[ABCEGHJ-NPRSTV-Z]\d$")
_UK_POSTAL_RE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$")
_DE_FR_POSTAL_RE = re.compile(r"^\d{5}$")
_SE_POSTAL_RE = re.compile(r"^\d{3}\s?\d{2}$")
_AU_POSTAL_RE = re.compile(r"^\d{4}$")

_US_STATE_ZIP3_RANGES: dict[str, tuple[tuple[int, int], ...]] = {
    "AL": ((350, 369),), "AK": ((995, 999),), "AZ": ((850, 865),), "AR": ((716, 729),),
    "CA": ((900, 961),), "CO": ((800, 816),), "CT": ((60, 69),), "DE": ((197, 199),),
    "DC": ((200, 200), (202, 205), (569, 569)), "FL": ((320, 349),),
    "GA": ((300, 319), (398, 399)), "HI": ((967, 968),), "ID": ((832, 838),),
    "IL": ((600, 629),), "IN": ((460, 479),), "IA": ((500, 528),), "KS": ((660, 679),),
    "KY": ((400, 427),), "LA": ((700, 714),), "ME": ((39, 49),), "MD": ((206, 219),),
    "MA": ((10, 27), (55, 55)), "MI": ((480, 499),), "MN": ((550, 567),), "MS": ((386, 397),),
    "MO": ((630, 658),), "MT": ((590, 599),), "NE": ((680, 693),), "NV": ((889, 898),),
    "NH": ((30, 38),), "NJ": ((70, 89),), "NM": ((870, 884),),
    "NY": ((5, 5), (63, 63), (100, 149)), "NC": ((270, 289),), "ND": ((580, 588),),
    "OH": ((430, 459),), "OK": ((730, 749),), "OR": ((970, 979),), "PA": ((150, 196),),
    "PR": ((6, 9),), "RI": ((28, 29),), "SC": ((290, 299),), "SD": ((570, 577),),
    "TN": ((370, 385),), "TX": ((733, 733), (750, 799), (885, 885)), "UT": ((840, 847),),
    "VT": ((50, 59),), "VA": ((201, 201), (220, 246)), "WA": ((980, 994),),
    "WV": ((247, 268),), "WI": ((530, 549),), "WY": ((820, 831),),
}
_CA_PROVINCE_PREFIXES: dict[str, set[str]] = {
    "NL": {"A"}, "NS": {"B"}, "PE": {"C"}, "NB": {"E"}, "QC": {"G", "H", "J"},
    "ON": {"K", "L", "M", "N", "P"}, "MB": {"R"}, "SK": {"S"}, "AB": {"T"},
    "BC": {"V"}, "NT": {"X"}, "NU": {"X"}, "YT": {"Y"},
}
_FRAUD_REASON_HINTS = ("fraud", "unrecognized", "unauthorized", "盗刷", "欺诈")
_STRONG_MATCH_TOKENS = {"Y", "M", "MATCH", "PASS", "FULL_MATCH", "EXACT"}


def _parse_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be numeric, not bool")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, (int, float, str)):
        raw = value.strip() if isinstance(value, str) else value
        if raw == "":
            raise ValueError(f"{field_name} must not be blank")
        try:
            dec = Decimal(str(raw))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{field_name} must be a valid finite decimal") from exc
    else:
        raise ValueError(f"{field_name} must be numeric")
    if not dec.is_finite():
        raise ValueError(f"{field_name} must be finite")
    return dec


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _clean_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("optional evidence fields must be strings or None")
    stripped = value.strip()
    return stripped if stripped else None


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# 1) Pre-Shipment Address Risk Audit
# ---------------------------------------------------------------------------


class UnfulfilledAddressRecord(_StrictModel):
    """待发货订单收货地址记录。"""

    order_id: str = Field(min_length=1)
    recipient_name: str = Field(min_length=1)
    address1: str = Field(min_length=1)
    address2: str = ""
    city: str = Field(min_length=1)
    province_code: str = Field(min_length=1)
    postal_code: str = Field(min_length=1)
    country_code: str = Field(min_length=2, max_length=2)
    is_oversize_or_heavy: bool = False
    building_requires_unit: bool = False

    @field_validator("province_code", "postal_code", "country_code")
    @classmethod
    def _upper_codes(cls, value: str) -> str:
        return value.upper()


class AddressAuditInput(_StrictModel):
    """批量发货前地址异常扫描请求。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    addresses: tuple[UnfulfilledAddressRecord, ...] = Field(min_length=1)


class AddressRiskFinding(_StrictModel):
    """单笔地址风险发现、修正指引与挂起修正草案载荷。"""

    order_id: str
    recipient_name: str
    issue_codes: tuple[AddressIssueCode, ...]
    severity: Literal["BLOCKING", "WARNING"]
    original_address: str
    suggested_fix: str
    reason_plain: str
    propose_payload: dict[str, Any]


class AddressAuditOutput(_StrictModel):
    """待发货地址批量核验汇总输出。"""

    tenant_id: str
    store_id: str
    total_audited: int
    clean_count: int
    flagged_count: int
    findings: tuple[AddressRiskFinding, ...]
    propose_payloads: tuple[dict[str, Any], ...]
    summary_plain: str


def _postal_country_state_valid(rec: UnfulfilledAddressRecord) -> bool:
    country, province, postal = rec.country_code, rec.province_code, rec.postal_code
    if country == "US":
        m = _US_ZIP_RE.match(postal)
        ranges = _US_STATE_ZIP3_RANGES.get(province)
        if not m or ranges is None:
            return False
        prefix3 = int(m.group(1)[:3])
        return any(low <= prefix3 <= high for low, high in ranges)
    if country == "CA":
        m = _CA_POSTAL_RE.match(postal)
        allowed = _CA_PROVINCE_PREFIXES.get(province)
        return bool(m and allowed is not None and m.group(1) in allowed)
    if country in {"GB", "UK"}:
        return bool(_UK_POSTAL_RE.match(postal))
    if country in {"DE", "FR"}:
        return bool(_DE_FR_POSTAL_RE.match(postal))
    if country == "SE":
        return bool(_SE_POSTAL_RE.match(postal))
    if country == "AU":
        return bool(_AU_POSTAL_RE.match(postal))
    return len(postal) >= 3


def audit_unfulfilled_addresses(raw_input: AddressAuditInput | dict[str, Any]) -> AddressAuditOutput:
    """在打单发货前检出缺室号、缺门牌号、州邮编错配及大件寄往邮政信箱等退件高风险地址。"""
    data = validate_operator_input(AddressAuditInput, raw_input)
    findings: list[AddressRiskFinding] = []

    for rec in data.addresses:
        issues: list[AddressIssueCode] = []
        fixes: list[str] = []
        is_po_box = bool(_PO_BOX_RE.search(f"{rec.address1} {rec.address2}".strip()))

        if rec.is_oversize_or_heavy and is_po_box:
            issues.append("OVERSIZE_PO_BOX_BLOCKED")
            fixes.append("大件或重货无法派送邮政信箱，请联系买家更换真实街道门牌地址后再发货")
        if not is_po_box and not re.search(r"\d", rec.address1):
            issues.append("MISSING_STREET_NUMBER")
            fixes.append("街道行缺少门牌号，请向买家确认完整街道号码")
        has_unit = bool(rec.address2.strip()) or bool(_UNIT_RE.search(rec.address1))
        if (rec.building_requires_unit or bool(_MULTI_UNIT_HINT_RE.search(rec.address1))) and not has_unit:
            issues.append("MISSING_UNIT_OR_APT")
            fixes.append("公寓/写字楼地址缺少室号或楼层，请补充 Address 2 后再打单")
        if not _postal_country_state_valid(rec):
            issues.append("POSTAL_COUNTRY_STATE_MISMATCH")
            fixes.append(f"邮编 {rec.postal_code} 与国家/州省（{rec.country_code}-{rec.province_code}）不匹配，请核对修正")
        if not issues:
            continue

        orig = ", ".join(p for p in (rec.address1, rec.address2, rec.city, f"{rec.province_code} {rec.postal_code}", rec.country_code) if p)
        suggested_fix = "；".join(fixes) + "。"
        blocking_set = {"OVERSIZE_PO_BOX_BLOCKED", "POSTAL_COUNTRY_STATE_MISMATCH", "MISSING_STREET_NUMBER"}
        severity: Literal["BLOCKING", "WARNING"] = "BLOCKING" if any(c in blocking_set for c in issues) else "WARNING"
        reason_plain = f"订单 {rec.order_id}（{rec.recipient_name}）触发 {len(issues)} 项地址风险：{suggested_fix}"
        payload = {
            "action": "HOLD_AND_FIX_SHIPPING_ADDRESS",
            "order_id": rec.order_id,
            "recipient_name": rec.recipient_name,
            "issue_codes": list(issues),
            "original_address": orig,
            "suggested_fix": suggested_fix,
            "reason_plain": reason_plain,
        }
        findings.append(AddressRiskFinding(
            order_id=rec.order_id, recipient_name=rec.recipient_name,
            issue_codes=tuple(issues), severity=severity, original_address=orig,
            suggested_fix=suggested_fix, reason_plain=reason_plain, propose_payload=payload,
        ))

    total, flagged = len(data.addresses), len(findings)
    clean = total - flagged
    summary = (
        f"共扫描 {total} 笔待发货地址，拦截 {flagged} 笔高风险地址，{clean} 笔可正常打单。"
        if flagged else f"共扫描 {total} 笔待发货地址，全部完整匹配，可正常打单。"
    )
    return AddressAuditOutput(
        tenant_id=data.tenant_id, store_id=data.store_id,
        total_audited=total, clean_count=clean, flagged_count=flagged,
        findings=tuple(findings), propose_payloads=tuple(f.propose_payload for f in findings),
        summary_plain=summary,
    )


# ---------------------------------------------------------------------------
# 2) Anti-Fabrication Chargeback Defense Evidence Pack
# ---------------------------------------------------------------------------


class ChargebackDisputeInput(_StrictModel):
    """单笔拒付争议的实证抗辩材料输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    dispute_reason: str = Field(min_length=1)
    dispute_amount: Decimal
    avs_result: str | None = None
    cvv_result: str | None = None
    ip_country_matches_shipping: bool | None = None
    device_fingerprint_verified: bool | None = None
    carrier_tracking_number: str | None = None
    carrier_delivered_timestamp: str | None = None
    delivery_photo_or_weight_proof_ref: str | None = None
    checkout_policy_accepted_at: str | None = None
    support_interaction_logs: tuple[str, ...] = ()

    @field_validator("dispute_amount", mode="before")
    @classmethod
    def _val_amount(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "dispute_amount")
        if dec <= Decimal("0"):
            raise ValueError("dispute_amount must be > 0")
        return _money(dec)

    @field_validator(
        "avs_result", "cvv_result", "carrier_tracking_number",
        "carrier_delivered_timestamp", "delivery_photo_or_weight_proof_ref",
        "checkout_policy_accepted_at", mode="before",
    )
    @classmethod
    def _norm_opt_text(cls, value: Any) -> str | None:
        return _clean_optional_text(value)

    @field_validator("support_interaction_logs")
    @classmethod
    def _clean_logs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(item.strip() for item in value if item.strip())


class ChargebackDefensePackOutput(_StrictModel):
    """拒付抗辩证据包输出（缺失核心实证一律挂起，严禁编造证据）。"""

    tenant_id: str
    store_id: str
    order_id: str
    dispute_reason: str
    dispute_amount: Decimal
    status: ChargebackStatus
    win_readiness_score: int = Field(ge=0, le=100)
    missing_evidence_items: tuple[str, ...]
    collected_evidence: dict[str, Any]
    rebuttal_sections: tuple[str, ...]
    summary_plain: str


def build_chargeback_defense_pack(
    raw_input: ChargebackDisputeInput | dict[str, Any],
) -> ChargebackDefensePackOutput:
    """严格基于已核实原始证据组装拒付抗辩包；缺关键实证立即进入 INCOMPLETE_HOLD 绝不编造。"""
    data = validate_operator_input(ChargebackDisputeInput, raw_input)
    is_fraud = any(hint in data.dispute_reason.casefold() for hint in _FRAUD_REASON_HINTS)

    missing: list[str] = []
    for fname in ("carrier_tracking_number", "carrier_delivered_timestamp", "checkout_policy_accepted_at"):
        if getattr(data, fname) is None:
            missing.append(fname)
    if is_fraud:
        if data.avs_result is None:
            missing.append("avs_result")
        if data.ip_country_matches_shipping is None:
            missing.append("ip_country_matches_shipping")

    collected: dict[str, Any] = {}
    score = 0
    if data.carrier_tracking_number is not None:
        collected["carrier_tracking_number"] = data.carrier_tracking_number
        score += 20
    if data.carrier_delivered_timestamp is not None:
        collected["carrier_delivered_timestamp"] = data.carrier_delivered_timestamp
        score += 20
    if data.checkout_policy_accepted_at is not None:
        collected["checkout_policy_accepted_at"] = data.checkout_policy_accepted_at
        score += 15
    if data.delivery_photo_or_weight_proof_ref is not None:
        collected["delivery_photo_or_weight_proof_ref"] = data.delivery_photo_or_weight_proof_ref
        score += 12
    if data.avs_result is not None:
        collected["avs_result"] = data.avs_result
        score += 10 if data.avs_result.upper() in _STRONG_MATCH_TOKENS else 4
    if data.cvv_result is not None:
        collected["cvv_result"] = data.cvv_result
        score += 6 if data.cvv_result.upper() in _STRONG_MATCH_TOKENS else 2
    if data.ip_country_matches_shipping is not None:
        collected["ip_country_matches_shipping"] = data.ip_country_matches_shipping
        if data.ip_country_matches_shipping:
            score += 7
    if data.device_fingerprint_verified is not None:
        collected["device_fingerprint_verified"] = data.device_fingerprint_verified
        if data.device_fingerprint_verified:
            score += 5
    if data.support_interaction_logs:
        collected["support_interaction_logs"] = list(data.support_interaction_logs)
        score += 5

    sections: list[str] = []
    if missing:
        status: ChargebackStatus = "INCOMPLETE_HOLD"
        win_score = min(score, 65)
        sections.append(
            f"挂起说明：订单 {data.order_id} 缺少 {len(missing)} 项关键实证，系统严格禁止补造任何证据，请人工补齐后再提交抗辩。"
        )
        sections.append("待补齐实证项：" + "、".join(missing))
        summary = (
            f"订单 {data.order_id} 拒付证据包暂未就绪（就绪度 {win_score}/100），"
            f"缺少关键实证：{', '.join(missing)}，已挂起等待人工补齐。"
        )
    else:
        status = "READY_TO_SUBMIT"
        win_score = min(score, 100)
        sections.append(
            f"签收与轨迹证明：承运单号 {data.carrier_tracking_number}，妥投时间 {data.carrier_delivered_timestamp}。"
        )
        sections.append(f"结账条款确认记录：买家已于 {data.checkout_policy_accepted_at} 确认退换货及发货条款。")
        if data.delivery_photo_or_weight_proof_ref is not None:
            sections.append(f"附加妥投凭证：{data.delivery_photo_or_weight_proof_ref}。")
        if data.avs_result is not None or data.ip_country_matches_shipping is not None:
            sections.append(
                f"支付与收货核验：地址核验结果={data.avs_result or '未提供'}，"
                f"下单地与收货国家一致={data.ip_country_matches_shipping}。"
            )
        if data.support_interaction_logs:
            sections.append(f"客服沟通留痕：已附 {len(data.support_interaction_logs)} 条真实沟通记录。")
        summary = (
            f"订单 {data.order_id} 拒付抗辩证据包已就绪（就绪度 {win_score}/100），核心签收与核验材料齐全，可提交审核申诉。"
        )

    return ChargebackDefensePackOutput(
        tenant_id=data.tenant_id, store_id=data.store_id, order_id=data.order_id,
        dispute_reason=data.dispute_reason, dispute_amount=data.dispute_amount,
        status=status, win_readiness_score=win_score,
        missing_evidence_items=tuple(missing), collected_evidence=collected,
        rebuttal_sections=tuple(sections), summary_plain=summary,
    )


__all__ = [
    "AddressAuditInput", "AddressAuditOutput", "AddressIssueCode", "AddressRiskFinding",
    "ChargebackDefensePackOutput", "ChargebackDisputeInput", "ChargebackStatus",
    "UnfulfilledAddressRecord", "audit_unfulfilled_addresses", "build_chargeback_defense_pack",
]
