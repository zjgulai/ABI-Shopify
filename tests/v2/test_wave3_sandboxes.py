"""Wave 3 tests for Liquid strict2 sandbox and isolated checkout E2E verifier."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
SANDBOX_DIR = REPO_ROOT / "packages" / "sandbox"

for _entry in (str(REPO_ROOT), str(SANDBOX_DIR)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import checkout_e2e as top_level_checkout
import liquid_sandbox as top_level_liquid
import sandbox
import sandbox.checkout_e2e as pkg_checkout
import sandbox.liquid_sandbox as pkg_liquid
from checkout_e2e import (
    RUNNER_LOCAL_HTTP,
    RUNNER_PLAYWRIGHT,
    CheckoutE2EScenario,
    E2ECheckItem,
    E2EReplayReport,
    IsolatedMockStorefront,
    detect_checkout_runner,
    run_checkout_e2e_verification,
)
from liquid_sandbox import (
    DEFAULT_FORBIDDEN_LIQUID_FILTERS,
    DEPRECATED_LIQUID_FILTERS,
    ENGINE_PYTHON_FALLBACK,
    ENGINE_RUBY_STRICT2,
    METAFIELD_MAX_BYTES,
    LiquidSandboxIssue,
    LiquidSandboxReport,
    audit_liquid_template,
    detect_liquid_engine,
)


def _liquid_codes(report: LiquidSandboxReport) -> set[str]:
    return {issue.code for issue in report.issues}


def _e2e_codes(report: E2EReplayReport) -> set[str]:
    return {issue.code for issue in report.issues}


class TestWave3ImportsAndEngines(unittest.TestCase):
    def test_dual_reexport_identity(self) -> None:
        self.assertIs(top_level_liquid.audit_liquid_template, pkg_liquid.audit_liquid_template)
        self.assertIs(sandbox.audit_liquid_template, pkg_liquid.audit_liquid_template)
        self.assertIs(top_level_liquid.LiquidSandboxIssue, LiquidSandboxIssue)
        self.assertIs(sandbox.LiquidSandboxReport, LiquidSandboxReport)
        self.assertIs(top_level_liquid.DEPRECATED_LIQUID_FILTERS, DEPRECATED_LIQUID_FILTERS)
        self.assertIs(
            top_level_liquid.DEFAULT_FORBIDDEN_LIQUID_FILTERS,
            DEFAULT_FORBIDDEN_LIQUID_FILTERS,
        )

        self.assertIs(top_level_checkout.IsolatedMockStorefront, pkg_checkout.IsolatedMockStorefront)
        self.assertIs(sandbox.IsolatedMockStorefront, pkg_checkout.IsolatedMockStorefront)
        self.assertIs(
            top_level_checkout.run_checkout_e2e_verification,
            pkg_checkout.run_checkout_e2e_verification,
        )
        self.assertIs(sandbox.CheckoutE2EScenario, CheckoutE2EScenario)
        self.assertIs(sandbox.E2ECheckItem, E2ECheckItem)
        self.assertIs(sandbox.E2EReplayReport, E2EReplayReport)

    def test_honest_local_engine_detection(self) -> None:
        expected_liquid = (
            ENGINE_RUBY_STRICT2
            if pkg_liquid._probe_ruby_liquid() is not None
            else ENGINE_PYTHON_FALLBACK
        )
        expected_checkout = (
            RUNNER_PLAYWRIGHT
            if importlib.util.find_spec("playwright") is not None
            else RUNNER_LOCAL_HTTP
        )
        self.assertEqual(detect_liquid_engine(), expected_liquid)
        self.assertEqual(detect_checkout_runner(), expected_checkout)

    def test_ruby_liquid_strict2_branch_via_mock(self) -> None:
        probe_ok = subprocess.CompletedProcess(args=["ruby"], returncode=0, stdout="5.6.0\n", stderr="")
        audit_ok = subprocess.CompletedProcess(
            args=["ruby"],
            returncode=0,
            stdout=json.dumps({"render_score": 12, "issues": []}),
            stderr="",
        )
        with (
            mock.patch.object(pkg_liquid.shutil, "which", return_value="/usr/bin/ruby"),
            mock.patch.object(pkg_liquid.subprocess, "run", side_effect=[probe_ok, probe_ok, audit_ok]) as run_mock,
        ):
            report = audit_liquid_template("{{ product.title | escape }}")

        self.assertTrue(report.passed)
        self.assertEqual(report.engine, ENGINE_RUBY_STRICT2)
        self.assertGreaterEqual(report.render_score, 12)
        self.assertEqual(run_mock.call_count, 3)

    def test_ruby_liquid_strict2_blocks_parse_error_via_mock(self) -> None:
        probe_ok = subprocess.CompletedProcess(args=["ruby"], returncode=0, stdout="5.6.0\n", stderr="")
        audit_err = subprocess.CompletedProcess(
            args=["ruby"],
            returncode=0,
            stdout=json.dumps(
                {
                    "render_score": 0,
                    "issues": [
                        {
                            "code": "LIQUID_SYNTAX_ERROR",
                            "message": "Liquid syntax error: Expected end_of_string",
                            "line": 1,
                        }
                    ],
                }
            ),
            stderr="",
        )
        with (
            mock.patch.object(pkg_liquid.shutil, "which", return_value="/usr/bin/ruby"),
            mock.patch.object(pkg_liquid.subprocess, "run", side_effect=[probe_ok, audit_err]),
        ):
            report = audit_liquid_template(
                "{{ product.title }}",
                force_engine=ENGINE_RUBY_STRICT2,
            )

        self.assertFalse(report.passed)
        self.assertEqual(report.engine, ENGINE_RUBY_STRICT2)
        self.assertIn("LIQUID_SYNTAX_ERROR", _liquid_codes(report))

    def test_force_unavailable_engines_raise_explicitly(self) -> None:
        with mock.patch.object(pkg_liquid, "_probe_ruby_liquid", return_value=None):
            with self.assertRaises(RuntimeError):
                audit_liquid_template("{{ product.title }}", force_engine=ENGINE_RUBY_STRICT2)
        with mock.patch.object(pkg_checkout.importlib.util, "find_spec", return_value=None):
            with self.assertRaises(RuntimeError):
                run_checkout_e2e_verification(CheckoutE2EScenario(force_runner=RUNNER_PLAYWRIGHT))
        with self.assertRaises(ValueError):
            audit_liquid_template("{{ product.title }}", force_engine="unknown")
        with self.assertRaises(ValueError):
            run_checkout_e2e_verification(CheckoutE2EScenario(force_runner="unknown"))


class TestLiquidSandbox(unittest.TestCase):
    def test_compliant_template_passes(self) -> None:
        tpl = """
        <section data-product="{{ product.id }}">
          {% assign display_title = product.title | escape %}
          {% capture badge_html %}<span>{{ promo_badge | default: 'New' }}</span>{% endcapture %}
          <h1>{{ display_title }}</h1>
          {{ badge_html }}
          <img src="{{ product.featured_image | image_url: width: 600 }}" alt="{{ display_title }}">
          {% for variant in product.variants limit: 4 %}
            <p>{{ forloop.index }}: {{ variant.title }}</p>
          {% endfor %}
          <script src="https://cdn.example.com/pdp.js" defer></script>
          <script src="https://cdn.example.com/metrics.js" async></script>
          <script>window.__ok = true;</script>
          {% comment %} {{ ghost_ignored | img_url: '200x' }} {% endcomment %}
          {% raw %} {{ raw_ignored | eval }} {% endraw %}
        </section>
        """
        small_meta = {"momcozy.faq_json": {"items": [{"q": "Flange size?", "a": "24mm and 27mm"}]}}
        report = audit_liquid_template(
            tpl,
            allowed_variables={"promo_badge"},
            metafields_json=small_meta,
        )
        self.assertTrue(report.passed, msg=f"Unexpected issues: {report.issues}")
        self.assertEqual(report.engine, detect_liquid_engine())
        self.assertEqual(report.issues, [])
        self.assertLessEqual(report.render_score, report.render_score_limit)
        self.assertIn("momcozy.faq_json", report.metafield_bytes)
        self.assertLess(report.metafield_bytes["momcozy.faq_json"], METAFIELD_MAX_BYTES)

    def test_liquid_syntax_error_cases(self) -> None:
        cases = [
            "{{ product.title",
            "{% if product.available %}<p>Hi</p>",
            "{% for p in collections.all.products limit: 2 %}{{ p.title }}{% endif %}",
            "{% unless product.available %}Out{% endunless %}{% endif %}",
            "{{ product.title | }}",
            "{{ | upcase }}",
            "{% magic_unknown_tag foo %}",
        ]
        for snippet in cases:
            with self.subTest(snippet=snippet):
                report = audit_liquid_template(snippet)
                self.assertFalse(report.passed)
                self.assertIn("LIQUID_SYNTAX_ERROR", _liquid_codes(report))

    def test_liquid_deprecated_filters(self) -> None:
        for filt in ("img_url", "product_img_url", "collection_img_url", "article_img_url"):
            with self.subTest(filt=filt):
                tpl = f"{{{{ product.featured_image | {filt}: '400x' }}}}"
                report = audit_liquid_template(tpl)
                self.assertFalse(report.passed)
                self.assertIn("LIQUID_DEPRECATED_FILTER", _liquid_codes(report))

    def test_liquid_undeclared_variable(self) -> None:
        report = audit_liquid_template("{{ mystery_discount_rate }}")
        self.assertFalse(report.passed)
        self.assertIn("LIQUID_UNDECLARED_VARIABLE", _liquid_codes(report))
        self.assertTrue(any(i.symbol == "mystery_discount_rate" for i in report.issues))

        allowed_report = audit_liquid_template(
            "{{ mystery_discount_rate }}",
            allowed_variables={"mystery_discount_rate"},
        )
        self.assertTrue(allowed_report.passed)

    def test_liquid_forbidden_filter(self) -> None:
        for filt in ("eval", "system", "exec", "raw_sql"):
            with self.subTest(filt=filt):
                report = audit_liquid_template(f"{{{{ product.title | {filt} }}}}")
                self.assertFalse(report.passed)
                self.assertIn("LIQUID_FORBIDDEN_FILTER", _liquid_codes(report))

        custom_report = audit_liquid_template(
            "{{ product.title | custom_unsafe }}",
            forbidden_filters={"custom_unsafe"},
        )
        self.assertFalse(custom_report.passed)
        self.assertIn("LIQUID_FORBIDDEN_FILTER", _liquid_codes(custom_report))

    def test_liquid_render_score_exceeded(self) -> None:
        nested = """
        {% for p in collections.all.products %}
          {% for v in p.variants %}
            {{ v.title }}
          {% endfor %}
        {% endfor %}
        """
        report = audit_liquid_template(
            nested,
            render_score_limit=1000,
            collection_size_hint=50,
        )
        self.assertFalse(report.passed)
        self.assertGreaterEqual(report.render_score, 2500)
        self.assertIn("LIQUID_RENDER_SCORE_EXCEEDED", _liquid_codes(report))

        limited = """
        {% for p in collections.all.products limit: 5 %}
          {% for v in p.variants limit: 4 %}
            {{ v.title }}
          {% endfor %}
        {% endfor %}
        """
        ok_report = audit_liquid_template(
            limited,
            render_score_limit=1000,
            collection_size_hint=50,
        )
        self.assertTrue(ok_report.passed)
        self.assertLessEqual(ok_report.render_score, 1000)

    def test_liquid_render_blocking_script(self) -> None:
        tpl = '<script src="https://cdn.example.com/blocking.js"></script>'
        report = audit_liquid_template(tpl)
        self.assertFalse(report.passed)
        self.assertIn("LIQUID_RENDER_BLOCKING_SCRIPT", _liquid_codes(report))

        commented = '<!-- <script src="https://cdn.example.com/ignored.js"></script> -->'
        self.assertTrue(audit_liquid_template(commented).passed)

    def test_liquid_metafield_128kb_exceeded(self) -> None:
        oversized = {"momcozy.huge_payload": {"blob": "中" * 44000}}
        report = audit_liquid_template("{{ product.title }}", metafields_json=oversized)
        self.assertFalse(report.passed)
        self.assertIn("LIQUID_METAFIELD_128KB_EXCEEDED", _liquid_codes(report))
        self.assertGreater(report.metafield_bytes["momcozy.huge_payload"], METAFIELD_MAX_BYTES)

        exact_limit = {"momcozy.exact": "a" * METAFIELD_MAX_BYTES}
        ok_report = audit_liquid_template("{{ product.title }}", metafields_json=exact_limit)
        self.assertTrue(ok_report.passed)
        self.assertEqual(ok_report.metafield_bytes["momcozy.exact"], METAFIELD_MAX_BYTES)


class TestCheckoutE2EVerifier(unittest.TestCase):
    def test_positive_replay_invariants_and_clean_shutdown(self) -> None:
        before_threads = {t.ident for t in threading.enumerate()}
        report = run_checkout_e2e_verification()
        after_threads = {t.ident for t in threading.enumerate()}

        self.assertTrue(report.passed, msg=f"Unexpected E2E issues: {report.issues}")
        self.assertEqual(report.runner, detect_checkout_runner())
        self.assertEqual(report.issues, [])
        self.assertGreaterEqual(report.duration_ms, 0.0)
        self.assertEqual(len(report.plain_verdicts), 4)
        self.assertTrue(all(isinstance(v, str) and v.strip() for v in report.plain_verdicts))

        sku_lines = [line for line in report.cart_lines if line["sku"] == "SKU-MC-S12P"]
        self.assertEqual(len(sku_lines), 2)
        self.assertEqual(sku_lines[0]["properties"], {"Flange": "24mm"})
        self.assertEqual(sku_lines[1]["properties"], {"Flange": "27mm"})

        gift_lines = [line for line in report.cart_lines if line.get("is_gift")]
        self.assertEqual(len(gift_lines), 1)
        self.assertEqual(gift_lines[0]["sku"], "SKU-MC-G04")
        self.assertEqual(gift_lines[0]["rule_id"], "#R-042")
        self.assertEqual(gift_lines[0]["line_price"], 0.0)

        self.assertLessEqual(report.pricing_summary["total_error"], 0.01)
        self.assertGreaterEqual(report.pricing_summary["payable_total"], 0.0)
        self.assertTrue(report.pricing_summary["jsonld_product"])
        self.assertTrue(report.pricing_summary["jsonld_faq"])
        self.assertTrue(report.pricing_summary["webmcp_detected"])
        self.assertEqual(report.pricing_summary["js_error_count"], 0)
        self.assertEqual(after_threads - before_threads, set())

    def test_merge_bug_fails_with_cart_line_property_collision(self) -> None:
        report = run_checkout_e2e_verification(CheckoutE2EScenario(simulate_merge_bug=True))
        self.assertFalse(report.passed)
        self.assertIn("CART_LINE_PROPERTY_COLLISION", _e2e_codes(report))
        self.assertEqual(len(report.plain_verdicts), 4)

    def test_discount_drift_fails(self) -> None:
        report = run_checkout_e2e_verification(CheckoutE2EScenario(simulate_discount_drift=True))
        self.assertFalse(report.passed)
        self.assertIn("DISCOUNT_CALCULATION_DRIFT", _e2e_codes(report))
        self.assertGreater(report.pricing_summary["total_error"], 0.01)

    def test_negative_payable_floor_fails(self) -> None:
        report = run_checkout_e2e_verification(CheckoutE2EScenario(simulate_gift_negative_floor=True))
        self.assertFalse(report.passed)
        self.assertIn("NEGATIVE_PAYABLE_FLOOR", _e2e_codes(report))
        self.assertLess(report.pricing_summary["payable_total"], 0.0)

    def test_js_error_fails(self) -> None:
        report = run_checkout_e2e_verification(CheckoutE2EScenario(simulate_js_error=True))
        self.assertFalse(report.passed)
        self.assertIn("UNCAUGHT_JS_ERROR", _e2e_codes(report))
        self.assertGreaterEqual(report.pricing_summary["js_error_count"], 1)

    def test_missing_jsonld_fails(self) -> None:
        report = run_checkout_e2e_verification(CheckoutE2EScenario(simulate_missing_jsonld=True))
        self.assertFalse(report.passed)
        self.assertIn("MISSING_JSONLD_SCHEMA", _e2e_codes(report))
        self.assertFalse(report.pricing_summary["jsonld_product"])
        self.assertFalse(report.pricing_summary["jsonld_faq"])

    def test_missing_webmcp_fails(self) -> None:
        report = run_checkout_e2e_verification(CheckoutE2EScenario(simulate_missing_webmcp=True))
        self.assertFalse(report.passed)
        self.assertIn("MISSING_WEBMCP_CONTRACT", _e2e_codes(report))
        self.assertFalse(report.pricing_summary["webmcp_detected"])

    def test_storefront_binds_loopback_ephemeral_and_closes_cleanly(self) -> None:
        before_threads = {t.ident for t in threading.enumerate()}
        with IsolatedMockStorefront() as sf:
            self.assertTrue(sf.base_url.startswith("http://127.0.0.1:"))
            port = int(sf.base_url.rsplit(":", 1)[1])
            self.assertGreater(port, 0)
        after_threads = {t.ident for t in threading.enumerate()}
        self.assertEqual(after_threads - before_threads, set())
        with self.assertRaises(RuntimeError):
            _ = sf.base_url


if __name__ == "__main__":
    unittest.main()
