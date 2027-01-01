"""订单履约、欺诈风控、滞销清仓与退货三分流确定性算子引擎。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, ROUND_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

if __package__ and "." in __package__:
    from ..base import validate_operator_input
else:
    from base import validate_operator_input

_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")
_HUNDRED = Decimal("100")

ReturnReasonCategory = Literal[
    "BUYER_MISUNDERSTANDING",
    "QUALITY_DEFECT",
    "SUSPECTED_RETURN_ABUSE",
    "NORMAL_RETURN",
]

_ABUSE_KEYWORDS: tuple[str, ...] = (
    "empty box",
    "wrong item returned",
    "already used",
    "wardrobing",
    "fraud",
    "abuse",
    "chargeback",
    "恶意",
    "空包",
    "调包",
    "恶意退货",
    "已使用退回",
)
_QUALITY_KEYWORDS: tuple[str, ...] = (
    "broken",
    "defect",
    "leak",
    "motor",
    "stopped working",
    "crack",
    "fault",
    "sensor",
    "fan",
    "noisy",
    "noise",
    "won't turn on",
    "dead",
    "质量",
    "故障",
    "坏了",
    "异响",
    "缺陷",
    "传感器",
    "读数偏差",
    "异味",
    "无法开机",
    "不开机",
)
_MISUNDERSTANDING_KEYWORDS: tuple[str, ...] = (
    "size",
    "flange",
    "24mm",
    "27mm",
    "fit",
    "thought",
    "expected",
    "instruction",
    "how to",
    "filter",
    "plastic",
    "wrap",
    "plastic wrap",
    "unwrap",
    "plug",
    "voltage",
    "220v",
    "110v",
    "hepa",
    "cadr",
    "room size",
    "尺寸",
    "拍错",
    "不合适",
    "预期",
    "误解",
    "不会用",
    "以为",
    "滤芯",
    "塑料膜",
    "包装膜",
    "未拆膜",
    "插头",
    "欧标",
    "电压",
    "面积",
    "风量",
)

_RETURN_ACTION_MAP: dict[ReturnReasonCategory, tuple[str, str]] = {
    "BUYER_MISUNDERSTANDING": ("买家预期误解", "PDP_REWRITE_PROPOSAL"),
    "QUALITY_DEFECT": ("产品质量缺陷", "SUPPLY_CHAIN_TICKET"),
    "SUSPECTED_RETURN_ABUSE": ("疑似恶意退货", "RISK_WATCHLIST"),
    "NORMAL_RETURN": ("常规退货", "STANDARD_RESTOCK"),
}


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


def _money_ceil(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_UP)


def _pct(value: Decimal) -> Decimal:
    return value.quantize(_TENTH, rounding=ROUND_HALF_UP)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# 1. Order fraud risk scoring
# ---------------------------------------------------------------------------


class FraudOrderInput(_StrictModel):
    """单笔订单欺诈风险评分输入。"""

    order_id: str = Field(min_length=1)
    shipping_country: str = Field(min_length=2)
    card_issuer_country: str = Field(min_length=2)
    device_attempt_count: int = Field(ge=0)
    order_amount: Decimal
    billing_avs_mismatch: bool
    high_value_threshold: Decimal = Decimal("500.00")

    @field_validator("shipping_country", "card_issuer_country")
    @classmethod
    def _upper_country(cls, value: str) -> str:
        return value.upper()

    @field_validator("device_attempt_count", mode="before")
    @classmethod
    def _val_attempts(cls, value: Any) -> int:
        return _parse_non_bool_int(value, "device_attempt_count")

    @field_validator("order_amount", mode="before")
    @classmethod
    def _val_amount(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "order_amount")
        if dec < Decimal("0"):
            raise ValueError("order_amount must be >= 0")
        return _money(dec)

    @field_validator("high_value_threshold", mode="before")
    @classmethod
    def _val_threshold(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "high_value_threshold")
        if dec <= Decimal("0"):
            raise ValueError("high_value_threshold must be > 0")
        return _money(dec)


class FraudRiskBatchInput(_StrictModel):
    """批量订单欺诈风险评分输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    orders: list[FraudOrderInput]


