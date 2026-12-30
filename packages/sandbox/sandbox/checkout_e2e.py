"""Isolated zero-network checkout E2E replay verifier.

Provides ``IsolatedMockStorefront`` bound strictly to ``127.0.0.1:0`` and
verifies four golden commerce invariants. Auto-detects ``playwright`` if
installed (``playwright_chromium``); otherwise runs honestly through the
zero-dependency ``local_http_verifier`` runner.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

RUNNER_LOCAL_HTTP = "local_http_verifier"
RUNNER_PLAYWRIGHT = "playwright_chromium"

_CENT = Decimal("0.01")
_JSONLD_SCRIPT_RE = re.compile(
    r"<script\b[^>]*type\s*=\s*['\"]application/ld\+json['\"][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)
_INLINE_SCRIPT_RE = re.compile(
    r"<script\b(?![^>]*\bapplication/ld\+json\b)(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)
_JS_THROW_RE = re.compile(r"\bthrow\s+new\s+([A-Za-z]*Error)\s*\(\s*(['\"])(.*?)\2\s*\)")
_JS_UNCAUGHT_MARKER_RE = re.compile(r"__uncaughtErrors\.push\(\s*(['\"])(.*?)\1\s*\)")


def _to_money(value: Decimal | float | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Public models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CheckoutE2EScenario:
    """Deterministic storefront scenario and optional fault-injection knobs."""

    product_path: str = "/products/s12-pro"
    sku: str = "SKU-MC-S12P"
    product_title: str = "Momcozy S12 Pro Wearable Breast Pump"
    unit_price: float = 139.99
    variant_properties: tuple[dict[str, str], ...] = (
        {"Flange": "24mm"},
        {"Flange": "27mm"},
    )
    auto_discount_rate: float = 0.15
    gift_sku: str = "SKU-MC-G04"
    gift_rule_id: str = "#R-042"
    gift_title: str = "Momcozy Flange Insert Gift Pack"
    gift_threshold: float = 200.0
    simulate_merge_bug: bool = False
    simulate_discount_drift: bool | float = False
    simulate_gift_negative_floor: bool = False
    simulate_js_error: bool = False
    simulate_missing_jsonld: bool = False
    simulate_missing_webmcp: bool = False
    force_runner: str | None = None


@dataclass(frozen=True)
class E2ECheckItem:
    """Single commerce invariant failure or diagnostic item."""

    code: str
    name: str
    passed: bool
    detail: str
    plain_verdict: str


@dataclass
class E2EReplayReport:
    """Summary of an isolated checkout E2E replay run."""

    passed: bool
    runner: str
    duration_ms: float
    cart_lines: list[dict[str, Any]] = field(default_factory=list)
    pricing_summary: dict[str, Any] = field(default_factory=dict)
    plain_verdicts: list[str] = field(default_factory=list)
    issues: list[E2ECheckItem] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Runner detection
# ---------------------------------------------------------------------------


def detect_checkout_runner() -> str:
    """Detect whether Playwright is available locally; otherwise fall back honestly."""
    if importlib.util.find_spec("playwright") is not None:
        return RUNNER_PLAYWRIGHT
    return RUNNER_LOCAL_HTTP


# ---------------------------------------------------------------------------
# Zero-network mock storefront
# ---------------------------------------------------------------------------


def _build_pdp_html(scenario: CheckoutE2EScenario) -> str:
    jsonld_blocks: list[str] = []
    if not scenario.simulate_missing_jsonld:
        product_ld = {
            "@context": "https://schema.org",
            "@type": "Product",
            "sku": scenario.sku,
            "name": scenario.product_title,
            "offers": {
                "@type": "Offer",
                "price": f"{_to_money(scenario.unit_price):.2f}",
                "priceCurrency": "USD",
            },
        }
        faq_ld = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": "Does S12 Pro support 24mm and 27mm flange inserts?",
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": "Yes, each flange selection adds an independent cart line.",
                    },
                }
            ],
        }
        jsonld_blocks.append(
            f'<script type="application/ld+json">{json.dumps(product_ld, ensure_ascii=False)}</script>'
        )
        jsonld_blocks.append(
            f'<script type="application/ld+json">{json.dumps(faq_ld, ensure_ascii=False)}</script>'
        )

    scripts: list[str] = []
    if not scenario.simulate_missing_webmcp:
        scripts.append(
            "<script>"
            "document.modelContext = {"
            "  productSku: " + json.dumps(scenario.sku) + ","
            "  tools: ['add_to_cart', 'simulate_checkout']"
            "};"
            "</script>"
        )
    if scenario.simulate_js_error:
        scripts.append(
            "<script>"
            "window.__uncaughtErrors = window.__uncaughtErrors || [];"
            "window.__uncaughtErrors.push(\"TypeError: Cannot read properties of undefined (reading 'variantId')\");"
            "throw new TypeError(\"Cannot read properties of undefined (reading 'variantId')\");"
            "</script>"
        )
    else:
        scripts.append("<script>window.__uncaughtErrors = [];</script>")

    return (
        "<!doctype html>"
        "<html lang=\"en\">"
        "<head>"
        f"<meta charset=\"utf-8\"><title>{scenario.product_title}</title>"
        + "".join(jsonld_blocks)
        + "</head>"
        "<body>"
        f"<main data-sku=\"{scenario.sku}\"><h1>{scenario.product_title}</h1></main>"
        + "".join(scripts)
        + "</body></html>"
    )


class _IsolatedHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class IsolatedMockStorefront:
    """Thread-safe local mock Shopify storefront bound strictly to ``127.0.0.1:0``."""

    def __init__(
        self,
        scenario: CheckoutE2EScenario | None = None,
        *,
        simulate_merge_bug: bool | None = None,
        simulate_discount_drift: bool | float | None = None,
        simulate_gift_negative_floor: bool | None = None,
        simulate_js_error: bool | None = None,
        simulate_missing_jsonld: bool | None = None,
        simulate_missing_webmcp: bool | None = None,
    ) -> None:
        base = scenario or CheckoutE2EScenario()
        self.scenario = CheckoutE2EScenario(
            product_path=base.product_path,
            sku=base.sku,
            product_title=base.product_title,
            unit_price=base.unit_price,
            variant_properties=base.variant_properties,
            auto_discount_rate=base.auto_discount_rate,
            gift_sku=base.gift_sku,
            gift_rule_id=base.gift_rule_id,
            gift_title=base.gift_title,
            gift_threshold=base.gift_threshold,
            simulate_merge_bug=base.simulate_merge_bug if simulate_merge_bug is None else simulate_merge_bug,
            simulate_discount_drift=(
                base.simulate_discount_drift
                if simulate_discount_drift is None
                else simulate_discount_drift
            ),
            simulate_gift_negative_floor=(
                base.simulate_gift_negative_floor
                if simulate_gift_negative_floor is None
                else simulate_gift_negative_floor
            ),
            simulate_js_error=base.simulate_js_error if simulate_js_error is None else simulate_js_error,
            simulate_missing_jsonld=(
                base.simulate_missing_jsonld
                if simulate_missing_jsonld is None
                else simulate_missing_jsonld
            ),
            simulate_missing_webmcp=(
                base.simulate_missing_webmcp
                if simulate_missing_webmcp is None
                else simulate_missing_webmcp
            ),
            force_runner=base.force_runner,
        )
        self._lock = threading.Lock()
        self._lines: list[dict[str, Any]] = []
        self._server: _IsolatedHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        if self._server is None:
            raise RuntimeError("IsolatedMockStorefront is not running")
        return f"http://127.0.0.1:{self._server.server_port}"

    def _add_to_cart(self, payload: dict[str, Any]) -> dict[str, Any]:
        sku = str(payload.get("sku") or payload.get("id") or self.scenario.sku)
        title = str(payload.get("title") or self.scenario.product_title)
        quantity = max(1, int(payload.get("quantity", 1)))
        unit_price = _to_money(payload.get("unit_price", self.scenario.unit_price))
        props_raw = payload.get("properties") or {}
        properties = {str(k): str(v) for k, v in props_raw.items()}

        with self._lock:
            if self.scenario.simulate_merge_bug:
                for line in self._lines:
                    if line["sku"] == sku:
                        line["quantity"] += quantity
                        line["line_price"] = float(_to_money(Decimal(str(line["unit_price"])) * line["quantity"]))
                        line["properties"] = dict(properties)
                        return {"added": dict(line), "cart": self._cart_snapshot_locked()}
            else:
                prop_key = json.dumps(properties, sort_keys=True, ensure_ascii=False)
                for line in self._lines:
                    existing_key = json.dumps(line["properties"], sort_keys=True, ensure_ascii=False)
                    if line["sku"] == sku and existing_key == prop_key:
                        line["quantity"] += quantity
                        line["line_price"] = float(_to_money(Decimal(str(line["unit_price"])) * line["quantity"]))
                        return {"added": dict(line), "cart": self._cart_snapshot_locked()}

            new_line = {
                "line_id": f"{sku}-{len(self._lines) + 1}",
                "sku": sku,
                "title": title,
                "quantity": quantity,
                "unit_price": float(unit_price),
                "line_price": float(_to_money(unit_price * quantity)),
                "properties": properties,
                "is_gift": False,
                "rule_id": None,
            }
            self._lines.append(new_line)
            return {"added": dict(new_line), "cart": self._cart_snapshot_locked()}

    def _cart_snapshot_locked(self) -> dict[str, Any]:
        subtotal = sum((_to_money(line["line_price"]) for line in self._lines), Decimal("0.00"))
        item_count = sum(int(line["quantity"]) for line in self._lines)
        return {
            "item_count": item_count,
            "subtotal": float(_to_money(subtotal)),
            "items": [dict(line, properties=dict(line["properties"])) for line in self._lines],
        }

    def _get_cart(self) -> dict[str, Any]:
        with self._lock:
            return self._cart_snapshot_locked()

    def _simulate_checkout(self, payload: dict[str, Any]) -> dict[str, Any]:
        rate = Decimal(str(payload.get("auto_discount_rate", self.scenario.auto_discount_rate)))
        gift_sku = str(payload.get("gift_sku", self.scenario.gift_sku))
        gift_rule_id = str(payload.get("gift_rule_id", self.scenario.gift_rule_id))
        gift_title = str(payload.get("gift_title", self.scenario.gift_title))
        gift_threshold = _to_money(payload.get("gift_threshold", self.scenario.gift_threshold))

        with self._lock:
            cart_lines = [dict(line, properties=dict(line["properties"])) for line in self._lines]

        subtotal = _to_money(sum((_to_money(line["line_price"]) for line in cart_lines), Decimal("0.00")))
        expected_discount = _to_money(subtotal * rate)

        drift = self.scenario.simulate_discount_drift
        if isinstance(drift, bool):
            drift_amount = Decimal("2.50") if drift else Decimal("0.00")
        else:
            drift_amount = _to_money(drift)

        applied_discount = _to_money(expected_discount + drift_amount)
        expected_total = _to_money(max(Decimal("0.00"), subtotal - expected_discount))

        if self.scenario.simulate_gift_negative_floor:
            applied_discount = _to_money(subtotal + Decimal("15.00"))
            payable_total = _to_money(subtotal - applied_discount)
        else:
            payable_total = _to_money(subtotal - applied_discount)

        gift_line: dict[str, Any] | None = None
        if subtotal >= gift_threshold and gift_rule_id == "#R-042":
            gift_line = {
                "line_id": f"{gift_sku}-gift",
                "sku": gift_sku,
                "title": gift_title,
                "quantity": 1,
                "unit_price": 0.0,
                "line_price": 0.0,
                "properties": {"GiftRule": gift_rule_id},
                "is_gift": True,
                "rule_id": gift_rule_id,
            }
            cart_lines.append(gift_line)

        return {
            "cart_lines": cart_lines,
            "subtotal": float(subtotal),
            "expected_discount": float(expected_discount),
            "applied_discount": float(applied_discount),
            "expected_total": float(expected_total),
            "payable_total": float(payable_total),
            "gift_line": gift_line,
            "gift_rule_id": gift_rule_id if gift_line else None,
        }

    def __enter__(self) -> IsolatedMockStorefront:
        storefront = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _send_json(self, status: int, payload: dict[str, Any]) -> None:
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send_bytes(status, "application/json; charset=utf-8", raw)

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                return json.loads(raw.decode("utf-8") or "{}")

            def do_GET(self) -> None:  # noqa: N802
                if self.path == storefront.scenario.product_path or self.path == "/products/s12-pro":
                    html = _build_pdp_html(storefront.scenario).encode("utf-8")
                    self._send_bytes(200, "text/html; charset=utf-8", html)
                    return
                if self.path == "/cart.js":
                    self._send_json(200, storefront._get_cart())
                    return
                if self.path == "/favicon.ico":
                    self._send_bytes(204, "image/x-icon", b"")
                    return
                self._send_json(404, {"error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                if self.path == "/cart/add.js":
                    self._send_json(200, storefront._add_to_cart(self._read_json()))
                    return
                if self.path == "/checkout/simulate":
                    self._send_json(200, storefront._simulate_checkout(self._read_json()))
                    return
                self._send_json(404, {"error": "not_found"})

        self._server = _IsolatedHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="isolated-mock-storefront",
            daemon=True,
        )
        self._thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


# ---------------------------------------------------------------------------
# Verification helpers (local loopback only, proxy-disabled)
# ---------------------------------------------------------------------------


def _build_loopback_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_get_text(opener: urllib.request.OpenerDirector, url: str) -> str:
    req = urllib.request.Request(url, method="GET")
    with opener.open(req, timeout=5.0) as resp:
        return resp.read().decode("utf-8")


def _http_post_json(
    opener: urllib.request.OpenerDirector,
    url: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(req, timeout=5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _inspect_pdp_html(html: str) -> tuple[bool, bool, bool, list[str]]:
    """Inspect served PDP HTML for JSON-LD types, WebMCP contract, and JS errors."""
    found_types: set[str] = set()
    for match in _JSONLD_SCRIPT_RE.finditer(html):
        raw = match.group(1).strip()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "@type" in data:
            found_types.add(str(data["@type"]))
        elif isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict) and "@type" in entry:
                    found_types.add(str(entry["@type"]))

    has_product_ld = "Product" in found_types
    has_faq_ld = "FAQPage" in found_types
    has_webmcp = "document.modelContext" in html

    js_errors: list[str] = []
    for script_match in _INLINE_SCRIPT_RE.finditer(html):
        script_body = script_match.group(1)
        for err_match in _JS_UNCAUGHT_MARKER_RE.finditer(script_body):
            js_errors.append(err_match.group(2))
        for throw_match in _JS_THROW_RE.finditer(script_body):
            msg = f"{throw_match.group(1)}: {throw_match.group(3)}"
            if msg not in js_errors:
                js_errors.append(msg)

    return has_product_ld, has_faq_ld, has_webmcp, js_errors


def _evaluate_invariants(
    scenario: CheckoutE2EScenario,
    *,
    cart_lines_before_checkout: list[dict[str, Any]],
    checkout: dict[str, Any],
    has_product_ld: bool,
    has_faq_ld: bool,
    has_webmcp: bool,
    js_errors: list[str],
) -> tuple[list[str], list[E2ECheckItem], dict[str, Any]]:
    issues: list[E2ECheckItem] = []
    plain_verdicts: list[str] = []

    # Invariant 1: Line-item property splitting.
    expected_props = list(scenario.variant_properties)
    matching_lines = [line for line in cart_lines_before_checkout if line.get("sku") == scenario.sku]
    observed_props = [line.get("properties") for line in matching_lines]
    prop_labels = " 与 ".join(
        next(iter(p.values()), "") if len(p) == 1 else json.dumps(p, ensure_ascii=False)
        for p in expected_props
    )
    prop_ok = (
        len(matching_lines) == len(expected_props)
        and all(prop in observed_props for prop in expected_props)
    )
    if prop_ok:
        plain_verdicts.append(
            f"同款不同规格（{prop_labels}）已拆分为 {len(matching_lines)} 条独立购物车行，属性完整保留。"
        )
    else:
        verdict = (
            f"同款不同规格（{prop_labels}）未正确拆分（实际仅 {len(matching_lines)} 行，属性被合并或覆盖），存在错发规格风险。"
        )
        plain_verdicts.append(verdict)
        issues.append(
            E2ECheckItem(
                code="CART_LINE_PROPERTY_COLLISION",
                name="cart_line_property_split",
                passed=False,
                detail=f"Expected {len(expected_props)} split lines {expected_props}, got {observed_props}",
                plain_verdict=verdict,
            )
        )

    # Invariant 2: Auto-discount accuracy (<= 0.01) + $0.00 gift + payable >= 0.00.
    subtotal = _to_money(checkout.get("subtotal", 0))
    expected_discount = _to_money(checkout.get("expected_discount", 0))
    applied_discount = _to_money(checkout.get("applied_discount", 0))
    expected_total = _to_money(checkout.get("expected_total", 0))
    payable_total = _to_money(checkout.get("payable_total", 0))
    total_error = abs(payable_total - expected_total)
    gift_line = checkout.get("gift_line")
    gift_expected = subtotal >= _to_money(scenario.gift_threshold)
    gift_ok = (not gift_expected) or (
        isinstance(gift_line, dict)
        and gift_line.get("sku") == scenario.gift_sku
        and gift_line.get("rule_id") == "#R-042"
        and _to_money(gift_line.get("unit_price", -1)) == Decimal("0.00")
        and _to_money(gift_line.get("line_price", -1)) == Decimal("0.00")
    )
    negative_floor_hit = payable_total < Decimal("0.00")
    drift_hit = total_error > _CENT

    if negative_floor_hit:
        issues.append(
            E2ECheckItem(
                code="NEGATIVE_PAYABLE_FLOOR",
                name="pricing_non_negative_floor",
                passed=False,
                detail=f"Payable total {payable_total} dropped below 0.00",
                plain_verdict=f"赠品与折扣叠加后应付总额为 ${payable_total:.2f}，已击穿零元底线。",
            )
        )
    if drift_hit:
        issues.append(
            E2ECheckItem(
                code="DISCOUNT_CALCULATION_DRIFT",
                name="pricing_discount_accuracy",
                passed=False,
                detail=(
                    f"Expected payable {expected_total}, got {payable_total} "
                    f"(error {total_error} > 0.01)"
                ),
                plain_verdict=(
                    f"自动折扣试算出现偏差，预期应付 ${expected_total:.2f}，"
                    f"实测应付 ${payable_total:.2f}（误差 ${total_error:.2f}）。"
                ),
            )
        )
    if not gift_ok:
        issues.append(
            E2ECheckItem(
                code="GIFT_LINE_INVALID",
                name="gift_whitelist_rule",
                passed=False,
                detail=f"Invalid gift line for rule {scenario.gift_rule_id}: {gift_line}",
                plain_verdict=f"赠品规则 {scenario.gift_rule_id}（{scenario.gift_sku}）未按 $0.00 正常挂入。",
            )
        )

    if not negative_floor_hit and not drift_hit and gift_ok:
        plain_verdicts.append(
            f"自动折扣与 {scenario.gift_rule_id} 赠品（{scenario.gift_sku}，$0.00）"
            f"试算误差 ${total_error:.2f}，实测应付 ${payable_total:.2f} 且未跌破零元。"
        )
    elif negative_floor_hit:
        plain_verdicts.append(
            f"赠品与折扣叠加后应付总额为 ${payable_total:.2f}，已击穿零元底线，禁止放行。"
        )
    elif drift_hit:
        plain_verdicts.append(
            f"自动折扣试算偏差 ${total_error:.2f}（预期 ${expected_total:.2f}，实测 ${payable_total:.2f}），超过 $0.01 上限。"
        )
    else:
        plain_verdicts.append(
            f"赠品规则 {scenario.gift_rule_id}（{scenario.gift_sku}）校验异常，未能以 $0.00 正确挂载。"
        )

    # Invariant 3: Zero uncaught JS errors.
    if not js_errors:
        plain_verdicts.append("商品页与加购结账模拟全程未检测到未捕获脚本异常。")
    else:
        verdict = f"商品页检测到 {len(js_errors)} 处未捕获脚本异常，可能阻断买家下单。"
        plain_verdicts.append(verdict)
        issues.append(
            E2ECheckItem(
                code="UNCAUGHT_JS_ERROR",
                name="zero_js_errors",
                passed=False,
                detail="; ".join(js_errors),
                plain_verdict=verdict,
            )
        )

    # Invariant 4: Product + FAQPage JSON-LD and WebMCP contract.
    missing_ld: list[str] = []
    if not has_product_ld:
        missing_ld.append("Product")
    if not has_faq_ld:
        missing_ld.append("FAQPage")
    if missing_ld:
        issues.append(
            E2ECheckItem(
                code="MISSING_JSONLD_SCHEMA",
                name="jsonld_schema_presence",
                passed=False,
                detail=f"Missing JSON-LD types: {', '.join(missing_ld)}",
                plain_verdict=f"商品页缺少 {'、'.join(missing_ld)} 结构化数据。",
            )
        )
    if not has_webmcp:
        issues.append(
            E2ECheckItem(
                code="MISSING_WEBMCP_CONTRACT",
                name="webmcp_contract_presence",
                passed=False,
                detail="document.modelContext contract missing on PDP",
                plain_verdict="商品页缺少 WebMCP（document.modelContext）契约声明。",
            )
        )

    if not missing_ld and has_webmcp:
        plain_verdicts.append("已检测到 Product 与 FAQPage 结构化数据及 WebMCP（document.modelContext）契约。")
    elif missing_ld and not has_webmcp:
        plain_verdicts.append(
            f"商品页同时缺少 {'、'.join(missing_ld)} 结构化数据与 WebMCP（document.modelContext）契约。"
        )
    elif missing_ld:
        plain_verdicts.append(f"商品页缺少 {'、'.join(missing_ld)} 结构化数据，影响搜索与智能体理解。")
    else:
        plain_verdicts.append("商品页缺少 WebMCP（document.modelContext）契约，智能体无法安全调用加购能力。")

    pricing_summary = {
        "subtotal": float(subtotal),
        "expected_discount": float(expected_discount),
        "applied_discount": float(applied_discount),
        "expected_total": float(expected_total),
        "payable_total": float(payable_total),
        "total_error": float(total_error),
        "gift_sku": gift_line.get("sku") if isinstance(gift_line, dict) else None,
        "gift_rule_id": gift_line.get("rule_id") if isinstance(gift_line, dict) else None,
        "gift_price": gift_line.get("line_price") if isinstance(gift_line, dict) else None,
        "jsonld_product": has_product_ld,
        "jsonld_faq": has_faq_ld,
        "webmcp_detected": has_webmcp,
        "js_error_count": len(js_errors),
    }
    return plain_verdicts, issues, pricing_summary


def _run_cart_and_checkout_http(
    opener: urllib.request.OpenerDirector,
    scenario: CheckoutE2EScenario,
    base_url: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    for props in scenario.variant_properties:
        _http_post_json(
            opener,
            f"{base_url}/cart/add.js",
            {
                "sku": scenario.sku,
                "title": scenario.product_title,
                "quantity": 1,
                "unit_price": scenario.unit_price,
                "properties": dict(props),
            },
        )

    req = urllib.request.Request(f"{base_url}/cart.js", method="GET")
    with opener.open(req, timeout=5.0) as resp:
        cart_payload = json.loads(resp.read().decode("utf-8"))

    checkout_payload = _http_post_json(
        opener,
        f"{base_url}/checkout/simulate",
        {
            "auto_discount_rate": scenario.auto_discount_rate,
            "gift_sku": scenario.gift_sku,
            "gift_rule_id": scenario.gift_rule_id,
            "gift_title": scenario.gift_title,
            "gift_threshold": scenario.gift_threshold,
        },
    )
    return list(cart_payload.get("items", [])), checkout_payload


def _run_local_http_replay(
    scenario: CheckoutE2EScenario,
    base_url: str,
) -> tuple[list[dict[str, Any]], dict[str, Any], bool, bool, bool, list[str]]:
    opener = _build_loopback_opener()
    pdp_html = _http_get_text(opener, f"{base_url}{scenario.product_path}")
    has_product_ld, has_faq_ld, has_webmcp, js_errors = _inspect_pdp_html(pdp_html)
    cart_lines, checkout_payload = _run_cart_and_checkout_http(opener, scenario, base_url)
    return cart_lines, checkout_payload, has_product_ld, has_faq_ld, has_webmcp, js_errors


def _run_playwright_replay(
    scenario: CheckoutE2EScenario,
    base_url: str,
) -> tuple[list[dict[str, Any]], dict[str, Any], bool, bool, bool, list[str]]:
    if importlib.util.find_spec("playwright") is None:
        raise RuntimeError(
            "Runner 'playwright_chromium' requested, but playwright is not installed."
        )
    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Runner 'playwright_chromium' requested, but playwright is not installed."
        ) from exc

    launch_kwargs: dict[str, Any] = {"headless": True}
    if sys.platform.startswith("linux"):
        launch_kwargs["args"] = [
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
        ]

    js_errors: list[str] = []

    def _record_js_error(message: str) -> None:
        if message and message not in js_errors:
            js_errors.append(message)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch_kwargs)
        try:
            page = browser.new_page()
            page.on("pageerror", lambda err: _record_js_error(str(err)))
            page.on(
                "console",
                lambda msg: _record_js_error(msg.text) if getattr(msg, "type", None) == "error" else None,
            )
            page.goto(f"{base_url}{scenario.product_path}", wait_until="load")
            dom_audit = page.evaluate(
                """() => {
                    const types = new Set();
                    for (const el of document.querySelectorAll('script[type="application/ld+json"]')) {
                        try {
                            const data = JSON.parse(el.textContent || '');
                            const items = Array.isArray(data) ? data : [data];
                            for (const item of items) {
                                if (item && typeof item === 'object' && '@type' in item) {
                                    types.add(String(item['@type']));
                                }
                            }
                        } catch (_e) {}
                    }
                    return {
                        has_product_ld: types.has('Product'),
                        has_faq_ld: types.has('FAQPage'),
                        has_webmcp: typeof document.modelContext === 'object' && document.modelContext !== null,
                    };
                }"""
            )
            session_result = page.evaluate(
                """async (cfg) => {
                    for (const props of cfg.variant_properties) {
                        const addResp = await fetch('/cart/add.js', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({
                                sku: cfg.sku,
                                title: cfg.product_title,
                                quantity: 1,
                                unit_price: cfg.unit_price,
                                properties: props,
                            }),
                        });
                        if (!addResp.ok) throw new Error('cart add failed: ' + addResp.status);
                        await addResp.json();
                    }
                    const cartResp = await fetch('/cart.js');
                    if (!cartResp.ok) throw new Error('cart get failed: ' + cartResp.status);
                    const cartPayload = await cartResp.json();
                    const chkResp = await fetch('/checkout/simulate', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(cfg.checkout_req),
                    });
                    if (!chkResp.ok) throw new Error('checkout simulate failed: ' + chkResp.status);
                    const checkoutPayload = await chkResp.json();
                    return {
                        cart_lines: Array.isArray(cartPayload.items) ? cartPayload.items : [],
                        checkout_payload: checkoutPayload,
                    };
                }""",
                {
                    "sku": scenario.sku,
                    "product_title": scenario.product_title,
                    "unit_price": scenario.unit_price,
                    "variant_properties": [dict(props) for props in scenario.variant_properties],
                    "checkout_req": {
                        "auto_discount_rate": scenario.auto_discount_rate,
                        "gift_sku": scenario.gift_sku,
                        "gift_rule_id": scenario.gift_rule_id,
                        "gift_title": scenario.gift_title,
                        "gift_threshold": scenario.gift_threshold,
                    },
                },
            )
        finally:
            browser.close()

    has_product_ld = bool(dom_audit.get("has_product_ld"))
    has_faq_ld = bool(dom_audit.get("has_faq_ld"))
    has_webmcp = bool(dom_audit.get("has_webmcp"))
    cart_lines = list(session_result.get("cart_lines", []))
    checkout_payload = dict(session_result.get("checkout_payload", {}))
    return cart_lines, checkout_payload, has_product_ld, has_faq_ld, has_webmcp, js_errors


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------


def run_checkout_e2e_verification(
    scenario: CheckoutE2EScenario | None = None,
) -> E2EReplayReport:
    """Run an isolated zero-network checkout E2E verification replay."""
    active = scenario or CheckoutE2EScenario()
    if active.force_runner not in (None, RUNNER_LOCAL_HTTP, RUNNER_PLAYWRIGHT):
        raise ValueError(f"Unsupported checkout E2E runner: {active.force_runner!r}")

    runner = active.force_runner if active.force_runner is not None else detect_checkout_runner()
    started = time.perf_counter()

    with IsolatedMockStorefront(active) as storefront:
        if runner == RUNNER_PLAYWRIGHT:
            (
                cart_lines_before_checkout,
                checkout_payload,
                has_product_ld,
                has_faq_ld,
                has_webmcp,
                js_errors,
            ) = _run_playwright_replay(active, storefront.base_url)
        else:
            (
                cart_lines_before_checkout,
                checkout_payload,
                has_product_ld,
                has_faq_ld,
                has_webmcp,
                js_errors,
            ) = _run_local_http_replay(active, storefront.base_url)

    duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
    plain_verdicts, issues, pricing_summary = _evaluate_invariants(
        active,
        cart_lines_before_checkout=cart_lines_before_checkout,
        checkout=checkout_payload,
        has_product_ld=has_product_ld,
        has_faq_ld=has_faq_ld,
        has_webmcp=has_webmcp,
        js_errors=js_errors,
    )
    return E2EReplayReport(
        passed=len(issues) == 0,
        runner=runner,
        duration_ms=duration_ms,
        cart_lines=list(checkout_payload.get("cart_lines", cart_lines_before_checkout)),
        pricing_summary=pricing_summary,
        plain_verdicts=plain_verdicts,
        issues=issues,
    )
