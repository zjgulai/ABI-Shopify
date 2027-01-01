"""达人/KOL 真实全口径单位经济与阶梯佣金核算确定性算子（m05/m07）。"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry

DEFAULT_NEUTRAL_CM3_FLOOR_PCT = Decimal("30.0")
_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")
_HUNDRED = Decimal("100")

CreatorVerdict = Literal["SCALE", "RENEGOTIATE", "STOP"]

_VERDICT_LABELS: dict[CreatorVerdict, str] = {
    "SCALE": "扩量续签",
    "RENEGOTIATE": "改纯佣重谈",
    "STOP": "立即止损",
}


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


def _pct(value: Decimal) -> Decimal:
    return value.quantize(_TENTH, rounding=ROUND_HALF_UP)


def _resolve_cm3_floor_pct(
    *,
    brand_pack: Any | None,
    explicit_floor_pct: Decimal | None,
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
    if explicit_floor_pct is not None:
        return _pct(explicit_floor_pct)
    found = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
    if found is not None:
        return _pct(found[0].cm3_floor_pct)
    return DEFAULT_NEUTRAL_CM3_FLOOR_PCT


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class CommissionTierSpec(_StrictModel):
    """阶梯佣金档位定义（左闭右开超额累进区间）。"""

    min_net_revenue: Decimal
    max_net_revenue: Decimal | None = None
    rate: Decimal

    @field_validator("min_net_revenue", mode="before")
    @classmethod
    def _val_min_rev(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "min_net_revenue")
        if dec < Decimal("0"):
            raise ValueError("min_net_revenue must be >= 0")
        return _money(dec)

    @field_validator("max_net_revenue", mode="before")
    @classmethod
    def _val_max_rev(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        dec = _parse_decimal(value, "max_net_revenue")
        if dec <= Decimal("0"):
            raise ValueError("max_net_revenue must be > 0 when provided")
        return _money(dec)

    @field_validator("rate", mode="before")
    @classmethod
    def _val_rate(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "rate")
        if dec < Decimal("0") or dec > Decimal("1"):
            raise ValueError("rate must be in [0, 1]")
        return dec

    @model_validator(mode="after")
    def _val_bounds(self) -> CommissionTierSpec:
        if self.max_net_revenue is not None and self.max_net_revenue <= self.min_net_revenue:
            raise ValueError("max_net_revenue must be strictly greater than min_net_revenue")
        return self


class CreatorCampaignInput(_StrictModel):
    """单个达人合作周期的全口径营收、退款、寄样、坑位费与阶梯佣金输入。"""

    creator_id: str = Field(min_length=1)
    creator_handle: str = Field(min_length=1)
    channel: str = Field(min_length=1)
    attributed_gross_revenue: Decimal
    refunded_revenue: Decimal
    product_cogs: Decimal
    fulfillment_shipping_cost: Decimal
    seeding_product_cogs: Decimal
    seeding_shipping_cost: Decimal
    flat_retainer_fee: Decimal
    commission_tiers: tuple[CommissionTierSpec, ...] = ()
    commission_clawback_on_refund: bool = True

    @field_validator(
        "attributed_gross_revenue",
        "refunded_revenue",
        "product_cogs",
        "fulfillment_shipping_cost",
        "seeding_product_cogs",
        "seeding_shipping_cost",
        "flat_retainer_fee",
        mode="before",
    )
    @classmethod
    def _val_non_neg(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, str(info.field_name))
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return _money(dec)

    @model_validator(mode="after")
    def _val_refund_and_tiers(self) -> CreatorCampaignInput:
        if self.refunded_revenue > self.attributed_gross_revenue:
            raise ValueError("refunded_revenue cannot exceed attributed_gross_revenue")
        ordered = sorted(self.commission_tiers, key=lambda t: t.min_net_revenue)
        for prev, curr in zip(ordered, ordered[1:]):
            if prev.max_net_revenue is None or prev.max_net_revenue > curr.min_net_revenue:
                raise ValueError("commission_tiers ranges must not overlap")
        return self


class CreatorUnitEconomicsRow(_StrictModel):
    """单个达人全口径真实单位经济与续签/止损结论。"""

    creator_id: str
    creator_handle: str
    channel: str
    attributed_gross_revenue: Decimal
    refunded_revenue: Decimal
    net_settled_revenue: Decimal
    commission_base_revenue: Decimal
    effective_commission: Decimal
    seeding_total_cost: Decimal
    flat_retainer_fee: Decimal
    product_cogs: Decimal
    fulfillment_shipping_cost: Decimal
    total_all_in_cost: Decimal
    true_net_contribution: Decimal
    true_net_margin_pct: Decimal
    cm3_floor_pct: Decimal
    margin_gap_vs_floor_pct: Decimal
    verdict: CreatorVerdict
    verdict_label_plain: str
    reason_plain: str


class CreatorEconomicsAuditInput(_StrictModel):
    """达人组合全口径单位经济批量核算请求。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    creators: tuple[CreatorCampaignInput, ...] = Field(min_length=1)
    cm3_floor_pct: Decimal | None = None

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("cm3_floor_pct", mode="before")
    @classmethod
    def _val_floor(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        dec = _parse_decimal(value, "cm3_floor_pct")
        if dec < Decimal("0") or dec > _HUNDRED:
            raise ValueError("cm3_floor_pct must be between 0 and 100")
        return _pct(dec)


class CreatorEconomicsAuditOutput(_StrictModel):
    """达人组合真实盈亏核算汇总。"""

    tenant_id: str
    store_id: str
    currency: str
    cm3_floor_pct: Decimal
    total_creators: int
    scale_count: int
    renegotiate_count: int
    stop_count: int
    total_net_settled_revenue: Decimal
    total_all_in_cost: Decimal
    total_true_net_contribution: Decimal
    portfolio_true_net_margin_pct: Decimal
    rows: tuple[CreatorUnitEconomicsRow, ...]
    summary_plain: str


def _compute_progressive_commission(
    base_revenue: Decimal,
    tiers: tuple[CommissionTierSpec, ...],
) -> Decimal:
    if base_revenue <= Decimal("0.00") or not tiers:
        return Decimal("0.00")
    ordered = sorted(tiers, key=lambda t: t.min_net_revenue)
    total_commission = Decimal("0.00")
    for tier in ordered:
        if base_revenue <= tier.min_net_revenue:
            break
        upper = base_revenue if tier.max_net_revenue is None else min(base_revenue, tier.max_net_revenue)
        slice_amt = upper - tier.min_net_revenue
        if slice_amt > Decimal("0.00"):
            total_commission += slice_amt * tier.rate
    return _money(total_commission)


def evaluate_creator_unit_economics(
    raw_input: CreatorEconomicsAuditInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
) -> CreatorEconomicsAuditOutput:
    """核算达人真实结算收入、阶梯佣金（含退款回扣）、全口径成本与真实净利，按动态品牌底线分级。"""
    data = validate_operator_input(CreatorEconomicsAuditInput, raw_input)
    floor_pct = _resolve_cm3_floor_pct(
        brand_pack=brand_pack,
        explicit_floor_pct=data.cm3_floor_pct,
        tenant_id=data.tenant_id,
        store_id=data.store_id,
    )

    rows: list[CreatorUnitEconomicsRow] = []
    for creator in data.creators:
        net_settled = _money(creator.attributed_gross_revenue - creator.refunded_revenue)
        comm_base = (
            net_settled if creator.commission_clawback_on_refund else creator.attributed_gross_revenue
        )
        effective_comm = _compute_progressive_commission(comm_base, creator.commission_tiers)
        seeding_total = _money(creator.seeding_product_cogs + creator.seeding_shipping_cost)
        all_in_cost = _money(
            creator.product_cogs
            + creator.fulfillment_shipping_cost
            + seeding_total
            + creator.flat_retainer_fee
            + effective_comm
        )
        contrib = _money(net_settled - all_in_cost)
        if net_settled > Decimal("0.00"):
            margin_pct = _pct(contrib * _HUNDRED / net_settled)
        else:
            margin_pct = Decimal("-100.0") if all_in_cost > Decimal("0.00") else Decimal("0.0")

        gap_pct = _pct(margin_pct - floor_pct)
        if contrib <= Decimal("0.00") or margin_pct <= Decimal("0.0"):
            verdict: CreatorVerdict = "STOP"
            reason_plain = (
                f"扣除寄样、坑位费与佣金后真实净贡献为 {data.currency} {contrib:.2f}（净利率 {margin_pct}%），已亏损建议立即止损。"
            )
        elif margin_pct >= floor_pct and contrib > Decimal("0.00"):
            verdict = "SCALE"
            reason_plain = (
                f"真实净利率 {margin_pct}% 达到底线 {floor_pct}%，净贡献 {data.currency} {contrib:.2f}，建议扩量续签。"
            )
        else:
            verdict = "RENEGOTIATE"
            reason_plain = (
                f"真实净利率 {margin_pct}% 为正但低于品牌底线 {floor_pct}%（差距 {gap_pct}%），建议取消固定坑位费改纯佣重谈。"
            )

        rows.append(
            CreatorUnitEconomicsRow(
                creator_id=creator.creator_id,
                creator_handle=creator.creator_handle,
                channel=creator.channel,
                attributed_gross_revenue=creator.attributed_gross_revenue,
                refunded_revenue=creator.refunded_revenue,
                net_settled_revenue=net_settled,
                commission_base_revenue=comm_base,
                effective_commission=effective_comm,
                seeding_total_cost=seeding_total,
                flat_retainer_fee=creator.flat_retainer_fee,
                product_cogs=creator.product_cogs,
                fulfillment_shipping_cost=creator.fulfillment_shipping_cost,
                total_all_in_cost=all_in_cost,
                true_net_contribution=contrib,
                true_net_margin_pct=margin_pct,
                cm3_floor_pct=floor_pct,
                margin_gap_vs_floor_pct=gap_pct,
                verdict=verdict,
                verdict_label_plain=_VERDICT_LABELS[verdict],
                reason_plain=reason_plain,
            )
        )

    verdict_rank = {"STOP": 0, "RENEGOTIATE": 1, "SCALE": 2}
    rows.sort(key=lambda r: (verdict_rank[r.verdict], r.true_net_contribution, r.creator_id))

    total_net = _money(sum((r.net_settled_revenue for r in rows), Decimal("0.00")))
    total_cost = _money(sum((r.total_all_in_cost for r in rows), Decimal("0.00")))
    total_contrib = _money(sum((r.true_net_contribution for r in rows), Decimal("0.00")))
    portfolio_margin = (
        _pct(total_contrib * _HUNDRED / total_net)
        if total_net > Decimal("0.00")
        else (Decimal("-100.0") if total_cost > Decimal("0.00") else Decimal("0.0"))
    )

    scale_count = sum(1 for r in rows if r.verdict == "SCALE")
    reneg_count = sum(1 for r in rows if r.verdict == "RENEGOTIATE")
    stop_count = sum(1 for r in rows if r.verdict == "STOP")

    summary_plain = (
        f"共核算 {len(rows)} 位达人（底线 {floor_pct}%）："
        f"{scale_count} 位可扩量续签、{reneg_count} 位需改纯佣重谈、{stop_count} 位建议立即止损；"
        f"组合真实净贡献 {data.currency} {total_contrib:.2f}（净利率 {portfolio_margin}%）。"
    )

    return CreatorEconomicsAuditOutput(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        cm3_floor_pct=floor_pct,
        total_creators=len(rows),
        scale_count=scale_count,
        renegotiate_count=reneg_count,
        stop_count=stop_count,
        total_net_settled_revenue=total_net,
        total_all_in_cost=total_cost,
        total_true_net_contribution=total_contrib,
        portfolio_true_net_margin_pct=portfolio_margin,
        rows=tuple(rows),
        summary_plain=summary_plain,
    )


__all__ = [
    "CommissionTierSpec",
    "CreatorCampaignInput",
    "CreatorEconomicsAuditInput",
    "CreatorEconomicsAuditOutput",
    "CreatorUnitEconomicsRow",
    "CreatorVerdict",
    "DEFAULT_NEUTRAL_CM3_FLOOR_PCT",
    "evaluate_creator_unit_economics",
]
