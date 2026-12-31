"""Three-layer brand decoupling Pydantic v2 contracts (VerticalPack & BrandPack)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from schemas.contracts.core import _MYSHOPIFY_DOMAIN_PATTERN, _ContractModel

_SLUG_PATTERN = r"^[a-z0-9][a-z0-9-]*$"
_CURRENCY_CODE_PATTERN = r"^[A-Z]{3}$"

EvidenceCardCategory = Literal[
    "PLATFORM_REGULATION",
    "STORE_EMPIRICAL",
    "OPERATIONAL_GUARDRAIL",
]
BrandStoreStatus = Literal[
    "PROVISIONING",
    "ACTIVE",
    "READY",
    "PAUSED",
    "READ_ONLY",
    "DECOMMISSIONED",
]


def _is_wildcard(value: str) -> bool:
    stripped = value.strip()
    return stripped == "*" or stripped.casefold() == "all"


def _normalize_non_blank_tuple(
    values: tuple[str, ...],
    field_name: str,
    *,
    uppercase: bool = False,
) -> tuple[str, ...]:
    cleaned: list[str] = []
    for raw in values:
        item = raw.strip()
        if not item:
            raise ValueError(f"{field_name} entries must not be blank")
        cleaned.append(item.upper() if uppercase else item)
    return tuple(cleaned)


class ComplianceProfileContract(_ContractModel):
    """Vertical-scoped regulatory certificates, required specs, and forbidden claims."""

    market_required_certs: dict[str, tuple[str, ...]]
    required_specs: tuple[str, ...] = Field(min_length=1)
    forbidden_claim_terms: tuple[str, ...] = Field(min_length=1)
    neutral_compatibility_prefixes: tuple[str, ...] = Field(min_length=1)
    compliance_gate_label: str = Field(min_length=1)

    @field_validator("market_required_certs")
    @classmethod
    def _validate_market_certs(
        cls,
        value: dict[str, tuple[str, ...]],
    ) -> dict[str, tuple[str, ...]]:
        if not value:
            raise ValueError("market_required_certs must not be empty")
        normalized: dict[str, tuple[str, ...]] = {}
        for market_key, certs in value.items():
            market = market_key.strip().upper()
            if not market:
                raise ValueError("market_required_certs keys must not be blank")
            if not certs:
                raise ValueError(f"market_required_certs[{market!r}] must not be empty")
            normalized[market] = _normalize_non_blank_tuple(
                certs,
                f"market_required_certs[{market!r}]",
                uppercase=True,
            )
        return normalized

    @field_validator("required_specs")
    @classmethod
    def _validate_required_specs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "required_specs")

    @field_validator("forbidden_claim_terms")
    @classmethod
    def _validate_forbidden_claims(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "forbidden_claim_terms")

    @field_validator("neutral_compatibility_prefixes")
    @classmethod
    def _validate_prefixes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "neutral_compatibility_prefixes")


class LifecycleTemplateContract(_ContractModel):
    """Vertical-scoped consumable repurchase / retention lifecycle cohort template."""

    template_id: str = Field(min_length=1)
    cohort_code: str = Field(min_length=1)
    plain_title: str = Field(min_length=1)
    window_min_days: int = Field(ge=0)
    window_max_days: int = Field(ge=0)
    primary_categories: tuple[str, ...] = Field(min_length=1)
    default_recall_value: float = Field(ge=0.0)
    opt_out_label: str = Field(min_length=1)
    recommended_action: str = Field(min_length=1)

    @field_validator("primary_categories")
    @classmethod
    def _validate_primary_categories(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "primary_categories", uppercase=True)

    @model_validator(mode="after")
    def _validate_window_bounds(self) -> LifecycleTemplateContract:
        if self.window_max_days < self.window_min_days:
            raise ValueError(
                f"window_max_days ({self.window_max_days}) must be >= window_min_days ({self.window_min_days})"
            )
        return self


class TaxonomyRuleContract(_ContractModel):
    """Vertical-scoped Shopify & Google product category mapping rule."""

    keyword: str = Field(min_length=1)
    shopify_category: str = Field(min_length=1)
    google_category: str = Field(min_length=1)
    shopify_taxonomy_id: str | None = None
    google_product_category_id: str | None = None
    aliases: tuple[str, ...] = ()

    @field_validator("aliases")
    @classmethod
    def _validate_aliases(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "aliases")


class EvidenceBasisCardContract(_ContractModel):
    """Vertical-scoped compliance & empirical evidence card for Screen 17 SOP search."""

    card_id: str = Field(min_length=1)
    category: EvidenceCardCategory
    category_label: str = Field(min_length=1)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    rule_count_note: str = Field(min_length=1)
    markets: tuple[str, ...] = Field(min_length=1)
    keywords: tuple[str, ...] = Field(min_length=1)
    version: str = Field(min_length=1)
    target_operator_id: str = Field(min_length=1)

    @field_validator("markets")
    @classmethod
    def _validate_markets(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "markets", uppercase=True)

    @field_validator("keywords")
    @classmethod
    def _validate_keywords(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "keywords")


class VerticalPack(_ContractModel):
    """Layer 2: Industry vertical configuration shared across brands in the same sector."""

    vertical_id: str = Field(pattern=_SLUG_PATTERN)
    display_name: str = Field(min_length=1)
    short_label: str = Field(min_length=1)
    compliance_profile: ComplianceProfileContract
    lifecycle_templates: tuple[LifecycleTemplateContract, ...] = Field(min_length=1)
    taxonomy_rules: tuple[TaxonomyRuleContract, ...] = Field(min_length=1)
    evidence_basis_cards: tuple[EvidenceBasisCardContract, ...] = Field(min_length=1)
    default_sop_tags: tuple[str, ...] = ()

    @field_validator("default_sop_tags")
    @classmethod
    def _validate_sop_tags(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "default_sop_tags")

    @model_validator(mode="after")
    def _validate_unique_children(self) -> VerticalPack:
        template_ids = [item.template_id for item in self.lifecycle_templates]
        if len(template_ids) != len(set(template_ids)):
            raise ValueError("lifecycle_templates contains duplicate template_id")
        cohort_codes = [item.cohort_code for item in self.lifecycle_templates]
        if len(cohort_codes) != len(set(cohort_codes)):
            raise ValueError("lifecycle_templates contains duplicate cohort_code")
        card_ids = [item.card_id for item in self.evidence_basis_cards]
        if len(card_ids) != len(set(card_ids)):
            raise ValueError("evidence_basis_cards contains duplicate card_id")
        return self


class BrandStoreSpec(_ContractModel):
    """Single physically isolated Shopify store belonging to a BrandPack."""

    store_id: str = Field(min_length=1)
    slug: str = Field(pattern=_SLUG_PATTERN)
    display_name: str = Field(min_length=1)
    myshopify_domain: str = Field(pattern=_MYSHOPIFY_DOMAIN_PATTERN)
    currency_code: str = Field(min_length=3, max_length=3)
    currency_symbol: str = Field(min_length=1)
    fx_rate_from_usd: str = Field(min_length=1)
    tax_regime: str = Field(min_length=1)
    tax_note: str = Field(min_length=1)
    store_status: BrandStoreStatus
    status_label: str = Field(min_length=1)
    market_code: str = Field(min_length=2, max_length=8)
    market_label: str = Field(min_length=1)
    market_pill: str = Field(min_length=1)
    markets: tuple[str, ...] = Field(min_length=1)
    locales: tuple[str, ...] = Field(min_length=1)
    compliance_tags: tuple[str, ...] = ()
    is_benchmark_store: bool = False
    product_count: int = Field(ge=0)
    sku_count_label: str = Field(min_length=1)
    isolation_note: str = Field(min_length=1)
    summary_note: str = Field(min_length=1)
    timezone: str = Field(min_length=1)
    primary_route: str = Field(default="/cockpit", min_length=1)

    @field_validator("currency_code")
    @classmethod
    def _validate_currency_code(cls, value: str) -> str:
        upper = value.upper()
        if len(upper) != 3 or not upper.isalpha():
            raise ValueError(f"currency_code must match {_CURRENCY_CODE_PATTERN}")
        return upper

    @field_validator("market_code")
    @classmethod
    def _validate_market_code(cls, value: str) -> str:
        return value.upper()

    @field_validator("markets")
    @classmethod
    def _validate_markets(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "markets", uppercase=True)

    @field_validator("locales")
    @classmethod
    def _validate_locales(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "locales")

    @field_validator("compliance_tags")
    @classmethod
    def _validate_compliance_tags(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "compliance_tags")

    @field_validator("fx_rate_from_usd")
    @classmethod
    def _validate_fx_rate(cls, value: str) -> str:
        try:
            dec = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"fx_rate_from_usd must be a valid decimal string, got {value!r}") from exc
        if not dec.is_finite() or dec <= Decimal("0"):
            raise ValueError(f"fx_rate_from_usd must be finite and > 0, got {value!r}")
        return value

    @property
    def fx_rate_decimal(self) -> Decimal:
        """Exact Decimal FX rate from USD to store currency."""
        return Decimal(self.fx_rate_from_usd)

    @property
    def pg_store_status(self) -> str:
        """Store status compatible with PG16 Migration 0001 chk_stores_status."""
        if self.store_status == "READY":
            return "ACTIVE"
        return self.store_status


class BrandCompetitorSpec(_ContractModel):
    """Brand-agnostic competitor GEO & AI answer presence benchmark row."""

    rank: int = Field(ge=1)
    brand: str = Field(min_length=1)
    domain: str = Field(min_length=1)
    is_self: bool
    geo_citation_share_pct: float = Field(ge=0.0, le=100.0)
    ai_answer_presence_pct: float = Field(ge=0.0, le=100.0)
    schema_readiness: str = Field(min_length=1)
    webmcp_status: str = Field(min_length=1)
    avg_mention_position: float = Field(gt=0.0)
    delta_vs_self_pp: float
    price_segment: str = Field(min_length=1)


class BrandDefaultExceptionSpec(_ContractModel):
    """Scoped 4D field-level default exception seeded for a brand store."""

    rule_ref: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    entity_selector: dict[str, Any]
    rule_code: str = Field(min_length=1)
    target_field: str = Field(min_length=1)
    reason_code: str = Field(min_length=1)
    approved_by: str = Field(min_length=1)
    plain_summary: str = Field(min_length=1)

    @field_validator("entity_selector")
    @classmethod
    def _validate_selector(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("entity_selector must be non-empty")
        for key, item in value.items():
            if not isinstance(key, str) or not key.strip() or _is_wildcard(key):
                raise ValueError(f"Invalid entity_selector key: {key!r}")
            if isinstance(item, str) and (not item.strip() or _is_wildcard(item)):
                raise ValueError(f"Wildcard or blank entity_selector value for {key!r} is forbidden")
            if item is None:
                raise ValueError(f"entity_selector value for {key!r} must not be None")
        return value

    @field_validator("rule_code", "target_field")
    @classmethod
    def _forbid_wildcard(cls, value: str, info: Any) -> str:
        if _is_wildcard(value):
            raise ValueError(f"{info.field_name} cannot be wildcard '*' or 'all'")
        return value


class BrandPack(_ContractModel):
    """Layer 3: Brand tenant identity, CM3 margin floor, isolated stores, and fixtures."""

    brand_id: str = Field(pattern=_SLUG_PATTERN)
    legacy_brand_ids: tuple[str, ...] = ()
    vertical_id: str = Field(pattern=_SLUG_PATTERN)
    tenant_id: str = Field(min_length=1)
    brand_name: str = Field(min_length=1)
    short_brand_name: str = Field(min_length=1)
    workbench_title: str = Field(min_length=1)
    operator_handle: str = Field(min_length=1)
    operator_display_name: str = Field(min_length=1)
    operator_initials: str = Field(min_length=1, max_length=4)
    cm3_floor: float = Field(gt=0.0, lt=1.0)
    default_store_id: str = Field(min_length=1)
    launchpad_default_store_id: str = Field(min_length=1)
    stores: tuple[BrandStoreSpec, ...] = Field(min_length=1)
    competitors: tuple[BrandCompetitorSpec, ...] = Field(min_length=1)
    default_exceptions: tuple[BrandDefaultExceptionSpec, ...] = ()
    demo_fixtures: dict[str, Any] = Field(default_factory=dict)

    @field_validator("legacy_brand_ids")
    @classmethod
    def _validate_legacy_ids(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_non_blank_tuple(value, "legacy_brand_ids")

    @model_validator(mode="after")
    def _validate_brand_referential_integrity(self) -> BrandPack:
        store_ids = [item.store_id for item in self.stores]
        if len(store_ids) != len(set(store_ids)):
            raise ValueError("BrandPack stores contains duplicate store_id")
        slugs = [item.slug for item in self.stores]
        if len(slugs) != len(set(slugs)):
            raise ValueError("BrandPack stores contains duplicate slug")
        domains = [item.myshopify_domain for item in self.stores]
        if len(domains) != len(set(domains)):
            raise ValueError("BrandPack stores contains duplicate myshopify_domain")

        store_id_set = set(store_ids)
        if self.default_store_id not in store_id_set:
            raise ValueError(
                f"default_store_id {self.default_store_id!r} not found in brand stores"
            )
        if self.launchpad_default_store_id not in store_id_set:
            raise ValueError(
                f"launchpad_default_store_id {self.launchpad_default_store_id!r} not found in brand stores"
            )
        for exc_rule in self.default_exceptions:
            if exc_rule.store_id not in store_id_set:
                raise ValueError(
                    f"default_exceptions rule {exc_rule.rule_ref!r} references unknown store_id {exc_rule.store_id!r}"
                )

        self_entries = [item for item in self.competitors if item.is_self]
        if len(self_entries) != 1:
            raise ValueError(
                f"BrandPack competitors must contain exactly one is_self=True entry, got {len(self_entries)}"
            )
        return self

    @property
    def cm3_floor_pct(self) -> Decimal:
        """Exact Decimal percentage floor (e.g., 0.28 -> Decimal('28.0'), 0.32 -> Decimal('32.0'))."""
        return (Decimal(str(self.cm3_floor)) * Decimal("100")).quantize(
            Decimal("0.1"),
            rounding=ROUND_HALF_UP,
        )

    @property
    def primary_legacy_brand_id(self) -> str:
        """Primary legacy brand ID for backward-compatible DB rows (falls back to brand_id)."""
        return self.legacy_brand_ids[0] if self.legacy_brand_ids else self.brand_id

    @property
    def competitor_trademarks(self) -> tuple[str, ...]:
        """Non-self competitor brand trademarks for compliance checks."""
        return tuple(item.brand for item in self.competitors if not item.is_self)

    def store_by_id(self, store_id: str) -> BrandStoreSpec | None:
        """Return matching BrandStoreSpec by canonical store_id or None."""
        cleaned = store_id.strip()
        for item in self.stores:
            if item.store_id == cleaned:
                return item
        return None


__all__ = [
    "BrandCompetitorSpec",
    "BrandDefaultExceptionSpec",
    "BrandPack",
    "BrandStoreSpec",
    "BrandStoreStatus",
    "ComplianceProfileContract",
    "EvidenceBasisCardContract",
    "EvidenceCardCategory",
    "LifecycleTemplateContract",
    "TaxonomyRuleContract",
    "VerticalPack",
]
