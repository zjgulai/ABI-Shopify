"""Wave 7 Single-Brain v2 lossless legacy parity & safety regression suite (100% offline)."""

from __future__ import annotations

import ast
import copy
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
for _pkg_dir in (
    REPO_ROOT,
    REPO_ROOT / "packages" / "control-plane",
    REPO_ROOT / "packages" / "operators",
    REPO_ROOT / "packages" / "sandbox",
    REPO_ROOT / "packages" / "orchestrator",
    REPO_ROOT / "packages" / "connectors",
    REPO_ROOT / "packages" / "mcp-gateway",
):
    _entry = str(_pkg_dir)
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

from compliance_ops.precheck_rules import (  # noqa: E402
    ALLOWLIST_CONTEXT,
    DEFAULT_RULES_LOCK_PATH,
    DEFAULT_RULES_PATH,
    IMAGE_MIN,
    TITLE_MAX,
    RuleLoadError,
    build_precheck_view,
    evaluate_intake_gate,
    load_rules,
    rules_sha256,
    run_listing_precheck,
    verify_rules_lock,
)
from connectors import lark_ops, shopify_admin, shopify_draft  # noqa: E402
from connectors.shopify_draft import (  # noqa: E402
    DraftProductInput,
    Media,
    ProductOption,
    Variant,
)
from refine_ops.catalog_dedup import (  # noqa: E402
    find_duplicate_products,
    suggest_keep_product,
)
from visual_theme_ops.catalog_inspectors import (  # noqa: E402
    HANDLE_SOFT_MAX,
    META_MAX,
    META_MIN,
    TITLE_SOFT_MAX,
    WEIGHT,
    audit_product_quality,
    audit_product_seo,
    build_site_readiness_checks,
    score_quality_issues,
    score_seo_issues,
    score_site_readiness,
)
from voc_audit_ops import rework_attribution  # noqa: E402

FORBIDDEN_KEY_EXT = "." + "pem"
EXCLUDED_SCAN_DIRS = {
    ".git",
    ".venv",
    ".venv-v2",
    "__pycache__",
    "node_modules",
    ".next",
    "out",
    "coverage",
}


def _load_module_from_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _clean_product_dict() -> dict:
    return {
        "title": "Organic Cotton Baby Blanket Soft Knit",
        "descriptionHtml": (
            "<p>Soft breathable organic cotton baby blanket for everyday comfort "
            "and cozy naps at home or on the go.</p>"
        ),
        "vendor": "DemoBrand",
        "handle": "organic-cotton-baby-blanket",
        "productType": "Baby Blanket",
        "tags": ["blanket", "cotton", "nursery"],
        "options": [{"name": "Color", "values": ["Cream", "Sage"]}],
        "variants": {
            "nodes": [
                {
                    "id": "gid://shopify/ProductVariant/1",
                    "title": "Cream",
                    "price": "29.99",
                    "compareAtPrice": "34.99",
                    "inventoryItem": {"sku": "DB-BK-01"},
                    "selectedOptions": [{"name": "Color", "value": "Cream"}],
                }
            ]
        },
        "media": {
            "nodes": [
                {"mediaContentType": "IMAGE"},
                {"mediaContentType": "IMAGE"},
                {"mediaContentType": "IMAGE"},
            ]
        },
        "seo": {
            "title": "Organic Cotton Baby Blanket | Soft Everyday Nursery Essential",
            "description": (
                "Breathable organic cotton baby blanket woven for gentle everyday "
                "comfort in the crib, stroller, and travel bag."
            ),
        },
        "metafields": [{"namespace": "custom", "key": "material", "value": "cotton"}],
    }


def _clean_draft_pack() -> DraftProductInput:
    return DraftProductInput(
        pack_id="pack-cotton-blanket",
        title="Organic Cotton Baby Blanket",
        description_html="<p>Soft cotton blanket for everyday comfort.</p>",
        vendor="DemoBrand",
        product_type="Blanket",
        tags=["blanket"],
        variants=[Variant(option_values=[], price="29.99", sku="DB-BK-01")],
        media=[
            Media(url="https://example.com/front.jpg", alt="front"),
            Media(url="https://example.com/side.jpg", alt="side"),
            Media(url="https://example.com/detail.jpg", alt="detail"),
        ],
    )


def _iter_imported_top_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.append(node.module)
    return found


# ==========================================================================
# 1. 84 Compliance Rules, Precheck & Intake Gate
# ==========================================================================


