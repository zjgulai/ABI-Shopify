"""到岸成本核算、起订量补货采购规划与多箱套装 BOM 齐套核验算子（m01/m08）。"""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation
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
_HUNDRED = Decimal("100")

FreightMode = Literal["SEA", "AIR"]
BomIssueType = Literal["MISSING_CARTON", "WRONG_CARTON", "QUANTITY_MISMATCH"]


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


def _resolve_cm3_floor_pct(brand_pack: Any | None, tenant_id: str, store_id: str) -> Decimal:
    if brand_pack is not None:
        if isinstance(brand_pack, str):
            try:
                return _pct(get_default_pack_registry().get_brand_pack(brand_pack).cm3_floor_pct)
            except KeyError as exc:
                raise ContractViolationError(f"Unknown brand_pack: {brand_pack!r}") from exc
        floor_pct = getattr(brand_pack, "cm3_floor_pct", None)
        if floor_pct is not None:
            return _pct(_parse_decimal(floor_pct, "brand_pack.cm3_floor_pct"))
        floor_ratio = getattr(brand_pack, "cm3_floor", None)
        if floor_ratio is not None:
            return _pct(_parse_decimal(floor_ratio, "brand_pack.cm3_floor") * _HUNDRED)
        raise ContractViolationError("brand_pack must expose cm3_floor or cm3_floor_pct")
    found = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
    return _pct(found[0].cm3_floor_pct) if found is not None else DEFAULT_NEUTRAL_CM3_FLOOR_PCT


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# 1) Landed Cost & MOQ PO Replenishment Engine
# ---------------------------------------------------------------------------


class SkuSupplyPlanInput(_StrictModel):
    """单个 SKU 的出厂价、运费、关税、在库/在途与交期补货参数。"""

    sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    fob_unit_cost: Decimal
    freight_mode: FreightMode
    freight_unit_cost: Decimal
    tariff_rate: Decimal
    insurance_unit_cost: Decimal
    historical_landed_cost: Decimal
    on_hand_qty: int = Field(ge=0)
    in_transit_qty: int = Field(ge=0)
    weighted_daily_sales: Decimal
    lead_time_days: int = Field(ge=1)
    safety_stock_days: int = Field(ge=0)
    moq: int = Field(ge=1)
    cost_surge_warn_pct: Decimal = Decimal("8.0")

    @field_validator("on_hand_qty", "in_transit_qty", "lead_time_days", "safety_stock_days", "moq", mode="before")
    @classmethod
    def _val_ints(cls, value: Any, info: Any) -> int:
        return _parse_strict_int(value, str(info.field_name))

    @field_validator(
        "fob_unit_cost", "freight_unit_cost", "insurance_unit_cost",
        "weighted_daily_sales", "cost_surge_warn_pct", mode="before",
    )
    @classmethod
    def _val_non_neg_dec(cls, value: Any, info: Any) -> Decimal:
        dec = _parse_decimal(value, str(info.field_name))
        if dec < Decimal("0"):
            raise ValueError(f"{info.field_name} must be >= 0")
        return dec

    @field_validator("tariff_rate", mode="before")
    @classmethod
    def _val_tariff(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "tariff_rate")
        if dec < Decimal("0") or dec > Decimal("1"):
            raise ValueError("tariff_rate must be in [0, 1]")
        return dec

    @field_validator("historical_landed_cost", mode="before")
    @classmethod
    def _val_hist_cost(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "historical_landed_cost")
        if dec <= Decimal("0"):
            raise ValueError("historical_landed_cost must be > 0")
        return _money(dec)


