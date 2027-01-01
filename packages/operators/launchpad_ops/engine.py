"""建站与迁移向导算子引擎：301 重定向审计与 6 步硬门禁状态机。"""

from __future__ import annotations

import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..compliance_ops.engine import ComplianceProductInput, audit_product_compliance
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from compliance_ops.engine import ComplianceProductInput, audit_product_compliance
    from pack_registry import get_default_pack_registry

DEFAULT_CM3_FLOOR_PCT = Decimal("28.0")
DEFAULT_MAX_PLUGINS = 6
DEFAULT_MIN_CORE_SKUS = 10

REQUIRED_POLICY_PAGES: tuple[str, ...] = ("privacy", "refund_30d", "warranty", "terms")

MARKET_TAX_REQUIREMENTS: dict[str, str] = {
    "US": "US_SALES_TAX",
    "EU": "EU_VAT_IOSS",
    "UK": "UK_VAT_GBP",
    "CA": "CA_GST_HST_CAD",
}

BLOCKED_HIGH_TAX_PLUGINS: frozenset[str] = frozenset(
    {
        "popup-wheel-heavy",
        "auto-pop-exit-intent",
        "legacy-jquery-slider",
        "flash-countdown-bar",
        "spy-pixel-loader",
        "bloated-page-builder",
    }
)

_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_WHITESPACE_RE = re.compile(r"\s")


def _load_liquid_audit():
    try:
        from sandbox.liquid_sandbox import audit_liquid_template

        return audit_liquid_template
    except ModuleNotFoundError:
        sandbox_root = Path(__file__).resolve().parents[3] / "packages" / "sandbox"
        if str(sandbox_root) not in sys.path:
            sys.path.insert(0, str(sandbox_root))
        from sandbox.liquid_sandbox import audit_liquid_template

        return audit_liquid_template


def _load_checkout_e2e():
    try:
        from sandbox.checkout_e2e import CheckoutE2EScenario, run_checkout_e2e_verification

        return CheckoutE2EScenario, run_checkout_e2e_verification
    except ModuleNotFoundError:
        sandbox_root = Path(__file__).resolve().parents[3] / "packages" / "sandbox"
        if str(sandbox_root) not in sys.path:
            sys.path.insert(0, str(sandbox_root))
        from sandbox.checkout_e2e import CheckoutE2EScenario, run_checkout_e2e_verification

        return CheckoutE2EScenario, run_checkout_e2e_verification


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


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# 301 Redirect audit
# ---------------------------------------------------------------------------