class TestWave7CompliancePrecheckAndIntake(unittest.TestCase):
    def test_loads_exact_84_rules_and_verifies_lock_and_sha256(self) -> None:
        self.assertTrue(DEFAULT_RULES_PATH.is_file())
        self.assertTrue(DEFAULT_RULES_LOCK_PATH.is_file())
        hard, soft = load_rules()
        self.assertEqual(len(hard), 39)
        self.assertEqual(len(soft), 45)
        self.assertEqual(len(hard) + len(soft), 84)

        lock_res = verify_rules_lock()
        self.assertTrue(lock_res["ok"], lock_res)
        self.assertEqual(lock_res["hard_count"], 39)
        self.assertEqual(lock_res["soft_count"], 45)
        self.assertEqual(lock_res["total_rules"], 84)
        self.assertEqual(lock_res["lock_count"], 84)
        self.assertEqual(lock_res["missing_id_count"], 0)
        self.assertEqual(lock_res["drift"], [])
        self.assertEqual(lock_res["missing"], [])
        self.assertEqual(lock_res["extra"], [])

        digest = rules_sha256()
        self.assertRegex(digest, r"^[0-9a-f]{16}$")
        self.assertEqual(digest, lock_res["rules_sha256"])

    def test_broken_regex_in_rules_file_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            broken_rules = Path(td) / "broken_rules.json"
            broken_rules.write_text(
                json.dumps(
                    {
                        "hard": [{"id": "BROKEN-1", "regex": "[unterminated", "why": "invalid"}],
                        "soft": [],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(RuleLoadError):
                load_rules(broken_rules)
            with self.assertRaises(RuleLoadError):
                run_listing_precheck(_clean_product_dict(), rules_path=broken_rules)

            missing_rules = Path(td) / "does_not_exist.json"
            with self.assertRaises(RuleLoadError):
                load_rules(missing_rules)

    def test_allowlist_context_exempts_disclaimers_and_manufacturing_terms(self) -> None:
        self.assertGreaterEqual(len(ALLOWLIST_CONTEXT), 10)
        phrases = [
            "This blanket is not intended to diagnose, treat, cure, or prevent any disease.",
            "This accessory is not a medical device and does not treat or prevent illness.",
            "Not FDA approved; not certified; no known side effects reported.",
            "Please consult your doctor or pediatrician before changing your daily routine.",
            "Silicone cure time is 24 hours and metal clips are heat-treated for durability.",
        ]
        for phrase in phrases:
            with self.subTest(phrase=phrase[:40]):
                prod = _clean_product_dict()
                prod["descriptionHtml"] = f"<p>Soft cotton baby blanket. {phrase}</p>"
                res = run_listing_precheck(prod)
                self.assertEqual(res["block_count"], 0, res["findings"])
                claim_findings = [f for f in res["findings"] if f.get("rule") == "claim"]
                self.assertEqual(claim_findings, [], claim_findings)

    def test_eight_field_scan_catches_hidden_prohibited_claims(self) -> None:
        bad_claim = "clinically proven to cure mastitis"
        field_mutators = [
            ("title", lambda p: p.__setitem__("title", f"Blanket {bad_claim}")),
            ("description", lambda p: p.__setitem__("descriptionHtml", f"<p>{bad_claim}</p>")),
            ("tags", lambda p: p.__setitem__("tags", ["blanket", bad_claim])),
            ("product_type", lambda p: p.__setitem__("productType", f"Blanket {bad_claim}")),
            (
                "options",
                lambda p: p.__setitem__("options", [{"name": "Edition", "values": [bad_claim]}]),
            ),
            (
                "variants",
                lambda p: p["variants"]["nodes"][0].__setitem__("title", f"Cream {bad_claim}"),
            ),
            ("seo", lambda p: p["seo"].__setitem__("title", f"Blanket {bad_claim}")),
            ("handle", lambda p: p.__setitem__("handle", "blanket-clinically-proven-cure-mastitis")),
        ]
        for expected_field, mutate in field_mutators:
            with self.subTest(field=expected_field):
                prod = _clean_product_dict()
                mutate(prod)
                res = run_listing_precheck(prod)
                self.assertGreater(res["block_count"], 0, f"failed to block claim in {expected_field}")
                hit_fields = {
                    f.get("field") for f in res["findings"] if f.get("level") == "block" and f.get("rule") == "claim"
                }
                self.assertIn(expected_field, hit_fields)

    def test_precheck_required_fields_variants_media_title_and_price_rules(self) -> None:
        prod = _clean_product_dict()
        prod["title"] = "X" * (TITLE_MAX + 5) + " 中文 🎉"
        prod["vendor"] = ""
        prod["variants"]["nodes"][0]["price"] = "29.9"
        prod["variants"]["nodes"][0]["compareAtPrice"] = "19.99"
        prod["media"]["nodes"] = [{"mediaContentType": "IMAGE"}] * (IMAGE_MIN - 1)
        prod["metafields"] = []

        res = run_listing_precheck(prod)
        self.assertFalse(res["ok"])
        rules_hit = {(f["level"], f["rule"]) for f in res["findings"]}
        self.assertIn(("block", "required"), rules_hit)
        self.assertIn(("block", "variants"), rules_hit)
        self.assertIn(("block", "media"), rules_hit)
        self.assertIn(("warn", "title"), rules_hit)
        self.assertIn(("warn", "price"), rules_hit)
        self.assertIn(("info", "metafields"), rules_hit)

    def test_draft_input_forbids_status_and_hardcodes_draft_without_mcp(self) -> None:
        self.assertNotIn("status", DraftProductInput.model_fields)
        self.assertFalse(
            any("status" in name.lower() for name in DraftProductInput.model_fields),
            f"DraftProductInput must not expose status fields: {list(DraftProductInput.model_fields)}",
        )
        draft_path = REPO_ROOT / "packages" / "connectors" / "connectors" / "shopify_draft.py"
        self.assertIn('"status": "DRAFT"', draft_path.read_text(encoding="utf-8"))

        guarded_targets = [
            *sorted((REPO_ROOT / "packages" / "control-plane").rglob("*.py")),
            *sorted((REPO_ROOT / "packages" / "operators").rglob("*.py")),
            draft_path,
        ]
        offenders: list[str] = []
        for py in guarded_targets:
            if any(part in EXCLUDED_SCAN_DIRS for part in py.parts):
                continue
            for mod in _iter_imported_top_modules(py):
                top = mod.split(".")[0].lower()
                if top in ("mcp", "mcp_gateway", "flask"):
                    offenders.append(f"{py.relative_to(REPO_ROOT)} -> {mod}")
        self.assertEqual(offenders, [], f"Forbidden imports detected: {offenders}")

    def test_intake_gate_blocks_bad_claim_pack_with_zero_shopify_calls(self) -> None:
        bad_pack = _clean_draft_pack()
        bad_pack.description_html = "<p>Clinically proven to cure postpartum pain and mastitis.</p>"
        with (
            mock.patch.object(shopify_draft, "graphql", side_effect=AssertionError("zero calls")) as mg,
            mock.patch.object(shopify_draft, "get_product", side_effect=AssertionError("zero reads")) as mget,
            mock.patch.object(shopify_draft, "store_domain", side_effect=AssertionError("zero domain")) as mdom,
            mock.patch.object(shopify_draft, "log") as mlog,
            mock.patch.object(shopify_draft, "log_failure") as mfail,
        ):
            res = shopify_draft.create_draft(bad_pack)

        mg.assert_not_called()
        mget.assert_not_called()
        mdom.assert_not_called()
        mfail.assert_not_called()
        self.assertFalse(res["ok"])
        self.assertFalse(res["created"])
        self.assertTrue(res["blocked"])
        self.assertGreater(res["block_count"], 0)
        mlog.assert_called_once()
        rec = mlog.call_args.args[0]
        self.assertTrue(rec["ok"])
        self.assertEqual(rec["outcome"], "blocked")
        self.assertEqual(rec["phase"], "intake_gate")

    def test_intake_gate_catches_option_arity_and_undeclared_values(self) -> None:
        bad_variant_pack = DraftProductInput(
            pack_id="pack-bad-opt",
            title="Organic Cotton Baby Blanket",
            description_html="<p>Soft breathable organic cotton swaddle blanket for everyday comfort.</p>",
            vendor="DemoBrand",
            product_type="Blanket",
            tags=["swaddle"],
            product_options=[ProductOption(name="Size", values=["S", "M"])],
            variants=[
                Variant(option_values=["S", "Red"], price="29.99", sku="DB-BK-01"),
                Variant(option_values=["XL"], price="29.99", sku="DB-BK-02"),
            ],
            media=[
                Media(url="https://example.com/1.jpg", alt="1"),
                Media(url="https://example.com/2.jpg", alt="2"),
                Media(url="https://example.com/3.jpg", alt="3"),
            ],
        )
        view = shopify_draft.precheck_view(bad_variant_pack)
        self.assertEqual(view["variants"]["nodes"][0]["selectedOptions"][1]["name"], "__extra_option_1__")
        self.assertEqual(view, build_precheck_view(bad_variant_pack))

        gate_blocks = evaluate_intake_gate(bad_variant_pack)
        gate_ids = {b.get("rule_id") for b in gate_blocks}
        self.assertIn("INTAKE_OPT_ARITY", gate_ids)
        self.assertIn("INTAKE_OPT_VALUE", gate_ids)

        with (
            mock.patch.object(shopify_draft, "graphql") as mg,
            mock.patch.object(shopify_draft, "log"),
            mock.patch.object(shopify_draft, "log_failure") as mfail,
        ):
            res = shopify_draft.create_draft(bad_variant_pack)
        self.assertEqual(mg.call_count, 0)
        mfail.assert_not_called()
        self.assertTrue(res["blocked"])
        self.assertIn("INTAKE_OPT_ARITY", res["rule_ids"])
        self.assertIn("INTAKE_OPT_VALUE", res["rule_ids"])

    def test_intake_gate_catches_missing_product_options(self) -> None:
        pack = _clean_draft_pack()
        pack.product_options = []
        pack.variants = [Variant(option_values=["M"], price="29.99", sku="DB-BK-01")]

        with (
            mock.patch.object(shopify_draft, "graphql") as mg,
            mock.patch.object(shopify_draft, "log"),
            mock.patch.object(shopify_draft, "log_failure") as mfail,
        ):
            res = shopify_draft.create_draft(pack)
        self.assertEqual(mg.call_count, 0)
        mfail.assert_not_called()
        self.assertTrue(res["blocked"])
        self.assertIn("INTAKE_OPT_MISSING", res["rule_ids"])


# ==========================================================================
# 2. Four Read-Only Inspectors Parity (Quality / SEO / Dedup / Site Readiness)
# ==========================================================================


class TestWave7ReadOnlyInspectors(unittest.TestCase):
    def test_quality_audit_brand_agnostic_default_vs_explicit_channel_prefix(self) -> None:
        prod = _clean_product_dict()
        prod["tags"] = ["棉毯", "nursery"]
        prod["handle"] = "organic-cotton-baby-blanket"

        default_codes = {i["code"] for i in audit_product_quality(prod)}
        self.assertNotIn("tags_chinese", default_codes)
        self.assertNotIn("handle_no_channel_prefix", default_codes)

        channel_codes = {i["code"] for i in audit_product_quality(prod, channel_prefix="ch-")}
        self.assertIn("tags_chinese", channel_codes)
        self.assertIn("handle_no_channel_prefix", channel_codes)

    def test_quality_audit_all_structural_branches_and_scoring(self) -> None:
        noisy = {
            "title": "Premium Wearable Pump",
            "descriptionHtml": "<p>Includes 6 pieces for easy setup.</p>",
            "handle": "premium-wearable-pump",
            "productType": "",
            "tags": [],
            "options": [{"name": "Default Title", "values": ["Default Title"]}],
            "variants": {
                "nodes": [
                    {"price": "129.00", "compareAtPrice": "129.00", "inventoryItem": {"sku": "DUP-1"}},
                    {"price": "129.00", "compareAtPrice": "129.00", "inventoryItem": {"sku": "DUP-1"}},
                    {"price": "129.00", "compareAtPrice": "129.00", "inventoryItem": {"sku": ""}},
                    {"price": "129.00", "compareAtPrice": "129.00", "inventoryItem": {"sku": "OK-4"}},
                ]
            },
            "media": {"nodes": [{"mediaContentType": "IMAGE"}, {"mediaContentType": "IMAGE"}]},
        }
        issues = audit_product_quality(noisy)
        codes = {i["code"] for i in issues}
        for expected in (
            "variant_placeholder",
            "flat_price",
            "sku_missing",
            "sku_duplicate",
            "compare_at_equals_price",
            "images_vs_variants",
            "images_few",
            "desc_thin_for_price",
            "type_missing",
            "tags_empty",
            "count_vs_variants",
        ):
            self.assertIn(expected, codes, f"missing expected quality code: {expected}")

        # Verify exact scoring formula and floor at 0
        self.assertEqual(score_quality_issues([]), 100)
        self.assertEqual(
            score_quality_issues([
                {"severity": "high"},
                {"severity": "medium"},
                {"severity": "low"},
            ]),
            100 - 25 - 10 - 3,
        )
        self.assertEqual(score_quality_issues([{"severity": "high"}] * 5), 0)

        # Verify type_title_mismatch separately
        mismatch = _clean_product_dict()
        mismatch["productType"] = "Stroller Organizer"
        mismatch_codes = {i["code"] for i in audit_product_quality(mismatch)}
        self.assertIn("type_title_mismatch", mismatch_codes)

    def test_seo_audit_all_nine_deterministic_checks_and_scoring(self) -> None:
        self.assertEqual(TITLE_SOFT_MAX, 60)
        self.assertEqual(META_MIN, 70)
        self.assertEqual(META_MAX, 160)
        self.assertEqual(HANDLE_SOFT_MAX, 75)

        prod_a = {
            "title": "Soft Soft Blanket Blanket Everyday Everyday Nursery Blanket Extra Long Product Name",
            "handle": "the-and-for-with-of-completely-unrelated-url-slug-that-keeps-going-and-going-over-seventy-five-chars",
            "seo": {"title": "", "description": ""},
            "descriptionHtml": "<p>Short body.</p>",
            "tags": ["stroller", "travel"],
            "media": {"nodes": [{"mediaContentType": "IMAGE"}]},
        }
        codes_a = {i["code"] for i in audit_product_seo(prod_a)}
        for expected in (
            "seo_title_missing_long_title",
            "seo_desc_missing_short_body",
            "handle_too_long",
            "handle_noise_words",
            "title_handle_mismatch",
            "alt_unverified",
            "title_keyword_stuffing",
            "tags_title_disjoint",
        ):
            self.assertIn(expected, codes_a, f"missing expected SEO code: {expected}")

        prod_b = _clean_product_dict()
        prod_b["seo"] = {"title": "A" * (TITLE_SOFT_MAX + 5), "description": "B" * (META_MAX + 10)}
        codes_b = {i["code"] for i in audit_product_seo(prod_b)}
        self.assertIn("seo_title_too_long", codes_b)
        self.assertIn("seo_desc_too_long", codes_b)

        prod_c = _clean_product_dict()
        prod_c["seo"] = {"title": "Good SEO Title", "description": "Too short meta."}
        codes_c = {i["code"] for i in audit_product_seo(prod_c)}
        self.assertIn("seo_desc_too_short", codes_c)

        self.assertEqual(score_seo_issues([]), 100)
        self.assertEqual(
            score_seo_issues([{"severity": "high"}, {"severity": "medium"}, {"severity": "low"}]),
            62,
        )

    def test_dedup_sku_identical_subset_bundle_and_partial_overlap(self) -> None:
        products = [
            {
                "id": "gid://shopify/Product/1",
                "title": "Bottle Warmer Standard",
                "variants": {"nodes": [{"inventoryItem": {"sku": "SKU-A"}}, {"inventoryItem": {"sku": "SKU-B"}}]},
            },
            {
                "id": "gid://shopify/Product/2",
                "title": "Bottle Warmer Duplicate",
                "variants": {"nodes": [{"inventoryItem": {"sku": "SKU-A"}}, {"inventoryItem": {"sku": "SKU-B"}}]},
            },
            {
                "id": "gid://shopify/Product/3",
                "title": "Single Travel Bottle",
                "variants": {"nodes": [{"inventoryItem": {"sku": "SKU-X"}}]},
            },
            {
                "id": "gid://shopify/Product/4",
                "title": "Travel Bottle Bundle",
                "variants": {
                    "nodes": [
                        {"inventoryItem": {"sku": "SKU-X"}},
                        {"inventoryItem": {"sku": "SKU-Y"}},
                    ]
                },
            },
            {
                "id": "gid://shopify/Product/5",
                "title": "Starter Kit Alpha",
                "variants": {
                    "nodes": [
                        {"inventoryItem": {"sku": "SKU-M"}},
                        {"inventoryItem": {"sku": "SKU-N"}},
                    ]
                },
            },
            {
                "id": "gid://shopify/Product/6",
                "title": "Starter Kit Beta",
                "variants": {
                    "nodes": [
                        {"inventoryItem": {"sku": "SKU-N"}},
                        {"inventoryItem": {"sku": "SKU-P"}},
                    ]
                },
            },
        ]
        groups = find_duplicate_products(products)
        by_pair = {tuple(g["product_ids"]): g for g in groups}

        ident = by_pair[("gid://shopify/Product/1", "gid://shopify/Product/2")]
        self.assertEqual(ident["reason"], "sku_overlap")
        self.assertEqual(ident["confidence"], "high")

        subset = by_pair[("gid://shopify/Product/3", "gid://shopify/Product/4")]
        self.assertEqual(subset["reason"], "sku_overlap")
        self.assertEqual(subset["confidence"], "medium")
        self.assertIn("bundle", subset["why"])

        partial = by_pair[("gid://shopify/Product/5", "gid://shopify/Product/6")]
        self.assertEqual(partial["reason"], "sku_overlap")
        self.assertEqual(partial["confidence"], "medium")

        idx = {p["id"]: p for p in products}
        self.assertEqual(suggest_keep_product(subset, idx), "gid://shopify/Product/4")

    def test_dedup_normalized_title_and_jaccard_similarity(self) -> None:
        products = [
            {"id": "gid://shopify/Product/10", "title": "Organic Cotton Swaddle Blanket!", "variants": {"nodes": []}},
            {"id": "gid://shopify/Product/11", "title": "organic   cotton swaddle blanket", "variants": {"nodes": []}},
            {
                "id": "gid://shopify/Product/12",
                "title": "Wireless Portable Handsfree Breast Pump",
                "variants": {"nodes": []},
            },
            {
                "id": "gid://shopify/Product/13",
                "title": "Wireless Portable Handsfree Breast Pump Wearable",
                "variants": {"nodes": []},
            },
            {"id": "gid://shopify/Product/14", "title": "Silicone Teething Ring", "variants": {"nodes": []}},
        ]
        groups = find_duplicate_products(products)
        by_pair = {tuple(g["product_ids"]): g for g in groups}

        exact = by_pair[("gid://shopify/Product/10", "gid://shopify/Product/11")]
        self.assertEqual(exact["reason"], "title_identical")
        self.assertEqual(exact["confidence"], "high")

        jac = by_pair[("gid://shopify/Product/12", "gid://shopify/Product/13")]
        self.assertEqual(jac["reason"], "title_similar")
        self.assertEqual(jac["confidence"], "medium")
        self.assertFalse(any("gid://shopify/Product/14" in g["product_ids"] for g in groups))

    def test_site_readiness_all_17_checks_five_states_and_manual_receipts(self) -> None:
        shop = {
            "name": "Demo Store",
            "contactEmail": "support@demo.example",
            "primaryDomain": {"host": "demo.myshopify.com", "sslEnabled": True},
        }
        counts = {"active": 0, "draft": 12}
        collections = [{"title": "All Products"}]
        settings = {
            "receipt_支付网关已激活": {"value": "Shopify Payments active 2026-12-01"},
            "receipt_税务登记与税率": "US nexus configured",
        }
        checks = build_site_readiness_checks(shop, counts, collections, settings)
        self.assertEqual(len(checks), 17)

        by_name = {c["name"]: c for c in checks}
        self.assertEqual(by_name["店铺基础信息"]["status"], "pass")
        self.assertEqual(by_name["至少 1 个 ACTIVE 商品"]["status"], "fail")
        self.assertEqual(by_name["自定义主域名"]["status"], "fail")
        self.assertEqual(by_name["SSL 已启用"]["status"], "pass")
        self.assertEqual(by_name["支付网关已激活"]["status"], "pass")
        self.assertEqual(by_name["税务登记与税率"]["status"], "pass")
        self.assertEqual(by_name["真实测试订单"]["status"], "manual_required")

        unknown_count = sum(1 for c in checks if c["status"] == "unknown_scope")
        self.assertEqual(unknown_count, 7)

    def test_site_readiness_denominator_never_drops_unknown_or_manual(self) -> None:
        shop = {
            "name": "Demo Store",
            "contactEmail": "support@demo.example",
            "primaryDomain": {"host": "shop.example.com", "sslEnabled": True},
        }
        checks = build_site_readiness_checks(
            shop,
            {"active": 5, "draft": 1},
            [{"title": "Best Sellers"}],
            {},
        )
        scored = score_site_readiness(checks)
        expected_total = sum(WEIGHT[c["blocking"]] for c in checks)
        self.assertEqual(scored["total"], expected_total)
        self.assertEqual(scored["by_status"]["unknown_scope"], 7)
        self.assertEqual(scored["by_status"]["manual_required"], 5)
        self.assertEqual(scored["by_status"]["pass"], 5)
        self.assertFalse(scored["ready_for_launch_review"])
        self.assertLess(scored["readiness_pct"], 50.0)

        all_pass = [{**c, "status": "pass"} for c in checks]
        full_score = score_site_readiness(all_pass)
        self.assertEqual(full_score["readiness_pct"], 100.0)
        self.assertTrue(full_score["ready_for_launch_review"])


# ==========================================================================
# 3. 14-Day Rework Attribution & Ledger Contract (14 tests)
# ==========================================================================


class TestWave7ReworkAttribution(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self._orig_run = rework_attribution.RUN_LOG
        self._orig_dec = rework_attribution.DECISION_LOG
        rework_attribution.RUN_LOG = self.tmp_dir / "runs.jsonl"
        rework_attribution.DECISION_LOG = self.tmp_dir / "review_decisions.jsonl"

    def tearDown(self) -> None:
        rework_attribution.RUN_LOG = self._orig_run
        rework_attribution.DECISION_LOG = self._orig_dec
        self._tmp.cleanup()

    def _seed(self, runs: list[dict], decisions: list[dict] | None = None) -> None:
        rework_attribution.RUN_LOG.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in runs),
            encoding="utf-8",
        )
        if decisions is not None:
            rework_attribution.DECISION_LOG.write_text(
                "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in decisions),
                encoding="utf-8",
            )

    def test_decision_is_attributed_to_producing_agent(self) -> None:
        self._seed(
            [
                {
                    "agent": "listing",
                    "tool": "create_draft_product",
                    "ok": True,
                    "product_id": "gid://shopify/Product/1",
                    "task_id": "t1",
                }
            ],
            [{"product_id": "gid://shopify/Product/1", "decision": "reject", "task_id": "t1"}],
        )
        got = rework_attribution.resolve_producing_agent("gid://shopify/Product/1", "t1")
        self.assertEqual(got, "listing")

    def test_unknown_product_is_unattributed_not_guessed(self) -> None:
        self._seed([{"agent": "listing", "tool": "x", "ok": True, "product_id": "gid://shopify/Product/9"}])
        got = rework_attribution.resolve_producing_agent("gid://shopify/Product/404", "")
        self.assertEqual(got, "unattributed")

    def test_task_attribution_is_bound_to_the_created_product(self) -> None:
        self._seed([
            {
                "agent": "inspector",
                "tool": "inspect_products",
                "ok": True,
                "product_id": "gid://shopify/Product/1",
                "task_id": "audit-1",
            },
            {
                "agent": "failed-writer",
                "tool": "create_draft_product",
                "ok": False,
                "product_id": "gid://shopify/Product/1",
                "task_id": "failed-1",
            },
            {
                "agent": "listing",
                "tool": "create_draft_product",
                "ok": True,
                "product_id": "gid://shopify/Product/1",
                "task_id": "create-1",
            },
            {
                "agent": "other-writer",
                "tool": "create_draft_product",
                "ok": True,
                "product_id": "gid://shopify/Product/2",
                "task_id": "create-2",
            },
        ])
        pid = "gid://shopify/Product/1"
        for task_id in ("", "create-1", "create-2", "audit-1", "failed-1"):
            self.assertEqual(rework_attribution.resolve_producing_agent(pid, task_id), "listing")
        self.assertEqual(
            rework_attribution.resolve_producing_agent("gid://shopify/Product/404", "create-2"),
            "unattributed",
        )

    def test_failed_or_read_only_runs_are_not_product_producers(self) -> None:
        self._seed([
            {
                "agent": "inspector",
                "tool": "inspect_products",
                "ok": True,
                "product_id": "gid://shopify/Product/1",
                "task_id": "audit-1",
            },
            {
                "agent": "listing",
                "tool": "create_draft_product",
                "ok": False,
                "product_id": "gid://shopify/Product/1",
                "task_id": "failed-1",
            },
        ])
        self.assertEqual(
            rework_attribution.resolve_producing_agent("gid://shopify/Product/1"),
            "unattributed",
        )
        self.assertEqual(
            rework_attribution.resolve_producing_agent("gid://shopify/Product/1", "audit-1"),
            "unattributed",
        )

    def test_first_review_uses_chronological_order_across_timezones(self) -> None:
        decisions = [
            {
                "product_id": str(i),
                "producing_agent": "listing",
                "run_kind": "real",
                "ts": "2026-12-05T00:00:00Z" if i < 5 else "2026-11-28T00:00:00+0000",
                "decision": "reject" if i == 0 else "approve",
                "reject_reason_code": "agent" if i == 0 else None,
                "review_seconds": 30,
            }
            for i in range(10)
        ]
        # Later in UTC (2026-12-05T07:00:00Z), even though local wall-clock date is Dec 4
        decisions.append({
            "product_id": "0",
            "producing_agent": "listing",
            "run_kind": "real",
            "ts": "2026-12-04T23:00:00-08:00",
            "decision": "approve",
            "review_seconds": 30,
        })
        self._seed([], decisions)
        anchor = rework_attribution.parse_ts("2026-12-07T12:00:00Z")
        result = rework_attribution.compute_agent_status("listing", now=anchor)
        self.assertEqual(result["week_proposals"], [5, 5])
        self.assertEqual(result["proposals_in_window"], 10)
        self.assertEqual(result["rework_blockers"], [])
        self.assertEqual(result["agent_rejects_in_window"], 1)
        self.assertEqual(result["rework_rate"], 0.1)

    def test_append_writes_producing_agent_and_prevents_spoofing_and_tolerates_corrupt_lines(self) -> None:
        self._seed([
            {
                "agent": "listing",
                "tool": "create_draft_product",
                "ok": True,
                "product_id": "gid://shopify/Product/100",
                "task_id": "task-100",
            }
        ])
        rec = rework_attribution.append_decision({
            "product_id": "gid://shopify/Product/100",
            "task_id": "task-100",
            "decision": "approve",
            "producing_agent": "spoofed_agent",
            "agent": "spoofed_writer",
            "ts": "1999-01-01T00:00:00+0000",
        })
        self.assertEqual(rec["producing_agent"], "listing")
        self.assertEqual(rec["agent"], "review")
        self.assertNotEqual(rec["agent"], rec["producing_agent"])
        self.assertNotEqual(rec["ts"], "1999-01-01T00:00:00+0000")

        with rework_attribution.DECISION_LOG.open("a", encoding="utf-8") as fh:
            fh.write("{corrupt_truncated_json\n")
        self.assertIn("gid://shopify/Product/100", rework_attribution.latest_decisions())
        self.assertEqual(len(rework_attribution.decision_history("gid://shopify/Product/100")), 1)

    def test_rework_rate_is_per_agent_not_global(self) -> None:
        self._seed(
            [
                {
                    "agent": "listing",
                    "tool": "create_draft_product",
                    "ok": True,
                    "product_id": "gid://shopify/Product/1",
                    "task_id": "t1",
                },
                {
                    "agent": "listing",
                    "tool": "create_draft_product",
                    "ok": True,
                    "product_id": "gid://shopify/Product/2",
                    "task_id": "t2",
                },
            ],
            [
                {
                    "product_id": "gid://shopify/Product/1",
                    "task_id": "t1",
                    "decision": "reject",
                    "producing_agent": "listing",
                },
                {
                    "product_id": "gid://shopify/Product/2",
                    "task_id": "t2",
                    "decision": "approve",
                    "producing_agent": "listing",
                },
            ],
        )
        listing = rework_attribution.compute_agent_status("listing")
        inspector = rework_attribution.compute_agent_status("inspector")
        self.assertEqual(listing["rejected"], 1)
        self.assertEqual(inspector["rejected"], 0)
        self.assertEqual(inspector["decisions_total"], 0)
        self.assertIsNone(listing["rework_rate"])

    def test_rework_rate_none_when_data_insufficient(self) -> None:
        runs = [
            {
                "agent": "listing",
                "tool": "create_draft_product",
                "ok": True,
                "product_id": f"gid://shopify/Product/{i}",
                "task_id": f"t{i}",
            }
            for i in range(3)
        ]
        decisions = [
            {
                "product_id": f"gid://shopify/Product/{i}",
                "task_id": f"t{i}",
                "decision": "reject" if i == 0 else "approve",
                "reject_reason_code": "agent" if i == 0 else None,
                "review_seconds": 60,
                "producing_agent": "listing",
                "ts": f"2026-11-0{5 - i}T10:00:00+0800",
            }
            for i in range(3)
        ]
        self._seed(runs, decisions)
        anchor = rework_attribution.parse_ts("2026-11-05T18:00:00+0800")
        got = rework_attribution.compute_agent_status("listing", now=anchor)
        self.assertIsNone(got["rework_rate"])
        self.assertTrue(got["rework_blockers"])
        self.assertEqual(got["proposals_in_window"], 3)

    def test_rework_rate_computed_when_data_sufficient(self) -> None:
        runs = [
            {
                "agent": "listing",
                "tool": "create_draft_product",
                "ok": True,
                "product_id": f"gid://shopify/Product/{i}",
                "task_id": f"t{i}",
            }
            for i in range(10)
        ]
        decisions = []
        for i in range(10):
            day = "2026-11-04" if i < 5 else "2026-10-28"
            decisions.append({
                "product_id": f"gid://shopify/Product/{i}",
                "task_id": f"t{i}",
                "decision": "reject" if i < 2 else "approve",
                "reject_reason_code": "agent" if i < 2 else None,
                "review_seconds": 60,
                "producing_agent": "listing",
                "ts": f"{day}T10:00:00+0800",
            })
        self._seed(runs, decisions)
        anchor = rework_attribution.parse_ts("2026-11-05T18:00:00+0800")
        got = rework_attribution.compute_agent_status("listing", now=anchor)
        self.assertEqual(got["rework_rate"], 0.2)
        self.assertEqual(got["week_proposals"], [5, 5])
        self.assertEqual(got["rework_blockers"], [])

    def test_legacy_decisions_excluded_from_agent_rework(self) -> None:
        self._seed(
            [{"agent": "listing", "tool": "x", "ok": True, "product_id": "gid://shopify/Product/1"}],
            [{"product_id": "gid://shopify/Product/1", "decision": "reject"}],
        )
        self.assertEqual(rework_attribution.compute_agent_status("listing")["decisions_total"], 0)
        self.assertEqual(rework_attribution.unattributed_decisions(), 1)

    def test_store_level_fields_not_copied_to_each_agent(self) -> None:
        self._seed([{"agent": "listing", "tool": "x", "ok": True}])
        st = rework_attribution.compute_agent_status("listing")
        self.assertNotIn("published", st)
        self.assertNotIn("in_store", st)

    def test_failure_recorded_and_unrecorded_runs_visible(self) -> None:
        self._seed([
            {"agent": "listing", "tool": "x", "ok": True},
            {"agent": "listing", "tool": "z"},
        ])
        rework_attribution.log_failure("create_draft_product", RuntimeError("boom"), phase="write_variants")
        runs = rework_attribution.read_runs()
        failed_runs = [r for r in runs if r.get("ok") is False]
        self.assertEqual(len(failed_runs), 1)
        self.assertIn("boom", failed_runs[0]["error"])

        st = rework_attribution.compute_agent_status("listing")
        self.assertEqual(st["successes"], 1)
        self.assertEqual(st["failures"], 1)
        self.assertEqual(st["unrecorded"], 1)

    def test_snapshot_isolates_live_products_to_non_t0_agents(self) -> None:
        snap = rework_attribution.snapshot_agents(live_products=411)
        by_id = {a["id"]: a["status"]["produced_live"] for a in snap}
        self.assertEqual(by_id["listing"], 411)
        for ro_id in ("inspector", "seo", "dedup", "site_ready"):
            self.assertIsNone(by_id[ro_id], f"T0 read-only agent {ro_id} must not inherit store live count")

    def test_backfill_decision_attribution_is_idempotent_and_atomic(self) -> None:
        self._seed(
            [
                {
                    "agent": "listing",
                    "tool": "create_draft_product",
                    "ok": True,
                    "product_id": "gid://shopify/Product/1",
                    "task_id": "t1",
                }
            ],
            [
                {"product_id": "gid://shopify/Product/1", "task_id": "t1", "decision": "approve"},
                {"product_id": "gid://shopify/Product/999", "task_id": "", "decision": "reject"},
            ],
        )
        dry = rework_attribution.backfill_decision_attribution(
            rework_attribution.DECISION_LOG,
            rework_attribution.RUN_LOG,
            dry_run=True,
        )
        self.assertTrue(dry["exists"])
        self.assertFalse(dry["written"])
        self.assertEqual(dry["changed"], 1)
        self.assertEqual(dry["unresolved"], 1)

        applied = rework_attribution.backfill_decision_attribution(
            rework_attribution.DECISION_LOG,
            rework_attribution.RUN_LOG,
            dry_run=False,
        )
        self.assertTrue(applied["written"])
        self.assertEqual(applied["changed"], 1)
        self.assertEqual(applied["unresolved"], 1)
        self.assertFalse((self.tmp_dir / "review_decisions.jsonl.tmp").exists())

        latest = rework_attribution.latest_decisions()
        self.assertEqual(latest["gid://shopify/Product/1"]["producing_agent"], "listing")
        self.assertEqual(latest["gid://shopify/Product/999"]["producing_agent"], "unattributed")

        rerun = rework_attribution.backfill_decision_attribution(
            rework_attribution.DECISION_LOG,
            rework_attribution.RUN_LOG,
            dry_run=False,
        )
        self.assertFalse(rerun["written"])
        self.assertEqual(rerun["changed"], 0)
        self.assertEqual(rerun["unresolved"], 0)


# ==========================================================================
# 4. DRAFT Cleanup Safety (8 tests) & Product Pagination Safety (9 tests)
# ==========================================================================


class TestWave7DraftCleanupSafety(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = _clean_draft_pack()
        self.assertEqual(run_listing_precheck(shopify_draft.precheck_view(self.pack))["block_count"], 0)
        self.product_id = "gid://shopify/Product/100"
        self.variant_id = "gid://shopify/ProductVariant/101"
        self.created = {
            "productCreate": {
                "product": {
                    "id": self.product_id,
                    "handle": "cotton-baby-blanket",
                    "status": "DRAFT",
                },
                "userErrors": [],
            }
        }
        self.orphan = {
            "id": self.product_id,
            "status": "DRAFT",
            "variants": {
                "nodes": [
                    {
                        "id": self.variant_id,
                        "price": "0.00",
                        "inventoryItem": {"sku": ""},
                    }
                ]
            },
        }
        for name in ("graphql", "get_product", "log", "log_failure", "store_domain"):
            patcher = mock.patch.object(shopify_draft, name)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.graphql.side_effect = AssertionError("Unexpected Shopify write")
        self.get_product.side_effect = AssertionError("Unexpected Shopify read")
        self.store_domain.return_value = "offline.myshopify.com"
        network = mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("Real network calls are forbidden"),
        )
        network.start()
        self.addCleanup(network.stop)

    def test_create_never_deletes_non_draft_or_unknown_status(self) -> None:
        for status in ("ACTIVE", "ARCHIVED", "UNKNOWN", None, "", "missing"):
            with self.subTest(status=status):
                current = copy.deepcopy(self.orphan)
                if status == "missing":
                    current.pop("status")
                else:
                    current["status"] = status
                self.graphql.reset_mock()
                self.log.reset_mock()
                self.log_failure.reset_mock()
                self.graphql.side_effect = [self.created, {"productDelete": {"userErrors": []}}]
                self.get_product.side_effect = None
                self.get_product.return_value = current

                with self.assertRaisesRegex(RuntimeError, "期望 DRAFT"):
                    shopify_draft.create_draft(self.pack)

                self.assertEqual([c.args[0] for c in self.graphql.call_args_list], [shopify_draft.Q_CREATE])
                self.log_failure.assert_called_once()
                self.assertEqual(self.log_failure.call_args.kwargs["phase"], "write_variants")
                records = [
                    c.args[0] for c in self.log.call_args_list if c.args[0]["tool"] == "_discard_orphan"
                ]
                self.assertEqual(len(records), 1)
                self.assertFalse(records[0]["ok"])
                self.assertEqual(records[0]["product_id"], self.product_id)

    def test_delete_user_errors_are_logged_without_hiding_variant_failure(self) -> None:
        failure = RuntimeError("variant write failed")
        self.graphql.side_effect = [
            self.created,
            failure,
            {
                "productDelete": {
                    "deletedProductId": None,
                    "userErrors": [{"field": ["id"], "message": "Delete denied"}],
                }
            },
        ]
        self.get_product.side_effect = None
        self.get_product.return_value = self.orphan

        with self.assertRaises(RuntimeError) as raised:
            shopify_draft.create_draft(self.pack)

        self.assertIs(raised.exception, failure)
        self.assertEqual(
            [c.args[0] for c in self.graphql.call_args_list],
            [shopify_draft.Q_CREATE, shopify_draft.Q_UPDATE_VARIANTS, shopify_draft.Q_DELETE_ORPHAN],
        )
        self.log_failure.assert_called_once()
        record = self.log.call_args.args[0]
        self.assertEqual(record["tool"], "_discard_orphan")
        self.assertFalse(record["ok"])
        self.assertEqual(record["reason"], "cleanup_failed")
        self.assertIn("productDelete userErrors", record["error"])
        self.assertIn("Delete denied", record["error"])
        self.assertFalse(any(c.args[0].get("ok") for c in self.log.call_args_list))

    def test_failed_variant_write_deletes_draft_orphan(self) -> None:
        failure = RuntimeError("variant write failed")
        self.graphql.side_effect = [
            self.created,
            failure,
            {"productDelete": {"deletedProductId": self.product_id, "userErrors": []}},
        ]
        self.get_product.side_effect = None
        self.get_product.return_value = self.orphan

        with self.assertRaises(RuntimeError) as raised:
            shopify_draft.create_draft(self.pack)

        self.assertIs(raised.exception, failure)
        self.assertEqual(
            [c.args[0] for c in self.graphql.call_args_list],
            [shopify_draft.Q_CREATE, shopify_draft.Q_UPDATE_VARIANTS, shopify_draft.Q_DELETE],
        )
        self.assertEqual(self.graphql.call_args.args[1], {"input": {"id": self.product_id}})
        self.log.assert_called_once_with({
            "tool": "_discard_orphan",
            "ok": True,
            "product_id": self.product_id,
        })
        self.log_failure.assert_called_once()
        self.assertIs(self.log_failure.call_args.args[1], failure)

    def test_failed_variant_write_keeps_modified_drafts(self) -> None:
        default = self.orphan["variants"]["nodes"][0]
        changed_variants = {
            "sku": [{**default, "inventoryItem": {"sku": "MANUAL-SKU"}}],
            "price": [{**default, "price": "29.99"}],
            "multiple": [default, {**default, "id": "gid://shopify/ProductVariant/102"}],
            "empty": [],
        }
        for change, variants in changed_variants.items():
            with self.subTest(change=change):
                current = {**self.orphan, "variants": {"nodes": variants}}
                failure = RuntimeError("variant write failed")
                self.graphql.reset_mock()
                self.log.reset_mock()
                self.graphql.side_effect = [self.created, failure]
                self.get_product.side_effect = [self.orphan, self.orphan, current]

                with self.assertRaises(RuntimeError) as raised:
                    shopify_draft.create_draft(self.pack)

                self.assertIs(raised.exception, failure)
                self.assertEqual(
                    [c.args[0] for c in self.graphql.call_args_list],
                    [shopify_draft.Q_CREATE, shopify_draft.Q_UPDATE_VARIANTS],
                )
                self.log.assert_called_once_with({
                    "tool": "_discard_orphan",
                    "ok": False,
                    "reason": "not_orphan",
                    "product_id": self.product_id,
                    "variant_count": len(variants),
                })

    def test_cleanup_read_failure_keeps_product_and_original_error(self) -> None:
        failure = RuntimeError("variant write failed")
        self.graphql.side_effect = [self.created, failure]
        self.get_product.side_effect = [
            self.orphan,
            self.orphan,
            RuntimeError("read unavailable"),
        ]

        with self.assertRaises(RuntimeError) as raised:
            shopify_draft.create_draft(self.pack)

        self.assertIs(raised.exception, failure)
        self.assertEqual(
            [c.args[0] for c in self.graphql.call_args_list],
            [shopify_draft.Q_CREATE, shopify_draft.Q_UPDATE_VARIANTS],
        )
        self.log.assert_called_once()
        record = self.log.call_args.args[0]
        self.assertFalse(record["ok"])
        self.assertEqual(record["reason"], "cleanup_failed")
        self.assertIn("read unavailable", record["error"])

    def test_clean_pack_creates_variants_reads_back_draft_and_logs(self) -> None:
        variant = {
            "id": self.variant_id,
            "price": "29.99",
            "inventoryItem": {"sku": "DB-BK-01"},
        }
        self.graphql.side_effect = [
            self.created,
            {"productVariantsBulkUpdate": {"productVariants": [variant], "userErrors": []}},
        ]
        self.get_product.side_effect = [
            self.orphan,
            self.orphan,
            {**self.orphan, "variants": {"nodes": [variant]}},
        ]
        calls = mock.Mock()
        for name in ("graphql", "get_product", "log"):
            calls.attach_mock(getattr(self, name), name)

        result = shopify_draft.create_draft(self.pack)

        self.assertEqual(
            [c[0] for c in calls.mock_calls],
            ["graphql", "get_product", "get_product", "graphql", "get_product", "log"],
        )
        self.assertEqual(
            [c.args[0] for c in self.graphql.call_args_list],
            [shopify_draft.Q_CREATE, shopify_draft.Q_UPDATE_VARIANTS],
        )
        self.assertEqual(self.graphql.call_args_list[0].args[1]["product"]["status"], "DRAFT")
        self.assertEqual(
            self.graphql.call_args_list[1].args[1],
            {"productId": self.product_id, "variants": [variant]},
        )
        self.assertEqual(result["product_id"], self.product_id)
        self.assertEqual(result["status"], "DRAFT")
        self.assertEqual(result["variants_created"], 1)
        record = self.log.call_args.args[0]
        self.assertTrue(record["ok"])
        self.assertEqual(record["outcome"], "created")
        self.assertEqual(record["status_readback"], "DRAFT")
        self.assertEqual(record["variants_written"], 1)
        self.assertEqual(record["variant_count"], 1)
        self.assertEqual(record["task_id"], result["task_id"])
        self.assertEqual(record["pack_id"], "pack-cotton-blanket")
        self.log_failure.assert_not_called()

    def test_blocked_pack_makes_zero_shopify_calls(self) -> None:
        self.pack.description_html = "<p>Clinically proven to cure postpartum pain and mastitis.</p>"

        result = shopify_draft.create_draft(self.pack)

        self.graphql.assert_not_called()
        self.get_product.assert_not_called()
        self.store_domain.assert_not_called()
        self.log_failure.assert_not_called()
        self.assertTrue(result["blocked"])
        self.assertFalse(result["created"])
        self.assertFalse(result["ok"])
        self.assertGreater(result["block_count"], 0)
        self.log.assert_called_once()
        record = self.log.call_args.args[0]
        self.assertTrue(record["ok"])
        self.assertEqual(record["outcome"], "blocked")
        self.assertEqual(record["phase"], "intake_gate")
        self.assertEqual(record["task_id"], result["task_id"])
        self.assertEqual(record["pack_id"], "pack-cotton-blanket")

    def test_cleanup_rechecks_status_after_variant_write_failure(self) -> None:
        for status in ("ACTIVE", "ARCHIVED", None):
            with self.subTest(status=status):
                failure = RuntimeError("variant write failed")
                self.graphql.reset_mock()
                self.log.reset_mock()
                self.graphql.side_effect = [self.created, failure]
                self.get_product.side_effect = [
                    self.orphan,
                    self.orphan,
                    {**self.orphan, "status": status},
                ]

                with self.assertRaises(RuntimeError) as raised:
                    shopify_draft.create_draft(self.pack)

                self.assertIs(raised.exception, failure)
                self.assertEqual(
                    [c.args[0] for c in self.graphql.call_args_list],
                    [shopify_draft.Q_CREATE, shopify_draft.Q_UPDATE_VARIANTS],
                )
                self.log.assert_called_once_with({
                    "tool": "_discard_orphan",
                    "ok": False,
                    "reason": "not_draft",
                    "product_id": self.product_id,
                    "status_readback": status,
                })


class TestWave7ProductPaginationSafety(unittest.TestCase):
    def setUp(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(411)]

        def fake_graphql(query: str, variables: dict):
            del query
            start = int(variables["after"]) if variables["after"] is not None else 0
            nodes = self.items[start : start + variables["first"]]
            end = start + len(nodes)
            return {
                "products": {
                    "nodes": nodes,
                    "pageInfo": {
                        "hasNextPage": end < len(self.items),
                        "endCursor": str(end) if end < len(self.items) else None,
                    },
                }
            }

        patcher = mock.patch.object(shopify_admin, "graphql", side_effect=fake_graphql)
        self.graphql = patcher.start()
        self.addCleanup(patcher.stop)
        network = mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("Real network calls are forbidden"),
        )
        network.start()
        self.addCleanup(network.stop)

    def test_10001_products_exceed_default_page_budget_and_raise(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10001)]

        with self.assertRaisesRegex(RuntimeError, "max_pages"):
            shopify_admin.paginate_products("id")

        self.assertEqual(self.graphql.call_count, 40)
        self.assertEqual(self.graphql.call_args.args[1]["after"], "9750")

    def test_incomplete_page_metadata_or_empty_page_raises(self) -> None:
        nodes = [{"id": "gid://shopify/Product/1"}]
        cases = (
            ("missing_cursor", {"nodes": nodes, "pageInfo": {"hasNextPage": True}}, "endCursor"),
            ("null_cursor", {"nodes": nodes, "pageInfo": {"hasNextPage": True, "endCursor": None}}, "endCursor"),
            ("empty_cursor", {"nodes": nodes, "pageInfo": {"hasNextPage": True, "endCursor": ""}}, "endCursor"),
            ("empty_page", {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": "next"}}, "empty page"),
            ("missing_nodes", {"pageInfo": {"hasNextPage": True, "endCursor": "next"}}, "empty page"),
            ("missing_page_info", {"nodes": nodes}, "hasNextPage"),
            ("missing_has_next", {"nodes": nodes, "pageInfo": {"endCursor": "next"}}, "hasNextPage"),
        )
        for name, connection, error in cases:
            with self.subTest(case=name):
                self.graphql.reset_mock()
                self.graphql.side_effect = None
                self.graphql.return_value = {"products": connection}

                with self.assertRaisesRegex(RuntimeError, error):
                    shopify_admin.paginate_products("id")

                self.graphql.assert_called_once()

    def test_repeated_or_cyclic_cursor_raises_before_another_request(self) -> None:
        for cursors in (("opaque-A", "opaque-A"), ("opaque-A", "opaque-B", "opaque-A")):
            with self.subTest(cursors=cursors):
                self.graphql.reset_mock()
                self.graphql.side_effect = [
                    {
                        "products": {
                            "nodes": [{"id": f"gid://shopify/Product/{i}"}],
                            "pageInfo": {"hasNextPage": True, "endCursor": cursor},
                        }
                    }
                    for i, cursor in enumerate(cursors)
                ] + [{"products": {"nodes": [], "pageInfo": {"hasNextPage": False}}}]

                with self.assertRaisesRegex(RuntimeError, "endCursor"):
                    shopify_admin.paginate_products("id")

                self.assertEqual(self.graphql.call_count, len(cursors))

    def test_fetches_all_411_products_until_confirmed_final_page(self) -> None:
        for limit in (None, 1000):
            with self.subTest(limit=limit):
                self.graphql.reset_mock()

                result = shopify_admin.paginate_products("id", query="status:draft", limit=limit)

                self.assertEqual(len(result), 411)
                self.assertEqual(result, self.items)
                self.assertEqual(
                    [c.args[1] for c in self.graphql.call_args_list],
                    [
                        {"first": 250, "after": None, "query": "status:draft"},
                        {"first": 250, "after": "250", "query": "status:draft"},
                    ],
                )

    def test_exactly_10000_products_complete_on_last_allowed_page(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10000)]

        result = shopify_admin.paginate_products("id")

        self.assertEqual(len(result), 10000)
        self.assertEqual(result, self.items)
        self.assertEqual(self.graphql.call_count, 40)

    def test_empty_store_with_no_next_page_returns_empty_list(self) -> None:
        self.items = []

        self.assertEqual(shopify_admin.paginate_products("id"), [])
        self.graphql.assert_called_once()

    def test_explicit_limit_returns_early_including_last_allowed_page(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10001)]
        for limit, calls, last_size in ((120, 1, 120), (300, 2, 50), (10000, 40, 250)):
            with self.subTest(limit=limit):
                self.graphql.reset_mock()

                result = shopify_admin.paginate_products("id", limit=limit)

                self.assertEqual(len(result), limit)
                self.assertEqual(result, self.items[:limit])
                self.assertEqual(self.graphql.call_count, calls)
                self.assertEqual(self.graphql.call_args.args[1]["first"], last_size)

    def test_unreached_explicit_limit_does_not_hide_page_budget_exhaustion(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10001)]

        with self.assertRaisesRegex(RuntimeError, "max_pages"):
            shopify_admin.paginate_products("id", limit=10001)

        self.assertEqual(self.graphql.call_count, 40)

    def test_reached_explicit_limit_does_not_require_next_cursor(self) -> None:
        self.graphql.side_effect = None
        self.graphql.return_value = {
            "products": {
                "nodes": [{"id": "first"}, {"id": "second"}],
                "pageInfo": {"hasNextPage": True},
            }
        }

        result = shopify_admin.paginate_products("id", limit=2, max_pages=1)

        self.assertEqual(result, [{"id": "first"}, {"id": "second"}])
        self.graphql.assert_called_once()