class LandedCostAndPoInput(_StrictModel):
    """批量到岸成本核算与补货采购建议输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    currency: str = Field(default="USD", min_length=1)
    items: tuple[SkuSupplyPlanInput, ...] = Field(min_length=1)

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()


class SkuSupplyPlanRow(_StrictModel):
    """单个 SKU 的到岸成本波动预警与 MOQ 补货计算结果。"""

    sku: str
    title: str
    freight_mode: FreightMode
    landed_cost: Decimal
    historical_landed_cost: Decimal
    cost_delta_pct: Decimal
    cost_surge_alert: bool
    on_hand_qty: int
    in_transit_qty: int
    available_qty: int
    reorder_point: int
    days_until_stockout: Decimal | None
    stockout_risk_days: Decimal
    moq: int
    recommended_po_qty: int
    estimated_po_capital: Decimal
    needs_replenishment: bool
    propose_payload: dict[str, Any] | None
    summary_plain: str


class LandedCostAndPoOutput(_StrictModel):
    """到岸成本与采购补货规划汇总输出。"""

    tenant_id: str
    store_id: str
    currency: str
    cm3_floor_pct: Decimal
    evaluated_sku_count: int
    replenishment_sku_count: int
    cost_surge_alert_count: int
    total_estimated_po_capital: Decimal
    rows: tuple[SkuSupplyPlanRow, ...]
    propose_payloads: tuple[dict[str, Any], ...]
    summary_plain: str


def compute_landed_cost_and_po(
    raw_input: LandedCostAndPoInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
) -> LandedCostAndPoOutput:
    """计算真实到岸成本、成本飙升预警、再订货点、断货风险天数及按起订量向上取整的采购建议。"""
    data = validate_operator_input(LandedCostAndPoInput, raw_input)
    floor_pct = _resolve_cm3_floor_pct(brand_pack, data.tenant_id, data.store_id)
    rows: list[SkuSupplyPlanRow] = []
    propose_payloads: list[dict[str, Any]] = []

    for item in data.items:
        landed = _money(
            item.fob_unit_cost * (Decimal("1") + item.tariff_rate)
            + item.freight_unit_cost + item.insurance_unit_cost
        )
        cost_delta_pct = _pct((landed - item.historical_landed_cost) * _HUNDRED / item.historical_landed_cost)
        cost_surge_alert = cost_delta_pct >= _pct(item.cost_surge_warn_pct)

        available_qty = item.on_hand_qty + item.in_transit_qty
        reorder_point = int(
            (item.weighted_daily_sales * Decimal(item.lead_time_days + item.safety_stock_days))
            .to_integral_value(rounding=ROUND_CEILING)
        )
        if item.weighted_daily_sales > Decimal("0"):
            days_until_stockout: Decimal | None = _pct(Decimal(available_qty) / item.weighted_daily_sales)
            gap = Decimal(item.lead_time_days) - days_until_stockout
            stockout_risk_days = _pct(gap) if gap > Decimal("0") else Decimal("0.0")
        else:
            days_until_stockout = None
            stockout_risk_days = Decimal("0.0")

        if available_qty >= reorder_point or item.weighted_daily_sales == Decimal("0"):
            recommended_po_qty = 0
        else:
            shortfall = reorder_point - available_qty
            recommended_po_qty = ((shortfall + item.moq - 1) // item.moq) * item.moq

        estimated_capital = _money(landed * Decimal(recommended_po_qty))
        needs_replenishment = recommended_po_qty > 0
        if needs_replenishment:
            propose_payload: dict[str, Any] | None = {
                "action": "CREATE_PO_REPLENISHMENT",
                "sku": item.sku,
                "title": item.title,
                "freight_mode": item.freight_mode,
                "recommended_po_qty": recommended_po_qty,
                "moq": item.moq,
                "unit_landed_cost": str(landed),
                "estimated_po_capital": str(estimated_capital),
                "currency": data.currency,
                "cost_surge_alert": cost_surge_alert,
                "stockout_risk_days": str(stockout_risk_days),
            }
            propose_payloads.append(propose_payload)
            summary_plain = (
                f"{item.title}（{item.sku}）可用库存 {available_qty} 件低于补货点 {reorder_point} 件，"
                f"建议按起订量 {item.moq} 补采 {recommended_po_qty} 件（预计占用 {data.currency} {estimated_capital:.2f}）。"
            )
        else:
            propose_payload = None
            summary_plain = (
                f"{item.title}（{item.sku}）可用库存 {available_qty} 件已覆盖补货点 {reorder_point} 件，暂无需补采。"
            )

        rows.append(SkuSupplyPlanRow(
            sku=item.sku, title=item.title, freight_mode=item.freight_mode,
            landed_cost=landed, historical_landed_cost=item.historical_landed_cost,
            cost_delta_pct=cost_delta_pct, cost_surge_alert=cost_surge_alert,
            on_hand_qty=item.on_hand_qty, in_transit_qty=item.in_transit_qty,
            available_qty=available_qty, reorder_point=reorder_point,
            days_until_stockout=days_until_stockout, stockout_risk_days=stockout_risk_days,
            moq=item.moq, recommended_po_qty=recommended_po_qty,
            estimated_po_capital=estimated_capital, needs_replenishment=needs_replenishment,
            propose_payload=propose_payload, summary_plain=summary_plain,
        ))

    rows.sort(key=lambda r: (-r.stockout_risk_days, -r.estimated_po_capital, r.sku))
    total_capital = _money(sum((r.estimated_po_capital for r in rows), Decimal("0.00")))
    replenish_count = sum(1 for r in rows if r.needs_replenishment)
    surge_count = sum(1 for r in rows if r.cost_surge_alert)
    return LandedCostAndPoOutput(
        tenant_id=data.tenant_id, store_id=data.store_id, currency=data.currency,
        cm3_floor_pct=floor_pct, evaluated_sku_count=len(rows),
        replenishment_sku_count=replenish_count, cost_surge_alert_count=surge_count,
        total_estimated_po_capital=total_capital, rows=tuple(rows),
        propose_payloads=tuple(propose_payloads),
        summary_plain=(
            f"共测算 {len(rows)} 个 SKU：{replenish_count} 个触发补货建议（预计采购资金 {data.currency} {total_capital:.2f}），"
            f"{surge_count} 个触发到岸成本上涨预警。"
        ),
    )


class BomCartonComponent(_StrictModel):
    """套装单个子箱组件配比定义。"""

    carton_code: str = Field(min_length=1)
    component_sku: str = Field(min_length=1)
    required_qty_per_bundle: int = Field(ge=1)

    @field_validator("required_qty_per_bundle", mode="before")
    @classmethod
    def _val_qty(cls, value: Any) -> int:
        return _parse_strict_int(value, "required_qty_per_bundle")


class BundleBomSpec(_StrictModel):
    """多箱套装的标准箱件组成清单。"""

    bundle_sku: str = Field(min_length=1)
    bundle_title: str = ""
    components: tuple[BomCartonComponent, ...] = Field(min_length=1)

    @field_validator("components")
    @classmethod
    def _val_unique_cartons(cls, value: tuple[BomCartonComponent, ...]) -> tuple[BomCartonComponent, ...]:
        seen: set[str] = set()
        for comp in value:
            key = comp.carton_code.casefold()
            if key in seen:
                raise ValueError(f"Duplicate carton_code in bundle spec: {comp.carton_code}")
            seen.add(key)
        return value


class PackedCartonRecord(_StrictModel):
    """仓库实扫装箱单条记录。"""

    carton_code: str = Field(min_length=1)
    component_sku: str = Field(min_length=1)
    packed_qty: int = Field(ge=0)

    @field_validator("packed_qty", mode="before")
    @classmethod
    def _val_packed(cls, value: Any) -> int:
        return _parse_strict_int(value, "packed_qty")


class OrderShipmentCartonInput(_StrictModel):
    """单笔套装发货订单的实扫装箱明细。"""

    order_id: str = Field(min_length=1)
    bundle_sku: str = Field(min_length=1)
    bundle_qty: int = Field(default=1, ge=1)
    packed_cartons: tuple[PackedCartonRecord, ...] = ()

    @field_validator("bundle_qty", mode="before")
    @classmethod
    def _val_bundle_qty(cls, value: Any) -> int:
        return _parse_strict_int(value, "bundle_qty")


class MultiCartonBomInput(_StrictModel):
    """多箱套装发货前齐套核验批量输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    bom_specs: tuple[BundleBomSpec, ...] = Field(min_length=1)
    shipments: tuple[OrderShipmentCartonInput, ...] = Field(min_length=1)

    @field_validator("bom_specs")
    @classmethod
    def _val_unique_bundles(cls, value: tuple[BundleBomSpec, ...]) -> tuple[BundleBomSpec, ...]:
        seen: set[str] = set()
        for spec in value:
            key = spec.bundle_sku.casefold()
            if key in seen:
                raise ValueError(f"Duplicate bundle_sku: {spec.bundle_sku}")
            seen.add(key)
        return value


