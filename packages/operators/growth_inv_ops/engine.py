"""增长、广告真实净利与库存联动确定性算子引擎。"""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry

DEFAULT_MARGIN_FLOOR_RATIO = 0.28
DEFAULT_P0_MARGIN_CUTOFF = 0.23
DEFAULT_P1_INVENTORY_DAYS_CUTOFF = 3.0
DEFAULT_P2_MARGIN_CUTOFF = 0.30
DEFAULT_P2_INVENTORY_DAYS_CUTOFF = 10.0


def _reject_bool_nonfinite_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be numeric, not bool")
    if not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field_name} must be finite")
    return result


def _reject_bool_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer, not bool or float")
    return value


def _fmt_usd(amount: float) -> str:
    return f"${round(amount):,.0f}"


def _fmt_pct(ratio: float) -> str:
    return f"{ratio * 100.0:.1f}%"


def _fmt_stock(stock_units: int, inventory_days: float) -> str:
    if stock_units <= 0:
        return "0 件"
    if inventory_days == int(inventory_days):
        return f"{int(inventory_days)} 天"
    return f"{inventory_days:.1f} 天"


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# 1) Ad Campaign Profit & Inventory Guardrail Evaluation
# ---------------------------------------------------------------------------


class AdCampaignInput(_StrictModel):
    """单个广告组 7 日消耗、真实净利率与库存可售输入契约。"""

    campaign_id: str = Field(min_length=1)
    channel: str = Field(min_length=1)
    campaign_name: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    spend_7d_usd: float = Field(ge=0.0)
    platform_roas: float = Field(ge=0.0)
    real_net_margin_ratio: float = Field(ge=-1.0, le=1.0)
    inventory_days: float = Field(ge=0.0)
    stock_units: int = Field(ge=0)
    monthly_impact_usd: float | None = Field(default=None, ge=0.0)

    @field_validator("spend_7d_usd", "platform_roas", "real_net_margin_ratio", "inventory_days", mode="before")
    @classmethod
    def _validate_numbers(cls, value: Any, info: Any) -> float:
        return _reject_bool_nonfinite_float(value, str(info.field_name))

    @field_validator("monthly_impact_usd", mode="before")
    @classmethod
    def _validate_optional_impact(cls, value: Any) -> float | None:
        if value is None:
            return None
        return _reject_bool_nonfinite_float(value, "monthly_impact_usd")

    @field_validator("stock_units", mode="before")
    @classmethod
    def _validate_stock_units(cls, value: Any) -> int:
        return _reject_bool_int(value, "stock_units")