class FraudOrderScore(_StrictModel):
    """单笔订单欺诈评分结论。"""

    order_id: str
    score: int
    risk_level: Literal["HIGH_RISK", "MEDIUM_RISK", "LOW_RISK"]
    auto_hold: bool
    recommendation: str
    triggered_factors: tuple[str, ...]
    order_amount: Decimal


class FraudRiskBatchResult(_StrictModel):
    """批量订单风控汇总结果。"""

    tenant_id: str
    store_id: str
    total_orders: int
    high_risk_count: int
    auto_hold_count: int
    scores: tuple[FraudOrderScore, ...]


def score_order_fraud_risk(
    raw_input: FraudRiskBatchInput | dict[str, Any],
) -> FraudRiskBatchResult:
    """按确定性权重评分：跨境卡国家不一致+40，设备重试>=3 +35，大额+25，AVS 不匹配+20。"""
    data = validate_operator_input(FraudRiskBatchInput, raw_input)
    results: list[FraudOrderScore] = []
    high_risk = 0
    auto_holds = 0

    for order in data.orders:
        score = 0
        factors: list[str] = []
        if order.shipping_country != order.card_issuer_country:
            score += 40
            factors.append("CROSS_BORDER_CARD_MISMATCH")
        if order.device_attempt_count >= 3:
            score += 35
            factors.append("HIGH_DEVICE_ATTEMPTS")
        if order.order_amount >= order.high_value_threshold:
            score += 25
            factors.append("HIGH_VALUE_ORDER")
        if order.billing_avs_mismatch:
            score += 20
            factors.append("BILLING_AVS_MISMATCH")

        if score >= 70:
            risk_level: Literal["HIGH_RISK", "MEDIUM_RISK", "LOW_RISK"] = "HIGH_RISK"
            auto_hold = True
            recommendation = "挂起人工核实"
            high_risk += 1
            auto_holds += 1
        elif score >= 40:
            risk_level = "MEDIUM_RISK"
            auto_hold = False
            recommendation = "关注复核后发货"
        else:
            risk_level = "LOW_RISK"
            auto_hold = False
            recommendation = "正常自动放行"

        results.append(
            FraudOrderScore(
                order_id=order.order_id,
                score=score,
                risk_level=risk_level,
                auto_hold=auto_hold,
                recommendation=recommendation,
                triggered_factors=tuple(factors),
                order_amount=order.order_amount,
            )
        )

    return FraudRiskBatchResult(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        total_orders=len(results),
        high_risk_count=high_risk,
        auto_hold_count=auto_holds,
        scores=tuple(results),
    )


# ---------------------------------------------------------------------------
# 2. 3PL SLA breach detection
# ---------------------------------------------------------------------------


