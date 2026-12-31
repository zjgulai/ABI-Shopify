"""私密折扣码泄露与套利失血检测确定性算子（m05）。"""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry

DEFAULT_NEUTRAL_CM3_FLOOR_PCT = Decimal("30.0")
_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")
_SHARE_PREC = Decimal("0.0001")
_HUNDRED = Decimal("100")

DiscountScopeType = Literal[
    "VIP_ONLY",
    "KOL_EXCLUSIVE",
    "FIRST_ORDER",
    "INTERNAL_STAFF",
]
DiscountLeakClass = Literal[
    "NON_TARGET_SEGMENT_ABUSE",
    "VELOCITY_SPIKE_SCRAPED",
    "DISCOUNT_DEPTH_BREACH",
]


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


def _parse_strict_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer, not bool or float")
    return value


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _pct(value: Decimal) -> Decimal:
    return value.quantize(_TENTH, rounding=ROUND_HALF_UP)


def _resolve_cm3_floor_pct(
    brand_pack: Any | None,
    tenant_id: str,
    store_id: str,
) -> Decimal:
    if brand_pack is not None:
        if isinstance(brand_pack, str):
            try:
                resolved = get_default_pack_registry().get_brand_pack(brand_pack)
            except KeyError as exc:
                raise ContractViolationError(f"Unknown brand_pack: {brand_pack!r}") from exc
            return _pct(resolved.cm3_floor_pct)
        floor_pct = getattr(brand_pack, "cm3_floor_pct", None)
        if floor_pct is not None:
            return _pct(_parse_decimal(floor_pct, "brand_pack.cm3_floor_pct"))
        floor_ratio = getattr(brand_pack, "cm3_floor", None)
        if floor_ratio is not None:
            return _pct(_parse_decimal(floor_ratio, "brand_pack.cm3_floor") * _HUNDRED)
        raise ContractViolationError("brand_pack must expose cm3_floor or cm3_floor_pct")
    found = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
    if found is not None:
        return _pct(found[0].cm3_floor_pct)
    return DEFAULT_NEUTRAL_CM3_FLOOR_PCT


def _extract_day_bucket(hour_label: str) -> str:
    if len(hour_label) >= 10 and hour_label[4] == "-" and hour_label[7] == "-":
        return hour_label[:10]
    return "single_day"


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class DiscountCodePolicyInput(_StrictModel):
    """单个私密/受限折扣码的使用边界策略。"""

    code: str = Field(min_length=1)
    scope_type: DiscountScopeType
    expected_segment: str = Field(min_length=1)
    daily_usage_cap: int = Field(ge=1)
    max_discount_pct: Decimal

    @field_validator("daily_usage_cap", mode="before")
    @classmethod
    def _val_cap(cls, value: Any) -> int:
        return _parse_strict_int(value, "daily_usage_cap")

    @field_validator("max_discount_pct", mode="before")
    @classmethod
    def _val_max_pct(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "max_discount_pct")
        if dec < Decimal("0") or dec > _HUNDRED:
            raise ValueError("max_discount_pct must be between 0 and 100")
        return _pct(dec)


class DiscountRedemptionRecord(_StrictModel):
    """单笔折扣码核销流水记录。"""

    order_id: str = Field(min_length=1)
    code: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    is_new_customer: bool
    customer_segment: str = Field(min_length=1)
    order_subtotal: Decimal
    discount_amount: Decimal
    redeemed_at_hour: str = Field(min_length=1)

    @field_validator("order_subtotal", mode="before")
    @classmethod
    def _val_subtotal(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "order_subtotal")
        if dec <= Decimal("0"):
            raise ValueError("order_subtotal must be > 0")
        return _money(dec)

    @field_validator("discount_amount", mode="before")
    @classmethod
    def _val_discount(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "discount_amount")
        if dec < Decimal("0"):
            raise ValueError("discount_amount must be >= 0")
        return _money(dec)


