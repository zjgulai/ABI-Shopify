"""AEO/GEO 结构化商品实体与零幻觉规格守门算子（m06）。"""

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

_CENT = Decimal("0.01")
AeoEntityStatus = Literal["READY", "HOLD_MISSING_VERIFIED_SPECS"]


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


def _normalize_spec_key(name: str) -> str:
    return "_".join(name.strip().casefold().replace("-", "_").split())


def _normalize_schema_iri(value: str) -> str:
    stripped = value.strip()
    return stripped if stripped.startswith(("https://schema.org/", "http://schema.org/")) else f"https://schema.org/{stripped}"


def _resolve_vertical_required_specs(
    *, brand_pack: Any | None, vertical_pack: Any | None, tenant_id: str, store_id: str,
) -> tuple[str, ...]:
    reg = get_default_pack_registry()
    rv, rb = vertical_pack, brand_pack
    if isinstance(rv, str):
        try:
            rv = reg.get_vertical_pack(rv)
        except KeyError as exc:
            raise ContractViolationError(f"Unknown vertical_pack: {vertical_pack!r}") from exc
    if isinstance(rb, str):
        try:
            rb = reg.get_brand_pack(rb)
        except KeyError as exc:
            raise ContractViolationError(f"Unknown brand_pack: {brand_pack!r}") from exc
    if rv is None and rb is not None:
        v_id = getattr(rb, "vertical_id", None)
        if v_id:
            rv = reg.get_vertical_pack(str(v_id))
    if rv is None and rb is None:
        found = reg.resolve_by_tenant_store(tenant_id, store_id)
        if found is not None:
            rv = found[1]
    if rv is None:
        return ()
    profile = getattr(rv, "compliance_profile", None)
    if profile is None:
        raise ContractViolationError("vertical_pack must expose compliance_profile.required_specs")
    return tuple(profile.required_specs)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class VerifiedSpecItem(_StrictModel):
    """带权威溯源证明的单条商品实测/核验规格。"""

    name: str = Field(min_length=1)
    value: str = Field(min_length=1)
    unit_text: str | None = None
    verified_source: str = Field(min_length=1)

    @field_validator("value", mode="before")
    @classmethod
    def _coerce_value(cls, value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (int, float, Decimal)):
            return str(value)
        if isinstance(value, str) and value.strip():
            return value.strip()
        raise ValueError("value must be a non-blank scalar string, number, or bool")

    @field_validator("unit_text", mode="before")
    @classmethod
    def _clean_unit(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("unit_text must be a string or None")
        return value.strip() or None


class ShippingDetailsSpec(_StrictModel):
    """Schema.org OfferShippingDetails 运费与时效结构化输入。"""

    shipping_rate: Decimal
    currency: str = Field(min_length=3, max_length=3)
    origin_country: str = Field(min_length=2, max_length=2)
    destination_country: str = Field(min_length=2, max_length=2)
    handling_days_min: int = Field(ge=0)
    handling_days_max: int = Field(ge=0)
    transit_days_min: int = Field(ge=0)
    transit_days_max: int = Field(ge=0)

    @field_validator("currency", "origin_country", "destination_country")
    @classmethod
    def _upper_codes(cls, value: str) -> str:
        return value.upper()

    @field_validator("shipping_rate", mode="before")
    @classmethod
    def _val_rate(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "shipping_rate")
        if dec < Decimal("0"):
            raise ValueError("shipping_rate must be >= 0")
        return _money(dec)

    @field_validator("handling_days_min", "handling_days_max", "transit_days_min", "transit_days_max", mode="before")
    @classmethod
    def _val_days(cls, value: Any, info: Any) -> int:
        return _parse_strict_int(value, str(info.field_name))

    @model_validator(mode="after")
    def _val_day_bounds(self) -> ShippingDetailsSpec:
        if self.handling_days_max < self.handling_days_min:
            raise ValueError("handling_days_max must be >= handling_days_min")
        if self.transit_days_max < self.transit_days_min:
            raise ValueError("transit_days_max must be >= transit_days_min")
        return self


class MerchantReturnPolicySpec(_StrictModel):
    """Schema.org MerchantReturnPolicy 退货政策结构化输入。"""

    applicable_country: str = Field(min_length=2, max_length=2)
    return_days: int = Field(ge=0)
    return_method: str = Field(min_length=1)
    return_fees: str = Field(min_length=1)

    @field_validator("applicable_country")
    @classmethod
    def _upper_country(cls, value: str) -> str:
        return value.upper()

    @field_validator("return_days", mode="before")
    @classmethod
    def _val_return_days(cls, value: Any) -> int:
        return _parse_strict_int(value, "return_days")


class AeoProductEntityInput(_StrictModel):
    """生成 AEO/GEO Schema.org Product 结构化实体的严格输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    brand_name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    product_url: str = Field(min_length=1)
    price: Decimal
    currency: str = Field(default="USD", min_length=3, max_length=3)
    availability: str = Field(default="InStock", min_length=1)
    gtin: str | None = None
    image_urls: tuple[str, ...] = ()
    verified_specs: tuple[VerifiedSpecItem, ...] = ()
    required_specs: tuple[str, ...] | None = None
    shipping_details: ShippingDetailsSpec | None = None
    return_policy: MerchantReturnPolicySpec | None = None

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("price", mode="before")
    @classmethod
    def _val_price(cls, value: Any) -> Decimal:
        dec = _parse_decimal(value, "price")
        if dec <= Decimal("0"):
            raise ValueError("price must be > 0")
        return _money(dec)

    @field_validator("gtin", mode="before")
    @classmethod
    def _clean_gtin(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("gtin must be a string or None")
        return value.strip() or None

    @field_validator("image_urls")
    @classmethod
    def _clean_images(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned: list[str] = []
        for url in value:
            if not url.strip():
                raise ValueError("image_urls entries must not be blank")
            cleaned.append(url.strip())
        return tuple(cleaned)


class AeoProductEntityOutput(_StrictModel):
    """AEO/GEO 结构化商品卡片生成结果（缺核验规格立即挂起，严禁编造参数）。"""

    tenant_id: str
    store_id: str
    sku: str
    status: AeoEntityStatus
    aeo_entity_score: int = Field(ge=0, le=100)
    required_specs: tuple[str, ...]
    missing_specs: tuple[str, ...]
    remediation_checklist: tuple[str, ...]
    json_ld: dict[str, Any] | None
    summary_plain: str


def build_aeo_product_entity(
    raw_input: AeoProductEntityInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    vertical_pack: Any | None = None,
) -> AeoProductEntityOutput:
    """仅基于已核验规格生成 Schema.org Product 实体；缺失必填行业规格或无核验规格时挂起阻断。"""
    data = validate_operator_input(AeoProductEntityInput, raw_input)
    required_specs = (
        data.required_specs
        if data.required_specs is not None
        else _resolve_vertical_required_specs(
            brand_pack=brand_pack, vertical_pack=vertical_pack,
            tenant_id=data.tenant_id, store_id=data.store_id,
        )
    )
    spec_keys = {_normalize_spec_key(spec.name) for spec in data.verified_specs}
    missing_specs = [req for req in required_specs if _normalize_spec_key(req) not in spec_keys]
    if not data.verified_specs and not missing_specs:
        missing_specs.append("verified_specs")

    if not data.verified_specs or missing_specs:
        checklist = [
            f"请从权威检测报告或出厂参数表补齐已核验规格「{spec}」，并填写可靠来源（verified_source）。"
            for spec in missing_specs
        ]
        if data.shipping_details is None:
            checklist.append("建议同步补充运费与派送时效信息以提升商品实体完整度。")
        if data.return_policy is None:
            checklist.append("建议同步补充退货天数与退货运费政策以提升搜索引擎与问答引用率。")
        partial = (
            15
            + (10 if data.shipping_details else 0)
            + (10 if data.return_policy else 0)
            + (5 if data.gtin else 0)
            + (5 if data.image_urls else 0)
        )
        return AeoProductEntityOutput(
            tenant_id=data.tenant_id, store_id=data.store_id, sku=data.sku,
            status="HOLD_MISSING_VERIFIED_SPECS", aeo_entity_score=min(partial, 45),
            required_specs=required_specs, missing_specs=tuple(missing_specs),
            remediation_checklist=tuple(checklist), json_ld=None,
            summary_plain=(
                f"商品 {data.product_name}（{data.sku}）缺少必填已核验规格（{', '.join(missing_specs)}），"
                "系统严禁编造参数，已挂起等待人工补齐实测数据。"
            ),
        )

    additional_properties: list[dict[str, Any]] = []
    has_unit = False
    for spec in data.verified_specs:
        prop: dict[str, Any] = {
            "@type": "PropertyValue",
            "name": spec.name,
            "value": spec.value,
            "description": f"Verified source: {spec.verified_source}",
        }
        if spec.unit_text is not None:
            prop["unitText"] = spec.unit_text
            has_unit = True
        additional_properties.append(prop)

    offer: dict[str, Any] = {
        "@type": "Offer",
        "url": data.product_url,
        "priceCurrency": data.currency,
        "price": str(data.price),
        "availability": _normalize_schema_iri(data.availability),
    }
    remediation: list[str] = []
    score = 50 + (5 if (len(data.verified_specs) >= 3 or has_unit) else 0)

    if data.shipping_details is not None:
        sd = data.shipping_details
        offer["shippingDetails"] = {
            "@type": "OfferShippingDetails",
            "shippingRate": {"@type": "MonetaryAmount", "value": str(sd.shipping_rate), "currency": sd.currency},
            "shippingOrigin": {"@type": "DefinedRegion", "addressCountry": sd.origin_country},
            "shippingDestination": {"@type": "DefinedRegion", "addressCountry": sd.destination_country},
            "deliveryTime": {
                "@type": "ShippingDeliveryTime",
                "handlingTime": {"@type": "QuantitativeValue", "minValue": sd.handling_days_min, "maxValue": sd.handling_days_max, "unitCode": "DAY"},
                "transitTime": {"@type": "QuantitativeValue", "minValue": sd.transit_days_min, "maxValue": sd.transit_days_max, "unitCode": "DAY"},
            },
        }
        score += 20
    else:
        remediation.append("补充运费与时效信息（shipping_details）可再提升 20 分实体完整度。")

    if data.return_policy is not None:
        rp = data.return_policy
        cat = (
            "https://schema.org/MerchantReturnFiniteReturnWindow"
            if rp.return_days > 0
            else "https://schema.org/MerchantReturnNotPermitted"
        )
        offer["hasMerchantReturnPolicy"] = {
            "@type": "MerchantReturnPolicy",
            "applicableCountry": rp.applicable_country,
            "returnPolicyCategory": cat,
            "merchantReturnDays": rp.return_days,
            "returnMethod": _normalize_schema_iri(rp.return_method),
            "returnFees": _normalize_schema_iri(rp.return_fees),
        }
        score += 15
    else:
        remediation.append("补充退货政策（return_policy）可再提升 15 分实体完整度。")

    json_ld: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Product",
        "sku": data.sku,
        "name": data.product_name,
        "description": data.description,
        "url": data.product_url,
        "brand": {"@type": "Brand", "name": data.brand_name},
        "additionalProperty": additional_properties,
        "offers": offer,
    }
    if data.gtin is not None:
        json_ld["gtin"] = data.gtin
        score += 5
    else:
        remediation.append("补充商品条码（GTIN）可提升商品唯一识别准确度。")
    if data.image_urls:
        json_ld["image"] = list(data.image_urls)
        score += 5
    else:
        remediation.append("补充合规商品主图链接可提升富结果展示率。")

    final_score = min(score, 100)
    return AeoProductEntityOutput(
        tenant_id=data.tenant_id, store_id=data.store_id, sku=data.sku,
        status="READY", aeo_entity_score=final_score,
        required_specs=required_specs, missing_specs=(),
        remediation_checklist=tuple(remediation), json_ld=json_ld,
        summary_plain=(
            f"商品 {data.product_name}（{data.sku}）已基于 {len(data.verified_specs)} 条实测核验参数生成结构化商品卡片"
            f"（完整度 {final_score}/100）。"
        ),
    )


__all__ = [
    "AeoEntityStatus", "AeoProductEntityInput", "AeoProductEntityOutput",
    "MerchantReturnPolicySpec", "ShippingDetailsSpec", "VerifiedSpecItem",
    "build_aeo_product_entity",
]
