"""财务确定性算子引擎：四层贡献毛利瀑布、促销叠加防亏损模拟、双渠道回款对账。"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from itertools import combinations
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry

DEFAULT_CM3_FLOOR_PCT = Decimal("28.0")
_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")
_HUNDRED = Decimal("100")
_MAX_ENUM_COUPONS = 4
_MAX_ENUM_AUTOS = 4


def _resolve_dynamic_cm3_floor_pct(
    *,
    brand_pack: Any | None = None,
    cm3_floor: Any | None = None,
    tenant_id: str | None = None,
    store_id: str | None = None,
    explicit_floor_supplied: bool = False,
) -> Decimal | None:
    """Resolve CM3 floor percentage from explicit cm3_floor, BrandPack, or (tenant_id, store_id)."""
    if cm3_floor is not None:
        dec = _parse_decimal(cm3_floor, "cm3_floor")
        if Decimal("0") < dec < Decimal("1"):
            return _pct(dec * _HUNDRED)
        if Decimal("0") <= dec <= _HUNDRED:
            return _pct(dec)
        raise ContractViolationError("cm3_floor must be in (0, 1) or [0, 100]")
    if brand_pack is not None:
        if isinstance(brand_pack, str):
            try:
                resolved = get_default_pack_registry().get_brand_pack(brand_pack)
            except KeyError as exc:
                raise ContractViolationError(f"Unknown brand_pack: {brand_pack!r}") from exc
            return _pct(resolved.cm3_floor_pct)
        floor_pct_attr = getattr(brand_pack, "cm3_floor_pct", None)
        if floor_pct_attr is not None:
            return _pct(_parse_decimal(floor_pct_attr, "brand_pack.cm3_floor_pct"))
        floor_attr = getattr(brand_pack, "cm3_floor", None)
        if floor_attr is not None:
            return _pct(_parse_decimal(floor_attr, "brand_pack.cm3_floor") * _HUNDRED)
        raise ContractViolationError("brand_pack must expose cm3_floor or cm3_floor_pct")
    if not explicit_floor_supplied and tenant_id and store_id:
        found = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
        if found is not None:
            return _pct(found[0].cm3_floor_pct)
    return None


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
            raise ValueError(f"{field_name} must be a valid finite decimal number") from exc
    else:
        raise ValueError(f"{field_name} must be numeric, got {type(value).__name__}")
    if not dec.is_finite():
        raise ValueError(f"{field_name} must be finite")
    return dec


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _pct(value: Decimal) -> Decimal:
    return value.quantize(_TENTH, rounding=ROUND_HALF_UP)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# 1. CM1 / CM2 / CM3 waterfall
# ---------------------------------------------------------------------------


class CmWaterfallInput(_StrictModel):
    """四层贡献毛利瀑布输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    period_label: str = Field(default="month", min_length=1)
    net_revenue: Decimal
    cogs: Decimal
    fulfillment_and_packaging_cost: Decimal
    payment_fee_cost: Decimal
    ad_spend_total: Decimal | None = None
    ad_channel_spends: dict[str, Decimal] = Field(default_factory=dict)
    cm3_floor_pct: Decimal = DEFAULT_CM3_FLOOR_PCT

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("net_revenue", mode="before")
    @classmethod
    def _val_revenue(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "net_revenue")
        if dec <= Decimal("0"):
            raise ValueError("net_revenue must be > 0")
        return dec

    @field_validator("cogs", "fulfillment_and_packaging_cost", "payment_fee_cost", mode="before")
    @classmethod
    def _val_non_neg_cost(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return dec

    @field_validator("ad_spend_total", mode="before")
    @classmethod
    def _val_ad_spend_total(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        dec = _parse_decimal(value, "ad_spend_total")
        if dec < Decimal("0"):
            raise ValueError("ad_spend_total must be >= 0")
        return dec

    @field_validator("ad_channel_spends", mode="before")
    @classmethod
    def _val_ad_channels(cls, value: Any) -> dict[str, Decimal]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("ad_channel_spends must be a mapping")
        parsed: dict[str, Decimal] = {}
        for key, item in value.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("ad_channel_spends keys must be non-blank strings")
            dec = _parse_decimal(item, f"ad_channel_spends.{key}")
            if dec < Decimal("0"):
                raise ValueError(f"ad_channel_spends.{key} must be >= 0")
            parsed[key.strip()] = _money(dec)
        return parsed

    @field_validator("cm3_floor_pct", mode="before")
    @classmethod
    def _val_floor(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "cm3_floor_pct")
        if dec < Decimal("0") or dec > _HUNDRED:
            raise ValueError("cm3_floor_pct must be between 0 and 100")
        return dec

    @model_validator(mode="after")
    def _reconcile_ad_spend(self) -> CmWaterfallInput:
        if self.ad_spend_total is None and not self.ad_channel_spends:
            raise ValueError("Either ad_spend_total or ad_channel_spends must be provided")
        if self.ad_spend_total is not None and self.ad_channel_spends:
            channel_sum = _money(sum(self.ad_channel_spends.values(), Decimal("0.00")))
            declared = _money(self.ad_spend_total)
            if abs(channel_sum - declared) > _CENT:
                raise ValueError(
                    f"ad_spend_total ({declared}) does not match sum of ad_channel_spends ({channel_sum})"
                )
        return self


class WaterfallRow(_StrictModel):
    """单层中文利润瀑布行。"""

    step_code: Literal["NET_REVENUE", "CM1", "CM2", "CM3"]
    plain_label: str = Field(min_length=1)
    amount: Decimal
    deduction_amount: Decimal
    deduction_label: str = Field(min_length=1)
    margin_pct: Decimal


class CmWaterfallResult(_StrictModel):
    """CM1/CM2/CM3 确定性瀑布核算结果。"""

    tenant_id: str
    store_id: str
    currency: str
    period_label: str
    net_revenue: Decimal
    cogs: Decimal
    fulfillment_and_packaging_cost: Decimal
    payment_fee_cost: Decimal
    ad_spend_total: Decimal
    cm1_amount: Decimal
    cm1_pct: Decimal
    cm2_amount: Decimal
    cm2_pct: Decimal
    cm3_amount: Decimal
    cm3_pct: Decimal
    cm3_floor_pct: Decimal
    is_above_floor: bool
    floor_gap_pct: Decimal
    ad_channel_breakdown: dict[str, Decimal]
    rows: tuple[WaterfallRow, ...]


def compute_cm_waterfall(
    raw_input: CmWaterfallInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    cm3_floor: Decimal | float | str | None = None,
) -> CmWaterfallResult:
    """计算 net_revenue → CM1 → CM2 → CM3 四层利润瀑布与底线差距。"""
    explicit_floor = (
        isinstance(raw_input, dict) and "cm3_floor_pct" in raw_input
    ) or isinstance(raw_input, CmWaterfallInput)
    data = validate_operator_input(CmWaterfallInput, raw_input)
    resolved_floor = _resolve_dynamic_cm3_floor_pct(
        brand_pack=brand_pack,
        cm3_floor=cm3_floor,
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        explicit_floor_supplied=explicit_floor,
    )
    if resolved_floor is not None:
        data = data.model_copy(update={"cm3_floor_pct": resolved_floor})
    net_rev = _money(data.net_revenue)
    cogs = _money(data.cogs)
    fulfillment = _money(data.fulfillment_and_packaging_cost)
    pay_fee = _money(data.payment_fee_cost)
    ad_total = (
        _money(data.ad_spend_total)
        if data.ad_spend_total is not None
        else _money(sum(data.ad_channel_spends.values(), Decimal("0.00")))
    )
    floor_pct = _pct(data.cm3_floor_pct)

    cm1 = _money(net_rev - cogs)
    cm2_deduction = _money(fulfillment + pay_fee)
    cm2 = _money(cm1 - cm2_deduction)
    cm3 = _money(cm2 - ad_total)

    cm1_pct = _pct(cm1 * _HUNDRED / net_rev)
    cm2_pct = _pct(cm2 * _HUNDRED / net_rev)
    cm3_pct = _pct(cm3 * _HUNDRED / net_rev)
    gap_pct = _pct(cm3_pct - floor_pct)

    rows = (
        WaterfallRow(
            step_code="NET_REVENUE",
            plain_label="净收入（扣除退款与税费后）",
            amount=net_rev,
            deduction_amount=Decimal("0.00"),
            deduction_label="起始口径",
            margin_pct=Decimal("100.0"),
        ),
        WaterfallRow(
            step_code="CM1",
            plain_label="商品毛利（扣除货品成本）",
            amount=cm1,
            deduction_amount=cogs,
            deduction_label="货品成本",
            margin_pct=cm1_pct,
        ),
        WaterfallRow(
            step_code="CM2",
            plain_label="履约后毛利（扣除物流包装与手续费）",
            amount=cm2,
            deduction_amount=cm2_deduction,
            deduction_label="物流包装与支付手续费",
            margin_pct=cm2_pct,
        ),
        WaterfallRow(
            step_code="CM3",
            plain_label="最终贡献利润（扣除广告投放）",
            amount=cm3,
            deduction_amount=ad_total,
            deduction_label="广告投放花费",
            margin_pct=cm3_pct,
        ),
    )

    return CmWaterfallResult(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        period_label=data.period_label,
        net_revenue=net_rev,
        cogs=cogs,
        fulfillment_and_packaging_cost=fulfillment,
        payment_fee_cost=pay_fee,
        ad_spend_total=ad_total,
        cm1_amount=cm1,
        cm1_pct=cm1_pct,
        cm2_amount=cm2,
        cm2_pct=cm2_pct,
        cm3_amount=cm3,
        cm3_pct=cm3_pct,
        cm3_floor_pct=floor_pct,
        is_above_floor=cm3_pct >= floor_pct,
        floor_gap_pct=gap_pct,
        ad_channel_breakdown=dict(data.ad_channel_spends),
        rows=rows,
    )


# ---------------------------------------------------------------------------
# 2. Promo stacking simulator
# ---------------------------------------------------------------------------


class DiscountRuleBase(_StrictModel):
    discount_type: Literal["PERCENT", "FIXED"]
    value: Decimal
    stackable: bool = True

    @field_validator("value", mode="before")
    @classmethod
    def _val_value(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "value")
        if dec <= Decimal("0"):
            raise ValueError("discount value must be > 0")
        return dec

    @model_validator(mode="after")
    def _val_percent_cap(self) -> DiscountRuleBase:
        if self.discount_type == "PERCENT" and self.value > _HUNDRED:
            raise ValueError("PERCENT discount value must be <= 100")
        return self


class CouponRule(DiscountRuleBase):
    """优惠码规则。"""

    code: str = Field(min_length=1)


class AutoDiscountRule(DiscountRuleBase):
    """自动满减/自动折扣规则。"""

    rule_id: str = Field(min_length=1)
    label: str = Field(min_length=1)


class FreeGiftRule(_StrictModel):
    """赠品规则（售价 $0，但携带真实货品与履约成本）。"""

    sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    unit_cogs: Decimal
    unit_fulfillment_cost: Decimal
    threshold_amount: Decimal = Decimal("0.00")

    @field_validator("unit_cogs", "unit_fulfillment_cost", "threshold_amount", mode="before")
    @classmethod
    def _val_non_neg(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return dec


class PromoStackingInput(_StrictModel):
    """促销叠加防亏损仿真输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    order_subtotal: Decimal
    order_cogs: Decimal
    order_fulfillment_cost: Decimal
    payment_fee_rate: Decimal = Decimal("0.029")
    payment_fee_fixed: Decimal = Decimal("0.30")
    cm3_floor_pct: Decimal = DEFAULT_CM3_FLOOR_PCT
    ad_cost_allocated: Decimal = Decimal("0.00")
    coupon_codes: list[CouponRule] = Field(default_factory=list)
    auto_discounts: list[AutoDiscountRule] = Field(default_factory=list)
    member_discount_pct: Decimal = Decimal("0.0")
    bundle_discount_amount: Decimal = Decimal("0.00")
    free_gifts: list[FreeGiftRule] = Field(default_factory=list)

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("order_subtotal", mode="before")
    @classmethod
    def _val_subtotal(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "order_subtotal")
        if dec <= Decimal("0"):
            raise ValueError("order_subtotal must be > 0")
        return dec

    @field_validator(
        "order_cogs",
        "order_fulfillment_cost",
        "payment_fee_fixed",
        "ad_cost_allocated",
        "bundle_discount_amount",
        mode="before",
    )
    @classmethod
    def _val_non_neg(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return dec

    @field_validator("payment_fee_rate", mode="before")
    @classmethod
    def _val_fee_rate(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "payment_fee_rate")
        if dec < Decimal("0") or dec >= Decimal("1"):
            raise ValueError("payment_fee_rate must be in [0, 1)")
        return dec

    @field_validator("member_discount_pct", "cm3_floor_pct", mode="before")
    @classmethod
    def _val_pct_range(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0") or dec > _HUNDRED:
            raise ValueError(f"{info.field_name} must be between 0 and 100")
        return dec

    @model_validator(mode="after")
    def _bound_rule_lists(self) -> PromoStackingInput:
        if len(self.coupon_codes) > _MAX_ENUM_COUPONS:
            raise ValueError(f"coupon_codes supports at most {_MAX_ENUM_COUPONS} rules per simulation")
        if len(self.auto_discounts) > _MAX_ENUM_AUTOS:
            raise ValueError(f"auto_discounts supports at most {_MAX_ENUM_AUTOS} rules per simulation")
        return self


class PromoCombinationScenario(_StrictModel):
    """单组促销叠加组合测算结果。"""

    combo_id: str
    applied_labels: tuple[str, ...]
    total_discount: Decimal
    final_payable: Decimal
    gift_cost_total: Decimal
    payment_fee: Decimal
    cm3_amount: Decimal
    cm3_pct: Decimal
    blocked: bool
    block_reasons: tuple[str, ...]


class PromoStackingResult(_StrictModel):
    """促销叠加枚举与底线阻断汇总。"""

    tenant_id: str
    store_id: str
    currency: str
    cm3_floor_pct: Decimal
    passed: bool
    combination_count: int
    blocked_count: int
    negative_payable_count: int
    cm3_breach_count: int
    block_codes: tuple[str, ...]
    worst_case: PromoCombinationScenario
    combinations: tuple[PromoCombinationScenario, ...]


def _rule_discount_amount(subtotal: Decimal, rule: DiscountRuleBase) -> Decimal:
    if rule.discount_type == "FIXED":
        return _money(rule.value)
    return _money(subtotal * rule.value / _HUNDRED)


def _valid_subsets(rules: list[Any]) -> list[tuple[Any, ...]]:
    subsets: list[tuple[Any, ...]] = [()]
    for size in range(1, len(rules) + 1):
        for combo in combinations(rules, size):
            if size == 1 or all(item.stackable for item in combo):
                subsets.append(combo)
    return subsets


def simulate_promo_stacking(
    raw_input: PromoStackingInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    cm3_floor: Decimal | float | str | None = None,
) -> PromoStackingResult:
    """枚举优惠码、自动折扣、会员折、捆绑立减与赠品组合，阻断负应付及破底线场景。"""
    explicit_floor = (
        isinstance(raw_input, dict) and "cm3_floor_pct" in raw_input
    ) or isinstance(raw_input, PromoStackingInput)
    data = validate_operator_input(PromoStackingInput, raw_input)
    resolved_floor = _resolve_dynamic_cm3_floor_pct(
        brand_pack=brand_pack,
        cm3_floor=cm3_floor,
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        explicit_floor_supplied=explicit_floor,
    )
    if resolved_floor is not None:
        data = data.model_copy(update={"cm3_floor_pct": resolved_floor})
    subtotal = _money(data.order_subtotal)
    base_cogs = _money(data.order_cogs)
    base_fulfill = _money(data.order_fulfillment_cost)
    ad_alloc = _money(data.ad_cost_allocated)
    floor_pct = _pct(data.cm3_floor_pct)

    coupon_subsets = _valid_subsets(list(data.coupon_codes))
    auto_subsets = _valid_subsets(list(data.auto_discounts))
    member_opts = (False, True) if data.member_discount_pct > Decimal("0") else (False,)
    bundle_opts = (False, True) if data.bundle_discount_amount > Decimal("0") else (False,)
    eligible_gifts = [g for g in data.free_gifts if subtotal >= _money(g.threshold_amount)]
    gift_opts = (False, True) if eligible_gifts else (False,)

    scenarios: list[PromoCombinationScenario] = []
    all_block_codes: set[str] = set()
    neg_count = 0
    cm3_breach_count = 0
    idx = 0

    for coupons in coupon_subsets:
        for autos in auto_subsets:
            for use_member in member_opts:
                for use_bundle in bundle_opts:
                    for use_gifts in gift_opts:
                        idx += 1
                        labels: list[str] = []
                        discount = Decimal("0.00")

                        if use_bundle:
                            bundle_amt = _money(data.bundle_discount_amount)
                            discount += bundle_amt
                            labels.append(f"捆绑立减-{bundle_amt:.2f}")
                        for auto in autos:
                            amt = _rule_discount_amount(subtotal, auto)
                            discount += amt
                            labels.append(f"自动折扣:{auto.rule_id}")
                        for coupon in coupons:
                            amt = _rule_discount_amount(subtotal, coupon)
                            discount += amt
                            labels.append(f"优惠码:{coupon.code}")
                        if use_member:
                            member_amt = _money(subtotal * data.member_discount_pct / _HUNDRED)
                            discount += member_amt
                            labels.append(f"会员折:{_pct(data.member_discount_pct):.1f}%")

                        gift_cogs = Decimal("0.00")
                        gift_fulfill = Decimal("0.00")
                        if use_gifts:
                            for gift in eligible_gifts:
                                gift_cogs += _money(gift.unit_cogs)
                                gift_fulfill += _money(gift.unit_fulfillment_cost)
                                labels.append(f"赠品:{gift.sku}")

                        total_discount = _money(discount)
                        final_payable = _money(subtotal - total_discount)
                        gift_cost_total = _money(gift_cogs + gift_fulfill)
                        pay_fee = (
                            _money(final_payable * data.payment_fee_rate + data.payment_fee_fixed)
                            if final_payable > Decimal("0.00")
                            else Decimal("0.00")
                        )
                        cm3_amount = _money(
                            final_payable
                            - base_cogs
                            - base_fulfill
                            - gift_cost_total
                            - pay_fee
                            - ad_alloc
                        )
                        cm3_pct = _pct(cm3_amount * _HUNDRED / subtotal)

                        reasons: list[str] = []
                        if final_payable < Decimal("0.00"):
                            reasons.append("NEGATIVE_PAYABLE")
                            neg_count += 1
                        if cm3_pct < floor_pct:
                            reasons.append("CM3_FLOOR_BREACH")
                            cm3_breach_count += 1
                        all_block_codes.update(reasons)

                        scenarios.append(
                            PromoCombinationScenario(
                                combo_id=f"COMBO-{idx:03d}",
                                applied_labels=tuple(labels) if labels else ("无优惠基准",),
                                total_discount=total_discount,
                                final_payable=final_payable,
                                gift_cost_total=gift_cost_total,
                                payment_fee=pay_fee,
                                cm3_amount=cm3_amount,
                                cm3_pct=cm3_pct,
                                blocked=bool(reasons),
                                block_reasons=tuple(reasons),
                            )
                        )

    worst_case = min(scenarios, key=lambda item: (item.final_payable, item.cm3_pct))
    blocked_count = sum(1 for item in scenarios if item.blocked)
    return PromoStackingResult(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        cm3_floor_pct=floor_pct,
        passed=blocked_count == 0,
        combination_count=len(scenarios),
        blocked_count=blocked_count,
        negative_payable_count=neg_count,
        cm3_breach_count=cm3_breach_count,
        block_codes=tuple(sorted(all_block_codes)),
        worst_case=worst_case,
        combinations=tuple(scenarios),
    )


# ---------------------------------------------------------------------------
# 3. Dual payment channel reconciliation
# ---------------------------------------------------------------------------


class DiscrepancyOrderItem(_StrictModel):
    """渠道差异订单明细（如在途退款 #ORD-98104 -$180.00）。"""

    order_id: str = Field(min_length=1)
    amount: Decimal
    reason: str = Field(min_length=1)
    status: Literal[
        "IN_TRANSIT_REFUND",
        "SETTLEMENT_HOLD",
        "CHARGEBACK_PENDING",
        "OTHER",
    ] = "IN_TRANSIT_REFUND"

    @field_validator("amount", mode="before")
    @classmethod
    def _val_amount(cls, value: Any) -> Decimal:
        return _money(_parse_decimal(value, "amount"))


class PaymentChannelInput(_StrictModel):
    """单一收款渠道对账输入。"""

    channel_name: str = Field(min_length=1)
    orders_captured: Decimal
    bank_settled: Decimal
    gateway_fee: Decimal = Decimal("0.00")
    in_transit_refunds: Decimal = Decimal("0.00")
    discrepancy_orders: list[DiscrepancyOrderItem] = Field(default_factory=list)

    @field_validator("orders_captured", "bank_settled", "gateway_fee", "in_transit_refunds", mode="before")
    @classmethod
    def _val_non_neg(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return _money(dec)


class PaymentReconciliationInput(_StrictModel):
    """双渠道/多渠道回款对账输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    period_label: str = Field(default="month", min_length=1)
    channels: list[PaymentChannelInput] = Field(min_length=1)

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()


class PaymentChannelReconciliation(_StrictModel):
    """单渠道回款差异与解释结果。"""

    channel_name: str
    orders_captured: Decimal
    bank_settled: Decimal
    gateway_fee: Decimal
    in_transit_refunds: Decimal
    variance: Decimal
    explained_timing_total: Decimal
    unexplained_variance: Decimal
    status: Literal["BALANCED", "EXPLAINED_TIMING_DIFF", "UNEXPLAINED_VARIANCE"]
    flags: tuple[str, ...]
    discrepancy_orders: tuple[DiscrepancyOrderItem, ...]


class PaymentReconciliationResult(_StrictModel):
    """跨渠道回款对账总结果。"""

    tenant_id: str
    store_id: str
    currency: str
    period_label: str
    channels: tuple[PaymentChannelReconciliation, ...]
    total_orders_captured: Decimal
    total_bank_settled: Decimal
    total_gateway_fee: Decimal
    total_in_transit_refunds: Decimal
    total_variance: Decimal
    total_unexplained_variance: Decimal
    reconciled: bool
    status: Literal["BALANCED", "EXPLAINED_TIMING_DIFF", "UNEXPLAINED_VARIANCE"]
    flagged_channels: tuple[str, ...]


def reconcile_dual_payments(
    raw_input: PaymentReconciliationInput | dict[str, Any],
) -> PaymentReconciliationResult:
    """逐渠道核对 orders_captured vs bank_settled + gateway_fee + in_transit_refunds 并定位未解释差额。"""
    data = validate_operator_input(PaymentReconciliationInput, raw_input)

    channel_results: list[PaymentChannelReconciliation] = []
    flagged: list[str] = []
    has_timing = False
    has_unexplained = False

    sum_captured = Decimal("0.00")
    sum_settled = Decimal("0.00")
    sum_fee = Decimal("0.00")
    sum_in_transit = Decimal("0.00")
    sum_variance = Decimal("0.00")
    sum_unexplained = Decimal("0.00")

    for ch in data.channels:
        variance = _money((ch.bank_settled + ch.gateway_fee) - ch.orders_captured)
        flags: list[str] = []
        if ch.discrepancy_orders:
            explained = _money(sum((item.amount for item in ch.discrepancy_orders), Decimal("0.00")))
            if ch.in_transit_refunds != Decimal("0.00") and ch.in_transit_refunds != abs(explained):
                flags.append("REFUND_SUMMARY_ORDER_MISMATCH")
        else:
            explained = _money(-ch.in_transit_refunds)

        effective_in_transit = (
            ch.in_transit_refunds if ch.in_transit_refunds != Decimal("0.00") else abs(explained)
        )
        unexplained = _money(variance - explained)

        if unexplained != Decimal("0.00"):
            flags.append("UNEXPLAINED_VARIANCE")
            status: Literal["BALANCED", "EXPLAINED_TIMING_DIFF", "UNEXPLAINED_VARIANCE"] = (
                "UNEXPLAINED_VARIANCE"
            )
            has_unexplained = True
            flagged.append(ch.channel_name)
        elif flags:
            status = "UNEXPLAINED_VARIANCE"
            has_unexplained = True
            flagged.append(ch.channel_name)
        elif variance == Decimal("0.00"):
            status = "BALANCED"
        else:
            status = "EXPLAINED_TIMING_DIFF"
            has_timing = True

        sum_captured += ch.orders_captured
        sum_settled += ch.bank_settled
        sum_fee += ch.gateway_fee
        sum_in_transit += effective_in_transit
        sum_variance += variance
        sum_unexplained += unexplained

        channel_results.append(
            PaymentChannelReconciliation(
                channel_name=ch.channel_name,
                orders_captured=ch.orders_captured,
                bank_settled=ch.bank_settled,
                gateway_fee=ch.gateway_fee,
                in_transit_refunds=_money(effective_in_transit),
                variance=variance,
                explained_timing_total=explained,
                unexplained_variance=unexplained,
                status=status,
                flags=tuple(flags),
                discrepancy_orders=tuple(ch.discrepancy_orders),
            )
        )

    if has_unexplained:
        overall_status: Literal["BALANCED", "EXPLAINED_TIMING_DIFF", "UNEXPLAINED_VARIANCE"] = (
            "UNEXPLAINED_VARIANCE"
        )
    elif has_timing:
        overall_status = "EXPLAINED_TIMING_DIFF"
    else:
        overall_status = "BALANCED"

    return PaymentReconciliationResult(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        period_label=data.period_label,
        channels=tuple(channel_results),
        total_orders_captured=_money(sum_captured),
        total_bank_settled=_money(sum_settled),
        total_gateway_fee=_money(sum_fee),
        total_in_transit_refunds=_money(sum_in_transit),
        total_variance=_money(sum_variance),
        total_unexplained_variance=_money(sum_unexplained),
        reconciled=not has_unexplained,
        status=overall_status,
        flagged_channels=tuple(flagged),
    )


class FullFinanceReconciliationInput(_StrictModel):
    """综合财务核算请求（瀑布 + 可选促销仿真 + 可选双渠道对账）。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    waterfall: CmWaterfallInput
    promo_stacking: PromoStackingInput | None = None
    reconciliation: PaymentReconciliationInput | None = None
