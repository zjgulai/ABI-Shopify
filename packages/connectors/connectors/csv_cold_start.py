"""Day-1 零凭据离线 CSV 冷启动解析与多算子串联体检引擎（纯标准库 csv + Decimal，零网络请求）。"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

try:
    from packages.operators.base import ContractViolationError, validate_operator_input
    from packages.operators.compliance_ops import audit_product_compliance
    from packages.operators.growth_inv_ops import (
        DiscountCodePolicyInput, DiscountRedemptionRecord,
        detect_leaked_discount_codes, evaluate_ad_campaigns,
    )
    from packages.operators.pack_registry import get_default_pack_registry
    from packages.operators.voc_audit_ops import analyze_voc_misunderstandings
except ImportError:  # pragma: no cover
    from base import ContractViolationError, validate_operator_input
    from compliance_ops import audit_product_compliance
    from growth_inv_ops import (
        DiscountCodePolicyInput, DiscountRedemptionRecord,
        detect_leaked_discount_codes, evaluate_ad_campaigns,
    )
    from pack_registry import get_default_pack_registry
    from voc_audit_ops import analyze_voc_misunderstandings

NEUTRAL_DEFAULT_FLOOR_PCT = Decimal("30.0")
_CENT, _TENTH, _HUNDRED = Decimal("0.01"), Decimal("0.1"), Decimal("100")
_CURRENCY_STRIP_RE = re.compile(r"[\s,$€£¥]|CA\$|US\$")
_ISO_HOUR_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2})")
_MISUNDERSTANDING_HINTS = ("size", "fit", "manual", "instruction", "how to", "thought", "expected", "wrap", "plastic", "plug", "voltage", "尺寸", "拍错", "说明", "预期", "以为", "拆膜", "插头")
_HARDWARE_HINTS = ("broken", "defect", "dead", "noise", "noisy", "motor", "leak", "won't turn on", "坏了", "故障", "异响", "漏", "无法开机", "质量")
_LOGISTICS_HINTS = ("shipping", "delivery", "damaged box", "late", "missing package", "courier", "物流", "快递", "破损", "延迟", "丢件")
DAY2_UPGRADE_CHECKLIST: tuple[str, ...] = (
    "在店铺后台创建最小只读权限访问凭据，并在工作台完成域名锁验证，切换至自动增量同步。",
    "开启本地订单账本与自动对账，将离线表格估算毛利升级为按实付、退款与手续费逐笔核算。",
    "启用私密折扣码停用、商品文案改稿与预算止损的人工审批流，所有高风险改动先审后写并可回滚。",
    "按站点启用市场资质与禁用词守门，并配置定时巡检与异常提醒。",
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


def _money(v: Decimal) -> Decimal: return v.quantize(_CENT, rounding=ROUND_HALF_UP)
def _pct(v: Decimal) -> Decimal: return v.quantize(_TENTH, rounding=ROUND_HALF_UP)
def _cell(row: dict[str, str], col: str | None) -> str: return row.get(col, "").strip() if col else ""
def _hour_bucket(raw: str) -> str:
    m = _ISO_HOUR_RE.match(raw.strip())
    return f"{m.group(1)}T{m.group(2)}" if m else "2026-01-01T12"


def _open_csv(csv_text: str, label: str) -> tuple[list[dict[str, str]], dict[str, str]]:
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ContractViolationError(f"{label}为空，请粘贴或上传包含表头与数据行的导出表格。")
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ContractViolationError(f"{label}缺少有效表头，请检查导出文件格式。")
    hmap: dict[str, str] = {}
    for raw in reader.fieldnames:
        if raw is not None:
            norm = " ".join(raw.strip().casefold().split())
            if norm and norm not in hmap:
                hmap[norm] = raw
    rows = [
        {k: (v or "").strip() for k, v in r.items() if k is not None}
        for r in reader
        if r and any(v is not None and str(v).strip() for k, v in r.items() if k is not None)
    ]
    if not rows:
        raise ContractViolationError(f"{label}仅包含表头、没有有效数据行，请补充至少一条记录。")
    return rows, hmap


def _col(hmap: dict[str, str], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        norm = " ".join(alias.strip().casefold().split())
        if norm in hmap:
            return hmap[norm]
    return None


def _require_cols(hmap: dict[str, str], label: str, specs: tuple[tuple[str, tuple[str, ...]], ...]) -> list[str]:
    found = [_col(hmap, aliases) for _, aliases in specs]
    missing = [name for (name, _), c in zip(specs, found) if c is None]
    if missing:
        raise ContractViolationError(f"{label}缺少必需列：{'、'.join(missing)}，请核对表头后重新上传。")
    return [c for c in found if c is not None]


def _csv_dec(
    raw: str, label: str, row_num: int, col_label: str, *,
    allow_blank: bool = False, default: Decimal = Decimal("0.00"), allow_neg: bool = False,
) -> Decimal:
    text = raw.strip()
    if not text:
        if allow_blank:
            return default
        raise ContractViolationError(f"{label}第 {row_num} 行缺少「{col_label}」数值，请补齐后重新体检。")
    try:
        dec = Decimal(_CURRENCY_STRIP_RE.sub("", text).rstrip("%"))
    except (InvalidOperation, ValueError) as exc:
        raise ContractViolationError(f"{label}第 {row_num} 行的「{col_label}」不是有效数字：{raw!r}，请修正后重试。") from exc
    if not dec.is_finite():
        raise ContractViolationError(f"{label}第 {row_num} 行的「{col_label}」包含非法数值：{raw!r}。")
    if not allow_neg and dec < Decimal("0"):
        raise ContractViolationError(f"{label}第 {row_num} 行的「{col_label}」不能为负数：{raw!r}。")
    return dec


def _csv_int(
    raw: str, label: str, row_num: int, col_label: str, *,
    allow_blank: bool = False, default: int = 0, min_val: int | None = None,
) -> int:
    text = raw.strip()
    if not text:
        if allow_blank:
            return default
        raise ContractViolationError(f"{label}第 {row_num} 行缺少整数「{col_label}」，请补齐后重试。")
    try:
        dec = Decimal(text.replace(",", ""))
    except (InvalidOperation, ValueError) as exc:
        raise ContractViolationError(f"{label}第 {row_num} 行的「{col_label}」不是有效整数：{raw!r}。") from exc
    if not dec.is_finite() or dec != dec.to_integral_value():
        raise ContractViolationError(f"{label}第 {row_num} 行的「{col_label}」必须为整数：{raw!r}。")
    val = int(dec)
    if min_val is not None and val < min_val:
        raise ContractViolationError(f"{label}第 {row_num} 行的「{col_label}」不能小于 {min_val}：{raw!r}。")
    return val


class ParsedOrderHeader(_StrictModel):
    order_id: str
    subtotal: Decimal
    shipping: Decimal
    taxes: Decimal
    total: Decimal
    discount_code: str
    discount_amount: Decimal
    refunded_amount: Decimal
    financial_status: str
    customer_id: str
    customer_segment: str
    is_new_customer: bool
    redeemed_at_hour: str
    currency: str


class ParsedOrderLineItem(_StrictModel):
    order_id: str
    sku: str
    name: str
    quantity: int
    unit_price: Decimal


class ParsedOrdersCsv(_StrictModel):
    """去重后的 Shopify 订单表格结构化汇总。"""

    raw_row_count: int
    unique_order_count: int
    deduplicated_rows_count: int
    total_line_items: int
    total_units_sold: int
    currency: str
    gross_subtotal: Decimal
    total_shipping: Decimal
    total_taxes: Decimal
    total_discounts: Decimal
    total_refunded: Decimal
    net_total_collected: Decimal
    orders: tuple[ParsedOrderHeader, ...]
    line_items: tuple[ParsedOrderLineItem, ...]


def parse_shopify_orders_csv(csv_text: str) -> ParsedOrdersCsv:
    """解析 Shopify 订单导出表，按 Name/Order ID 对多行商品订单头金额严格去重。"""
    label = "订单导出表格"
    rows, hmap = _open_csv(csv_text, label)
    col_id, col_sub, col_tot = _require_cols(
        hmap, label,
        (("Name（或 Order ID）", ("name", "order id", "order_id")), ("Subtotal", ("subtotal",)), ("Total", ("total",))),
    )
    opt = {k: _col(hmap, v) for k, v in {
        "ship": ("shipping",), "tax": ("taxes", "tax"), "dcode": ("discount code", "discount_code"),
        "damt": ("discount amount", "discount_amount"), "ref": ("refunded amount", "refunded_amount"),
        "fin": ("financial status", "financial_status"), "cust": ("email", "customer id", "customer_id"),
        "seg": ("customer segment", "customer_segment", "tags"), "new": ("is new customer", "is_new_customer"),
        "created": ("created at", "created_at"), "curr": ("currency",), "sku": ("lineitem sku", "sku"),
        "lname": ("lineitem name", "lineitem_name"), "lqty": ("lineitem quantity", "quantity"), "lprice": ("lineitem price", "price"),
    }.items()}
    orders_by_id: dict[str, ParsedOrderHeader] = {}
    seen_customers: set[str] = set()
    line_items: list[ParsedOrderLineItem] = []
    dedup_rows, detected_currency = 0, "USD"
    for idx, row in enumerate(rows, start=2):
        oid = _cell(row, col_id)
        if not oid:
            raise ContractViolationError(f"{label}第 {idx} 行缺少订单号（Name/Order ID）。")
        if oid in orders_by_id:
            dedup_rows += 1
            for c, cname in ((col_sub, "Subtotal"), (col_tot, "Total"), (opt["ship"], "Shipping"), (opt["tax"], "Taxes"), (opt["damt"], "Discount Amount"), (opt["ref"], "Refunded Amount")):
                if _cell(row, c):
                    _csv_dec(_cell(row, c), label, idx, cname, allow_blank=True)
        else:
            subtotal = _money(_csv_dec(_cell(row, col_sub), label, idx, "Subtotal"))
            total = _money(_csv_dec(_cell(row, col_tot), label, idx, "Total"))
            shipping = _money(_csv_dec(_cell(row, opt["ship"]), label, idx, "Shipping", allow_blank=True))
            taxes = _money(_csv_dec(_cell(row, opt["tax"]), label, idx, "Taxes", allow_blank=True))
            disc_amt = _money(_csv_dec(_cell(row, opt["damt"]), label, idx, "Discount Amount", allow_blank=True))
            ref_amt = _money(_csv_dec(_cell(row, opt["ref"]), label, idx, "Refunded Amount", allow_blank=True))
            curr_raw = _cell(row, opt["curr"]).upper() or detected_currency
            curr = curr_raw if (len(curr_raw) == 3 and curr_raw.isalpha()) else detected_currency
            detected_currency = curr
            cust_id = _cell(row, opt["cust"]) or f"cust_{oid}"
            raw_new = _cell(row, opt["new"])
            is_new = raw_new.casefold() in {"true", "1", "yes", "new", "y", "是"} if raw_new else (cust_id.casefold() not in seen_customers)
            seen_customers.add(cust_id.casefold())
            orders_by_id[oid] = ParsedOrderHeader(
                order_id=oid, subtotal=subtotal, shipping=shipping, taxes=taxes, total=total,
                discount_code=_cell(row, opt["dcode"]), discount_amount=disc_amt, refunded_amount=ref_amt,
                financial_status=_cell(row, opt["fin"]) or "paid", customer_id=cust_id,
                customer_segment=_cell(row, opt["seg"]) or "GENERAL", is_new_customer=is_new,
                redeemed_at_hour=_hour_bucket(_cell(row, opt["created"])), currency=curr,
            )
        lsku = _cell(row, opt["sku"]) or f"ITEM-{oid}"
        line_items.append(ParsedOrderLineItem(
            order_id=oid, sku=lsku, name=_cell(row, opt["lname"]) or lsku,
            quantity=_csv_int(_cell(row, opt["lqty"]), label, idx, "Lineitem quantity", allow_blank=True, default=1, min_val=0),
            unit_price=_money(_csv_dec(_cell(row, opt["lprice"]), label, idx, "Lineitem price", allow_blank=True)),
        ))
    olist = tuple(orders_by_id.values())
    return ParsedOrdersCsv(
        raw_row_count=len(rows), unique_order_count=len(olist), deduplicated_rows_count=dedup_rows,
        total_line_items=len(line_items), total_units_sold=sum(i.quantity for i in line_items), currency=detected_currency,
        gross_subtotal=_money(sum((o.subtotal for o in olist), Decimal("0.00"))),
        total_shipping=_money(sum((o.shipping for o in olist), Decimal("0.00"))),
        total_taxes=_money(sum((o.taxes for o in olist), Decimal("0.00"))),
        total_discounts=_money(sum((o.discount_amount for o in olist), Decimal("0.00"))),
        total_refunded=_money(sum((o.refunded_amount for o in olist), Decimal("0.00"))),
        net_total_collected=_money(sum((o.total for o in olist), Decimal("0.00"))),
        orders=olist, line_items=tuple(line_items),
    )


class ParsedProductRecord(_StrictModel):
    handle: str
    sku: str
    title: str
    product_type: str
    body_html: str
    price: Decimal
    inventory_quantity: int
    target_markets: tuple[str, ...]
    certifications: tuple[str, ...]
    specs: dict[str, Any]


class ParsedProductsCsv(_StrictModel):
    raw_row_count: int
    unique_product_count: int
    products: tuple[ParsedProductRecord, ...]


def _parse_specs_cell(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return {str(k).strip(): v for k, v in parsed.items() if str(k).strip()}
        except json.JSONDecodeError:
            pass
    out: dict[str, Any] = {}
    for pair in re.split(r"[;|]", text):
        if "=" in pair:
            k, v = (p.strip() for p in pair.split("=", 1))
            if k:
                out[k] = True if v.casefold() == "true" else (False if v.casefold() == "false" else v)
    return out


def parse_shopify_products_csv(csv_text: str) -> ParsedProductsCsv:
    """解析 Shopify 商品导出表并保留合规审核所需标题、售价、库存、资质与规格。"""
    label = "商品导出表格"
    rows, hmap = _open_csv(csv_text, label)
    col_handle, col_title, col_price = _require_cols(
        hmap, label, (("Handle", ("handle",)), ("Title", ("title",)), ("Variant Price", ("variant price", "price"))),
    )
    opt = {k: _col(hmap, v) for k, v in {
        "sku": ("variant sku", "sku"), "body": ("body (html)", "description", "body_html"),
        "type": ("type", "product type", "product_type"), "inv": ("variant inventory qty", "inventory_quantity", "inventory"),
        "mkts": ("target markets", "markets"), "certs": ("certifications", "certs"), "specs": ("specs", "verified_specs"),
    }.items()}

    parents: dict[str, tuple[str, str, str]] = {}
    products: list[ParsedProductRecord] = []
    for idx, row in enumerate(rows, start=2):
        handle = _cell(row, col_handle)
        if not handle:
            raise ContractViolationError(f"{label}第 {idx} 行缺少商品标识（Handle）。")
        title, body, ptype = _cell(row, col_title), _cell(row, opt["body"]), _cell(row, opt["type"])
        if handle in parents:
            title, body, ptype = title or parents[handle][0], body or parents[handle][1], ptype or parents[handle][2]
        else:
            if not title:
                raise ContractViolationError(f"{label}第 {idx} 行缺少商品标题（Title）。")
            parents[handle] = (title, body, ptype or "GENERAL")
        price = _money(_csv_dec(_cell(row, col_price), label, idx, "Variant Price", allow_neg=True))
        inv = _csv_int(_cell(row, opt["inv"]), label, idx, "Variant Inventory Qty", allow_blank=True, default=10)
        markets = tuple(m.strip().upper() for m in re.split(r"[,;|]", _cell(row, opt["mkts"])) if m.strip())
        certs = tuple(c.strip().upper() for c in re.split(r"[,;|]", _cell(row, opt["certs"])) if c.strip())
        products.append(ParsedProductRecord(
            handle=handle, sku=_cell(row, opt["sku"]) or handle.upper(), title=title,
            product_type=ptype or "GENERAL", body_html=body, price=price, inventory_quantity=inv,
            target_markets=markets, certifications=certs, specs=_parse_specs_cell(_cell(row, opt["specs"])),
        ))
    return ParsedProductsCsv(raw_row_count=len(rows), unique_product_count=len(parents), products=tuple(products))


class ParsedAdCampaignRow(_StrictModel):
    campaign_id: str
    channel: str
    campaign_name: str
    sku: str
    spend_7d_usd: Decimal
    platform_roas: Decimal
    real_net_margin_ratio: Decimal
    inventory_days: Decimal
    stock_units: int


class ParsedAdsCsv(_StrictModel):
    campaign_count: int
    total_spend: Decimal
    campaigns: tuple[ParsedAdCampaignRow, ...]


def parse_ads_csv(csv_text: str) -> ParsedAdsCsv:
    """解析广告投放导出表（Meta/Google/TikTok 通用列），供利润与断货止损算子复用。"""
    label = "广告投放导出表格"
    rows, hmap = _open_csv(csv_text, label)
    col_id, col_ch, col_name, col_spend, col_roas = _require_cols(hmap, label, (
        ("Campaign ID", ("campaign id", "campaign_id")), ("Channel", ("channel", "platform")),
        ("Campaign Name", ("campaign name", "campaign_name")),
        ("Spend", ("spend", "spend_7d_usd", "spend_usd")), ("ROAS", ("roas", "platform_roas")),
    ))
    col_sku, col_margin = _col(hmap, ("sku",)), _col(hmap, ("real_net_margin_ratio", "net margin ratio", "net margin pct"))
    col_inv, col_stock = _col(hmap, ("inventory_days", "inventory days")), _col(hmap, ("stock_units", "stock units"))
    campaigns: list[ParsedAdCampaignRow] = []
    for idx, row in enumerate(rows, start=2):
        cid, ch, cname = _cell(row, col_id), _cell(row, col_ch), _cell(row, col_name)
        if not cid or not ch or not cname:
            raise ContractViolationError(f"{label}第 {idx} 行缺少广告组编号、渠道或名称。")
        spend = _money(_csv_dec(_cell(row, col_spend), label, idx, "Spend"))
        roas = _money(_csv_dec(_cell(row, col_roas), label, idx, "ROAS"))
        raw_m_txt = _cell(row, col_margin)
        if raw_m_txt:
            raw_m = _csv_dec(raw_m_txt, label, idx, "Net Margin", allow_neg=True)
            if abs(raw_m) > Decimal("1") or "%" in raw_m_txt:
                raw_m = raw_m / _HUNDRED
            margin_ratio = max(Decimal("-0.99"), min(Decimal("0.99"), raw_m))
        else:
            margin_ratio = max(Decimal("-0.95"), min(Decimal("0.95"), Decimal("0.55") - Decimal("1") / max(roas, Decimal("0.25"))))
        campaigns.append(ParsedAdCampaignRow(
            campaign_id=cid, channel=ch, campaign_name=cname, sku=_cell(row, col_sku) or cid,
            spend_7d_usd=spend, platform_roas=roas,
            real_net_margin_ratio=margin_ratio.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
            inventory_days=_pct(_csv_dec(_cell(row, col_inv), label, idx, "Inventory Days", allow_blank=True, default=Decimal("14.0"))),
            stock_units=_csv_int(_cell(row, col_stock), label, idx, "Stock Units", allow_blank=True, default=100, min_val=0),
        ))
    return ParsedAdsCsv(campaign_count=len(campaigns), total_spend=_money(sum((c.spend_7d_usd for c in campaigns), Decimal("0.00"))), campaigns=tuple(campaigns))


class ParsedReviewRow(_StrictModel):
    review_id: str
    sku: str
    product_name: str
    rating: int
    review_text: str
    category: Literal["misunderstanding", "hardware_defect", "logistics", "other"]
    issue_phrase: str


class ParsedReviewsCsv(_StrictModel):
    total_reviews: int
    negative_review_count: int
    reviews: tuple[ParsedReviewRow, ...]


def _classify_review(text: str, explicit: str) -> Literal["misunderstanding", "hardware_defect", "logistics", "other"]:
    low_cat = explicit.strip().casefold()
    if low_cat in {"misunderstanding", "hardware_defect", "logistics", "other"}:
        return low_cat  # type: ignore[return-value]
    low = text.casefold()
    if any(k in low for k in _HARDWARE_HINTS):
        return "hardware_defect"
    if any(k in low for k in _LOGISTICS_HINTS):
        return "logistics"
    return "misunderstanding" if any(k in low for k in _MISUNDERSTANDING_HINTS) else "other"


def parse_reviews_csv(csv_text: str) -> ParsedReviewsCsv:
    """解析商品评价导出表，提取 1-3 星差评并分类为误解类与非文案类缺陷。"""
    label = "评价导出表格"
    rows, hmap = _open_csv(csv_text, label)
    col_id, col_sku, col_rating, col_text = _require_cols(hmap, label, (
        ("Review ID", ("review id", "review_id")), ("SKU", ("sku",)),
        ("Rating", ("rating", "stars")), ("Review Text", ("review text", "review_text", "body", "content")),
    ))
    col_pname, col_cat, col_phrase = _col(hmap, ("product name", "product_name")), _col(hmap, ("category",)), _col(hmap, ("issue phrase", "issue_phrase"))
    reviews: list[ParsedReviewRow] = []
    for idx, row in enumerate(rows, start=2):
        rid, sku, body = _cell(row, col_id), _cell(row, col_sku), _cell(row, col_text)
        if not rid or not sku or not body:
            raise ContractViolationError(f"{label}第 {idx} 行缺少评价编号、SKU 或正文内容。")
        rating = _csv_int(_cell(row, col_rating), label, idx, "Rating", min_val=1)
        if rating > 5:
            raise ContractViolationError(f"{label}第 {idx} 行的「Rating」必须在 1 到 5 之间：{rating}。")
        cat = _classify_review(body, _cell(row, col_cat))
        fb = "使用预期与详情说明不一致" if cat == "misunderstanding" else ("硬件或质量问题" if cat == "hardware_defect" else "物流或通用反馈")
        reviews.append(ParsedReviewRow(review_id=rid, sku=sku, product_name=_cell(row, col_pname) or sku, rating=rating, review_text=body, category=cat, issue_phrase=_cell(row, col_phrase) or fb))
    return ParsedReviewsCsv(total_reviews=len(reviews), negative_review_count=sum(1 for r in reviews if r.rating <= 3), reviews=tuple(reviews))


class ColdStartDiagnoseInput(_StrictModel):
    """Day-1 离线 CSV 零凭据冷启动体检输入契约。"""

    tenant_id: str = Field(default="tnt_cold_start", min_length=1)
    store_id: str = Field(default="str_cold_start", min_length=1)
    brand_id: str | None = None
    orders_csv: str | None = None
    products_csv: str | None = None
    ads_csv: str | None = None
    reviews_csv: str | None = None
    discount_policies: tuple[DiscountCodePolicyInput, ...] = ()
    estimated_cogs_ratio: Decimal = Decimal("0.32")
    estimated_fulfillment_ratio: Decimal = Decimal("0.12")
    estimated_payment_fee_ratio: Decimal = Decimal("0.029")

    @field_validator("estimated_cogs_ratio", "estimated_fulfillment_ratio", "estimated_payment_fee_ratio", mode="before")
    @classmethod
    def _val_ratios(cls, value: Any, info: Any) -> Decimal:
        if isinstance(value, bool):
            raise ValueError(f"{info.field_name} must be numeric")
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        cap = Decimal("0.20") if info.field_name == "estimated_payment_fee_ratio" else Decimal("0.95")
        if not dec.is_finite() or dec < Decimal("0") or dec > cap:
            raise ValueError(f"{info.field_name} must be in [0, {cap}]")
        return dec

    @model_validator(mode="after")
    def _require_any_csv(self) -> ColdStartDiagnoseInput:
        if not any(isinstance(c, str) and c.strip() for c in (self.orders_csv, self.products_csv, self.ads_csv, self.reviews_csv)):
            raise ValueError("请至少提供一份导出表格（订单、商品、广告或评价表）进行离线体检。")
        return self


class ColdStartDiagnosticReport(_StrictModel):
    """Day-1 零凭据冷启动体检报告（串联 4 项真实确定性算子）。"""

    tenant_id: str
    store_id: str
    brand_mode: str
    brand_name: str
    vertical_id: str | None
    currency: str
    cm3_floor_pct: Decimal
    mode_label: str
    parsed_orders: ParsedOrdersCsv | None
    parsed_products: ParsedProductsCsv | None
    parsed_ads: ParsedAdsCsv | None
    parsed_reviews: ParsedReviewsCsv | None
    revenue_profit_summary: dict[str, Any]
    leaked_discounts: dict[str, Any] | None
    burning_ad_groups: dict[str, Any] | None
    product_compliance_issues: tuple[dict[str, Any], ...]
    fixable_review_clusters: dict[str, Any] | None
    day2_upgrade_checklist: tuple[str, ...]
    summary_plain: str


def _infer_policy(code: str) -> DiscountCodePolicyInput:
    up = code.upper()
    if any(t in up for t in ("STAFF", "EMP", "INTERNAL")):
        return DiscountCodePolicyInput(code=code, scope_type="INTERNAL_STAFF", expected_segment="STAFF", daily_usage_cap=3, max_discount_pct=Decimal("25.0"))
    if any(t in up for t in ("KOL", "CREATOR", "INF")):
        return DiscountCodePolicyInput(code=code, scope_type="KOL_EXCLUSIVE", expected_segment="KOL", daily_usage_cap=10, max_discount_pct=Decimal("15.0"))
    if any(t in up for t in ("FIRST", "WELCOME", "NEW")):
        return DiscountCodePolicyInput(code=code, scope_type="FIRST_ORDER", expected_segment="NEW_CUSTOMER", daily_usage_cap=15, max_discount_pct=Decimal("15.0"))
    return DiscountCodePolicyInput(code=code, scope_type="VIP_ONLY", expected_segment="VIP", daily_usage_cap=10, max_discount_pct=Decimal("20.0"))


def run_csv_cold_start_diagnosis(
    raw_input: ColdStartDiagnoseInput | dict[str, Any],
) -> ColdStartDiagnosticReport:
    """零 API 凭据运行离线表格体检：去重营收毛利、折扣码失血、广告止损、商品合规与差评改稿。"""
    data = validate_operator_input(ColdStartDiagnoseInput, raw_input)
    reg = get_default_pack_registry()
    resolved_brand: Any | None = None
    resolved_vertical: Any | None = None
    if data.brand_id is None or data.brand_id.strip().casefold() == "neutral_default":
        brand_mode, brand_name, vertical_id, floor_pct = "neutral_default", "通用中立评估模式", None, NEUTRAL_DEFAULT_FLOOR_PCT
    else:
        try:
            resolved_brand = reg.get_brand_pack(data.brand_id)
        except KeyError as exc:
            raise ContractViolationError(f"未找到品牌配置包：{data.brand_id!r}") from exc
        resolved_vertical = reg.get_vertical_pack(resolved_brand.vertical_id)
        brand_mode, brand_name = resolved_brand.brand_id, resolved_brand.brand_name
        vertical_id, floor_pct = resolved_vertical.vertical_id, _pct(resolved_brand.cm3_floor_pct)

    parsed_orders = parse_shopify_orders_csv(data.orders_csv) if data.orders_csv else None
    parsed_products = parse_shopify_products_csv(data.products_csv) if data.products_csv else None
    parsed_ads = parse_ads_csv(data.ads_csv) if data.ads_csv else None
    parsed_reviews = parse_reviews_csv(data.reviews_csv) if data.reviews_csv else None
    currency = parsed_orders.currency if parsed_orders else "USD"
    ad_spend_est = parsed_ads.total_spend if parsed_ads else Decimal("0.00")

    leaked_dict: dict[str, Any] | None = None
    if parsed_orders is not None:
        net_merch = max(Decimal("0.00"), _money(parsed_orders.gross_subtotal - parsed_orders.total_refunded))
        est_cm3 = _money(
            net_merch - _money(net_merch * data.estimated_cogs_ratio)
            - _money(net_merch * data.estimated_fulfillment_ratio)
            - _money(parsed_orders.net_total_collected * data.estimated_payment_fee_ratio) - ad_spend_est
        )
        est_cm3_pct = _pct(est_cm3 * _HUNDRED / net_merch) if net_merch > Decimal("0.00") else Decimal("0.0")
        revenue_profit_summary: dict[str, Any] = {
            "currency": currency, "raw_row_count": parsed_orders.raw_row_count,
            "unique_order_count": parsed_orders.unique_order_count,
            "deduplicated_rows_count": parsed_orders.deduplicated_rows_count,
            "total_units_sold": parsed_orders.total_units_sold, "gross_subtotal": str(parsed_orders.gross_subtotal),
            "total_discounts": str(parsed_orders.total_discounts), "total_refunded": str(parsed_orders.total_refunded),
            "net_total_collected": str(parsed_orders.net_total_collected), "estimated_ad_spend": str(ad_spend_est),
            "estimated_cm3_amount": str(est_cm3), "estimated_cm3_pct": str(est_cm3_pct),
            "cm3_floor_pct": str(floor_pct), "is_above_floor": est_cm3_pct >= floor_pct,
        }
        redemptions = [
            DiscountRedemptionRecord(
                order_id=o.order_id, code=o.discount_code, customer_id=o.customer_id,
                is_new_customer=o.is_new_customer, customer_segment=o.customer_segment,
                order_subtotal=o.subtotal, discount_amount=o.discount_amount, redeemed_at_hour=o.redeemed_at_hour,
            )
            for o in parsed_orders.orders if o.discount_code and o.subtotal > Decimal("0.00")
        ]
        policies = list(data.discount_policies) if data.discount_policies else [_infer_policy(c) for c in dict.fromkeys(r.code for r in redemptions)]
        if policies:
            leaked_dict = detect_leaked_discount_codes(
                {"tenant_id": data.tenant_id, "store_id": data.store_id, "currency": currency, "policies": [p.model_dump() for p in policies], "redemptions": [r.model_dump() for r in redemptions]},
                brand_pack=resolved_brand,
            ).model_dump(mode="json")
    else:
        revenue_profit_summary = {
            "currency": currency, "unique_order_count": 0, "deduplicated_rows_count": 0,
            "cm3_floor_pct": str(floor_pct), "note_plain": "未提供订单导出表，跳过营收去重与折扣码失血体检。",
        }

    burning_ads: dict[str, Any] | None = None
    if parsed_ads is not None:
        fr = float(floor_pct / _HUNDRED)
        burning_ads = evaluate_ad_campaigns(
            {
                "tenant_id": data.tenant_id, "store_id": data.store_id,
                "campaigns": [
                    {"campaign_id": c.campaign_id, "channel": c.channel, "campaign_name": c.campaign_name, "sku": c.sku, "spend_7d_usd": float(c.spend_7d_usd), "platform_roas": float(c.platform_roas), "real_net_margin_ratio": float(c.real_net_margin_ratio), "inventory_days": float(c.inventory_days), "stock_units": c.stock_units}
                    for c in parsed_ads.campaigns
                ],
                "margin_floor_ratio": fr, "p0_margin_cutoff": round(max(0.01, fr - 0.05), 4), "p2_margin_cutoff": round(min(0.99, fr + 0.02), 4),
            },
            brand_pack=resolved_brand,
        ).model_dump(mode="json")

    compliance_issues: list[dict[str, Any]] = []
    if parsed_products is not None:
        ref_now = datetime(2026, 12, 31, 0, 0, 0, tzinfo=timezone.utc)
        future_exp = ref_now + timedelta(days=365)
        for prod in parsed_products.products:
            markets = (prod.target_markets or ("US",)) if resolved_vertical else ("GLOBAL",)
            req_specs = tuple(resolved_vertical.compliance_profile.required_specs) if resolved_vertical else ()
            trademarks = resolved_brand.competitor_trademarks if resolved_brand else ()
            certs = [{"market": markets[0], "cert_type": c, "expires_at": future_exp, "certificate_id": f"CSV-{prod.sku}-{c}"} for c in prod.certifications]
            comp = audit_product_compliance(
                {"tenant_id": data.tenant_id, "store_id": data.store_id, "sku": prod.sku, "product_type": prod.product_type, "title": prod.title, "body_html": prod.body_html, "price": prod.price, "inventory_quantity": prod.inventory_quantity, "target_markets": markets, "certifications": certs, "specs": dict(prod.specs), "verified_spec_source": dict(prod.specs), "required_specs": req_specs, "competitor_trademarks": trademarks, "reference_time": ref_now},
                brand_pack=resolved_brand, vertical_pack=resolved_vertical,
            )
            compliance_issues.append({"sku": prod.sku, "title": prod.title, "passed": comp.passed, "blocking_count": len(comp.blocking_violations), "blocking_violations": [v.model_dump(mode="json") for v in comp.blocking_violations]})

    voc_dict: dict[str, Any] | None = None
    if parsed_reviews is not None and parsed_reviews.negative_review_count > 0:
        neg_rows = [r for r in parsed_reviews.reviews if r.rating <= 3]
        grouped_rev: dict[tuple[str, str, str], list[ParsedReviewRow]] = defaultdict(list)
        for r in neg_rows:
            grouped_rev[(r.sku, r.category, r.issue_phrase)].append(r)
        clusters = [
            {
                "cluster_id": f"CSV-CLU-{c_idx:03d}", "sku": sku, "product_name": items[0].product_name,
                "issue_phrase": phrase, "review_count": len(items), "category": cat,
                "sample_quotes": tuple(r.review_text for r in items[:3]),
                "root_cause_plain": f"离线评价汇总发现 {len(items)} 条集中反馈：{phrase}",
                "current_pdp_copy": f"{items[0].product_name} 现有详情说明缺少针对「{phrase}」的前置提示",
                "suggested_pdp_copy": f"在 {items[0].product_name} 首屏参数与开箱提示卡补充「{phrase}」清晰指引",
                "estimated_monthly_saving_usd": float(len(items) * 35),
            }
            for c_idx, ((sku, cat, phrase), items) in enumerate(sorted(grouped_rev.items()), start=1)
        ]
        voc_dict = analyze_voc_misunderstandings({"tenant_id": data.tenant_id, "store_id": data.store_id, "window_days": 14, "total_negative_reviews": len(neg_rows), "clusters": clusters}).model_dump(mode="json")

    leak_cnt = leaked_dict["leaked_code_count"] if leaked_dict else 0
    ad_p0 = burning_ads["p0_count"] if burning_ads else 0
    comp_fail = sum(1 for item in compliance_issues if not item["passed"])
    voc_fix = voc_dict["fixable_count"] if voc_dict else 0

    return ColdStartDiagnosticReport(
        tenant_id=data.tenant_id, store_id=data.store_id, brand_mode=brand_mode,
        brand_name=brand_name, vertical_id=vertical_id, currency=currency,
        cm3_floor_pct=floor_pct, mode_label="离线表格零凭据冷启动体检",
        parsed_orders=parsed_orders, parsed_products=parsed_products,
        parsed_ads=parsed_ads, parsed_reviews=parsed_reviews,
        revenue_profit_summary=revenue_profit_summary, leaked_discounts=leaked_dict,
        burning_ad_groups=burning_ads, product_compliance_issues=tuple(compliance_issues),
        fixable_review_clusters=voc_dict, day2_upgrade_checklist=DAY2_UPGRADE_CHECKLIST,
        summary_plain=(
            f"已完成零凭据离线体检（{brand_name}，净利底线 {floor_pct}%）：检出 {leak_cnt} 枚泄露折扣码、"
            f"{ad_p0} 组需立即暂停广告、{comp_fail} 款合规阻塞商品、{voc_fix} 条可通过改稿缓解的误解差评。"
        ),
    )


__all__ = [
    "ColdStartDiagnoseInput", "ColdStartDiagnosticReport", "DAY2_UPGRADE_CHECKLIST",
    "NEUTRAL_DEFAULT_FLOOR_PCT", "ParsedAdCampaignRow", "ParsedAdsCsv", "ParsedOrderHeader",
    "ParsedOrderLineItem", "ParsedOrdersCsv", "ParsedProductRecord", "ParsedProductsCsv",
    "ParsedReviewRow", "ParsedReviewsCsv", "parse_ads_csv", "parse_reviews_csv",
    "parse_shopify_orders_csv", "parse_shopify_products_csv", "run_csv_cold_start_diagnosis",
]