class EvaluateAdCampaignsRequest(_StrictModel):
    """广告组批量真实利润与断货风险评估请求。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    campaigns: list[AdCampaignInput] = Field(min_length=1)
    margin_floor_ratio: float = Field(default=DEFAULT_MARGIN_FLOOR_RATIO, gt=0.0, le=1.0)
    p0_margin_cutoff: float = Field(default=DEFAULT_P0_MARGIN_CUTOFF, gt=0.0, le=1.0)
    p1_inventory_days_cutoff: float = Field(default=DEFAULT_P1_INVENTORY_DAYS_CUTOFF, gt=0.0)
    p2_margin_cutoff: float = Field(default=DEFAULT_P2_MARGIN_CUTOFF, gt=0.0, le=1.0)
    p2_inventory_days_cutoff: float = Field(default=DEFAULT_P2_INVENTORY_DAYS_CUTOFF, gt=0.0)

    @field_validator(
        "margin_floor_ratio",
        "p0_margin_cutoff",
        "p1_inventory_days_cutoff",
        "p2_margin_cutoff",
        "p2_inventory_days_cutoff",
        mode="before",
    )
    @classmethod
    def _validate_thresholds(cls, value: Any, info: Any) -> float:
        return _reject_bool_nonfinite_float(value, str(info.field_name))

    @model_validator(mode="after")
    def _validate_threshold_order(self) -> EvaluateAdCampaignsRequest:
        if self.p0_margin_cutoff >= self.margin_floor_ratio:
            raise ValueError("p0_margin_cutoff must be strictly less than margin_floor_ratio")
        if self.p2_margin_cutoff < self.margin_floor_ratio:
            raise ValueError("p2_margin_cutoff must be >= margin_floor_ratio")
        if self.p2_inventory_days_cutoff <= self.p1_inventory_days_cutoff:
            raise ValueError("p2_inventory_days_cutoff must exceed p1_inventory_days_cutoff")
        return self


class AdCampaignDecision(_StrictModel):
    """广告组确定性分级与动作建议输出。"""

    campaign_id: str
    channel: str
    campaign_name: str
    sku: str
    spend_7d_usd: float
    spend_7d_label: str
    platform_roas: float
    platform_roas_label: str
    real_net_margin_ratio: float
    real_net_margin_pct_label: str
    inventory_days: float
    stock_units: int
    stock_label: str
    tier: Literal["P0", "P1", "P2", "WATCH"]
    action_code: Literal["PAUSE", "CUT_30", "SCALE_UP", "HOLD"]
    action_label: str
    cta_label: str
    suggested_budget_delta_pct: float
    reason_plain: str
    estimated_monthly_impact_usd: float
    estimated_monthly_impact_label: str


class EvaluateAdCampaignsOutput(_StrictModel):
    """广告组批量评估聚合输出。"""

    tenant_id: str
    store_id: str
    margin_floor_ratio: float
    margin_floor_pct_label: str
    decisions: list[AdCampaignDecision]
    p0_count: int
    p1_count: int
    p2_count: int
    watch_count: int
    total_spend_7d_usd: float
    estimated_avoided_loss_usd: float


def _classify_campaign(
    campaign: AdCampaignInput,
    req: EvaluateAdCampaignsRequest,
) -> AdCampaignDecision:
    out_of_stock = campaign.stock_units <= 0 or campaign.inventory_days <= 0.0
    below_p0_margin = campaign.real_net_margin_ratio < req.p0_margin_cutoff
    low_stock = campaign.inventory_days < req.p1_inventory_days_cutoff
    below_floor = campaign.real_net_margin_ratio < req.margin_floor_ratio

    if out_of_stock or below_p0_margin:
        tier: Literal["P0", "P1", "P2", "WATCH"] = "P0"
        action_code: Literal["PAUSE", "CUT_30", "SCALE_UP", "HOLD"] = "PAUSE"
        action_label = "立即暂停"
        cta_label = "申请暂停"
        budget_delta = -100.0
        reasons: list[str] = []
        if out_of_stock:
            reasons.append("已断货仍在投放")
        if below_p0_margin:
            reasons.append(f"真实净利 {_fmt_pct(campaign.real_net_margin_ratio)} 跌破止损线 {_fmt_pct(req.p0_margin_cutoff)}")
        reason_plain = "，".join(reasons)
        monthly_impact = (
            campaign.monthly_impact_usd
            if campaign.monthly_impact_usd is not None
            else round(campaign.spend_7d_usd * 4.0, 2)
        )
        impact_label = f"预估每月少亏 {_fmt_usd(monthly_impact)}"
    elif low_stock or below_floor:
        tier = "P1"
        action_code = "CUT_30"
        action_label = "降预算 30%"
        cta_label = "申请降额"
        budget_delta = -30.0
        reasons = []
        if low_stock:
            reasons.append(f"库存仅够卖 {_fmt_stock(campaign.stock_units, campaign.inventory_days)}")
        if below_floor:
            reasons.append(f"真实净利 {_fmt_pct(campaign.real_net_margin_ratio)} 低于底线 {_fmt_pct(req.margin_floor_ratio)}")
        reason_plain = "，".join(reasons)
        monthly_impact = (
            campaign.monthly_impact_usd
            if campaign.monthly_impact_usd is not None
            else round(campaign.spend_7d_usd * 0.30 * 4.0, 2)
        )
        impact_label = f"预估每月省下 {_fmt_usd(monthly_impact)}"
    elif (
        campaign.real_net_margin_ratio >= req.p2_margin_cutoff
        and campaign.inventory_days >= req.p2_inventory_days_cutoff
    ):
        tier = "P2"
        action_code = "SCALE_UP"
        action_label = "适合加预算"
        cta_label = "申请放量"
        budget_delta = 20.0
        reason_plain = (
            f"真实净利 {_fmt_pct(campaign.real_net_margin_ratio)} 且库存充足（{_fmt_stock(campaign.stock_units, campaign.inventory_days)}）"
        )
        monthly_impact = (
            campaign.monthly_impact_usd
            if campaign.monthly_impact_usd is not None
            else round(campaign.spend_7d_usd * 0.20 * max(campaign.platform_roas, 1.0) * campaign.real_net_margin_ratio * 4.0, 2)
        )
        impact_label = f"预估每月多赚 {_fmt_usd(monthly_impact)}"
    else:
        tier = "WATCH"
        action_code = "HOLD"
        action_label = "保持观察"
        cta_label = "暂不调整"
        budget_delta = 0.0
        reason_plain = "真实净利与库存均处于平稳区间"
        monthly_impact = campaign.monthly_impact_usd or 0.0
        impact_label = "暂无需调额"

    return AdCampaignDecision(
        campaign_id=campaign.campaign_id,
        channel=campaign.channel,
        campaign_name=campaign.campaign_name,
        sku=campaign.sku,
        spend_7d_usd=round(campaign.spend_7d_usd, 2),
        spend_7d_label=_fmt_usd(campaign.spend_7d_usd),
        platform_roas=round(campaign.platform_roas, 2),
        platform_roas_label=f"{campaign.platform_roas:.2f}x",
        real_net_margin_ratio=round(campaign.real_net_margin_ratio, 4),
        real_net_margin_pct_label=_fmt_pct(campaign.real_net_margin_ratio),
        inventory_days=round(campaign.inventory_days, 1),
        stock_units=campaign.stock_units,
        stock_label=_fmt_stock(campaign.stock_units, campaign.inventory_days),
        tier=tier,
        action_code=action_code,
        action_label=action_label,
        cta_label=cta_label,
        suggested_budget_delta_pct=budget_delta,
        reason_plain=reason_plain,
        estimated_monthly_impact_usd=round(monthly_impact, 2),
        estimated_monthly_impact_label=impact_label,
    )


def _resolve_brand_floor_ratio(
    brand_pack: Any | None,
    tenant_id: str | None,
    store_id: str | None,
) -> float | None:
    if brand_pack is not None:
        if isinstance(brand_pack, str):
            try:
                resolved = get_default_pack_registry().get_brand_pack(brand_pack)
            except KeyError as exc:
                raise ContractViolationError(f"Unknown brand_pack: {brand_pack!r}") from exc
            return float(resolved.cm3_floor)
        floor_attr = getattr(brand_pack, "cm3_floor", None)
        if floor_attr is not None:
            return float(floor_attr)
        raise ContractViolationError("brand_pack must expose cm3_floor")
    if tenant_id and store_id:
        found = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
        if found is not None:
            return float(found[0].cm3_floor)
    return None


def evaluate_ad_campaigns(
    raw_request: EvaluateAdCampaignsRequest | dict[str, Any],
    *,
    brand_pack: Any | None = None,
) -> EvaluateAdCampaignsOutput:
    """按断货与真实净利底线对广告组执行确定性 P0/P1/P2/WATCH 分级。"""
    if isinstance(raw_request, dict):
        payload = dict(raw_request)
        explicit_floor = "margin_floor_ratio" in payload
        floor_ratio = _resolve_brand_floor_ratio(
            brand_pack,
            str(payload.get("tenant_id") or "") or None,
            str(payload.get("store_id") or "") or None,
        )
        if floor_ratio is not None and (brand_pack is not None or not explicit_floor):
            payload["margin_floor_ratio"] = floor_ratio
            if "p0_margin_cutoff" not in payload or brand_pack is not None:
                payload["p0_margin_cutoff"] = round(max(0.01, floor_ratio - 0.05), 4)
            if "p2_margin_cutoff" not in payload or brand_pack is not None:
                payload["p2_margin_cutoff"] = round(min(0.99, floor_ratio + 0.02), 4)
        req = validate_operator_input(EvaluateAdCampaignsRequest, payload)
    else:
        req = validate_operator_input(EvaluateAdCampaignsRequest, raw_request)
        if brand_pack is not None:
            floor_ratio = _resolve_brand_floor_ratio(brand_pack, req.tenant_id, req.store_id)
            if floor_ratio is not None:
                req = validate_operator_input(
                    EvaluateAdCampaignsRequest,
                    {
                        **req.model_dump(),
                        "margin_floor_ratio": floor_ratio,
                        "p0_margin_cutoff": round(max(0.01, floor_ratio - 0.05), 4),
                        "p2_margin_cutoff": round(min(0.99, floor_ratio + 0.02), 4),
                    },
                )
    decisions = [_classify_campaign(item, req) for item in req.campaigns]
    tier_order = {"P0": 0, "P1": 1, "P2": 2, "WATCH": 3}
    decisions.sort(key=lambda d: (tier_order[d.tier], -d.spend_7d_usd, d.campaign_id))

    p0_count = sum(1 for d in decisions if d.tier == "P0")
    p1_count = sum(1 for d in decisions if d.tier == "P1")
    p2_count = sum(1 for d in decisions if d.tier == "P2")
    watch_count = sum(1 for d in decisions if d.tier == "WATCH")
    total_spend = round(sum(d.spend_7d_usd for d in decisions), 2)
    avoided_loss = round(
        sum(
            d.estimated_monthly_impact_usd
            for d in decisions
            if d.tier in ("P0", "P1")
        ),
        2,
    )

    return EvaluateAdCampaignsOutput(
        tenant_id=req.tenant_id,
        store_id=req.store_id,
        margin_floor_ratio=req.margin_floor_ratio,
        margin_floor_pct_label=_fmt_pct(req.margin_floor_ratio),
        decisions=decisions,
        p0_count=p0_count,
        p1_count=p1_count,
        p2_count=p2_count,
        watch_count=watch_count,
        total_spend_7d_usd=total_spend,
        estimated_avoided_loss_usd=avoided_loss,
    )


# ---------------------------------------------------------------------------
# 2) 5-Step Conversion Drop Funnel Localization
# ---------------------------------------------------------------------------


class FunnelStepInput(_StrictModel):
    """5 步转化漏斗单步指标输入契约。"""

    step_order: int = Field(ge=1, le=5)
    label: str = Field(min_length=1)
    metric_value_label: str = Field(min_length=1)
    delta_pct: float | None = None
    is_rate_absolute: bool = False
    note_plain: str = ""

    @field_validator("step_order", mode="before")
    @classmethod
    def _validate_order(cls, value: Any) -> int:
        return _reject_bool_int(value, "step_order")

    @field_validator("delta_pct", mode="before")
    @classmethod
    def _validate_delta(cls, value: Any) -> float | None:
        if value is None:
            return None
        return _reject_bool_nonfinite_float(value, "delta_pct")


class LocalizeConversionDropRequest(_StrictModel):
    """详情页转化下滑 5 步漏斗归因请求。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    period_label: str = Field(default="近 7 天", min_length=1)
    steps: list[FunnelStepInput] = Field(min_length=5, max_length=5)
    drop_threshold_pct: float = Field(default=-5.0, le=0.0)

    @field_validator("drop_threshold_pct", mode="before")
    @classmethod
    def _validate_drop_threshold(cls, value: Any) -> float:
        return _reject_bool_nonfinite_float(value, "drop_threshold_pct")

    @model_validator(mode="after")
    def _validate_unique_orders(self) -> LocalizeConversionDropRequest:
        orders = sorted(step.step_order for step in self.steps)
        if orders != [1, 2, 3, 4, 5]:
            raise ValueError("steps must contain unique step_order values 1, 2, 3, 4, 5")
        return self


