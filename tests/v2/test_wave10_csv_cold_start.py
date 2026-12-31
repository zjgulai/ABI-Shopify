"""Wave 10 Suite 1: Day-1 zero-token CSV cold-start engine tests."""

from __future__ import annotations

import ast
import re
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
for _rel in ("", "packages/operators", "packages/connectors"):
    _p = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from connectors.csv_cold_start import (  # noqa: E402
    DAY2_UPGRADE_CHECKLIST,
    ColdStartDiagnoseInput,
    parse_ads_csv,
    parse_reviews_csv,
    parse_shopify_orders_csv,
    parse_shopify_products_csv,
    run_csv_cold_start_diagnosis,
)
from packages.operators.base import ContractViolationError  # noqa: E402

BACKEND_BRAND_RE = re.compile(
    r"Momcozy|momcozy|NordicAir|S12 Pro|AirPure|Elvie|Willow|吸奶器|鸭嘴阀|母婴|哺乳|M9|M10"
)
KEY_EXT_RE = re.compile(r"\." + "pem", re.IGNORECASE)


DIRTY_ORDERS_CSV = (
    "\ufeffName,Subtotal,Shipping,Taxes,Total,Discount Code,Discount Amount,Refunded Amount,"
    "Financial Status,Email,Customer Segment,Is New Customer,Created at,Currency,"
    "Lineitem sku,Lineitem name,Lineitem quantity,Lineitem price\n"
    "#1001,$200.00,15.00,18.00,$213.00,VIP20,20.00,0.00,paid,buyer1@example.com,GENERAL,true,2026-12-30T14:05:00Z,USD,SKU-A,Main Unit,1,150.00\n"
    "#1001,$200.00,15.00,18.00,$213.00,VIP20,20.00,0.00,paid,buyer1@example.com,GENERAL,true,2026-12-30T14:05:00Z,USD,SKU-B,Spare Pack,2,25.00\n"
    "#1001,$200.00,15.00,18.00,$213.00,VIP20,20.00,0.00,paid,buyer1@example.com,GENERAL,true,2026-12-30T14:05:00Z,USD,SKU-C,Gift Pouch,1,0.00\n"
    "#1002,120.00,0.00,0.00,120.00,VIP20,24.00,0.00,paid,buyer2@example.com,GENERAL,true,2026-12-30T14:12:00Z,USD,SKU-A,Main Unit,1,120.00\n"
    "#1002,,,,,,,,paid,buyer2@example.com,GENERAL,true,2026-12-30T14:12:00Z,USD,SKU-D,Travel Case,1,0.00\n"
    "#1003,\"$1,000.00\",0.00,0.00,\"$1,000.00\",,0.00,100.00,partially_refunded,vip@example.com,VIP,false,2026-12-30T15:00:00Z,USD,SKU-A,Bulk Kit,5,200.00\n"
)

ADS_30PCT_CSV = (
    "Campaign ID,Channel,Campaign Name,SKU,Spend,ROAS,Net Margin Pct,Inventory Days,Stock Units\n"
    "CMP-BORDER-30,Meta,Mid Margin Campaign,SKU-A,500.00,3.20,30.0%,18.0,220\n"
    "CMP-OOS-P0,Google,Out Of Stock Burner,SKU-B,900.00,2.10,18.0%,0.0,0\n"
)

PRODUCTS_MIXED_CSV = (
    "Handle,Title,Body (HTML),Type,Variant SKU,Variant Price,Variant Inventory Qty,Target Markets,Certifications,Specs\n"
    "hero-unit,Hero Device Standard,Quiet operation with verified manual,APPLIANCE,SKU-HERO,199.00,40,US,UL;FCC,hepa_grade=H13;cadr_m3h=420\n"
    "hero-unit,,,,SKU-HERO-BLK,209.00,25,US,UL;FCC,hepa_grade=H13;cadr_m3h=420\n"
    "bad-claim,Bad Claim Item,Clinically proven to cure asthma overnight,APPLIANCE,SKU-BAD,149.00,10,US,,material=silicone\n"
)

REVIEWS_MIXED_CSV = (
    "Review ID,SKU,Product Name,Rating,Review Text\n"
    "REV-01,SKU-HERO,Hero Unit,2,I forgot to remove the plastic wrap inside so airflow felt weak\n"
    "REV-02,SKU-HERO,Hero Unit,1,Instructions did not explain how to remove plastic wrap before first use\n"
    "REV-03,SKU-HERO,Hero Unit,1,Motor stopped working and makes loud noise after two days\n"
    "REV-04,SKU-HERO,Hero Unit,5,Super quiet and works great once unwrapped\n"
)