# ==========================================================================
# 5. RAG Scope & Baseline Gate (4 tests)
# ==========================================================================


class TestWave7RagScopeAndBaseline(unittest.TestCase):
    def test_rag_import_does_not_generate_files(self) -> None:
        with (
            mock.patch("os.makedirs", side_effect=AssertionError("import created a directory")),
            mock.patch("builtins.open", side_effect=AssertionError("import opened a file")),
        ):
            _load_module_from_path("wave7_rag_import_test", REPO_ROOT / "kb/_build/build_rag.py")

    def test_rag_source_scope_allows_only_business_nodes_and_core_governance(self) -> None:
        rag = _load_module_from_path("wave7_rag_scope_test", REPO_ROOT / "kb/_build/build_rag.py")
        allowed_nodes = (
            "00-战略与定位",
            "01-选品与市场调研",
            "02-建站与基础设施",
            "03-商品上架与Listing",
            "04-内容与素材生产",
            "05-营销与引流",
            "06-转化优化CRO",
            "07-数据与归因",
            "08-订单履约与供应链",
            "09-客户与会员运营",
            "10-自动化编排",
            "90-AI能力地图",
            "91-合规与风控",
            "92-组织与SOP",
        )
        allowed_docs = (
            "README.md",
            "Codex交接执行手册.md",
            "PRD_ABI智能化独立站.md",
            "项目总览与收敛.md",
        )
        denied_dirs = (
            "_sources",
            "marketplace",
            "site",
            "skills",
            "_rag",
            "_diagrams",
            "_build",
            "_kg",
            "_meta",
            "tools",
            ".hidden",
            "11-未知节点",
            "00-未知节点",
        )
        denied_paths = (
            "T4b生产检索启用TODO.md",
            "迭代方案与PRD_TODO.md",
            "新文档.md",
            "00-战略与定位/副本(1).md",
            "00-战略与定位/副本(1)/说明.md",
            "00-战略与定位/.hidden/说明.md",
            "00-战略与定位/.secret.md",
            "00-战略与定位/_sources/说明.md",
            "00-战略与定位/marketplace/说明.md",
            "00-战略与定位/site/说明.md",
            "00-战略与定位/skills/说明.md",
            "00-战略与定位/说明.txt",
            "00-战略与定位/../README.md",
            "../README.md",
            "../kb-sibling/README.md",
        )
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp).resolve() / "kb"
            with mock.patch.object(rag, "ROOT", str(kb)):
                for node in allowed_nodes:
                    for suffix in ("说明.md", "子目录/说明.md"):
                        with self.subTest(allowed=f"{node}/{suffix}"):
                            self.assertTrue(rag.should_index_md(str(kb / node / suffix)))
                for doc in allowed_docs:
                    with self.subTest(allowed=doc):
                        self.assertTrue(rag.should_index_md(str(kb / doc)))
                for rel in (*denied_paths, *(f"{d}/说明.md" for d in denied_dirs)):
                    with self.subTest(denied=rel):
                        self.assertFalse(rag.should_index_md(str(kb / rel)))
                self.assertFalse(rag.should_index_md(str(Path(tmp).resolve() / "README.md")))

    def test_rag_symlinks_cannot_bypass_source_scope(self) -> None:
        rag = _load_module_from_path("wave7_rag_symlink_test", REPO_ROOT / "kb/_build/build_rag.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            kb = root / "kb"
            node = kb / "00-战略与定位"
            node.mkdir(parents=True)
            safe = node / "说明.md"
            safe.write_text("allowed business document", encoding="utf-8")
            safe_link = node / "safe-link.md"
            safe_link.symlink_to(safe)
            forbidden_targets = (
                root / "README.md",
                root / "kb-sibling/00-战略与定位/说明.md",
                kb / "marketplace/说明.md",
                kb / "site/说明.md",
                kb / "_sources/说明.md",
                kb / "skills/说明.md",
                node / ".hidden/说明.md",
                node / "说明(1).md",
            )
            links = []
            for index, target in enumerate(forbidden_targets):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("forbidden source", encoding="utf-8")
                link = node / f"alias-{index}.md"
                link.symlink_to(target)
                links.append(link)
            directory_link = node / "external-dir"
            directory_link.symlink_to(root / "kb-sibling/00-战略与定位", target_is_directory=True)
            links.append(directory_link / "说明.md")
            top_link = kb / "01-选品与市场调研"
            top_link.symlink_to(root / "kb-sibling/00-战略与定位", target_is_directory=True)
            links.append(top_link / "说明.md")
            loop = node / "loop.md"
            loop.symlink_to(loop.name)
            links.append(loop)
            with mock.patch.object(rag, "ROOT", str(kb)):
                self.assertTrue(rag.should_index_md(str(safe_link)))
                for link in links:
                    with self.subTest(link=link.name):
                        self.assertFalse(rag.should_index_md(str(link)))

    def test_baseline_check_exits_nonzero_for_out_of_scope_chunk_sources(self) -> None:
        runner = """
import importlib.util
import sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("baseline", sys.argv[1])
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
baseline.ROOT = Path(sys.argv[2])
sys.argv = [sys.argv[1], "--check"]
baseline.main()
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for directory in ("kb/_rag", "kb/_kg", "kb/rules", "kb/00-战略与定位"):
                (root / directory).mkdir(parents=True)
            (root / "kb/_kg/graph.json").write_text(
                json.dumps({"entities": [None] * 260, "relations": [None] * 785}),
                encoding="utf-8",
            )
            (root / "kb/rules/rules.json").write_bytes(DEFAULT_RULES_PATH.read_bytes())
            (root / "kb/rules/rules.id.lock.json").write_bytes(DEFAULT_RULES_LOCK_PATH.read_bytes())
            safe_source = root / "kb/00-战略与定位/说明.md"
            safe_source.write_text("allowed business document", encoding="utf-8")
            (root / "kb/README.md").write_text("core governance", encoding="utf-8")
            outside = root / "README.md"
            outside.write_text("outside kb", encoding="utf-8")
            (safe_source.parent / "external.md").symlink_to(outside)
            chunks_path = root / "kb/_rag/chunks.jsonl"
            clean = [
                {"source_file": "00-战略与定位/说明.md", "stage": "00"},
                {"source_file": "README.md", "stage": ""},
            ]

            def run_check(chunks):
                content = "".join(json.dumps(chunk) + "\n" for chunk in chunks)
                chunks_path.write_text(content, encoding="utf-8")
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-c",
                        runner,
                        str(REPO_ROOT / "scripts/kb_baseline.py"),
                        str(root),
                    ],
                    cwd=root,
                    env={**os.environ, "HOME": str(root)},
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(chunks_path.read_text(encoding="utf-8"), content)
                self.assertFalse((root / "tmp/audit/baseline.json").exists())
                return result

            result = run_check(clean)
            self.assertEqual(result.returncode, 0, result.stderr)
            for source in (
                "marketplace/README.md",
                "site/README.md",
                "_sources/raw.md",
                "skills/SKILL.md",
                "11-新增目录/说明.md",
                "00-未知节点/说明.md",
                "新治理文档.md",
                "00-战略与定位/.hidden/说明.md",
                "00-战略与定位/说明(1).md",
                "00-战略与定位/副本(1)/说明.md",
                "../README.md",
                str(outside),
                "00-战略与定位/external.md",
                "",
                None,
                7,
                [],
                {},
            ):
                with self.subTest(source=source):
                    result = run_check(clean + [{"source_file": source, "stage": "00"}])
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("RAG 来源越界: 1 块", result.stderr)
            result = run_check(clean + [{"stage": "00"}])
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("RAG 来源越界: 1 块", result.stderr)


# ==========================================================================
# 6. Feishu Operational Bridge Boundaries (10 tests)
# ==========================================================================


class TestWave7LarkOpsBoundaries(unittest.TestCase):
    def setUp(self) -> None:
        self.daily_cli = _load_module_from_path(
            "wave7_v2_lark_daily_report",
            REPO_ROOT / "scripts" / "v2" / "lark_daily_report.py",
        )

    def test_daily_preview_is_offline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "report.json"
            report.write_text(
                json.dumps({"日期": "2026-12-09", "今日进展": "a", "验证结果": "b", "没做完的": "c"}),
                encoding="utf-8",
            )
            with (
                mock.patch.object(self.daily_cli, "load_cred", side_effect=AssertionError("读取了凭据")),
                mock.patch.object(self.daily_cli, "api", side_effect=AssertionError("发生网络请求")),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(self.daily_cli.main(["--file", str(report)]), 0)
                self.assertEqual(self.daily_cli.main([]), 2)

    def test_daily_selftest_is_offline(self) -> None:
        buf = io.StringIO()
        with (
            mock.patch.object(self.daily_cli, "api", side_effect=AssertionError("发生网络请求")),
            mock.patch.object(self.daily_cli, "load_cred", side_effect=AssertionError("读取了凭据")),
            redirect_stdout(buf),
        ):
            self.assertEqual(self.daily_cli.main(["--selftest"]), 0)
        self.assertIn("15/15 绿", buf.getvalue())

    def test_daily_http_failure_does_not_echo_response_body(self) -> None:
        error = urllib.error.HTTPError("https://example.test", 403, "denied", {}, None)
        with (
            mock.patch.object(error, "read", return_value=b"private-response") as body,
            mock.patch.object(urllib.request, "urlopen", side_effect=error),
        ):
            with self.assertRaises(lark_ops.UserError) as failure:
                lark_ops.api("/test")
        self.assertNotIn("private-response", str(failure.exception))
        body.assert_not_called()

    def test_daily_verification_rejects_extra_blocks(self) -> None:
        fields = {name: "line" for name in lark_ops.SECTIONS}
        blocks = lark_ops.build_section("D", fields) + [{"block_type": 3}]
        for i, block in enumerate(blocks):
            block["block_id"] = str(i)
        page = {"block_id": "p", "block_type": 1, "children": [b["block_id"] for b in blocks]}
        with mock.patch.object(self.daily_cli, "fetch_blocks", return_value=[page, *blocks]):
            self.assertIn(
                "日期节包含未核对的额外块",
                self.daily_cli.verify_day("test-token", "D", fields),
            )

    def test_daily_delete_uses_delete_method(self) -> None:
        with mock.patch.object(urllib.request, "urlopen") as network:
            network.return_value.__enter__.return_value.read.return_value = b'{"code":0}'
            lark_ops.delete_range("test-token", "page", 2, 4)
        req = network.call_args.args[0]
        self.assertEqual(req.get_method(), "DELETE")
        self.assertEqual(json.loads(req.data), {"start_index": 2, "end_index": 4})

    def test_daily_indices_follow_root_children_not_nested_blocks(self) -> None:
        page = {"block_id": "p", "block_type": 1, "children": ["a", "b"]}
        a = {"block_id": "a", "parent_id": "p", "block_type": 4}
        b = {"block_id": "b", "parent_id": "p", "block_type": 2}
        nested = {"block_id": "n", "parent_id": "a", "block_type": 2}
        self.assertEqual(lark_ops.split_page([page, b, nested, a]), (page, [a, b]))
        with self.assertRaises(lark_ops.UserError):
            lark_ops.split_page([page, a])

    def test_daily_secret_guard_blocks_shopify_and_private_keys(self) -> None:
        samples = (
            "shp" + "at_" + "x" * 32,
            "shp" + "ua_" + "y" * 24,
            "shp" + "ca_" + "z" * 24,
            "-----BEGIN " + "RSA PRIVATE " + "KEY-----",
            "Bearer " + "sample-secret",
            "s" + "k-" + "sample1234567890",
        )
        for value in samples:
            with self.subTest(prefix=value[:6]), self.assertRaises(lark_ops.UserError):
                lark_ops.check_secrets(value)

    def test_catalog_default_preview_never_calls_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "products-stable.json").write_text(
                json.dumps(
                    [
                        {
                            "商品ID": 1,
                            "标签": ["cotton"],
                            "描述正文": "text",
                            "发布时间": "2026-11-05T00:00:00Z",
                            "记录更新时间": "2026-11-05T00:00:00Z",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            (Path(td) / "variants-stable.json").write_text('[{"商品ID":1,"变体ID":2}]', encoding="utf-8")
            with (
                mock.patch.object(lark_ops.subprocess, "run", side_effect=AssertionError("发生外部调用")),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(lark_ops.catalog_push_main(["--snapshot-dir", td]), 0)
                with self.assertRaises(SystemExit):
                    lark_ops.catalog_push_main([])
                with self.assertRaises(SystemExit):
                    lark_ops.catalog_push_main(["--snapshot-dir", td, "--skip-products", "-1"])
                with self.assertRaises(SystemExit):
                    lark_ops.catalog_push_main(["--snapshot-dir", td, "--apply"])

    def test_catalog_apply_requires_explicit_target_and_batches(self) -> None:
        rows = [{"商品ID": str(i)} for i in range(201)]
        with (
            mock.patch.object(lark_ops, "load_catalog_products", return_value=rows),
            mock.patch.object(lark_ops, "load_catalog_variants", side_effect=AssertionError("不应读取SKU")),
            mock.patch.object(lark_ops, "call_lark_cli", return_value={"ok": True}) as cli,
            redirect_stdout(io.StringIO()),
        ):
            result = lark_ops.catalog_push_main([
                "--apply",
                "--products-only",
                "--base-token",
                "test-base",
                "--product-table",
                "test-table",
            ])
        self.assertEqual(result, 0)
        self.assertEqual(cli.call_count, 2)
        for size, call in zip((200, 1), cli.call_args_list):
            args = call.args[0]
            self.assertIn("test-base", args)
            self.assertIn("test-table", args)
            self.assertEqual(len(json.loads(args[-1])["create_records"]), size)

    def test_bot_default_never_connects_and_apply_requires_event_key_and_dedups_p2p(self) -> None:
        out_preview = io.StringIO()
        with (
            mock.patch.object(lark_ops.subprocess, "Popen", side_effect=AssertionError("dry-run connected")),
            redirect_stdout(out_preview),
        ):
            rc_preview = lark_ops.bot_event_listener_main([], env={})
        self.assertEqual(rc_preview, 0)
        self.assertIn("DRY-RUN", out_preview.getvalue())

        err_missing = io.StringIO()
        with redirect_stderr(err_missing):
            rc_missing = lark_ops.bot_event_listener_main(["--apply"], env={})
        self.assertEqual(rc_missing, 2)
        self.assertIn("EVENT_KEY", err_missing.getvalue())

        replied: list[tuple[str, str, str]] = []
        lines = [
            "[info] lark-cli connected",
            "not-json",
            json.dumps({"event_id": "evt-1", "id": "msg-1", "sender_id": "u1", "content": "hello", "chat_type": "p2p"}),
            json.dumps({"event_id": "evt-1", "id": "msg-1", "sender_id": "u1", "content": "hello", "chat_type": "p2p"}),
            json.dumps({"event_id": "evt-2", "id": "msg-2", "sender_id": "u2", "content": "grp", "chat_type": "group"}),
            json.dumps({"event_id": "evt-3", "id": "", "sender_id": "u3", "content": "empty", "chat_type": "p2p"}),
            json.dumps({"event_id": "evt-4", "id": "msg-4", "sender_id": "u4", "content": "second", "chat_type": "p2p"}),
        ]
        out_apply = io.StringIO()
        with redirect_stdout(out_apply):
            rc_apply = lark_ops.bot_event_listener_main(
                ["--apply"],
                env={"EVENT_KEY": "im.message.receive_v1"},
                consume_lines=lines,
                reply_fn=lambda mid, sid, content: replied.append((mid, sid, content)),
            )
        self.assertEqual(rc_apply, 0)
        self.assertEqual(replied, [("msg-1", "u1", "hello"), ("msg-4", "u4", "second")])
        self.assertIn("[dedup] skip replayed event evt-1", out_apply.getvalue())


# ==========================================================================
# 7. Repo Single-Source Hygiene (7 tests)
# ==========================================================================


class TestWave7RepoSingleSourceHygiene(unittest.TestCase):
    def test_zero_duplicate_copy_files_in_repo(self) -> None:
        dups = [
            p.relative_to(REPO_ROOT)
            for p in REPO_ROOT.rglob("*(1)*")
            if not any(part in EXCLUDED_SCAN_DIRS for part in p.parts)
        ]
        self.assertEqual(dups, [], f"Duplicate (1) copy files remain: {dups[:5]}")

    def test_seven_kb_skills_symlinks_point_to_marketplace_single_source(self) -> None:
        mp_dir = REPO_ROOT / "kb" / "marketplace" / "plugins" / "shopify-ai-kb" / "skills"
        mp_skills = sorted(p.name for p in mp_dir.iterdir() if p.is_dir())
        self.assertEqual(len(mp_skills), 7)
        for name in mp_skills:
            link = REPO_ROOT / "kb" / "skills" / name
            self.assertTrue(link.is_symlink(), f"{link} must be a symlink to marketplace single source")
            self.assertFalse(Path(os.readlink(link)).is_absolute(), f"{link} must be a relative symlink")
            self.assertTrue((link / "SKILL.md").is_file(), f"{link}/SKILL.md is unreadable")
            self.assertEqual((link / "SKILL.md").resolve(), (mp_dir / name / "SKILL.md").resolve())

    def test_kb_dockerignore_excludes_raw_corpus_and_duplicates(self) -> None:
        dockerignore = REPO_ROOT / "kb" / ".dockerignore"
        self.assertTrue(dockerignore.is_file())
        lines = {
            ln.strip()
            for ln in dockerignore.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")
        }
        for forbidden in ("_sources/", "marketplace/", "**/*(1)*"):
            self.assertIn(forbidden, lines, f"kb/.dockerignore missing exclusion: {forbidden}")

    def test_packages_and_scripts_v2_zero_flask_and_zero_forbidden_key_ext(self) -> None:
        flask_hits: list[str] = []
        ext_hits: list[str] = []
        ext_re = re.compile(re.escape(FORBIDDEN_KEY_EXT) + r"\b", re.IGNORECASE)
        for base in (REPO_ROOT / "packages", REPO_ROOT / "scripts" / "v2"):
            for py in sorted(base.rglob("*.py")):
                if any(part in EXCLUDED_SCAN_DIRS for part in py.parts):
                    continue
                rel = str(py.relative_to(REPO_ROOT))
                text = py.read_text(encoding="utf-8")
                if ext_re.search(text):
                    ext_hits.append(rel)
                for mod in _iter_imported_top_modules(py):
                    if mod.split(".")[0].lower() == "flask":
                        flask_hits.append(f"{rel} -> {mod}")
        self.assertEqual(flask_hits, [], f"Flask imports detected: {flask_hits}")
        self.assertEqual(ext_hits, [], f"Forbidden private-key extension literals detected: {ext_hits}")

    def test_root_doc_paths_resolve(self) -> None:
        root_docs = ("AGENTS.md", "README.md")
        path_suffixes = (
            ".py",
            ".md",
            ".json",
            ".js",
            ".css",
            ".sh",
            ".jsonl",
            ".html",
            ".yaml",
            ".yml",
            ".txt",
            ".csv",
            ".conf",
            ".sql",
        )
        backtick_re = re.compile(r"`([^`\n]+)`")
        placeholder_chars = "<>*{}$|"
        stale: list[str] = []
        for name in root_docs:
            doc = REPO_ROOT / name
            self.assertTrue(doc.is_file(), f"Missing root governance doc: {name}")
            for token in backtick_re.findall(doc.read_text(encoding="utf-8")):
                token = token.strip()
                if "/" not in token or any(ch in token for ch in placeholder_chars) or " " in token:
                    continue
                if token.startswith(("http", "~", "/opt/", "/etc/", "/tmp/", "/var/")):
                    continue
                if not token.endswith(path_suffixes):
                    continue
                if not (REPO_ROOT / token.lstrip("/")).exists():
                    stale.append(f"{name} -> {token}")
        self.assertEqual(stale, [], f"Root governance docs reference missing repo paths: {stale}")

    def test_no_legacy_directories_or_flask_imports_remain(self) -> None:
        retired_paths = (
            "src/mas",
            "src",
            "kb/site",
            "deploy/mas",
            "deploy/nginx",
            "deploy/scripts",
            "deploy/kb",
            "archive",
            "drafts",
        )
        still_present = [rel for rel in retired_paths if (REPO_ROOT / rel).exists()]
        self.assertEqual(still_present, [], f"Retired legacy paths still exist: {still_present}")

        flask_hits: list[str] = []
        for py in sorted(REPO_ROOT.rglob("*.py")):
            if any(
                part in EXCLUDED_SCAN_DIRS or part.startswith(".venv") or part == "venv"
                for part in py.parts
            ):
                continue
            if not py.is_file():
                continue
            rel = str(py.relative_to(REPO_ROOT))
            for mod in _iter_imported_top_modules(py):
                if mod.split(".")[0].lower() == "flask":
                    flask_hits.append(f"{rel} -> {mod}")
        self.assertEqual(flask_hits, [], f"Repo-wide FLASK_IMPORTS must be 0, found: {flask_hits}")

    def test_tracked_files_have_zero_private_keys_env_or_tokens(self) -> None:
        proc = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            self.skipTest("git ls-files unavailable")
        tracked = [p.decode("utf-8", "surrogateescape") for p in proc.stdout.split(b"\0") if p]

        secret_file_suffixes = (FORBIDDEN_KEY_EXT, ".key", ".p12", ".pfx")
        bad_files = [
            rel
            for rel in tracked
            if rel.lower().endswith(secret_file_suffixes) or rel.rsplit("/", 1)[-1] == ".env"
        ]
        self.assertEqual(bad_files, [], f"Secret key or .env files are tracked: {bad_files}")

        ext_re = re.compile(re.escape(FORBIDDEN_KEY_EXT) + r"\b", re.IGNORECASE)
        token_patterns = (
            ("shopify-token", re.compile(r"(?:shp" + r"at|shp" + r"ss|shp" + r"ua|shp" + r"ca)_[A-Za-z0-9]{8,}")),
            ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
            ("sk-token", re.compile(r"\bs" + r"k-[A-Za-z0-9_-]{16,}")),
            ("private-key-block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE " + r"KEY-----")),
        )

        ext_hits: list[str] = []
        token_hits: list[str] = []
        for rel in tracked:
            path = REPO_ROOT / rel
            if not path.is_file():
                continue
            raw = path.read_bytes()
            if b"\x00" in raw[:8192]:
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if ext_re.search(text):
                ext_hits.append(rel)
            for label, pat in token_patterns:
                if pat.search(text):
                    token_hits.append(f"{rel} [{label}]")

        self.assertEqual(ext_hits, [], f"Tracked text files contain forbidden key extension refs: {ext_hits}")
        self.assertEqual(token_hits, [], f"Tracked text files contain live secret tokens: {token_hits}")


if __name__ == "__main__":
    unittest.main()