class FunnelStepAttribution(_StrictModel):
    """5 步转化漏斗单步归因结果。"""

    step_order: int
    label: str
    metric_value_label: str
    display_line: str
    delta_pct: float | None
    is_sole_root_cause: bool
    tag_label: str
    note_plain: str


class LocalizeConversionDropOutput(_StrictModel):
    """转化下滑 5 步漏斗定位输出。"""

    tenant_id: str
    store_id: str
    sku: str
    product_name: str
    period_label: str
    steps: list[FunnelStepAttribution]
    sole_root_cause_step: FunnelStepAttribution | None
    summary_plain: str


def localize_conversion_drop(
    raw_request: LocalizeConversionDropRequest | dict[str, Any],
) -> LocalizeConversionDropOutput:
    """在 5 步成交漏斗中确定性隔离唯一主因环节。"""
    req = validate_operator_input(LocalizeConversionDropRequest, raw_request)
    ordered = sorted(req.steps, key=lambda item: item.step_order)
    severe = [
        item
        for item in ordered
        if item.delta_pct is not None and item.delta_pct <= req.drop_threshold_pct
    ]
    root_order: int | None = None
    if severe:
        worst = min(severe, key=lambda item: (item.delta_pct if item.delta_pct is not None else 0.0, item.step_order))
        root_order = worst.step_order

    attributed: list[FunnelStepAttribution] = []
    sole_root: FunnelStepAttribution | None = None
    for item in ordered:
        is_root = root_order is not None and item.step_order == root_order
        if is_root:
            tag = "唯一主因"
        elif item.delta_pct is not None and item.delta_pct < 0.0:
            tag = "轻度波动"
        else:
            tag = "健康正常"
        entry = FunnelStepAttribution(
            step_order=item.step_order,
            label=item.label,
            metric_value_label=item.metric_value_label,
            display_line=f"{item.step_order}. {item.label} {item.metric_value_label}",
            delta_pct=item.delta_pct,
            is_sole_root_cause=is_root,
            tag_label=tag,
            note_plain=item.note_plain,
        )
        attributed.append(entry)
        if is_root:
            sole_root = entry

    if sole_root is not None:
        summary_plain = (
            f"{req.product_name} {req.period_label}成交下滑唯一主因定位为"
            f"“{sole_root.label} {sole_root.metric_value_label}”，其余环节未见严重异常。"
        )
    else:
        summary_plain = f"{req.product_name} {req.period_label} 5 步漏斗均未触发下滑主因阈值。"

    return LocalizeConversionDropOutput(
        tenant_id=req.tenant_id,
        store_id=req.store_id,
        sku=req.sku,
        product_name=req.product_name,
        period_label=req.period_label,
        steps=attributed,
        sole_root_cause_step=sole_root,
        summary_plain=summary_plain,
    )