class TestWave10CsvParsersAndDedup(unittest.TestCase):
    def test_dirty_multiline_orders_csv_deduplicates_header_money_exactly(self) -> None:
        parsed = parse_shopify_orders_csv(DIRTY_ORDERS_CSV)
        self.assertEqual(parsed.raw_row_count, 6)
        self.assertEqual(parsed.unique_order_count, 3)
        self.assertEqual(parsed.deduplicated_rows_count, 3)
        self.assertEqual(parsed.total_line_items, 6)
        self.assertEqual(parsed.total_units_sold, 11)
        self.assertEqual(parsed.currency, "USD")
        # Must NOT double-count #1001 ($200 x 3) -> exact sum = 200 + 120 + 1000 = 1320.00
        self.assertEqual(parsed.gross_subtotal, Decimal("1320.00"))
        self.assertEqual(parsed.total_shipping, Decimal("15.00"))
        self.assertEqual(parsed.total_taxes, Decimal("18.00"))
        self.assertEqual(parsed.total_discounts, Decimal("44.00"))
        self.assertEqual(parsed.total_refunded, Decimal("100.00"))
        self.assertEqual(parsed.net_total_collected, Decimal("1333.00"))

    def test_products_ads_and_reviews_parsers(self) -> None:
        prods = parse_shopify_products_csv(PRODUCTS_MIXED_CSV)
        self.assertEqual(prods.raw_row_count, 3)
        self.assertEqual(prods.unique_product_count, 2)
        self.assertEqual(prods.products[1].title, "Hero Device Standard")
        self.assertEqual(prods.products[0].specs["hepa_grade"], "H13")

        ads = parse_ads_csv(ADS_30PCT_CSV)
        self.assertEqual(ads.campaign_count, 2)
        self.assertEqual(ads.total_spend, Decimal("1400.00"))
        self.assertEqual(ads.campaigns[0].real_net_margin_ratio, Decimal("0.3000"))

        bare_ads = parse_ads_csv(
            "Campaign ID,Channel,Campaign Name,Spend,ROAS\nC1,Meta,Generic,300,4.0\n"
        )
        self.assertEqual(bare_ads.campaigns[0].real_net_margin_ratio, Decimal("0.3000"))

        revs = parse_reviews_csv(REVIEWS_MIXED_CSV)
        self.assertEqual(revs.total_reviews, 4)
        self.assertEqual(revs.negative_review_count, 3)
        cats = [r.category for r in revs.reviews if r.rating <= 3]
        self.assertEqual(cats.count("misunderstanding"), 2)
        self.assertEqual(cats.count("hardware_defect"), 1)

    def test_fail_closed_plain_chinese_errors_on_bad_csvs(self) -> None:
        bad_cases = (
            (parse_shopify_orders_csv, "", "为空"),
            (parse_shopify_orders_csv, "Name,Total\n#1,100\n", "缺少必需列"),
            (parse_shopify_orders_csv, "Name,Subtotal,Total\n", "没有有效数据行"),
            (parse_shopify_orders_csv, "Name,Subtotal,Total\n#1,abc,100\n", "不是有效数字"),
            (
                parse_shopify_orders_csv,
                "Name,Subtotal,Total\n#1,100,100\n#1,BAD_NUM,100\n",
                "不是有效数字",
            ),
            (parse_shopify_products_csv, "Handle,Title\nh1,Demo\n", "缺少必需列"),
            (parse_ads_csv, "Campaign ID,Channel,Campaign Name,Spend,ROAS\nC1,Meta,N,notnum,2.0\n", "不是有效数字"),
            (parse_reviews_csv, "Review ID,SKU,Rating,Review Text\nR1,S1,6,Too high\n", "必须在 1 到 5 之间"),
        )
        for fn, payload, expected_cn in bad_cases:
            with self.subTest(fn=fn.__name__, expected=expected_cn):
                with self.assertRaises(ContractViolationError) as ctx:
                    fn(payload)
                self.assertIn(expected_cn, str(ctx.exception))


