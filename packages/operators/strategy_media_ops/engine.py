"""选品策略与视觉视频工厂引擎：价格带洼地、单卖点收敛、4 角色毛利矩阵、9 主图实审与 15s 分镜校验。"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
    from ..visual_theme_ops import audit_product_image
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry
    from visual_theme_ops import audit_product_image

DEFAULT_CM3_FLOOR_PCT = Decimal("28.0")
REQUIRED_SKU_ROLES: tuple[Literal["MAIN", "BUNDLE", "GIFT", "ACCESSORY"], ...] = (
    "MAIN",
    "BUNDLE",
    "GIFT",
    "ACCESSORY",
)
EXPECTED_VIDEO_PHASES: tuple[Literal["hook", "comparison", "cta"], ...] = (
    "hook",
    "comparison",
    "cta",
)


def _compile_claim_term_pattern(term: str) -> re.Pattern[str]:
    """Compile an industry forbidden-claim term into a boundary/inflection-aware regex."""
    cleaned = term.strip()
    if re.search(r"[\u4e00-\u9fff]", cleaned):
        parts = [re.escape(p) for p in cleaned.split()]
        return re.compile(r"\s*".join(parts))
    tokens = cleaned.split()
    regex_parts: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low == "cure":
            regex_parts.append(r"cure(?:s|d|ing)?")
        elif low == "prevent":
            regex_parts.append(r"prevent(?:s|ed|ing)?")
        elif low == "treat":
            regex_parts.append(r"treat(?:s|ed|ing)?")
        elif low == "kill":
            regex_parts.append(r"kill(?:s|ed|ing)?")
        elif low == "treatment":
            regex_parts.append(r"(?:treatment|cure|drug|therapy)")
        else:
            regex_parts.append(re.escape(tok))
    expr = r"[-\s]+".join(regex_parts)
    prefix = r"\b" if cleaned and cleaned[0].isalnum() else ""
    suffix = r"\b" if cleaned and cleaned[-1].isalnum() else ""
    return re.compile(f"{prefix}{expr}{suffix}", re.IGNORECASE)


def _build_claim_patterns_from_terms(terms: tuple[str, ...]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    seen: set[str] = set()
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for term in terms:
        key = term.strip().casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        compiled.append((term.strip(), _compile_claim_term_pattern(term)))
    return tuple(compiled)


def _default_all_forbidden_claim_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    reg = get_default_pack_registry()
    terms: list[str] = []
    for vp in reg.list_vertical_packs():
        terms.extend(vp.compliance_profile.forbidden_claim_terms)
    return _build_claim_patterns_from_terms(tuple(terms))


FORBIDDEN_CLAIM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    _default_all_forbidden_claim_patterns()
)


def _resolve_brand_and_vertical(
    *,
    brand_pack: Any | None = None,
    vertical_pack: Any | None = None,
    tenant_id: str | None = None,
    store_id: str | None = None,
) -> tuple[Any | None, Any | None]:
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
    if resolved_brand is None and tenant_id and store_id:
        found = reg.resolve_by_tenant_store(tenant_id, store_id)
        if found is not None:
            resolved_brand = found[0]
            if resolved_vertical is None:
                resolved_vertical = found[1]
    if resolved_brand is not None and resolved_vertical is None:
        resolved_vertical = reg.get_vertical_pack(resolved_brand.vertical_id)
    return resolved_brand, resolved_vertical

_MULTI_CLAIM_DELIMITERS: tuple[tuple[str, str], ...] = (
    (";", "semicolon ';'"),
    ("；", "Chinese semicolon '；'"),
    ("|", "pipe '|'"),
    (" + ", "plus separator ' + '"),
    (" / ", "slash separator ' / '"),
    (" & ", "ampersand separator ' & '"),
)

_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_EN_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_TWO_DECIMAL = Decimal("0.01")
_ONE_DECIMAL = Decimal("0.1")


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_TWO_DECIMAL, rounding=ROUND_HALF_UP)


def _q1(value: Decimal) -> Decimal:
    return value.quantize(_ONE_DECIMAL, rounding=ROUND_HALF_UP)


def _fmt_price_num(value: Decimal) -> str:
    if value == value.to_integral_value():
        return f"{int(value)}"
    return f"{_q2(value):.2f}"


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# Shared Validators
# ---------------------------------------------------------------------------


def check_medical_or_exaggerated_claims(
    text: str,
    *,
    vertical_pack: Any | None = None,
    brand_pack: Any | None = None,
) -> list[str]:
    """检测中英文高风险医疗功效或夸大绝对化宣称，返回命中词条列表。"""
    if not text or not text.strip():
        return []
    _brand, resolved_vertical = _resolve_brand_and_vertical(
        brand_pack=brand_pack,
        vertical_pack=vertical_pack,
    )
    if resolved_vertical is not None:
        patterns = _build_claim_patterns_from_terms(
            resolved_vertical.compliance_profile.forbidden_claim_terms
        )
    else:
        patterns = FORBIDDEN_CLAIM_PATTERNS
    hits: list[str] = []
    for label, pattern in patterns:
        if pattern.search(text):
            hits.append(label)
    return hits


def validate_single_selling_point(
    core_selling_point: str,
    selling_points: tuple[str, ...] | list[str] = (),
    *,
    vertical_pack: Any | None = None,
    brand_pack: Any | None = None,
) -> str:
    """强制收敛为单一主卖点，拦截多卖点拼盘分隔符与医疗/夸大宣称。"""
    core = core_selling_point.strip() if isinstance(core_selling_point, str) else ""
    if not core:
        raise ContractViolationError("SELLING_POINT_BLANK: core_selling_point must not be blank")

    if len(selling_points) > 1:
        raise ContractViolationError(
            f"SINGLE_SELLING_POINT_VIOLATED: expected at most 1 selling point, got {len(selling_points)}"
        )

    for raw_pt in selling_points:
        if not isinstance(raw_pt, str) or not raw_pt.strip():
            raise ContractViolationError(
                "SELLING_POINT_BLANK: selling_points entries must not be blank"
            )
        cleaned_pt = raw_pt.strip()
        if cleaned_pt != core:
            raise ContractViolationError(
                "SINGLE_SELLING_POINT_VIOLATED: selling_points entry must match core_selling_point"
            )

    for token, desc in _MULTI_CLAIM_DELIMITERS:
        if token in core:
            raise ContractViolationError(
                f"SINGLE_SELLING_POINT_VIOLATED: concatenated multi-claim delimiter {desc} found in core_selling_point"
            )

    enum_clauses = [part.strip() for part in core.split("、") if part.strip()]
    if len(enum_clauses) >= 3:
        raise ContractViolationError(
            f"SINGLE_SELLING_POINT_VIOLATED: core_selling_point contains {len(enum_clauses)} '、' clauses (max 2)"
        )

    claim_hits = check_medical_or_exaggerated_claims(
        core,
        vertical_pack=vertical_pack,
        brand_pack=brand_pack,
    )
    if claim_hits:
        raise ContractViolationError(
            f"MEDICAL_OR_EXAGGERATED_CLAIM_BLOCKED: forbidden claim(s) {claim_hits} in core_selling_point"
        )
    return core


# ---------------------------------------------------------------------------
# 1) Price Band Valley Analysis
# ---------------------------------------------------------------------------


class PriceBandSpec(_StrictModel):
    low: Decimal = Field(ge=Decimal("0"))
    high: Decimal = Field(gt=Decimal("0"))

    @model_validator(mode="after")
    def _validate_bounds(self) -> PriceBandSpec:
        if self.high <= self.low:
            raise ValueError(f"band high ({self.high}) must exceed low ({self.low})")
        return self


class PriceBandValleyRequest(_StrictModel):
    competitor_prices: tuple[Decimal, ...] = Field(min_length=1)
    breakeven_price: Decimal = Field(gt=Decimal("0"))
    band_width: Decimal = Field(default=Decimal("30.00"), gt=Decimal("0"))
    min_band_start: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_band_end: Decimal | None = Field(default=None, gt=Decimal("0"))
    currency_symbol: str = Field(default="$", min_length=1)
    target_margin_cushion_pct: Decimal = Field(default=DEFAULT_CM3_FLOOR_PCT, ge=Decimal("0"), lt=Decimal("100"))
    bands: tuple[PriceBandSpec, ...] | None = None

    @field_validator("competitor_prices")
    @classmethod
    def _validate_positive_prices(cls, value: tuple[Decimal, ...]) -> tuple[Decimal, ...]:
        for price in value:
            if price <= Decimal("0"):
                raise ValueError(f"competitor price must be > 0, got {price}")
        return value


class PriceBandBucket(_StrictModel):
    label: str = Field(min_length=1)
    low: Decimal
    high: Decimal
    count: int = Field(ge=0)
    share_pct: Decimal = Field(ge=Decimal("0"))
    is_profitable: bool
    is_valley: bool


class PriceBandValleyOutput(_StrictModel):
    currency_symbol: str
    sample_count: int
    breakeven_price: Decimal
    bands: tuple[PriceBandBucket, ...]
    top_band_label: str
    top_band_share_pct: Decimal
    hhi_index: Decimal
    concentration_level: Literal["HIGH", "MODERATE", "LOW"]
    opportunity_band_label: str
    opportunity_band_low: Decimal
    opportunity_band_high: Decimal
    opportunity_band_competitor_count: int
    opportunity_band_share_pct: Decimal
    recommended_price: Decimal
    rationale: str


def _resolve_price_bands(req: PriceBandValleyRequest) -> list[PriceBandSpec]:
    if req.bands is not None:
        if not req.bands:
            raise ContractViolationError("bands must not be empty when provided")
        sorted_bands = sorted(req.bands, key=lambda b: (b.low, b.high))
        for prev, curr in zip(sorted_bands, sorted_bands[1:]):
            if curr.low < prev.high:
                raise ContractViolationError(
                    f"Overlapping price bands: [{prev.low}, {prev.high}] and [{curr.low}, {curr.high}]"
                )
        return sorted_bands

    min_p = min(req.competitor_prices)
    max_p = max(req.competitor_prices)
    width = req.band_width
    if req.min_band_start is not None:
        start = req.min_band_start
    else:
        start = (min_p // width) * width
    end_target = req.max_band_end if req.max_band_end is not None else max(max_p, req.breakeven_price + width)
    if end_target <= start:
        raise ContractViolationError("max_band_end must exceed min_band_start")

    specs: list[PriceBandSpec] = []
    cursor = start
    while cursor < end_target:
        next_edge = cursor + width
        specs.append(PriceBandSpec(low=cursor, high=next_edge))
        cursor = next_edge
    return specs


def _pick_charm_price(low: Decimal, high: Decimal, breakeven_price: Decimal) -> Decimal:
    floor_allowed = max(low, breakeven_price)
    if high <= floor_allowed:
        return _q2(high)
    top_ten = ((high - Decimal("0.01")) // Decimal("10")) * Decimal("10") - Decimal("0.01")
    if floor_allowed <= top_ten <= high:
        return _q2(top_ten)
    mid = (floor_allowed + high) / Decimal("2")
    mid_charm = Decimal(int(mid)) + Decimal("0.99")
    if floor_allowed <= mid_charm <= high:
        return _q2(mid_charm)
    return _q2(mid)


def analyze_price_band_valleys(
    raw_input: PriceBandValleyRequest | dict[str, Any],
) -> PriceBandValleyOutput:
    """分析竞品价格带集中度（Top 占比 / HHI），定位高于保本线的低密度利润洼地。"""
    req = validate_operator_input(PriceBandValleyRequest, raw_input)
    band_specs = _resolve_price_bands(req)

    counts = [0] * len(band_specs)
    for price in req.competitor_prices:
        assigned = False
        for idx, spec in enumerate(band_specs):
            is_last = idx == len(band_specs) - 1
            if (spec.low <= price <= spec.high) if is_last else (spec.low <= price < spec.high):
                counts[idx] += 1
                assigned = True
                break
        if not assigned:
            raise ContractViolationError(
                f"Competitor price {price} falls outside configured price bands "
                f"[{band_specs[0].low}, {band_specs[-1].high}]"
            )

    total = len(req.competitor_prices)
    shares: list[Decimal] = [
        _q1(Decimal(count) * Decimal("100") / Decimal(total))
        for count in counts
    ]
    hhi = _q1(sum((share * share for share in shares), Decimal("0")))
    if hhi >= Decimal("2500"):
        conc_level: Literal["HIGH", "MODERATE", "LOW"] = "HIGH"
    elif hhi >= Decimal("1500"):
        conc_level = "MODERATE"
    else:
        conc_level = "LOW"

    strict_profitable_indices = [
        idx for idx, spec in enumerate(band_specs) if spec.low >= req.breakeven_price
    ]
    profitable_indices = strict_profitable_indices or [
        idx for idx, spec in enumerate(band_specs) if spec.high > req.breakeven_price
    ]
    if not profitable_indices:
        raise ContractViolationError(
            f"No profitable price band exists above breakeven_price {req.breakeven_price}"
        )

    valley_idx = min(profitable_indices, key=lambda idx: (counts[idx], band_specs[idx].low))
    top_idx = max(range(len(band_specs)), key=lambda idx: (counts[idx], -idx))

    sym = req.currency_symbol
    buckets: list[PriceBandBucket] = []
    for idx, spec in enumerate(band_specs):
        label = f"{sym}{_fmt_price_num(spec.low)}–{sym}{_fmt_price_num(spec.high)}"
        buckets.append(
            PriceBandBucket(
                label=label,
                low=_q2(spec.low),
                high=_q2(spec.high),
                count=counts[idx],
                share_pct=shares[idx],
                is_profitable=(idx in profitable_indices),
                is_valley=(idx == valley_idx),
            )
        )

    valley_bucket = buckets[valley_idx]
    top_bucket = buckets[top_idx]
    recommended = _pick_charm_price(valley_bucket.low, valley_bucket.high, req.breakeven_price)
    rationale = (
        f"竞品最拥挤价格带为 {top_bucket.label}（占比 {top_bucket.share_pct:.1f}%，HHI {hhi:.1f}）；"
        f"{valley_bucket.label} 高于保本价 {sym}{_q2(req.breakeven_price):.2f} 且仅 "
        f"{valley_bucket.count} 款竞品（占比 {valley_bucket.share_pct:.1f}%），建议卡位 {sym}{recommended:.2f}。"
    )
    return PriceBandValleyOutput(
        currency_symbol=sym,
        sample_count=total,
        breakeven_price=_q2(req.breakeven_price),
        bands=tuple(buckets),
        top_band_label=top_bucket.label,
        top_band_share_pct=top_bucket.share_pct,
        hhi_index=hhi,
        concentration_level=conc_level,
        opportunity_band_label=valley_bucket.label,
        opportunity_band_low=valley_bucket.low,
        opportunity_band_high=valley_bucket.high,
        opportunity_band_competitor_count=valley_bucket.count,
        opportunity_band_share_pct=valley_bucket.share_pct,
        recommended_price=recommended,
        rationale=rationale,
    )


# ---------------------------------------------------------------------------
# 2) Strategy & 4-Role Pricing Matrix
# ---------------------------------------------------------------------------


class SkuPricingRoleInput(_StrictModel):
    role: Literal["MAIN", "BUNDLE", "GIFT", "ACCESSORY"]
    role_label: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    unit_cogs: Decimal = Field(ge=Decimal("0"))
    fulfillment_cost: Decimal = Field(ge=Decimal("0"))
    payment_fee_rate: Decimal = Field(default=Decimal("0.029"), ge=Decimal("0"), lt=Decimal("1"))
    ad_cost_rate: Decimal = Field(default=Decimal("0.071"), ge=Decimal("0"), lt=Decimal("1"))
    target_price: Decimal = Field(ge=Decimal("0"))
    coupon_discount_pct: Decimal = Field(default=Decimal("0.0"), ge=Decimal("0"), le=Decimal("100"))

    @model_validator(mode="after")
    def _validate_var_rates(self) -> SkuPricingRoleInput:
        if self.payment_fee_rate + self.ad_cost_rate >= Decimal("1"):
            raise ValueError("payment_fee_rate + ad_cost_rate must be < 1.0")
        return self


class StrategyPricingRequest(_StrictModel):
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    core_selling_point: str = Field(min_length=1)
    selling_points: tuple[str, ...] = ()
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    currency_symbol: str = Field(default="$", min_length=1)
    cm3_floor_pct: Decimal = Field(default=DEFAULT_CM3_FLOOR_PCT, gt=Decimal("0"), lt=Decimal("100"))
    sku_roles: tuple[SkuPricingRoleInput, ...] = Field(min_length=4, max_length=4)
    enforce_floor: bool = False

    @model_validator(mode="after")
    def _validate_roles(self) -> StrategyPricingRequest:
        roles = [item.role for item in self.sku_roles]
        if set(roles) != set(REQUIRED_SKU_ROLES):
            raise ValueError(
                f"sku_roles must contain exactly one each of {REQUIRED_SKU_ROLES}, got {tuple(roles)}"
            )
        return self


class SkuPricingRoleRow(_StrictModel):
    role: Literal["MAIN", "BUNDLE", "GIFT", "ACCESSORY"]
    role_label: str
    sku: str
    title: str
    cost_and_fulfillment: Decimal
    breakeven_price: Decimal
    target_price: Decimal
    coupon_discount_pct: Decimal
    after_coupon_price: Decimal
    after_coupon_cm3_amount: Decimal
    after_coupon_cm3_pct: Decimal
    below_cm3_floor: bool
    status_label: str


class StrategyPricingOutput(_StrictModel):
    tenant_id: str
    store_id: str
    sku: str
    product_name: str
    currency_code: str
    currency_symbol: str
    core_selling_point: str
    selling_point_converged: bool
    cm3_floor_pct: Decimal
    rows: tuple[SkuPricingRoleRow, ...]
    any_below_floor: bool
    floor_violations: tuple[str, ...]


def build_strategy_and_pricing_matrix(
    raw_input: StrategyPricingRequest | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    vertical_pack: Any | None = None,
) -> StrategyPricingOutput:
    """构建单卖点收敛策略与 4 角色 SKU（主品/套装/赠品/配件）券后毛利定价矩阵。"""
    explicit_floor = (
        isinstance(raw_input, dict) and "cm3_floor_pct" in raw_input
    ) or isinstance(raw_input, StrategyPricingRequest)
    req = validate_operator_input(StrategyPricingRequest, raw_input)
    resolved_brand, resolved_vertical = _resolve_brand_and_vertical(
        brand_pack=brand_pack,
        vertical_pack=vertical_pack,
        tenant_id=req.tenant_id,
        store_id=req.store_id,
    )
    if brand_pack is not None and resolved_brand is not None:
        req = req.model_copy(update={"cm3_floor_pct": resolved_brand.cm3_floor_pct})
    elif not explicit_floor and resolved_brand is not None:
        req = req.model_copy(update={"cm3_floor_pct": resolved_brand.cm3_floor_pct})

    core_point = validate_single_selling_point(
        req.core_selling_point,
        req.selling_points,
        vertical_pack=resolved_vertical,
        brand_pack=resolved_brand,
    )

    gift_ref: str | None = None
    if resolved_brand is not None:
        sm_fix = resolved_brand.demo_fixtures.get("strategy_media")
        if isinstance(sm_fix, dict) and isinstance(sm_fix.get("gift_exception_ref"), str):
            gift_ref = sm_fix["gift_exception_ref"].strip() or None
        elif resolved_brand.default_exceptions:
            gift_ref = resolved_brand.default_exceptions[0].rule_ref
    gift_status_label = f"赠品免检（{gift_ref}）" if gift_ref else "赠品免检"

    role_order = {role: idx for idx, role in enumerate(REQUIRED_SKU_ROLES)}
    ordered_inputs = sorted(req.sku_roles, key=lambda item: role_order[item.role])

    rows: list[SkuPricingRoleRow] = []
    violations: list[str] = []

    for item in ordered_inputs:
        fixed_cost = _q2(item.unit_cogs + item.fulfillment_cost)
        var_rate = item.payment_fee_rate + item.ad_cost_rate
        coupon_rate = item.coupon_discount_pct / Decimal("100")
        net_factor = Decimal("1") - var_rate
        coupon_factor = Decimal("1") - coupon_rate

        if coupon_factor > Decimal("0"):
            breakeven = _q2(fixed_cost / (coupon_factor * net_factor))
        else:
            breakeven = _q2(fixed_cost / net_factor)

        after_coupon = _q2(item.target_price * coupon_factor)
        cm3_amount = _q2(after_coupon * net_factor - fixed_cost)

        if item.role == "GIFT":
            cm3_pct = Decimal("0.0")
            below_floor = False
            status_label = gift_status_label
        else:
            if after_coupon > Decimal("0"):
                cm3_pct = _q1(cm3_amount * Decimal("100") / after_coupon)
            else:
                cm3_pct = Decimal("-100.0")
            below_floor = (
                item.target_price < breakeven
                or after_coupon <= Decimal("0")
                or cm3_pct < req.cm3_floor_pct
            )
            if below_floor:
                status_label = f"低于 {req.cm3_floor_pct:.1f}% 底线"
                violations.append(
                    f"{item.role}:{item.sku} after_coupon_cm3_pct={cm3_pct:.1f}% "
                    f"(target={item.target_price:.2f}, breakeven={breakeven:.2f}, floor={req.cm3_floor_pct:.1f}%)"
                )
            else:
                status_label = "毛利健康"

        rows.append(
            SkuPricingRoleRow(
                role=item.role,
                role_label=item.role_label,
                sku=item.sku,
                title=item.title,
                cost_and_fulfillment=fixed_cost,
                breakeven_price=breakeven,
                target_price=_q2(item.target_price),
                coupon_discount_pct=_q1(item.coupon_discount_pct),
                after_coupon_price=after_coupon,
                after_coupon_cm3_amount=cm3_amount,
                after_coupon_cm3_pct=cm3_pct,
                below_cm3_floor=below_floor,
                status_label=status_label,
            )
        )

    if req.enforce_floor and violations:
        raise ContractViolationError(
            "CM3_FLOOR_BREACH / CM3_FLOOR_VIOLATED: " + "; ".join(violations)
        )

    return StrategyPricingOutput(
        tenant_id=req.tenant_id,
        store_id=req.store_id,
        sku=req.sku,
        product_name=req.product_name,
        currency_code=req.currency_code.upper(),
        currency_symbol=req.currency_symbol,
        core_selling_point=core_point,
        selling_point_converged=True,
        cm3_floor_pct=_q1(req.cm3_floor_pct),
        rows=tuple(rows),
        any_below_floor=bool(violations),
        floor_violations=tuple(violations),
    )


# ---------------------------------------------------------------------------
# 3) 9:16 Video Storyboard & Timing Guard
# ---------------------------------------------------------------------------


class VideoSegmentInput(_StrictModel):
    phase: Literal["hook", "comparison", "cta"]
    time_range_label: str = Field(min_length=1)
    duration_sec: float = Field(gt=0.0)
    visual_note: str = Field(min_length=1)
    voiceover_script: str = Field(min_length=1)


class VideoStoryboardRequest(_StrictModel):
    video_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    aspect_ratio: str = Field(min_length=1)
    segments: tuple[VideoSegmentInput, ...] = Field(min_length=3, max_length=3)
    strict: bool = False
    max_duration_sec: float = Field(default=15.0, gt=0.0)
    max_cn_chars_per_sec: float = Field(default=5.5, gt=0.0)
    max_en_words_per_sec: float = Field(default=3.2, gt=0.0)


class VideoSegmentResult(_StrictModel):
    phase: Literal["hook", "comparison", "cta"]
    time_range_label: str
    duration_sec: float
    visual_note: str
    voiceover_script: str
    cn_chars_per_sec: float
    en_words_per_sec: float


class VideoStoryboardOutput(_StrictModel):
    video_id: str
    title: str
    aspect_ratio: str
    total_duration_sec: float
    passed: bool
    violations: tuple[str, ...]
    violation_messages: tuple[str, ...]
    segments: tuple[VideoSegmentResult, ...]


def validate_video_storyboard_and_timing(
    raw_input: VideoStoryboardRequest | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    vertical_pack: Any | None = None,
) -> VideoStoryboardOutput:
    """校验 9:16 竖版、三段式分镜、总时长 <=15.0s、口播语速及零医疗/夸大宣称。"""
    req = validate_operator_input(VideoStoryboardRequest, raw_input)

    violation_codes: list[str] = []
    violation_msgs: list[str] = []

    if req.aspect_ratio != "9:16":
        violation_codes.append("VIDEO_ASPECT_RATIO_INVALID")
        violation_msgs.append(f"Expected aspect_ratio '9:16', got '{req.aspect_ratio}'")

    phases = tuple(seg.phase for seg in req.segments)
    if phases != EXPECTED_VIDEO_PHASES:
        violation_codes.append("VIDEO_SEGMENT_STRUCTURE_INVALID")
        violation_msgs.append(
            f"Expected exact 3 ordered segments {EXPECTED_VIDEO_PHASES}, got {phases}"
        )

    total_duration = round(sum(seg.duration_sec for seg in req.segments), 2)
    if total_duration > req.max_duration_sec:
        violation_codes.append("VIDEO_DURATION_EXCEEDED_15S")
        violation_msgs.append(
            f"Video '{req.video_id}' total duration {total_duration:.2f}s exceeds {req.max_duration_sec:.2f}s ceiling"
        )

    title_claims = check_medical_or_exaggerated_claims(
        req.title,
        vertical_pack=vertical_pack,
        brand_pack=brand_pack,
    )
    if title_claims:
        violation_codes.append("VIDEO_MEDICAL_OR_EXAGGERATED_CLAIM")
        violation_msgs.append(f"Forbidden claim(s) {title_claims} in video title")

    evaluated_segments: list[VideoSegmentResult] = []
    for seg in req.segments:
        cn_count = len(_CJK_CHAR_RE.findall(seg.voiceover_script))
        en_count = len(_EN_WORD_RE.findall(seg.voiceover_script))
        cn_rate = round(cn_count / seg.duration_sec, 2)
        en_rate = round(en_count / seg.duration_sec, 2)

        if cn_count > 0 and cn_rate > req.max_cn_chars_per_sec:
            violation_codes.append("VIDEO_SPEECH_RATE_EXCEEDED_CN")
            violation_msgs.append(
                f"Segment '{seg.phase}' CN speech rate {cn_rate:.2f} chars/s exceeds {req.max_cn_chars_per_sec:.2f}"
            )
        if en_count > 0 and (cn_count == 0 or en_count >= 3) and en_rate > req.max_en_words_per_sec:
            violation_codes.append("VIDEO_SPEECH_RATE_EXCEEDED_EN")
            violation_msgs.append(
                f"Segment '{seg.phase}' EN speech rate {en_rate:.2f} words/s exceeds {req.max_en_words_per_sec:.2f}"
            )

        for field_label, text in (("visual_note", seg.visual_note), ("voiceover_script", seg.voiceover_script)):
            hits = check_medical_or_exaggerated_claims(
                text,
                vertical_pack=vertical_pack,
                brand_pack=brand_pack,
            )
            if hits:
                violation_codes.append("VIDEO_MEDICAL_OR_EXAGGERATED_CLAIM")
                violation_msgs.append(
                    f"Forbidden claim(s) {hits} in segment '{seg.phase}' {field_label}"
                )

        evaluated_segments.append(
            VideoSegmentResult(
                phase=seg.phase,
                time_range_label=seg.time_range_label,
                duration_sec=round(seg.duration_sec, 2),
                visual_note=seg.visual_note,
                voiceover_script=seg.voiceover_script,
                cn_chars_per_sec=cn_rate,
                en_words_per_sec=en_rate,
            )
        )

    passed = len(violation_codes) == 0
    if req.strict and not passed:
        raise ContractViolationError(
            f"VIDEO_STORYBOARD_REJECTED ({', '.join(dict.fromkeys(violation_codes))}): "
            + "; ".join(violation_msgs)
        )

    return VideoStoryboardOutput(
        video_id=req.video_id,
        title=req.title,
        aspect_ratio=req.aspect_ratio,
        total_duration_sec=total_duration,
        passed=passed,
        violations=tuple(dict.fromkeys(violation_codes)),
        violation_messages=tuple(violation_msgs),
        segments=tuple(evaluated_segments),
    )


# ---------------------------------------------------------------------------
# 4) Full Launch Media Pack (9 Images + 3 Videos + Matrix + Valley)
# ---------------------------------------------------------------------------


class MainImageAssetInput(_StrictModel):
    slot: int = Field(ge=1, le=9)
    title: str = Field(min_length=1)
    scene_label: str = Field(min_length=1)
    image_bytes: bytes = Field(min_length=1)
    min_width: int = Field(default=1000, ge=1)
    min_height: int = Field(default=1000, ge=1)


class MainImageAuditSummary(_StrictModel):
    slot: int
    title: str
    scene_label: str
    width: int
    height: int
    resolution: str
    border_white_ratio: float
    border_purity_pct: float
    image_backend: str
    passed: bool
    findings: tuple[str, ...]


class LaunchMediaPackRequest(_StrictModel):
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    core_selling_point: str = Field(min_length=1)
    selling_points: tuple[str, ...] = ()
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    currency_symbol: str = Field(default="$", min_length=1)
    cm3_floor_pct: Decimal = Field(default=DEFAULT_CM3_FLOOR_PCT, gt=Decimal("0"), lt=Decimal("100"))
    valley_request: PriceBandValleyRequest
    sku_roles: tuple[SkuPricingRoleInput, ...] = Field(min_length=4, max_length=4)
    main_images: tuple[MainImageAssetInput, ...] = Field(min_length=9, max_length=9)
    videos: tuple[VideoStoryboardRequest, ...] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def _validate_image_slots(self) -> LaunchMediaPackRequest:
        slots = [img.slot for img in self.main_images]
        if set(slots) != set(range(1, 10)):
            raise ValueError(f"main_images must contain unique slots 1..9, got {sorted(slots)}")
        return self


class LaunchMediaPackOutput(_StrictModel):
    tenant_id: str
    store_id: str
    sku: str
    product_name: str
    draft_status: Literal["DRAFT"]
    ready_for_approval: bool
    valley_analysis: PriceBandValleyOutput
    pricing_matrix: StrategyPricingOutput
    main_images: tuple[MainImageAuditSummary, ...]
    short_videos: tuple[VideoStoryboardOutput, ...]


def build_launch_media_pack(
    raw_input: LaunchMediaPackRequest | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    vertical_pack: Any | None = None,
) -> LaunchMediaPackOutput:
    """串联价格带洼地、单卖点与毛利硬底线、9 张主图像素实审与 3 条 15s 短视频强校验。"""
    explicit_floor = (
        isinstance(raw_input, dict) and "cm3_floor_pct" in raw_input
    ) or isinstance(raw_input, LaunchMediaPackRequest)
    req = validate_operator_input(LaunchMediaPackRequest, raw_input)
    resolved_brand, resolved_vertical = _resolve_brand_and_vertical(
        brand_pack=brand_pack,
        vertical_pack=vertical_pack,
        tenant_id=req.tenant_id,
        store_id=req.store_id,
    )
    effective_floor = (
        resolved_brand.cm3_floor_pct
        if (resolved_brand is not None and (brand_pack is not None or not explicit_floor))
        else req.cm3_floor_pct
    )

    valley_output = analyze_price_band_valleys(req.valley_request)
    pricing_output = build_strategy_and_pricing_matrix(
        {
            "tenant_id": req.tenant_id,
            "store_id": req.store_id,
            "sku": req.sku,
            "product_name": req.product_name,
            "core_selling_point": req.core_selling_point,
            "selling_points": req.selling_points,
            "currency_code": req.currency_code,
            "currency_symbol": req.currency_symbol,
            "cm3_floor_pct": effective_floor,
            "sku_roles": req.sku_roles,
            "enforce_floor": True,
        },
        brand_pack=resolved_brand if brand_pack is not None else None,
        vertical_pack=resolved_vertical,
    )

    image_summaries: list[MainImageAuditSummary] = []
    for img in sorted(req.main_images, key=lambda item: item.slot):
        audit_res = audit_product_image(
            {
                "image_bytes": img.image_bytes,
                "min_width": img.min_width,
                "min_height": img.min_height,
            }
        )
        finding_codes = tuple(f.rule_code for f in audit_res.findings)
        if not audit_res.passed:
            raise ContractViolationError(
                f"MAIN_IMAGE_AUDIT_FAILED: slot {img.slot} ({img.title}) failed pixel audit: {', '.join(finding_codes)}"
            )
        image_summaries.append(
            MainImageAuditSummary(
                slot=img.slot,
                title=img.title,
                scene_label=img.scene_label,
                width=audit_res.width,
                height=audit_res.height,
                resolution=f"{audit_res.width}x{audit_res.height}",
                border_white_ratio=audit_res.border_white_ratio,
                border_purity_pct=round(audit_res.border_white_ratio * 100.0, 1),
                image_backend=audit_res.image_backend,
                passed=audit_res.passed,
                findings=finding_codes,
            )
        )

    validated_videos: list[VideoStoryboardOutput] = []
    for video in req.videos:
        strict_video = video.model_copy(update={"strict": True})
        validated_videos.append(
            validate_video_storyboard_and_timing(
                strict_video,
                brand_pack=resolved_brand,
                vertical_pack=resolved_vertical,
            )
        )

    return LaunchMediaPackOutput(
        tenant_id=req.tenant_id,
        store_id=req.store_id,
        sku=req.sku,
        product_name=req.product_name,
        draft_status="DRAFT",
        ready_for_approval=True,
        valley_analysis=valley_output,
        pricing_matrix=pricing_output,
        main_images=tuple(image_summaries),
        short_videos=tuple(validated_videos),
    )


# ---------------------------------------------------------------------------
# Operator Action Envelope
# ---------------------------------------------------------------------------


class AnalyzeValleyAction(PriceBandValleyRequest):
    action: Literal["analyze_price_band_valleys"]


class BuildPricingMatrixAction(StrategyPricingRequest):
    action: Literal["build_strategy_and_pricing_matrix"]


class ValidateVideoAction(VideoStoryboardRequest):
    action: Literal["validate_video_storyboard_and_timing"]


class BuildLaunchPackAction(LaunchMediaPackRequest):
    action: Literal["build_launch_media_pack"]


class StrategyMediaActionEnvelope(_StrictModel):
    request: Annotated[
        AnalyzeValleyAction | BuildPricingMatrixAction | ValidateVideoAction | BuildLaunchPackAction,
        Field(discriminator="action"),
    ]