# ---------------------------------------------------------------------------
# 3) Operator Envelope Dispatch
# ---------------------------------------------------------------------------


class EvaluateAdCampaignsAction(EvaluateAdCampaignsRequest):
    action: Literal["evaluate_ad_campaigns"]


class LocalizeConversionDropAction(LocalizeConversionDropRequest):
    action: Literal["localize_conversion_drop"]


GrowthInvAction = Annotated[
    EvaluateAdCampaignsAction | LocalizeConversionDropAction,
    Field(discriminator="action"),
]


class GrowthInvActionEnvelope(_StrictModel):
    request: GrowthInvAction


__all__ = [
    "AdCampaignDecision",
    "AdCampaignInput",
    "DEFAULT_MARGIN_FLOOR_RATIO",
    "DEFAULT_P0_MARGIN_CUTOFF",
    "DEFAULT_P1_INVENTORY_DAYS_CUTOFF",
    "DEFAULT_P2_INVENTORY_DAYS_CUTOFF",
    "DEFAULT_P2_MARGIN_CUTOFF",
    "EvaluateAdCampaignsAction",
    "EvaluateAdCampaignsOutput",
    "EvaluateAdCampaignsRequest",
    "FunnelStepAttribution",
    "FunnelStepInput",
    "GrowthInvActionEnvelope",
    "LocalizeConversionDropAction",
    "LocalizeConversionDropOutput",
    "LocalizeConversionDropRequest",
    "evaluate_ad_campaigns",
    "localize_conversion_drop",
]