class RedirectRuleItem(BaseModel):
    """单条 301 重定向规则（保留首尾空白与控制字符以便确定性拦截）。"""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=False)

    source_path: str = Field(min_length=1)
    target_path: str = Field(min_length=1)
    status_code: int = 301

    @field_validator("status_code", mode="before")
    @classmethod
    def _reject_bool_status(cls, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("status_code must be an integer (not bool)")
        return value


class RedirectBatchInput(_StrictModel):
    """批量 301 重定向校验输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    rules: list[RedirectRuleItem]
    known_target_paths: list[str] | None = None


class RedirectAuditIssue(_StrictModel):
    """单条 301 重定向阻断错误或链式提示。"""

    code: str = Field(min_length=1)
    severity: Literal["ERROR", "WARNING"]
    source_path: str
    target_path: str | None = None
    message: str = Field(min_length=1)
    chain: tuple[str, ...] = ()


class RedirectBatchAuditResult(_StrictModel):
    """301 重定向批量校验输出。"""

    tenant_id: str
    store_id: str
    passed: bool
    rule_count: int
    error_count: int
    warning_count: int
    cycle_count: int
    multi_hop_chain_count: int
    dead_link_count: int
    invalid_path_count: int
    duplicate_conflict_count: int
    errors: tuple[RedirectAuditIssue, ...]
    warnings: tuple[RedirectAuditIssue, ...]


def _check_redirect_path_reason(path: str) -> str | None:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return "contains control character"
    if _WHITESPACE_RE.search(path):
        return "contains whitespace"
    if path.startswith("//"):
        return "protocol-relative external redirect is forbidden"
    if _SCHEME_RE.match(path) or "://" in path:
        return "external scheme or domain is forbidden"
    if not path.startswith("/"):
        return "path must start with '/'"
    return None


def _strip_query_fragment(path: str) -> str:
    return path.split("#", 1)[0].split("?", 1)[0]


def validate_redirect_rules_301(
    raw_input: RedirectBatchInput | dict[str, Any],
) -> RedirectBatchAuditResult:
    """校验 301 跳转规则：非法路径、自跳、多跳环路、重复冲突、死链与多跳链路。"""
    data = validate_operator_input(RedirectBatchInput, raw_input)
    errors: list[RedirectAuditIssue] = []
    warnings: list[RedirectAuditIssue] = []

    invalid_path_count = 0
    duplicate_conflict_count = 0
    dead_link_count = 0
    cycle_count = 0
    multi_hop_chain_count = 0

    known_targets_set: set[str] | None = None
    if data.known_target_paths is not None:
        known_targets_set = set()
        for kp in data.known_target_paths:
            known_targets_set.add(kp)
            known_targets_set.add(_strip_query_fragment(kp))

    source_targets: dict[str, list[str]] = {}
    graph: dict[str, str] = {}

    for rule in data.rules:
        if rule.status_code != 301:
            errors.append(
                RedirectAuditIssue(
                    code="INVALID_STATUS_CODE",
                    severity="ERROR",
                    source_path=rule.source_path,
                    target_path=rule.target_path,
                    message=f"Expected HTTP 301 redirect, got {rule.status_code}.",
                )
            )

        src_err = _check_redirect_path_reason(rule.source_path)
        tgt_err = _check_redirect_path_reason(rule.target_path)
        if src_err is not None:
            invalid_path_count += 1
            errors.append(
                RedirectAuditIssue(
                    code="INVALID_PATH",
                    severity="ERROR",
                    source_path=rule.source_path,
                    target_path=rule.target_path,
                    message=f"Invalid source_path {rule.source_path!r}: {src_err}.",
                )
            )
        if tgt_err is not None:
            invalid_path_count += 1
            errors.append(
                RedirectAuditIssue(
                    code="INVALID_PATH",
                    severity="ERROR",
                    source_path=rule.source_path,
                    target_path=rule.target_path,
                    message=f"Invalid target_path {rule.target_path!r}: {tgt_err}.",
                )
            )
        if src_err is not None or tgt_err is not None:
            continue

        if rule.source_path == rule.target_path:
            cycle_count += 1
            errors.append(
                RedirectAuditIssue(
                    code="SELF_REDIRECT",
                    severity="ERROR",
                    source_path=rule.source_path,
                    target_path=rule.target_path,
                    message=f"Self-redirect loop detected: {rule.source_path} -> {rule.target_path}.",
                    chain=(rule.source_path, rule.target_path),
                )
            )

        recorded = source_targets.setdefault(rule.source_path, [])
        if recorded:
            if rule.target_path != recorded[0]:
                duplicate_conflict_count += 1
                errors.append(
                    RedirectAuditIssue(
                        code="DUPLICATE_SOURCE_CONFLICT",
                        severity="ERROR",
                        source_path=rule.source_path,
                        target_path=rule.target_path,
                        message=(
                            f"Conflicting redirect targets for '{rule.source_path}': "
                            f"'{recorded[0]}' vs '{rule.target_path}'."
                        ),
                    )
                )
            else:
                warnings.append(
                    RedirectAuditIssue(
                        code="DUPLICATE_SOURCE_REDUNDANT",
                        severity="WARNING",
                        source_path=rule.source_path,
                        target_path=rule.target_path,
                        message=f"Redundant duplicate 301 rule for '{rule.source_path}'.",
                    )
                )
        else:
            recorded.append(rule.target_path)
            graph[rule.source_path] = rule.target_path

        if known_targets_set is not None:
            base_target = _strip_query_fragment(rule.target_path)
            if rule.target_path not in known_targets_set and base_target not in known_targets_set:
                dead_link_count += 1
                errors.append(
                    RedirectAuditIssue(
                        code="DEAD_TARGET_LINK",
                        severity="ERROR",
                        source_path=rule.source_path,
                        target_path=rule.target_path,
                        message=f"Redirect target '{rule.target_path}' does not exist in known target paths.",
                    )
                )

    # Detect multi-hop cycles and non-cycle multi-hop chains deterministically.
    seen_cycles: set[tuple[str, ...]] = set()
    reported_chains: set[tuple[str, ...]] = set()

    for start in sorted(graph.keys()):
        path_nodes = [start]
        index_map = {start: 0}
        curr = start
        while curr in graph:
            nxt = graph[curr]
            if nxt == curr:
                # Self-redirect already recorded above.
                break
            if nxt in index_map:
                cycle_slice = path_nodes[index_map[nxt] :]
                # Canonicalize rotation so A->B->C->A and B->C->A->B count once.
                min_pos = min(range(len(cycle_slice)), key=lambda idx: cycle_slice[idx])
                canonical = tuple(cycle_slice[min_pos:] + cycle_slice[:min_pos])
                if canonical not in seen_cycles:
                    seen_cycles.add(canonical)
                    cycle_count += 1
                    display_chain = canonical + (canonical[0],)
                    errors.append(
                        RedirectAuditIssue(
                            code="REDIRECT_CYCLE",
                            severity="ERROR",
                            source_path=canonical[0],
                            target_path=graph[canonical[0]],
                            message=f"Redirect cycle detected: {' -> '.join(display_chain)}.",
                            chain=display_chain,
                        )
                    )
                break
            index_map[nxt] = len(path_nodes)
            path_nodes.append(nxt)
            curr = nxt
        else:
            if len(path_nodes) >= 3:
                chain_tuple = tuple(path_nodes)
                if chain_tuple not in reported_chains:
                    reported_chains.add(chain_tuple)
                    multi_hop_chain_count += 1
                    warnings.append(
                        RedirectAuditIssue(
                            code="MULTI_HOP_CHAIN",
                            severity="WARNING",
                            source_path=chain_tuple[0],
                            target_path=chain_tuple[-1],
                            message=f"Multi-hop redirect chain should be flattened: {' -> '.join(chain_tuple)}.",
                            chain=chain_tuple,
                        )
                    )

    return RedirectBatchAuditResult(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        passed=len(errors) == 0,
        rule_count=len(data.rules),
        error_count=len(errors),
        warning_count=len(warnings),
        cycle_count=cycle_count,
        multi_hop_chain_count=multi_hop_chain_count,
        dead_link_count=dead_link_count,
        invalid_path_count=invalid_path_count,
        duplicate_conflict_count=duplicate_conflict_count,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


# ---------------------------------------------------------------------------
# 6-step Launchpad state machine
# ---------------------------------------------------------------------------


class LaunchpadStep1Input(_StrictModel):
    """第 1 步：选品与定位。"""

    target_market: Literal["US", "EU", "UK", "CA"]
    category_positioning: str = Field(min_length=1)
    cm3_floor_pct: Decimal = DEFAULT_CM3_FLOOR_PCT
    selected_hero_skus: tuple[str, ...] = ()

    @field_validator("target_market", mode="before")
    @classmethod
    def _upper_market(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("cm3_floor_pct", mode="before")
    @classmethod
    def _val_floor(cls, value: Any) -> Decimal:
        return _parse_decimal(value, "cm3_floor_pct")


class LaunchpadStep2Input(_StrictModel):
    """第 2 步：主题与合规政策页。"""

    liquid_template: str = Field(min_length=1)
    allowed_variables: tuple[str, ...] = ()
    policy_pages: tuple[str, ...] = ()
    installed_plugins: tuple[str, ...] = ()
    max_plugins: int = Field(default=DEFAULT_MAX_PLUGINS, ge=1)
    blocked_plugins: tuple[str, ...] = tuple(sorted(BLOCKED_HIGH_TAX_PLUGINS))
    metafields_json: dict[str, Any] | str | None = None


class LaunchpadStep3Input(_StrictModel):
    """第 3 步：支付、运费与目标市场税费。"""

    shopify_payments_enabled: bool
    paypal_enabled: bool
    shipping_table_configured: bool
    tax_profile: str = Field(min_length=1)

    @field_validator("tax_profile")
    @classmethod
    def _upper_tax(cls, value: str) -> str:
        return value.upper()


class LaunchpadStep4Input(_StrictModel):
    """第 4 步：首批商品合规上架（迁移模式附加 301 规则校验）。"""

    products: list[ComplianceProductInput] = Field(default_factory=list)
    min_core_skus: int = Field(default=DEFAULT_MIN_CORE_SKUS, ge=1)
    media_warnings: tuple[str, ...] = ()
    feed_warnings: tuple[str, ...] = ()
    redirect_rules: list[RedirectRuleItem] = Field(default_factory=list)
    known_target_paths: list[str] | None = None


def _resolve_step5_defaults(tenant_id: str, store_id: str) -> dict[str, Any]:
    """Resolve neutral or pack-driven default checkout E2E parameters without hardcoded brands."""
    defaults: dict[str, Any] = {
        "product_path": "/products/flagship-item",
        "sku": "SKU-HERO-01",
        "product_title": "Store Flagship Product",
        "unit_price": Decimal("139.99"),
        "auto_discount_rate": Decimal("0.15"),
        "gift_sku": "SKU-GIFT-01",
        "gift_rule_id": "#R-GIFT",
        "gift_title": "Complimentary Accessory Gift Pack",
        "gift_threshold": Decimal("200.00"),
    }
    found = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
    if found is None:
        return defaults
    brand_pack, _vp, store_spec = found
    sm_fix = brand_pack.demo_fixtures.get("strategy_media") or {}
    lp_fix_by_store = (brand_pack.demo_fixtures.get("launchpad") or {}).get("by_store") or {}
    lp_fix = lp_fix_by_store.get(store_id) or next(iter(lp_fix_by_store.values()), {})
    roles = sm_fix.get("sku_roles") or []
    main_role = next((r for r in roles if r.get("role") == "MAIN"), {})
    gift_role = next((r for r in roles if r.get("role") == "GIFT"), {})
    hero_sku = str(main_role.get("sku") or sm_fix.get("hero_sku") or defaults["sku"])
    slug_part = re.sub(r"[^a-z0-9]+", "-", hero_sku.lower()).strip("-") or "flagship-item"
    rate = store_spec.fx_rate_decimal
    raw_price = Decimal(str(main_role.get("target_price") or "139.99"))
    scaled_price = (raw_price * rate).quantize(Decimal("0.01"))
    scaled_threshold = (Decimal("200.00") * rate).quantize(Decimal("0.01"))
    gift_ref = str(
        sm_fix.get("gift_exception_ref")
        or (brand_pack.default_exceptions[0].rule_ref if brand_pack.default_exceptions else "#R-GIFT")
    )
    return {
        "product_path": f"/products/{slug_part}",
        "sku": hero_sku,
        "product_title": str(
            sm_fix.get("product_name") or main_role.get("title") or defaults["product_title"]
        ),
        "unit_price": scaled_price,
        "auto_discount_rate": Decimal("0.15"),
        "gift_sku": str(
            lp_fix.get("e2e_gift_sku") or gift_role.get("sku") or defaults["gift_sku"]
        ),
        "gift_rule_id": gift_ref,
        "gift_title": str(gift_role.get("title") or defaults["gift_title"]),
        "gift_threshold": scaled_threshold,
    }


class LaunchpadStep5Input(_StrictModel):
    """第 5 步：模拟下单压测配置（透传至 sandbox.checkout_e2e）。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    product_path: str = "/products/flagship-item"
    sku: str = "SKU-HERO-01"
    product_title: str = "Store Flagship Product"
    unit_price: Decimal = Decimal("139.99")
    auto_discount_rate: Decimal = Decimal("0.15")
    gift_sku: str = "SKU-GIFT-01"
    gift_rule_id: str = "#R-GIFT"
    gift_title: str = "Complimentary Accessory Gift Pack"
    gift_threshold: Decimal = Decimal("200.00")
    simulate_merge_bug: bool = False
    simulate_discount_drift: bool = False
    simulate_gift_negative_floor: bool = False
    simulate_js_error: bool = False
    simulate_missing_jsonld: bool = False
    simulate_missing_webmcp: bool = False
    force_runner: Literal["local_http_verifier", "playwright_chromium"] | None = None

    @model_validator(mode="before")
    @classmethod
    def _inject_pack_defaults(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        tenant_id = str(data.get("tenant_id") or "").strip()
        store_id = str(data.get("store_id") or "").strip()
        if not tenant_id or not store_id:
            return data
        defaults = _resolve_step5_defaults(tenant_id, store_id)
        merged = dict(data)
        for key, val in defaults.items():
            if key not in merged or merged[key] is None:
                merged[key] = val
        return merged

    @field_validator("unit_price", "auto_discount_rate", "gift_threshold", mode="before")
    @classmethod
    def _val_dec(cls, value: Any, info: Any) -> Decimal:
        return _parse_decimal(value, info.field_name)


class LaunchpadStep5Result(_StrictModel):
    """第 5 步模拟下单压测结果。"""

    tenant_id: str
    store_id: str
    passed: bool
    runner: str
    duration_ms: float
    cart_line_count: int
    plain_verdicts: tuple[str, ...]
    issue_codes: tuple[str, ...]
    pricing_summary: dict[str, Any]


class LaunchpadStateInput(_StrictModel):
    """6 步开站与迁移向导完整状态输入。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    mode: Literal["new_store", "migration"]
    step1: LaunchpadStep1Input
    step2: LaunchpadStep2Input
    step3: LaunchpadStep3Input
    step4: LaunchpadStep4Input
    step5_e2e_report: LaunchpadStep5Result | None = None


class LaunchpadStepStatus(_StrictModel):
    """单个向导步骤的硬门禁检查状态。"""

    step_number: int = Field(ge=1, le=6)
    title: str
    status: Literal["PASSED", "BLOCKED", "LOCKED", "UNLOCKED"]
    hard_gate_passed: bool
    blocking_reasons: tuple[str, ...]
    warnings: tuple[str, ...] = ()
    summary: dict[str, Any] = Field(default_factory=dict)


class LaunchpadStateResult(_StrictModel):
    """6 步开站状态评估输出。"""

    tenant_id: str
    store_id: str
    mode: Literal["new_store", "migration"]
    steps: tuple[LaunchpadStepStatus, ...]
    step6_unlocked: bool
    store_status: Literal["PROVISIONING", "READY_FOR_HANDOFF"]
    blocking_steps: tuple[int, ...]
    warnings: tuple[str, ...]
    step2_liquid_summary: dict[str, Any]
    step4_compliance_summary: dict[str, Any]
    redirect_audit: RedirectBatchAuditResult | None = None


class LaunchpadHandoffResult(_StrictModel):
    """第 6 步正式开站移交裁决输出。"""

    tenant_id: str
    store_id: str
    mode: Literal["new_store", "migration"]
    unlocked: bool
    handoff_ready: bool
    store_status: Literal["PROVISIONING", "LIVE_READY"]
    blocking_steps: tuple[int, ...]
    blocking_reasons: tuple[str, ...]
    state: LaunchpadStateResult


def run_launchpad_step5_e2e(
    raw_input: LaunchpadStep5Input | dict[str, Any],
) -> LaunchpadStep5Result:
    """直接调用 sandbox.checkout_e2e 执行第 5 步无外网模拟下单压测。"""
    req = validate_operator_input(LaunchpadStep5Input, raw_input)
    scenario_cls, runner_fn = _load_checkout_e2e()
    scenario = scenario_cls(
        product_path=req.product_path,
        sku=req.sku,
        product_title=req.product_title,
        unit_price=float(req.unit_price),
        auto_discount_rate=float(req.auto_discount_rate),
        gift_sku=req.gift_sku,
        gift_rule_id=req.gift_rule_id,
        gift_title=req.gift_title,
        gift_threshold=float(req.gift_threshold),
        simulate_merge_bug=req.simulate_merge_bug,
        simulate_discount_drift=req.simulate_discount_drift,
        simulate_gift_negative_floor=req.simulate_gift_negative_floor,
        simulate_js_error=req.simulate_js_error,
        simulate_missing_jsonld=req.simulate_missing_jsonld,
        simulate_missing_webmcp=req.simulate_missing_webmcp,
        force_runner=req.force_runner,
    )
    report = runner_fn(scenario)
    return LaunchpadStep5Result(
        tenant_id=req.tenant_id,
        store_id=req.store_id,
        passed=report.passed,
        runner=report.runner,
        duration_ms=report.duration_ms,
        cart_line_count=len(report.cart_lines),
        plain_verdicts=tuple(report.plain_verdicts),
        issue_codes=tuple(item.code for item in report.issues),
        pricing_summary=dict(report.pricing_summary),
    )


def evaluate_launchpad_state(
    raw_input: LaunchpadStateInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    vertical_pack: Any | None = None,
) -> LaunchpadStateResult:
    """按 6 步硬门禁顺序评估开站/迁移准备度，未全过前第 6 步保持硬锁。"""
    data = validate_operator_input(LaunchpadStateInput, raw_input)
    all_warnings: list[str] = []

    reg = get_default_pack_registry()
    resolved_brand = brand_pack
    resolved_vertical = vertical_pack
    if isinstance(resolved_brand, str):
        resolved_brand = reg.get_brand_pack(resolved_brand)
    if isinstance(resolved_vertical, str):
        resolved_vertical = reg.get_vertical_pack(resolved_vertical)
    if resolved_brand is None:
        found = reg.resolve_by_tenant_store(data.tenant_id, data.store_id)
        if found is not None:
            resolved_brand = found[0]
            if resolved_vertical is None:
                resolved_vertical = found[1]
    if resolved_brand is not None and resolved_vertical is None:
        resolved_vertical = reg.get_vertical_pack(resolved_brand.vertical_id)

    min_cm3_floor = (
        resolved_brand.cm3_floor_pct if resolved_brand is not None else DEFAULT_CM3_FLOOR_PCT
    )

    # Step 1: 选品与定位
    s1_reasons: list[str] = []
    if data.step1.cm3_floor_pct < min_cm3_floor:
        s1_reasons.append(
            f"贡献毛利底线 {data.step1.cm3_floor_pct}% 低于硬门槛 {min_cm3_floor}%。"
        )
    if not data.step1.selected_hero_skus:
        s1_reasons.append("尚未选择首批主推商品 SKU。")
    step1_status = LaunchpadStepStatus(
        step_number=1,
        title="选品与定位",
        status="PASSED" if not s1_reasons else "BLOCKED",
        hard_gate_passed=not s1_reasons,
        blocking_reasons=tuple(s1_reasons),
        summary={
            "target_market": data.step1.target_market,
            "cm3_floor_pct": str(data.step1.cm3_floor_pct),
            "hero_sku_count": len(data.step1.selected_hero_skus),
        },
    )

    # Step 2: 主题与合规页（调用真实 liquid_sandbox）
    audit_liquid_template = _load_liquid_audit()
    liquid_report = audit_liquid_template(
        data.step2.liquid_template,
        allowed_variables=data.step2.allowed_variables,
        metafields_json=data.step2.metafields_json,
    )
    s2_reasons: list[str] = []
    if not liquid_report.passed:
        codes = ", ".join(sorted({issue.code for issue in liquid_report.issues}))
        s2_reasons.append(f"主题模板检查未通过：{codes}。")
    normalized_pages = {p.strip().lower() for p in data.step2.policy_pages if p.strip()}
    missing_pages = [p for p in REQUIRED_POLICY_PAGES if p not in normalized_pages]
    if missing_pages:
        s2_reasons.append(f"缺少必配政策页：{', '.join(missing_pages)}。")
    plugin_cap = min(data.step2.max_plugins, DEFAULT_MAX_PLUGINS)
    cleaned_plugins = [p.strip().lower() for p in data.step2.installed_plugins if p.strip()]
    if len(cleaned_plugins) > plugin_cap:
        s2_reasons.append(f"已装插件数量 {len(cleaned_plugins)} 超过上限 {plugin_cap}。")
    blocked_set = {p.strip().lower() for p in data.step2.blocked_plugins}
    blocked_hits = sorted(set(cleaned_plugins) & blocked_set)
    if blocked_hits:
        s2_reasons.append(f"检测到高拖慢/禁用插件：{', '.join(blocked_hits)}。")
    liquid_summary = {
        "engine": liquid_report.engine,
        "passed": liquid_report.passed,
        "render_score": liquid_report.render_score,
        "render_score_limit": liquid_report.render_score_limit,
        "issue_codes": [issue.code for issue in liquid_report.issues],
        "missing_policy_pages": missing_pages,
        "plugin_count": len(cleaned_plugins),
        "plugin_cap": plugin_cap,
        "blocked_plugins_detected": blocked_hits,
    }
    step2_status = LaunchpadStepStatus(
        step_number=2,
        title="主题与合规页",
        status="PASSED" if not s2_reasons else "BLOCKED",
        hard_gate_passed=not s2_reasons,
        blocking_reasons=tuple(s2_reasons),
        summary=liquid_summary,
    )

    # Step 3: 支付与税费
    expected_tax = MARKET_TAX_REQUIREMENTS[data.step1.target_market]
    s3_reasons: list[str] = []
    if not data.step3.shopify_payments_enabled:
        s3_reasons.append("尚未开启主收款通道（Shopify Payments）。")
    if not data.step3.paypal_enabled:
        s3_reasons.append("尚未开启 PayPal 收款通道。")
    if not data.step3.shipping_table_configured:
        s3_reasons.append("尚未配置运费模板。")
    if data.step3.tax_profile != expected_tax:
        s3_reasons.append(
            f"市场 {data.step1.target_market} 需配置税费方案 {expected_tax}，当前为 {data.step3.tax_profile}。"
        )
    step3_status = LaunchpadStepStatus(
        step_number=3,
        title="支付与税费",
        status="PASSED" if not s3_reasons else "BLOCKED",
        hard_gate_passed=not s3_reasons,
        blocking_reasons=tuple(s3_reasons),
        summary={
            "expected_tax_profile": expected_tax,
            "actual_tax_profile": data.step3.tax_profile,
            "shopify_payments_enabled": data.step3.shopify_payments_enabled,
            "paypal_enabled": data.step3.paypal_enabled,
            "shipping_table_configured": data.step3.shipping_table_configured,
        },
    )

    # Step 4: 首批商品上架（调用真实 compliance_ops）+ 迁移模式 301 校验
    s4_reasons: list[str] = []
    s4_warnings: list[str] = []
    passed_skus: list[str] = []
    failed_skus: list[dict[str, Any]] = []
    for prod in data.step4.products:
        if prod.tenant_id != data.tenant_id or prod.store_id != data.store_id:
            raise ContractViolationError(
                f"Isolation mismatch for product SKU '{prod.sku}' in launchpad step 4"
            )
        audit = audit_product_compliance(
            prod,
            brand_pack=resolved_brand,
            vertical_pack=resolved_vertical,
        )
        if audit.passed:
            passed_skus.append(prod.sku)
        else:
            failed_skus.append(
                {
                    "sku": prod.sku,
                    "blocking_rules": [v.rule_code for v in audit.blocking_violations],
                }
            )
    if len(passed_skus) < data.step4.min_core_skus:
        s4_reasons.append(
            f"合规通过商品数 {len(passed_skus)} 低于核心上架门槛 {data.step4.min_core_skus}。"
        )
    if failed_skus:
        s4_reasons.append(
            f"存在 {len(failed_skus)} 款未通过合规检查的商品：{', '.join(x['sku'] for x in failed_skus)}。"
        )
    for msg in data.step4.media_warnings:
        s4_warnings.append(f"素材建议：{msg}")
    for msg in data.step4.feed_warnings:
        s4_warnings.append(f"渠道清单提示：{msg}")

    redirect_audit: RedirectBatchAuditResult | None = None
    if data.mode == "migration":
        redirect_audit = validate_redirect_rules_301(
            RedirectBatchInput(
                tenant_id=data.tenant_id,
                store_id=data.store_id,
                rules=data.step4.redirect_rules,
                known_target_paths=data.step4.known_target_paths,
            )
        )
        if redirect_audit.rule_count == 0:
            s4_reasons.append("老站迁移模式必须提供至少 1 条 301 跳转规则。")
        elif not redirect_audit.passed:
            s4_reasons.append(
                f"301 跳转规则存在 {redirect_audit.error_count} 处阻断错误，请修复环路/死链/非法路径后再继续。"
            )
        for warn in redirect_audit.warnings:
            s4_warnings.append(warn.message)

    all_warnings.extend(s4_warnings)
    step4_summary = {
        "total_products": len(data.step4.products),
        "passed_sku_count": len(passed_skus),
        "failed_sku_count": len(failed_skus),
        "min_core_skus": data.step4.min_core_skus,
        "failed_skus": failed_skus,
        "media_warnings": list(data.step4.media_warnings),
        "feed_warnings": list(data.step4.feed_warnings),
        "redirect_rule_count": redirect_audit.rule_count if redirect_audit is not None else 0,
        "redirect_passed": redirect_audit.passed if redirect_audit is not None else None,
    }
    step4_status = LaunchpadStepStatus(
        step_number=4,
        title="首批商品上架",
        status="PASSED" if not s4_reasons else "BLOCKED",
        hard_gate_passed=not s4_reasons,
        blocking_reasons=tuple(s4_reasons),
        warnings=tuple(s4_warnings),
        summary=step4_summary,
    )

    # Step 5: 模拟下单压测
    s5_reasons: list[str] = []
    if data.step5_e2e_report is None:
        s5_reasons.append("尚未运行第 5 步模拟下单压测。")
        s5_summary: dict[str, Any] = {"executed": False}
    else:
        if (
            data.step5_e2e_report.tenant_id != data.tenant_id
            or data.step5_e2e_report.store_id != data.store_id
        ):
            raise ContractViolationError(
                "Isolation mismatch between LaunchpadStateInput and step5_e2e_report"
            )
        if not data.step5_e2e_report.passed:
            s5_reasons.append(
                f"模拟下单压测未通过：{', '.join(data.step5_e2e_report.issue_codes) or '未知异常'}。"
            )
        s5_summary = {
            "executed": True,
            "passed": data.step5_e2e_report.passed,
            "runner": data.step5_e2e_report.runner,
            "issue_codes": list(data.step5_e2e_report.issue_codes),
        }
    step5_status = LaunchpadStepStatus(
        step_number=5,
        title="模拟下单压测",
        status="PASSED" if not s5_reasons else "BLOCKED",
        hard_gate_passed=not s5_reasons,
        blocking_reasons=tuple(s5_reasons),
        summary=s5_summary,
    )

    prereq_steps = (step1_status, step2_status, step3_status, step4_status, step5_status)
    blocking_steps = tuple(step.step_number for step in prereq_steps if not step.hard_gate_passed)
    step6_unlocked = len(blocking_steps) == 0

    step6_status = LaunchpadStepStatus(
        step_number=6,
        title="正式开站移交",
        status="UNLOCKED" if step6_unlocked else "LOCKED",
        hard_gate_passed=step6_unlocked,
        blocking_reasons=(
            ()
            if step6_unlocked
            else (f"前置步骤 {', '.join(f'第{n}步' for n in blocking_steps)} 未全部通过，开站移交已锁定。",)
        ),
        summary={"unlocked": step6_unlocked},
    )

    return LaunchpadStateResult(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        mode=data.mode,
        steps=(*prereq_steps, step6_status),
        step6_unlocked=step6_unlocked,
        store_status="READY_FOR_HANDOFF" if step6_unlocked else "PROVISIONING",
        blocking_steps=blocking_steps,
        warnings=tuple(all_warnings),
        step2_liquid_summary=liquid_summary,
        step4_compliance_summary=step4_summary,
        redirect_audit=redirect_audit,
    )


def complete_launchpad_handoff(
    raw_input: LaunchpadStateInput | dict[str, Any],
    *,
    brand_pack: Any | None = None,
    vertical_pack: Any | None = None,
) -> LaunchpadHandoffResult:
    """执行第 6 步正式开站移交：前置 1–5 步任一未过即硬锁并保持 PROVISIONING。"""
    state = evaluate_launchpad_state(
        raw_input,
        brand_pack=brand_pack,
        vertical_pack=vertical_pack,
    )
    if not state.step6_unlocked:
        reasons = tuple(
            f"第{step.step_number}步（{step.title}）：{'; '.join(step.blocking_reasons)}"
            for step in state.steps[:5]
            if not step.hard_gate_passed
        )
        return LaunchpadHandoffResult(
            tenant_id=state.tenant_id,
            store_id=state.store_id,
            mode=state.mode,
            unlocked=False,
            handoff_ready=False,
            store_status="PROVISIONING",
            blocking_steps=state.blocking_steps,
            blocking_reasons=reasons,
            state=state,
        )
    return LaunchpadHandoffResult(
        tenant_id=state.tenant_id,
        store_id=state.store_id,
        mode=state.mode,
        unlocked=True,
        handoff_ready=True,
        store_status="LIVE_READY",
        blocking_steps=(),
        blocking_reasons=(),
        state=state,
    )