class TestWave10ColdStartDiagnosisAndBrandIsolation(unittest.TestCase):
    def test_neutral_default_mode_chains_all_four_real_operators(self) -> None:
        for brand_arg in (None, "neutral_default"):
            with self.subTest(brand_id=brand_arg):
                report = run_csv_cold_start_diagnosis(
                    {
                        "brand_id": brand_arg,
                        "orders_csv": DIRTY_ORDERS_CSV,
                        "products_csv": PRODUCTS_MIXED_CSV,
                        "ads_csv": ADS_30PCT_CSV,
                        "reviews_csv": REVIEWS_MIXED_CSV,
                    }
                )
                self.assertEqual(report.brand_mode, "neutral_default")
                self.assertIsNone(report.vertical_id)
                self.assertEqual(report.cm3_floor_pct, Decimal("30.0"))
                self.assertEqual(report.revenue_profit_summary["unique_order_count"], 3)
                self.assertEqual(report.revenue_profit_summary["deduplicated_rows_count"], 3)
                self.assertEqual(report.revenue_profit_summary["gross_subtotal"], "1320.00")

                assert report.leaked_discounts is not None
                self.assertEqual(report.leaked_discounts["leaked_code_count"], 1)
                self.assertEqual(report.leaked_discounts["total_profit_bleed"], "44.00")

                assert report.burning_ad_groups is not None
                self.assertEqual(report.burning_ad_groups["p0_count"], 1)
                self.assertEqual(report.burning_ad_groups["margin_floor_ratio"], 0.3)

                # Product with medical claim fails compliance; neutral mode does not leak maternal certs
                by_sku = {item["sku"]: item for item in report.product_compliance_issues}
                self.assertFalse(by_sku["SKU-BAD"]["passed"])
                self.assertTrue(
                    any(
                        v["rule_code"] == "MEDICAL_CLAIM_PROHIBITED"
                        for v in by_sku["SKU-BAD"]["blocking_violations"]
                    )
                )

                assert report.fixable_review_clusters is not None
                self.assertEqual(report.fixable_review_clusters["fixable_count"], 2)
                self.assertEqual(report.fixable_review_clusters["isolated_defect_count"], 1)
                self.assertEqual(report.day2_upgrade_checklist, DAY2_UPGRADE_CHECKLIST)

    def test_dual_brand_dynamic_floors_and_vertical_compliance_zero_leakage(self) -> None:
        # Construct orders CSV where net_merch=1000, cogs=0.35, fulfill=0.15, fee=0.05, ad=150 -> CM3 = 30.0%!
        exact_30_orders = (
            "Name,Subtotal,Shipping,Taxes,Total,Discount Code,Discount Amount,Refunded Amount,Currency\n"
            "#2001,1000.00,0.00,0.00,1000.00,,0.00,0.00,USD\n"
        )
        exact_30_ads = (
            "Campaign ID,Channel,Campaign Name,SKU,Spend,ROAS,Net Margin Pct,Inventory Days,Stock Units\n"
            "CMP-30,Meta,Exact 30 Pct Margin,SKU-HERO,150.00,4.00,30.0%,20.0,150\n"
        )
        common = {
            "orders_csv": exact_30_orders,
            "products_csv": PRODUCTS_MIXED_CSV,
            "ads_csv": exact_30_ads,
            "estimated_cogs_ratio": Decimal("0.35"),
            "estimated_fulfillment_ratio": Decimal("0.15"),
            "estimated_payment_fee_ratio": Decimal("0.05"),
        }

        mc_report = run_csv_cold_start_diagnosis({**common, "brand_id": "momcozy-demo"})
        na_report = run_csv_cold_start_diagnosis({**common, "brand_id": "nordic-home-demo"})

        self.assertEqual(mc_report.cm3_floor_pct, Decimal("28.0"))
        self.assertEqual(na_report.cm3_floor_pct, Decimal("32.0"))
        self.assertEqual(mc_report.revenue_profit_summary["estimated_cm3_pct"], "30.0")
        self.assertTrue(mc_report.revenue_profit_summary["is_above_floor"])
        self.assertFalse(na_report.revenue_profit_summary["is_above_floor"])

        # Same 30.0% margin ad campaign is P2 (SCALE_UP) under 28% brand and P1 (CUT_30) under 32% brand!
        assert mc_report.burning_ad_groups is not None and na_report.burning_ad_groups is not None
        self.assertEqual(mc_report.burning_ad_groups["decisions"][0]["tier"], "P2")
        self.assertEqual(na_report.burning_ad_groups["decisions"][0]["tier"], "P1")

        # Vertical compliance check: SKU-HERO has UL+FCC + hepa_grade+cadr_m3h -> PASSES Nordic, FAILS Momcozy!
        mc_hero = next(i for i in mc_report.product_compliance_issues if i["sku"] == "SKU-HERO")
        na_hero = next(i for i in na_report.product_compliance_issues if i["sku"] == "SKU-HERO")
        self.assertTrue(na_hero["passed"])
        self.assertFalse(mc_hero["passed"])
        self.assertNotIn("Momcozy", na_report.model_dump_json())

    def test_contract_fail_closed_and_static_hygiene(self) -> None:
        with self.assertRaises(ContractViolationError):
            run_csv_cold_start_diagnosis({"tenant_id": "t1", "store_id": "s1"})
        with self.assertRaises(ContractViolationError):
            run_csv_cold_start_diagnosis({"orders_csv": DIRTY_ORDERS_CSV, "unknown_extra": 1})
        with self.assertRaises(ContractViolationError):
            run_csv_cold_start_diagnosis({"orders_csv": DIRTY_ORDERS_CSV, "brand_id": "nonexistent-brand"})
        self.assertEqual(ColdStartDiagnoseInput.model_config.get("extra"), "forbid")

        src_path = REPO_ROOT / "packages" / "connectors" / "connectors" / "csv_cold_start.py"
        text = src_path.read_text(encoding="utf-8")
        self.assertIsNone(BACKEND_BRAND_RE.search(text))
        self.assertIsNone(KEY_EXT_RE.search(text))
        tree = ast.parse(text, filename=str(src_path))
        forbidden = {"mcp", "mcp_gateway", "flask", "httpx", "requests", "urllib"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], forbidden)
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn(node.module.split(".")[0], forbidden)


if __name__ == "__main__":
    unittest.main()