class MultiCartonBomFinding(_StrictModel):
    order_id: str
    bundle_sku: str
    issue_type: BomIssueType
    carton_code: str
    expected_sku: str | None
    actual_sku: str | None
    expected_qty: int
    actual_qty: int
    reason_plain: str


class MultiCartonBomOutput(_StrictModel):
    tenant_id: str
    store_id: str
    total_shipments: int
    passed_shipments: int
    blocked_shipments: int
    blocked_order_ids: tuple[str, ...]
    release_allowed: bool
    findings: tuple[MultiCartonBomFinding, ...]
    summary_plain: str


def verify_multi_carton_bom(raw_input: MultiCartonBomInput | dict[str, Any]) -> MultiCartonBomOutput:
    """核对每笔多箱套装实扫箱件与标准配比，发现漏箱、错箱或数量不齐时拦截发货放行。"""
    data = validate_operator_input(MultiCartonBomInput, raw_input)
    spec_map = {spec.bundle_sku.casefold(): spec for spec in data.bom_specs}
    findings: list[MultiCartonBomFinding] = []
    blocked_orders: list[str] = []

    for shipment in data.shipments:
        spec = spec_map.get(shipment.bundle_sku.casefold())
        if spec is None:
            raise ContractViolationError(f"Unknown bundle_sku in bom_specs: {shipment.bundle_sku!r}")

        start_len = len(findings)
        expected_map = {
            c.carton_code.casefold(): (c.carton_code, c.component_sku, c.required_qty_per_bundle * shipment.bundle_qty)
            for c in spec.components
        }
        packed_by_code: dict[str, list[PackedCartonRecord]] = defaultdict(list)
        for rec in shipment.packed_cartons:
            ckey = rec.carton_code.casefold()
            if ckey not in expected_map:
                findings.append(MultiCartonBomFinding(
                    order_id=shipment.order_id, bundle_sku=shipment.bundle_sku,
                    issue_type="WRONG_CARTON", carton_code=rec.carton_code,
                    expected_sku=None, actual_sku=rec.component_sku, expected_qty=0, actual_qty=rec.packed_qty,
                    reason_plain=f"订单 {shipment.order_id} 装入了清单外子箱 {rec.carton_code}（{rec.component_sku}），已拦截放行。",
                ))
            else:
                packed_by_code[ckey].append(rec)

        for ckey, (canon_code, exp_sku, exp_qty) in expected_map.items():
            recs = packed_by_code.get(ckey, [])
            if not recs or sum(r.packed_qty for r in recs) == 0:
                findings.append(MultiCartonBomFinding(
                    order_id=shipment.order_id, bundle_sku=shipment.bundle_sku,
                    issue_type="MISSING_CARTON", carton_code=canon_code,
                    expected_sku=exp_sku, actual_sku=None, expected_qty=exp_qty, actual_qty=0,
                    reason_plain=f"订单 {shipment.order_id} 缺少必发子箱 {canon_code}（应装 {exp_sku} x {exp_qty}），已拦截放行。",
                ))
                continue
            for wrong in (r for r in recs if r.component_sku.casefold() != exp_sku.casefold()):
                findings.append(MultiCartonBomFinding(
                    order_id=shipment.order_id, bundle_sku=shipment.bundle_sku,
                    issue_type="WRONG_CARTON", carton_code=canon_code,
                    expected_sku=exp_sku, actual_sku=wrong.component_sku,
                    expected_qty=exp_qty, actual_qty=wrong.packed_qty,
                    reason_plain=f"订单 {shipment.order_id} 子箱 {canon_code} 实装错货 {wrong.component_sku}（应为 {exp_sku}），已拦截放行。",
                ))
            matched_qty = sum(r.packed_qty for r in recs if r.component_sku.casefold() == exp_sku.casefold())
            if matched_qty > 0 and matched_qty != exp_qty:
                findings.append(MultiCartonBomFinding(
                    order_id=shipment.order_id, bundle_sku=shipment.bundle_sku,
                    issue_type="QUANTITY_MISMATCH", carton_code=canon_code,
                    expected_sku=exp_sku, actual_sku=exp_sku, expected_qty=exp_qty, actual_qty=matched_qty,
                    reason_plain=f"订单 {shipment.order_id} 子箱 {canon_code} 数量不符：实装 {matched_qty} 件（应装 {exp_qty} 件），已拦截放行。",
                ))

        if len(findings) > start_len:
            blocked_orders.append(shipment.order_id)

    total = len(data.shipments)
    blocked = len(blocked_orders)
    release_allowed = blocked == 0
    summary = (
        f"共核验 {total} 票多箱套装订单，全部齐套通过，允许放行。"
        if release_allowed
        else f"共核验 {total} 票多箱套装订单，拦截 {blocked} 票异常（共 {len(findings)} 项差异），禁止放行。"
    )
    return MultiCartonBomOutput(
        tenant_id=data.tenant_id, store_id=data.store_id,
        total_shipments=total, passed_shipments=total - blocked,
        blocked_shipments=blocked, blocked_order_ids=tuple(blocked_orders),
        release_allowed=release_allowed, findings=tuple(findings), summary_plain=summary,
    )


__all__ = [
    "BomCartonComponent", "BomIssueType", "BundleBomSpec", "DEFAULT_NEUTRAL_CM3_FLOOR_PCT",
    "FreightMode", "LandedCostAndPoInput", "LandedCostAndPoOutput", "MultiCartonBomFinding",
    "MultiCartonBomInput", "MultiCartonBomOutput", "OrderShipmentCartonInput",
    "PackedCartonRecord", "SkuSupplyPlanInput", "SkuSupplyPlanRow",
    "compute_landed_cost_and_po", "verify_multi_carton_bom",
]