class LeakedDiscountAuditInput(_StrictModel):
    """私密折扣码泄露审计批量输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    policies: tuple[DiscountCodePolicyInput, ...] = Field(min_length=1)
    redemptions: tuple[DiscountRedemptionRecord, ...] = ()
    non_target_share_threshold: Decimal = Decimal("0.20")

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("non_target_share_threshold", mode="before")
    @classmethod
    def _val_threshold(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "non_target_share_threshold")
        if dec < Decimal("0") or dec > Decimal("1"):
            raise ValueError("non_target_share_threshold must be in [0, 1]")
        return dec.quantize(_SHARE_PREC, rounding=ROUND_HALF_UP)

    @field_validator("policies")
    @classmethod
    def _val_unique_policies(
        cls,
        value: tuple[DiscountCodePolicyInput, ...],
    ) -> tuple[DiscountCodePolicyInput, ...]:
        seen: set[str] = set()
        for policy in value:
            key = policy.code.casefold()
            if key in seen:
                raise ValueError(f"Duplicate discount policy code: {policy.code}")
            seen.add(key)
        return value


class LeakedDiscountFinding(_StrictModel):
    """单枚泄露或越权折扣码的确定性失血报告与停用提案载荷。"""

    code: str
    scope_type: DiscountScopeType
    expected_segment: str
    leak_classes: tuple[DiscountLeakClass, ...]
    severity: Literal["CRITICAL", "HIGH", "MEDIUM"]
    total_redemptions: int
    non_target_redemptions: int
    non_target_share: Decimal
    non_target_share_pct: Decimal
    daily_usage_cap: int
    peak_daily_redemptions: int
    peak_hour: str | None
    peak_hour_redemptions: int
    max_discount_pct: Decimal
    observed_max_discount_pct: Decimal
    depth_breach_count: int
    estimated_profit_bleed: Decimal
    affected_order_ids: tuple[str, ...]
    reason_plain: str
    propose_payload: dict[str, Any]


class LeakedDiscountAuditOutput(_StrictModel):
    """私密折扣码泄露巡检聚合输出。"""

    tenant_id: str
    store_id: str
    currency: str
    cm3_floor_pct: Decimal
    audited_policy_count: int
    total_redemptions_scanned: int
    leaked_code_count: int
    total_profit_bleed: Decimal
    findings: tuple[LeakedDiscountFinding, ...]
    propose_payloads: tuple[dict[str, Any], ...]
    summary_plain: str


def _is_non_target(policy: DiscountCodePolicyInput, rec: DiscountRedemptionRecord) -> bool:
    if policy.scope_type == "FIRST_ORDER":
        return not rec.is_new_customer
    return rec.customer_segment.casefold() != policy.expected_segment.casefold()


def detect_leaked_discount_codes(
    raw_input: LeakedDiscountAuditInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
) -> LeakedDiscountAuditOutput:
    """检测非目标客群滥用、异常高频抓取与折扣深度击穿，输出精确失血额与待审停用载荷。"""
    data = validate_operator_input(LeakedDiscountAuditInput, raw_input)
    floor_pct = _resolve_cm3_floor_pct(brand_pack, data.tenant_id, data.store_id)

    grouped: dict[str, list[DiscountRedemptionRecord]] = defaultdict(list)
    for rec in data.redemptions:
        grouped[rec.code.casefold()].append(rec)

    findings: list[LeakedDiscountFinding] = []
    for policy in data.policies:
        recs = grouped.get(policy.code.casefold(), [])
        total = len(recs)
        if total == 0:
            continue

        hour_counts: dict[str, int] = defaultdict(int)
        day_seen: dict[str, int] = defaultdict(int)
        non_target_indices: set[int] = set()
        over_cap_indices: set[int] = set()
        depth_excess_by_idx: dict[int, Decimal] = {}
        observed_max_pct = Decimal("0.0")

        for idx, rec in enumerate(recs):
            hour_counts[rec.redeemed_at_hour] += 1
            day_key = _extract_day_bucket(rec.redeemed_at_hour)
            day_seen[day_key] += 1
            if day_seen[day_key] > policy.daily_usage_cap:
                over_cap_indices.add(idx)

            if _is_non_target(policy, rec):
                non_target_indices.add(idx)

            disc_pct = _pct(rec.discount_amount * _HUNDRED / rec.order_subtotal)
            if disc_pct > observed_max_pct:
                observed_max_pct = disc_pct

            allowed_disc = _money(rec.order_subtotal * policy.max_discount_pct / _HUNDRED)
            if rec.discount_amount > allowed_disc:
                depth_excess_by_idx[idx] = _money(rec.discount_amount - allowed_disc)

        non_target_count = len(non_target_indices)
        non_target_share = (Decimal(non_target_count) / Decimal(total)).quantize(
            _SHARE_PREC,
            rounding=ROUND_HALF_UP,
        )
        non_target_share_pct = _pct(non_target_share * _HUNDRED)
        peak_daily = max(day_seen.values())
        peak_hour, peak_hour_count = max(
            hour_counts.items(),
            key=lambda kv: (kv[1], kv[0]),
        )

        leak_classes: list[DiscountLeakClass] = []
        if non_target_count > 0 and non_target_share >= data.non_target_share_threshold:
            leak_classes.append("NON_TARGET_SEGMENT_ABUSE")
        if peak_daily > policy.daily_usage_cap:
            leak_classes.append("VELOCITY_SPIKE_SCRAPED")
        if depth_excess_by_idx:
            leak_classes.append("DISCOUNT_DEPTH_BREACH")

        if not leak_classes:
            continue

        bleed = Decimal("0.00")
        affected_orders: list[str] = []
        for idx, rec in enumerate(recs):
            rec_bleed = Decimal("0.00")
            if idx in non_target_indices and "NON_TARGET_SEGMENT_ABUSE" in leak_classes:
                rec_bleed = rec.discount_amount
            elif idx in over_cap_indices and "VELOCITY_SPIKE_SCRAPED" in leak_classes:
                rec_bleed = rec.discount_amount
            elif idx in depth_excess_by_idx:
                rec_bleed = depth_excess_by_idx[idx]
            if rec_bleed > Decimal("0.00"):
                bleed += rec_bleed
                affected_orders.append(rec.order_id)

        bleed = _money(bleed)
        if len(leak_classes) >= 2 or policy.scope_type == "INTERNAL_STAFF":
            severity: Literal["CRITICAL", "HIGH", "MEDIUM"] = "CRITICAL"
        elif "VELOCITY_SPIKE_SCRAPED" in leak_classes or "DISCOUNT_DEPTH_BREACH" in leak_classes:
            severity = "HIGH"
        else:
            severity = "MEDIUM"

        reasons: list[str] = []
        if "NON_TARGET_SEGMENT_ABUSE" in leak_classes:
            reasons.append(
                f"非目标客群核销 {non_target_count}/{total} 笔（占比 {non_target_share_pct}%）"
            )
        if "VELOCITY_SPIKE_SCRAPED" in leak_classes:
            reasons.append(
                f"单日峰值核销 {peak_daily} 次超过上限 {policy.daily_usage_cap} 次，疑似已被插件抓取扩散"
            )
        if "DISCOUNT_DEPTH_BREACH" in leak_classes:
            reasons.append(
                f"最高实扣折扣 {observed_max_pct}% 突破约定上限 {policy.max_discount_pct}%（{len(depth_excess_by_idx)} 笔）"
            )
        reason_plain = "；".join(reasons) + f"；预估利润失血 {data.currency} {bleed:.2f}。"

        propose_payload = {
            "action": "DISABLE_OR_RESTRICT_DISCOUNT_CODE",
            "code": policy.code,
            "scope_type": policy.scope_type,
            "leak_classes": list(leak_classes),
            "estimated_profit_bleed": str(bleed),
            "currency": data.currency,
            "affected_order_count": len(affected_orders),
            "reason_plain": reason_plain,
        }

        findings.append(
            LeakedDiscountFinding(
                code=policy.code,
                scope_type=policy.scope_type,
                expected_segment=policy.expected_segment,
                leak_classes=tuple(leak_classes),
                severity=severity,
                total_redemptions=total,
                non_target_redemptions=non_target_count,
                non_target_share=non_target_share,
                non_target_share_pct=non_target_share_pct,
                daily_usage_cap=policy.daily_usage_cap,
                peak_daily_redemptions=peak_daily,
                peak_hour=peak_hour,
                peak_hour_redemptions=peak_hour_count,
                max_discount_pct=policy.max_discount_pct,
                observed_max_discount_pct=observed_max_pct,
                depth_breach_count=len(depth_excess_by_idx),
                estimated_profit_bleed=bleed,
                affected_order_ids=tuple(affected_orders),
                reason_plain=reason_plain,
                propose_payload=propose_payload,
            )
        )

    findings.sort(key=lambda f: (-f.estimated_profit_bleed, f.code))
    total_bleed = _money(sum((f.estimated_profit_bleed for f in findings), Decimal("0.00")))
    if findings:
        summary_plain = (
            f"共核查 {len(data.policies)} 枚受限折扣码，检出 {len(findings)} 枚存在泄露或越权核销，"
            f"累计利润失血 {data.currency} {total_bleed:.2f}，已生成停用/收口待审草案。"
        )
    else:
        summary_plain = f"共核查 {len(data.policies)} 枚受限折扣码，未发现异常扩散或折扣深度越界。"

    return LeakedDiscountAuditOutput(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        cm3_floor_pct=floor_pct,
        audited_policy_count=len(data.policies),
        total_redemptions_scanned=len(data.redemptions),
        leaked_code_count=len(findings),
        total_profit_bleed=total_bleed,
        findings=tuple(findings),
        propose_payloads=tuple(f.propose_payload for f in findings),
        summary_plain=summary_plain,
    )


__all__ = [
    "DEFAULT_NEUTRAL_CM3_FLOOR_PCT",
    "DiscountCodePolicyInput",
    "DiscountLeakClass",
    "DiscountRedemptionRecord",
    "DiscountScopeType",
    "LeakedDiscountAuditInput",
    "LeakedDiscountAuditOutput",
    "LeakedDiscountFinding",
    "detect_leaked_discount_codes",
]