class FulfillmentShipmentItem(_StrictModel):
    """单票 3PL 待揽收/已揽收运单记录。"""

    order_id: str = Field(min_length=1)
    warehouse: str = Field(min_length=1)
    created_at: datetime
    carrier_picked_at: datetime | None = None
    sla_hours: int = Field(default=48, ge=1)

    @field_validator("sla_hours", mode="before")
    @classmethod
    def _val_sla(cls, value: Any) -> int:
        return _parse_non_bool_int(value, "sla_hours")

    @field_validator("created_at")
    @classmethod
    def _val_created(cls, value: datetime) -> datetime:
        return _ensure_aware_utc(value, "created_at")

    @field_validator("carrier_picked_at")
    @classmethod
    def _val_picked(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_aware_utc(value, "carrier_picked_at")


class SlaBreachInput(_StrictModel):
    """3PL 48 小时未揽收超时检测输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    reference_time: datetime
    shipments: list[FulfillmentShipmentItem]

    @field_validator("reference_time")
    @classmethod
    def _val_ref(cls, value: datetime) -> datetime:
        return _ensure_aware_utc(value, "reference_time")


class SlaBreachItem(_StrictModel):
    """单票超时未揽收运单。"""

    order_id: str
    warehouse: str
    age_hours: Decimal
    sla_hours: int


class WarehouseBreachSummary(_StrictModel):
    """按仓库聚合的超时升级工单摘要。"""

    warehouse: str
    breach_count: int
    order_ids: tuple[str, ...]
    max_age_hours: Decimal
    escalation_ticket_summary: str


class SlaBreachReport(_StrictModel):
    """3PL 揽收超时巡检输出。"""

    tenant_id: str
    store_id: str
    reference_time: datetime
    total_shipments: int
    breach_count: int
    breaches: tuple[SlaBreachItem, ...]
    by_warehouse: tuple[WarehouseBreachSummary, ...]


def detect_3pl_sla_breaches(raw_input: SlaBreachInput | dict[str, Any]) -> SlaBreachReport:
    """检测 carrier_picked_at 为空且距下单超过 SLA（默认 48 小时）的运单并按仓聚合升级工单。"""
    data = validate_operator_input(SlaBreachInput, raw_input)
    breaches: list[SlaBreachItem] = []
    grouped: dict[str, list[SlaBreachItem]] = {}

    for ship in data.shipments:
        if ship.carrier_picked_at is not None:
            continue
        elapsed = data.reference_time - ship.created_at
        if elapsed > timedelta(hours=ship.sla_hours):
            age_hours = _pct(Decimal(str(elapsed.total_seconds())) / Decimal("3600"))
            item = SlaBreachItem(
                order_id=ship.order_id,
                warehouse=ship.warehouse,
                age_hours=age_hours,
                sla_hours=ship.sla_hours,
            )
            breaches.append(item)
            grouped.setdefault(ship.warehouse, []).append(item)

    summaries: list[WarehouseBreachSummary] = []
    for wh in sorted(grouped.keys()):
        wh_items = grouped[wh]
        max_age = max(item.age_hours for item in wh_items)
        order_ids = tuple(item.order_id for item in wh_items)
        summaries.append(
            WarehouseBreachSummary(
                warehouse=wh,
                breach_count=len(wh_items),
                order_ids=order_ids,
                max_age_hours=max_age,
                escalation_ticket_summary=(
                    f"{wh} 共有 {len(wh_items)} 票订单超 48 小时未揽收（最长 {max_age} 小时），"
                    f"建议立即催办并核查承运商取件异常：{', '.join(order_ids)}。"
                ),
            )
        )

    return SlaBreachReport(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        reference_time=data.reference_time,
        total_shipments=len(data.shipments),
        breach_count=len(breaches),
        breaches=tuple(breaches),
        by_warehouse=tuple(summaries),
    )


# ---------------------------------------------------------------------------
# 3. Aged inventory clearance pricing (ROUND_UP breakeven floor)
# ---------------------------------------------------------------------------


class ClearanceSkuItem(_StrictModel):
    """滞销库存清仓定价单个 SKU 输入。"""

    sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    inventory_age_days: int = Field(ge=0)
    on_hand_qty: int = Field(ge=0)
    unit_cogs: Decimal
    unit_fulfillment_cost: Decimal
    current_price: Decimal
    payment_fee_rate: Decimal = Decimal("0.029")
    target_discount_rate: Decimal = Decimal("0.35")

    @field_validator("inventory_age_days", "on_hand_qty", mode="before")
    @classmethod
    def _val_ints(cls, value: Any, info: Any) -> int:
        return _parse_non_bool_int(value, info.field_name)

    @field_validator("unit_cogs", "unit_fulfillment_cost", mode="before")
    @classmethod
    def _val_costs(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return _money(dec)

    @field_validator("current_price", mode="before")
    @classmethod
    def _val_price(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "current_price")
        if dec <= Decimal("0"):
            raise ValueError("current_price must be > 0")
        return _money(dec)

    @field_validator("payment_fee_rate", "target_discount_rate", mode="before")
    @classmethod
    def _val_rate(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, info.field_name)
        if dec < Decimal("0") or dec >= Decimal("1"):
            raise ValueError(f"{info.field_name} must be in [0, 1)")
        return dec


class ClearancePricingInput(_StrictModel):
    """超龄库存保本清仓定价输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    age_threshold_days: int = Field(default=90, ge=1)
    items: list[ClearanceSkuItem]

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("age_threshold_days", mode="before")
    @classmethod
    def _val_age_threshold(cls, value: Any) -> int:
        return _parse_non_bool_int(value, "age_threshold_days")


class ClearanceSkuProposal(_StrictModel):
    """单款滞销商品保本清仓建议与待审草案。"""

    sku: str
    title: str
    inventory_age_days: int
    on_hand_qty: int
    current_price: Decimal
    breakeven_floor: Decimal
    discounted_target_price: Decimal
    suggested_price: Decimal
    floor_protected: bool
    recoverable_revenue: Decimal
    proposal_draft: dict[str, Any]


class ClearancePricingReport(_StrictModel):
    """滞销库存保本清仓建议汇总。"""

    tenant_id: str
    store_id: str
    currency: str
    age_threshold_days: int
    evaluated_count: int
    eligible_count: int
    total_recoverable_revenue: Decimal
    proposals: tuple[ClearanceSkuProposal, ...]


def compute_clearance_pricing(
    raw_input: ClearancePricingInput | dict[str, Any],
) -> ClearancePricingReport:
    """对库龄 > 90 天且库存 > 0 的商品计算向上取整保本底价与清仓建议草案。"""
    data = validate_operator_input(ClearancePricingInput, raw_input)
    proposals: list[ClearanceSkuProposal] = []
    total_recoverable = Decimal("0.00")

    for item in data.items:
        if item.inventory_age_days <= data.age_threshold_days or item.on_hand_qty <= 0:
            continue
        raw_floor = (item.unit_cogs + item.unit_fulfillment_cost) / (
            Decimal("1") - item.payment_fee_rate
        )
        breakeven_floor = _money_ceil(raw_floor)
        discounted_target = _money(item.current_price * (Decimal("1") - item.target_discount_rate))
        suggested = max(breakeven_floor, discounted_target)
        floor_protected = breakeven_floor > discounted_target
        recoverable = _money(suggested * Decimal(item.on_hand_qty))
        total_recoverable += recoverable

        proposal_draft = {
            "proposal_type": "CLEARANCE_PRICE_PROPOSAL",
            "sku": item.sku,
            "title": item.title,
            "currency": data.currency,
            "current_price": str(item.current_price),
            "suggested_price": str(suggested),
            "breakeven_floor": str(breakeven_floor),
            "on_hand_qty": item.on_hand_qty,
            "floor_protected": floor_protected,
            "plain_summary": (
                f"{item.title}（{item.sku}）库龄 {item.inventory_age_days} 天、在库 {item.on_hand_qty} 件，"
                f"建议调价至 {data.currency} {suggested:.2f}（保本底价 {breakeven_floor:.2f}）。"
            ),
        }
        proposals.append(
            ClearanceSkuProposal(
                sku=item.sku,
                title=item.title,
                inventory_age_days=item.inventory_age_days,
                on_hand_qty=item.on_hand_qty,
                current_price=item.current_price,
                breakeven_floor=breakeven_floor,
                discounted_target_price=discounted_target,
                suggested_price=suggested,
                floor_protected=floor_protected,
                recoverable_revenue=recoverable,
                proposal_draft=proposal_draft,
            )
        )

    return ClearancePricingReport(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        age_threshold_days=data.age_threshold_days,
        evaluated_count=len(data.items),
        eligible_count=len(proposals),
        total_recoverable_revenue=_money(total_recoverable),
        proposals=tuple(proposals),
    )


# ---------------------------------------------------------------------------
# 4. Three-way return classification
# ---------------------------------------------------------------------------


class ReturnRecordInput(_StrictModel):
    """单笔退货记录输入。"""

    return_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    reason_text: str = Field(min_length=1)
    refund_amount: Decimal
    category_hint: ReturnReasonCategory | None = None

    @field_validator("refund_amount", mode="before")
    @classmethod
    def _val_refund(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "refund_amount")
        if dec < Decimal("0"):
            raise ValueError("refund_amount must be >= 0")
        return _money(dec)


class ReturnClassificationInput(_StrictModel):
    """退货三分流输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    returns: list[ReturnRecordInput]

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()


class ReturnBucketSummary(_StrictModel):
    """单个退货分流桶汇总与动作载荷。"""

    category: ReturnReasonCategory
    plain_label: str
    action_type: str
    count: int
    share_pct: Decimal
    refund_total: Decimal
    sample_reasons: tuple[str, ...]
    action_payload: dict[str, Any]


class ReturnClassificationReport(_StrictModel):
    """退货三分流与常规退货闭环输出。"""

    tenant_id: str
    store_id: str
    currency: str
    total_returns: int
    total_refund_amount: Decimal
    buckets: tuple[ReturnBucketSummary, ...]
    action_payloads: tuple[dict[str, Any], ...]


def _classify_reason_text(reason_text: str) -> ReturnReasonCategory:
    lowered = reason_text.casefold()
    if any(kw in lowered for kw in _ABUSE_KEYWORDS):
        return "SUSPECTED_RETURN_ABUSE"
    if any(kw in lowered for kw in _QUALITY_KEYWORDS):
        return "QUALITY_DEFECT"
    if any(kw in lowered for kw in _MISUNDERSTANDING_KEYWORDS):
        return "BUYER_MISUNDERSTANDING"
    return "NORMAL_RETURN"


def classify_returns_three_way(
    raw_input: ReturnClassificationInput | dict[str, Any],
) -> ReturnClassificationReport:
    """将退货分为买家预期误解、产品质量缺陷、疑似恶意退货与常规退货并生成对应动作草案。"""
    data = validate_operator_input(ReturnClassificationInput, raw_input)
    bucket_records: dict[ReturnReasonCategory, list[ReturnRecordInput]] = {
        "BUYER_MISUNDERSTANDING": [],
        "QUALITY_DEFECT": [],
        "SUSPECTED_RETURN_ABUSE": [],
        "NORMAL_RETURN": [],
    }

    for rec in data.returns:
        cat = rec.category_hint if rec.category_hint is not None else _classify_reason_text(rec.reason_text)
        bucket_records[cat].append(rec)

    total_count = len(data.returns)
    total_refund = _money(sum((r.refund_amount for r in data.returns), Decimal("0.00")))
    buckets: list[ReturnBucketSummary] = []
    payloads: list[dict[str, Any]] = []

    for cat in (
        "BUYER_MISUNDERSTANDING",
        "QUALITY_DEFECT",
        "SUSPECTED_RETURN_ABUSE",
        "NORMAL_RETURN",
    ):
        recs = bucket_records[cat]
        plain_label, action_type = _RETURN_ACTION_MAP[cat]
        count = len(recs)
        share_pct = (
            _pct(Decimal(count) * _HUNDRED / Decimal(total_count))
            if total_count > 0
            else Decimal("0.0")
        )
        refund_sum = _money(sum((r.refund_amount for r in recs), Decimal("0.00")))
        samples = tuple(r.reason_text for r in recs[:3])
        skus = sorted({r.sku for r in recs})
        action_payload = {
            "action_type": action_type,
            "category": cat,
            "plain_label": plain_label,
            "count": count,
            "affected_skus": skus,
            "return_ids": [r.return_id for r in recs],
            "refund_total": str(refund_sum),
            "sample_reasons": list(samples),
        }
        payloads.append(action_payload)
        buckets.append(
            ReturnBucketSummary(
                category=cat,
                plain_label=plain_label,
                action_type=action_type,
                count=count,
                share_pct=share_pct,
                refund_total=refund_sum,
                sample_reasons=samples,
                action_payload=action_payload,
            )
        )

    return ReturnClassificationReport(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        currency=data.currency,
        total_returns=total_count,
        total_refund_amount=total_refund,
        buckets=tuple(buckets),
        action_payloads=tuple(payloads),
    )


class FullFulfillmentCenterInput(_StrictModel):
    """履约与退货中心综合输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    fraud: FraudRiskBatchInput | None = None
    sla: SlaBreachInput | None = None
    clearance: ClearancePricingInput | None = None
    returns: ReturnClassificationInput | None = None
