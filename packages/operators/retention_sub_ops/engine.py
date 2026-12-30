"""复购、订阅与母婴生命周期分群确定性算子引擎。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

if __package__ and "." in __package__:
    from ..base import validate_operator_input
else:
    from base import validate_operator_input

_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")
_HUNDRED = Decimal("100")


def _ensure_aware_utc(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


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


def _parse_non_bool_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer (not bool or float)")
    return value


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _pct(value: Decimal) -> Decimal:
    return value.quantize(_TENTH, rounding=ROUND_HALF_UP)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# 1. Maternal lifecycle cohorts
# ---------------------------------------------------------------------------


class CustomerLifecycleRecord(_StrictModel):
    """单名客户生命周期与订阅状态记录。"""

    customer_id: str = Field(min_length=1)
    last_purchase_at: datetime
    primary_product_category: Literal[
        "BREAST_PUMP",
        "PREGNANCY_GEAR",
        "POSTPARTUM_CARE",
        "ACCESSORY",
        "OTHER",
    ]
    weaned_opt_out: bool = False
    lifecycle_stage: Literal[
        "LATE_PREGNANCY",
        "POSTPARTUM_0_3M",
        "POSTPARTUM_3_6M",
        "POSTPARTUM_6M_PLUS",
        "UNKNOWN",
    ] = "UNKNOWN"
    is_subscriber: bool = False
    consecutive_skipped_deliveries: int = Field(default=0, ge=0)
    estimated_recall_value: Decimal = Decimal("0.00")

    @field_validator("last_purchase_at")
    @classmethod
    def _val_last_purchase(cls, value: datetime) -> datetime:
        return _ensure_aware_utc(value, "last_purchase_at")

    @field_validator("consecutive_skipped_deliveries", mode="before")
    @classmethod
    def _val_skips(cls, value: Any) -> int:
        return _parse_non_bool_int(value, "consecutive_skipped_deliveries")

    @field_validator("estimated_recall_value", mode="before")
    @classmethod
    def _val_recall_value(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "estimated_recall_value")
        if dec < Decimal("0"):
            raise ValueError("estimated_recall_value must be >= 0")
        return _money(dec)


class MaternalCohortInput(_StrictModel):
    """母婴生命周期分群输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    reference_time: datetime
    customers: list[CustomerLifecycleRecord]
    valve_recall_default_value: Decimal = Decimal("28.00")
    vip_cross_sell_default_value: Decimal = Decimal("64.00")
    skip_save_default_value: Decimal = Decimal("42.00")

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("reference_time")
    @classmethod
    def _val_ref_time(cls, value: datetime) -> datetime:
        return _ensure_aware_utc(value, "reference_time")

    @field_validator(
        "valve_recall_default_value",
        "vip_cross_sell_default_value",
        "skip_save_default_value",
        mode="before",
    )
    @classmethod
    def _val_defaults(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return _money(dec)


class MaternalCohortSummary(_StrictModel):
    """单个母婴运营人群分群汇总。"""

    cohort_code: Literal[
        "VALVE_MEMBRANE_REPLACEMENT_30_60D",
        "LATE_PREG_TO_POSTPARTUM_VIP",
        "SUBSCRIBER_CONSECUTIVE_SKIP_RISK",
    ]
    plain_title: str
    customer_count: int
    customer_ids: tuple[str, ...]
    excluded_weaned_count: int
    recall_revenue: Decimal
    recommended_action: str


class MaternalCohortReport(_StrictModel):
    """母婴人群分层召回与防流失输出。"""

    tenant_id: str
    store_id: str
    currency: str
    reference_time: datetime
    total_customers: int
    excluded_weaned_total: int
    unique_targeted_customer_count: int
    total_cohort_recall_revenue: Decimal
    cohorts: tuple[MaternalCohortSummary, ...]


def segment_maternal_cohorts(
    raw_input: MaternalCohortInput | dict[str, Any],
) -> MaternalCohortReport:
    """按显式参考时间切分 3 大母婴复购/防流失人群并严格排除已断奶退订客户。"""
    data = validate_operator_input(MaternalCohortInput, raw_input)

    valve_ids: list[str] = []
    valve_rev = Decimal("0.00")
    valve_weaned_excluded = 0

    vip_ids: list[str] = []
    vip_rev = Decimal("0.00")
    vip_weaned_excluded = 0

    skip_ids: list[str] = []
    skip_rev = Decimal("0.00")
    skip_weaned_excluded = 0

    unique_targeted: set[str] = set()
    weaned_total = 0

    for cust in data.customers:
        age_days = (data.reference_time - cust.last_purchase_at).total_seconds() / 86400.0
        in_valve_window = cust.primary_product_category == "BREAST_PUMP" and 30.0 <= age_days <= 60.0
        in_vip_stage = cust.lifecycle_stage in ("LATE_PREGNANCY", "POSTPARTUM_0_3M")
        in_skip_risk = cust.is_subscriber and cust.consecutive_skipped_deliveries >= 2

        if cust.weaned_opt_out:
            weaned_total += 1
            if in_valve_window:
                valve_weaned_excluded += 1
            if in_vip_stage:
                vip_weaned_excluded += 1
            if in_skip_risk:
                skip_weaned_excluded += 1
            continue

        if in_valve_window:
            val = (
                cust.estimated_recall_value
                if cust.estimated_recall_value > Decimal("0.00")
                else data.valve_recall_default_value
            )
            valve_ids.append(cust.customer_id)
            valve_rev += val
            unique_targeted.add(cust.customer_id)

        if in_vip_stage:
            val = (
                cust.estimated_recall_value
                if cust.estimated_recall_value > Decimal("0.00")
                else data.vip_cross_sell_default_value
            )
            vip_ids.append(cust.customer_id)
            vip_rev += val
            unique_targeted.add(cust.customer_id)

        if in_skip_risk:
            val = (
                cust.estimated_recall_value
                if cust.estimated_recall_value > Decimal("0.00")
                else data.skip_save_default_value
            )
            skip_ids.append(cust.customer_id)
            skip_rev += val
            unique_targeted.add(cust.customer_id)

    cohorts = (
        MaternalCohortSummary(
            cohort_code="VALVE_MEMBRANE_REPLACEMENT_30_60D",
            plain_title="吸奶器购后 30–60 天耗材换新提醒",
            customer_count=len(valve_ids),
            customer_ids=tuple(valve_ids),
            excluded_weaned_count=valve_weaned_excluded,
            recall_revenue=_money(valve_rev),
            recommended_action="推送鸭嘴阀与隔膜换新邮件流（已自动排除断奶退订客户）",
        ),
        MaternalCohortSummary(
            cohort_code="LATE_PREG_TO_POSTPARTUM_VIP",
            plain_title="孕晚期→产后 0–3 月跨品类推荐",
            customer_count=len(vip_ids),
            customer_ids=tuple(vip_ids),
            excluded_weaned_count=vip_weaned_excluded,
            recall_revenue=_money(vip_rev),
            recommended_action="推荐产后护理与储奶袋组合包，提供会员专属礼遇",
        ),
        MaternalCohortSummary(
            cohort_code="SUBSCRIBER_CONSECUTIVE_SKIP_RISK",
            plain_title="订阅连续跳过 2 次以上流失预警",
            customer_count=len(skip_ids),
            customer_ids=tuple(skip_ids),
            excluded_weaned_count=skip_weaned_excluded,
            recall_revenue=_money(skip_rev),
            recommended_action="发起配送周期调整引导与灵活暂停挽留方案",
        ),
    )

    total_rev = _money(valve_rev + vip_rev + skip_rev)
    return MaternalCohortReport(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        reference_time=data.reference_time,
        total_customers=len(data.customers),
        excluded_weaned_total=weaned_total,
        unique_targeted_customer_count=len(unique_targeted),
        total_cohort_recall_revenue=total_rev,
        cohorts=cohorts,
    )


# ---------------------------------------------------------------------------
# 2. Retention email flows & cart upsell audit
# ---------------------------------------------------------------------------


class FlowMetricsInput(_StrictModel):
    """单条自动化邮件流指标输入。"""

    flow_id: str = Field(min_length=1)
    flow_type: Literal[
        "ABANDONED_CART",
        "POST_PURCHASE_ANTI_LEAK",
        "CONSUMABLE_RECALL",
        "SUBSCRIPTION_WINBACK",
    ]
    enabled: bool
    sent_count: int = Field(ge=0)
    converted_count: int = Field(ge=0)
    revenue_attributed: Decimal
    benchmark_conversion_pct: Decimal = Decimal("5.0")

    @field_validator("sent_count", "converted_count", mode="before")
    @classmethod
    def _val_counts(cls, value: Any, info: Any) -> int:
        return _parse_non_bool_int(value, info.field_name)

    @field_validator("revenue_attributed", "benchmark_conversion_pct", mode="before")
    @classmethod
    def _val_decs(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return dec


class CartUpsellMetricsInput(_StrictModel):
    """购物车配件加购指标输入。"""

    eligible_orders: int = Field(ge=0)
    upsell_attached_orders: int = Field(ge=0)
    baseline_aov: Decimal
    upsell_aov: Decimal
    target_attach_rate_pct: Decimal = Decimal("12.0")

    @field_validator("eligible_orders", "upsell_attached_orders", mode="before")
    @classmethod
    def _val_ints(cls, value: Any, info: Any) -> int:
        return _parse_non_bool_int(value, info.field_name)

    @field_validator("baseline_aov", mode="before")
    @classmethod
    def _val_base_aov(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "baseline_aov")
        if dec <= Decimal("0"):
            raise ValueError("baseline_aov must be > 0")
        return _money(dec)

    @field_validator("upsell_aov", "target_attach_rate_pct", mode="before")
    @classmethod
    def _val_non_neg(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return _money(dec) if info.field_name == "upsell_aov" else dec


class RetentionFlowAuditInput(_StrictModel):
    """邮件流与加购推荐审计输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    flows: list[FlowMetricsInput]
    cart_upsell: CartUpsellMetricsInput

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()


class FlowAuditItem(_StrictModel):
    """单条邮件流体检结果。"""

    flow_id: str
    flow_type: str
    enabled: bool
    conversion_pct: Decimal
    benchmark_conversion_pct: Decimal
    revenue_attributed: Decimal
    status: Literal["HEALTHY", "BELOW_BENCHMARK", "DISABLED"]


class RetentionFlowAuditResult(_StrictModel):
    """邮件流与加购推荐综合诊断及优化提案。"""

    tenant_id: str
    store_id: str
    currency: str
    abandoned_cart_healthy: bool
    anti_leak_guide_healthy: bool
    total_flow_revenue: Decimal
    upsell_attach_rate_pct: Decimal
    upsell_target_attach_rate_pct: Decimal
    aov_lift_amount: Decimal
    aov_lift_pct: Decimal
    flow_results: tuple[FlowAuditItem, ...]
    optimization_proposals: tuple[dict[str, Any], ...]


def audit_retention_flows_and_upsell(
    raw_input: RetentionFlowAuditInput | dict[str, Any],
) -> RetentionFlowAuditResult:
    """检查弃购挽回、购后防漏奶指引与购物车配件加购率/客单提升并输出优化提案。"""
    data = validate_operator_input(RetentionFlowAuditInput, raw_input)
    flow_results: list[FlowAuditItem] = []
    proposals: list[dict[str, Any]] = []
    total_rev = Decimal("0.00")

    abandoned_ok = False
    anti_leak_ok = False
    seen_types: set[str] = set()

    for flow in data.flows:
        seen_types.add(flow.flow_type)
        conv_pct = (
            _pct(Decimal(flow.converted_count) * _HUNDRED / Decimal(flow.sent_count))
            if flow.sent_count > 0
            else Decimal("0.0")
        )
        bench = _pct(flow.benchmark_conversion_pct)
        rev = _money(flow.revenue_attributed)
        total_rev += rev

        if not flow.enabled:
            status: Literal["HEALTHY", "BELOW_BENCHMARK", "DISABLED"] = "DISABLED"
            proposals.append(
                {
                    "proposal_type": "RETENTION_FLOW_ENABLE",
                    "flow_id": flow.flow_id,
                    "flow_type": flow.flow_type,
                    "plain_summary": f"自动化邮件流 {flow.flow_id} 当前已关闭，建议开启并配置免打扰频控。",
                }
            )
        elif conv_pct < bench:
            status = "BELOW_BENCHMARK"
            proposals.append(
                {
                    "proposal_type": "RETENTION_FLOW_OPTIMIZE",
                    "flow_id": flow.flow_id,
                    "flow_type": flow.flow_type,
                    "conversion_pct": str(conv_pct),
                    "benchmark_conversion_pct": str(bench),
                    "plain_summary": (
                        f"邮件流 {flow.flow_id} 转化率 {conv_pct}% 低于目标基准 {bench}%，"
                        "建议优化首屏标题、尺寸指引或触达时间窗口。"
                    ),
                }
            )
        else:
            status = "HEALTHY"
            if flow.flow_type == "ABANDONED_CART":
                abandoned_ok = True
            if flow.flow_type == "POST_PURCHASE_ANTI_LEAK":
                anti_leak_ok = True

        flow_results.append(
            FlowAuditItem(
                flow_id=flow.flow_id,
                flow_type=flow.flow_type,
                enabled=flow.enabled,
                conversion_pct=conv_pct,
                benchmark_conversion_pct=bench,
                revenue_attributed=rev,
                status=status,
            )
        )

    if "ABANDONED_CART" not in seen_types:
        proposals.append(
            {
                "proposal_type": "RETENTION_FLOW_CREATE",
                "flow_type": "ABANDONED_CART",
                "plain_summary": "缺少弃购挽回邮件流，建议补充 1 小时/24 小时双段温和提醒。",
            }
        )
    if "POST_PURCHASE_ANTI_LEAK" not in seen_types:
        proposals.append(
            {
                "proposal_type": "RETENTION_FLOW_CREATE",
                "flow_type": "POST_PURCHASE_ANTI_LEAK",
                "plain_summary": "缺少购后防漏奶使用指引邮件流，建议补齐以降低尺寸误解退货。",
            }
        )

    cu = data.cart_upsell
    attach_rate = (
        _pct(Decimal(cu.upsell_attached_orders) * _HUNDRED / Decimal(cu.eligible_orders))
        if cu.eligible_orders > 0
        else Decimal("0.0")
    )
    target_attach = _pct(cu.target_attach_rate_pct)
    aov_lift = _money(cu.upsell_aov - cu.baseline_aov)
    aov_lift_pct = _pct(aov_lift * _HUNDRED / cu.baseline_aov)

    if attach_rate < target_attach:
        proposals.append(
            {
                "proposal_type": "CART_UPSELL_OPTIMIZE",
                "attach_rate_pct": str(attach_rate),
                "target_attach_rate_pct": str(target_attach),
                "aov_lift_amount": str(aov_lift),
                "plain_summary": (
                    f"购物车配件加购率 {attach_rate}% 低于目标 {target_attach}%，"
                    "建议优先展示储奶袋与备用鸭嘴阀一键加购模块。"
                ),
            }
        )

    return RetentionFlowAuditResult(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        abandoned_cart_healthy=abandoned_ok,
        anti_leak_guide_healthy=anti_leak_ok,
        total_flow_revenue=_money(total_rev),
        upsell_attach_rate_pct=attach_rate,
        upsell_target_attach_rate_pct=target_attach,
        aov_lift_amount=aov_lift,
        aov_lift_pct=aov_lift_pct,
        flow_results=tuple(flow_results),
        optimization_proposals=tuple(proposals),
    )


class FullRetentionLifecycleInput(_StrictModel):
    """复购与订阅生命周期综合输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    cohorts: MaternalCohortInput | None = None
    flow_audit: RetentionFlowAuditInput | None = None
