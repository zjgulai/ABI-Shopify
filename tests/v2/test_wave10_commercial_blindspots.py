"""Wave 10 Suite 2: Golden & fail-closed tests for 6 commercial blindspot deterministic operators."""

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

from packages.operators.base import ContractViolationError  # noqa: E402
from packages.operators.finance_ops import evaluate_creator_unit_economics  # noqa: E402
from packages.operators.fulfillment_returns_ops import (  # noqa: E402
    audit_unfulfilled_addresses,
    build_chargeback_defense_pack,
    compute_landed_cost_and_po,
    verify_multi_carton_bom,
)
from packages.operators.growth_inv_ops import detect_leaked_discount_codes  # noqa: E402
from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402
from packages.operators.visual_theme_ops import (  # noqa: E402
    build_aeo_product_entity,
    evaluate_ab_experiment,
)

BACKEND_BRAND_RE = re.compile(
    r"Momcozy|momcozy|NordicAir|S12 Pro|AirPure|Elvie|Willow|吸奶器|鸭嘴阀|母婴|哺乳|M9|M10"
)
KEY_EXT_RE = re.compile(r"\." + "pem", re.IGNORECASE)


class TestWave10LeakedDiscounts(unittest.TestCase):
    def test_detects_all_three_leak_classes_and_exact_profit_bleed(self) -> None:
        out = detect_leaked_discount_codes(
            {
                "tenant_id": "tnt_eval",
                "store_id": "str_eval",
                "policies": [
                    {
                        "code": "VIP25",
                        "scope_type": "VIP_ONLY",
                        "expected_segment": "VIP",
                        "daily_usage_cap": 3,
                        "max_discount_pct": "25.0",
                    },
                    {
                        "code": "KOL15",
                        "scope_type": "KOL_EXCLUSIVE",
                        "expected_segment": "KOL_FOLLOWERS",
                        "daily_usage_cap": 5,
                        "max_discount_pct": "15.0",
                    },
                    {
                        "code": "WELCOME10",
                        "scope_type": "FIRST_ORDER",
                        "expected_segment": "NEW_CUSTOMER",
                        "daily_usage_cap": 10,
                        "max_discount_pct": "10.0",
                    },
                    {
                        "code": "CLEANVIP",
                        "scope_type": "VIP_ONLY",
                        "expected_segment": "VIP",
                        "daily_usage_cap": 5,
                        "max_discount_pct": "15.0",
                    },
                ],
                "redemptions": [
                    # VIP25: 1 legit VIP + 3 non-target -> 4 total (> cap 3) AND 75% non-target -> bleed = 3 * 25 = 75.00
                    {"order_id": "O1", "code": "VIP25", "customer_id": "C1", "is_new_customer": False, "customer_segment": "VIP", "order_subtotal": "100.00", "discount_amount": "25.00", "redeemed_at_hour": "2026-12-30T10"},
                    {"order_id": "O2", "code": "VIP25", "customer_id": "C2", "is_new_customer": True, "customer_segment": "EXTENSION", "order_subtotal": "100.00", "discount_amount": "25.00", "redeemed_at_hour": "2026-12-30T10"},
                    {"order_id": "O3", "code": "VIP25", "customer_id": "C3", "is_new_customer": True, "customer_segment": "EXTENSION", "order_subtotal": "100.00", "discount_amount": "25.00", "redeemed_at_hour": "2026-12-30T10"},
                    {"order_id": "O4", "code": "VIP25", "customer_id": "C4", "is_new_customer": True, "customer_segment": "EXTENSION", "order_subtotal": "100.00", "discount_amount": "25.00", "redeemed_at_hour": "2026-12-30T10"},
                    # KOL15: target segment, within cap, but stacked to 35% (excess $20.00) -> DISCOUNT_DEPTH_BREACH
                    {"order_id": "O5", "code": "KOL15", "customer_id": "C5", "is_new_customer": True, "customer_segment": "KOL_FOLLOWERS", "order_subtotal": "100.00", "discount_amount": "35.00", "redeemed_at_hour": "2026-12-30T11"},
                    # WELCOME10: repeat buyer abuses FIRST_ORDER code -> bleed = $10.00
                    {"order_id": "O6", "code": "WELCOME10", "customer_id": "C6", "is_new_customer": False, "customer_segment": "REPEAT", "order_subtotal": "100.00", "discount_amount": "10.00", "redeemed_at_hour": "2026-12-30T12"},
                    # CLEANVIP: fully compliant -> NOT flagged
                    {"order_id": "O7", "code": "CLEANVIP", "customer_id": "C7", "is_new_customer": False, "customer_segment": "VIP", "order_subtotal": "200.00", "discount_amount": "30.00", "redeemed_at_hour": "2026-12-30T13"},
                ],
            }
        )
        self.assertEqual(out.cm3_floor_pct, Decimal("30.0"))
        self.assertEqual(out.leaked_code_count, 3)
        self.assertEqual(out.total_profit_bleed, Decimal("105.00"))
        by_code = {f.code: f for f in out.findings}
        self.assertNotIn("CLEANVIP", by_code)
        self.assertIn("NON_TARGET_SEGMENT_ABUSE", by_code["VIP25"].leak_classes)
        self.assertIn("VELOCITY_SPIKE_SCRAPED", by_code["VIP25"].leak_classes)
        self.assertEqual(by_code["VIP25"].estimated_profit_bleed, Decimal("75.00"))
        self.assertEqual(by_code["VIP25"].propose_payload["action"], "DISABLE_OR_RESTRICT_DISCOUNT_CODE")
        self.assertEqual(by_code["VIP25"].propose_payload["code"], "VIP25")
        self.assertEqual(by_code["VIP25"].propose_payload["estimated_profit_bleed"], "75.00")
        self.assertEqual(by_code["KOL15"].leak_classes, ("DISCOUNT_DEPTH_BREACH",))
        self.assertEqual(by_code["KOL15"].estimated_profit_bleed, Decimal("20.00"))
        self.assertEqual(by_code["WELCOME10"].leak_classes, ("NON_TARGET_SEGMENT_ABUSE",))

    def test_fail_closed_validation(self) -> None:
        with self.assertRaises(ContractViolationError):
            detect_leaked_discount_codes({"tenant_id": "t", "store_id": "s", "policies": [], "extra_bad": 1})
        with self.assertRaises(ContractViolationError):
            detect_leaked_discount_codes(
                {
                    "tenant_id": "t", "store_id": "s",
                    "policies": [{"code": "A", "scope_type": "VIP_ONLY", "expected_segment": "VIP", "daily_usage_cap": True, "max_discount_pct": "10"}],
                }
            )


class TestWave10CreatorUnitEconomics(unittest.TestCase):
    def test_progressive_tiers_refund_clawback_and_dual_brand_floors(self) -> None:
        tiers = [
            {"min_net_revenue": "0", "max_net_revenue": "5000", "rate": "0.10"},
            {"min_net_revenue": "5000", "max_net_revenue": "15000", "rate": "0.15"},
            {"min_net_revenue": "15000", "max_net_revenue": None, "rate": "0.20"},
        ]
        # Net settled = 22000 - 2000 = 20000.
        # Clawback=True -> comm = 5000*0.10 + 10000*0.15 + 5000*0.20 = 3000.00
        # All-in costs = cogs(7000) + ship(2000) + seed_cogs(400) + seed_ship(100) + retainer(1500) + comm(3000) = 14000.00
        # True net contribution = 20000 - 14000 = 6000.00 -> exact 30.0% margin!
        payload = {
            "tenant_id": "tnt_eval",
            "store_id": "str_eval",
            "creators": [
                {
                    "creator_id": "CR-30",
                    "creator_handle": "@creator_thirty",
                    "channel": "TikTok",
                    "attributed_gross_revenue": "22000.00",
                    "refunded_revenue": "2000.00",
                    "product_cogs": "7000.00",
                    "fulfillment_shipping_cost": "2000.00",
                    "seeding_product_cogs": "400.00",
                    "seeding_shipping_cost": "100.00",
                    "flat_retainer_fee": "1500.00",
                    "commission_tiers": tiers,
                    "commission_clawback_on_refund": True,
                },
                {
                    "creator_id": "CR-LOSS",
                    "creator_handle": "@creator_bleed",
                    "channel": "Instagram",
                    "attributed_gross_revenue": "1000.00",
                    "refunded_revenue": "200.00",
                    "product_cogs": "400.00",
                    "fulfillment_shipping_cost": "100.00",
                    "seeding_product_cogs": "250.00",
                    "seeding_shipping_cost": "50.00",
                    "flat_retainer_fee": "500.00",
                    "commission_tiers": tiers,
                    "commission_clawback_on_refund": False,
                },
            ],
        }
        reg = get_default_pack_registry()
        mc = evaluate_creator_unit_economics(payload, brand_pack=reg.get_brand_pack("momcozy-demo"))
        na = evaluate_creator_unit_economics(payload, brand_pack=reg.get_brand_pack("nordic-home-demo"))
        neutral = evaluate_creator_unit_economics(payload)

        self.assertEqual(mc.cm3_floor_pct, Decimal("28.0"))
        self.assertEqual(na.cm3_floor_pct, Decimal("32.0"))
        self.assertEqual(neutral.cm3_floor_pct, Decimal("30.0"))

        mc_30 = next(r for r in mc.rows if r.creator_id == "CR-30")
        na_30 = next(r for r in na.rows if r.creator_id == "CR-30")
        mc_loss = next(r for r in mc.rows if r.creator_id == "CR-LOSS")

        self.assertEqual(mc_30.net_settled_revenue, Decimal("20000.00"))
        self.assertEqual(mc_30.effective_commission, Decimal("3000.00"))
        self.assertEqual(mc_30.total_all_in_cost, Decimal("14000.00"))
        self.assertEqual(mc_30.true_net_contribution, Decimal("6000.00"))
        self.assertEqual(mc_30.true_net_margin_pct, Decimal("30.0"))
        self.assertEqual(mc_30.verdict, "SCALE")
        self.assertEqual(na_30.verdict, "RENEGOTIATE")

        # Without refund clawback, CR-LOSS commission is on gross $1000 * 10% = $100.00 (not $80)
        self.assertEqual(mc_loss.effective_commission, Decimal("100.00"))
        self.assertEqual(mc_loss.verdict, "STOP")
        self.assertLess(mc_loss.true_net_contribution, Decimal("0.00"))

        # Fail-closed: overlapping tiers & refund > gross
        with self.assertRaises(ContractViolationError):
            evaluate_creator_unit_economics(
                {
                    "tenant_id": "t", "store_id": "s",
                    "creators": [{**payload["creators"][0], "refunded_revenue": "25000.00"}],
                }
            )


class TestWave10SupplyPoAndMultiCartonBom(unittest.TestCase):
    def test_landed_cost_surge_and_moq_ceil_po(self) -> None:
        out = compute_landed_cost_and_po(
            {
                "tenant_id": "tnt_eval",
                "store_id": "str_eval",
                "items": [
                    {
                        "sku": "SKU-AIR-01",
                        "title": "Flagship Unit",
                        "fob_unit_cost": "40.00",
                        "freight_mode": "AIR",
                        "freight_unit_cost": "14.00",
                        "tariff_rate": "0.15",
                        "insurance_unit_cost": "1.00",
                        "historical_landed_cost": "52.00",
                        "on_hand_qty": 100,
                        "in_transit_qty": 50,
                        "weighted_daily_sales": "12.5",
                        "lead_time_days": 20,
                        "safety_stock_days": 10,
                        "moq": 100,
                    },
                    {
                        "sku": "SKU-SAFE-02",
                        "title": "Accessory Kit",
                        "fob_unit_cost": "10.00",
                        "freight_mode": "SEA",
                        "freight_unit_cost": "2.00",
                        "tariff_rate": "0.10",
                        "insurance_unit_cost": "0.50",
                        "historical_landed_cost": "13.50",
                        "on_hand_qty": 500,
                        "in_transit_qty": 100,
                        "weighted_daily_sales": "10.0",
                        "lead_time_days": 25,
                        "safety_stock_days": 10,
                        "moq": 50,
                    },
                ],
            }
        )
        by_sku = {r.sku: r for r in out.rows}
        air = by_sku["SKU-AIR-01"]
        # landed = 40 * 1.15 + 14 + 1 = 61.00; delta = (61-52)/52 = +17.3% >= 8.0%
        self.assertEqual(air.landed_cost, Decimal("61.00"))
        self.assertEqual(air.cost_delta_pct, Decimal("17.3"))
        self.assertTrue(air.cost_surge_alert)
        # reorder_point = ceil(12.5 * 30) = 375; available = 150; shortfall = 225 -> rounded UP to MOQ 100 = 300!
        self.assertEqual(air.reorder_point, 375)
        self.assertEqual(air.days_until_stockout, Decimal("12.0"))
        self.assertEqual(air.stockout_risk_days, Decimal("8.0"))
        self.assertEqual(air.recommended_po_qty, 300)
        self.assertEqual(air.estimated_po_capital, Decimal("18300.00"))
        assert air.propose_payload is not None
        self.assertEqual(air.propose_payload["action"], "CREATE_PO_REPLENISHMENT")

        safe = by_sku["SKU-SAFE-02"]
        self.assertEqual(safe.recommended_po_qty, 0)
        self.assertIsNone(safe.propose_payload)
        self.assertFalse(safe.cost_surge_alert)

    def test_multi_carton_bom_blocks_missing_wrong_and_qty_mismatch(self) -> None:
        bom = {
            "bundle_sku": "BND-DUO",
            "bundle_title": "Two-Carton Duo Bundle",
            "components": [
                {"carton_code": "CTN-A", "component_sku": "MAIN-01", "required_qty_per_bundle": 1},
                {"carton_code": "CTN-B", "component_sku": "ACC-02", "required_qty_per_bundle": 2},
            ],
        }
        ok = verify_multi_carton_bom(
            {
                "tenant_id": "t", "store_id": "s", "bom_specs": [bom],
                "shipments": [
                    {
                        "order_id": "ORD-OK", "bundle_sku": "BND-DUO", "bundle_qty": 2,
                        "packed_cartons": [
                            {"carton_code": "CTN-A", "component_sku": "MAIN-01", "packed_qty": 2},
                            {"carton_code": "CTN-B", "component_sku": "ACC-02", "packed_qty": 4},
                        ],
                    }
                ],
            }
        )
        self.assertTrue(ok.release_allowed)
        self.assertEqual(ok.blocked_shipments, 0)

        bad = verify_multi_carton_bom(
            {
                "tenant_id": "t", "store_id": "s", "bom_specs": [bom],
                "shipments": [
                    {
                        "order_id": "ORD-MISS", "bundle_sku": "BND-DUO", "bundle_qty": 1,
                        "packed_cartons": [{"carton_code": "CTN-A", "component_sku": "MAIN-01", "packed_qty": 1}],
                    },
                    {
                        "order_id": "ORD-WRONG-QTY", "bundle_sku": "BND-DUO", "bundle_qty": 1,
                        "packed_cartons": [
                            {"carton_code": "CTN-A", "component_sku": "WRONG-99", "packed_qty": 1},
                            {"carton_code": "CTN-B", "component_sku": "ACC-02", "packed_qty": 1},
                            {"carton_code": "CTN-EXTRA", "component_sku": "EXTRA-01", "packed_qty": 1},
                        ],
                    },
                ],
            }
        )
        self.assertFalse(bad.release_allowed)
        self.assertEqual(bad.blocked_shipments, 2)
        issue_types = {f.issue_type for f in bad.findings}
        self.assertEqual(issue_types, {"MISSING_CARTON", "WRONG_CARTON", "QUANTITY_MISMATCH"})


class TestWave10AddressAuditAndChargebackDefense(unittest.TestCase):
    def test_address_audit_flags_all_four_risk_classes(self) -> None:
        out = audit_unfulfilled_addresses(
            {
                "tenant_id": "t", "store_id": "s",
                "addresses": [
                    {
                        "order_id": "A-OK", "recipient_name": "Alex", "address1": "742 Evergreen Terrace",
                        "address2": "Apt 4B", "city": "Los Angeles", "province_code": "CA",
                        "postal_code": "90012", "country_code": "US", "building_requires_unit": True,
                    },
                    {
                        "order_id": "A-UNIT", "recipient_name": "Blair", "address1": "500 Market Plaza",
                        "address2": "", "city": "San Francisco", "province_code": "CA",
                        "postal_code": "94105", "country_code": "US", "building_requires_unit": True,
                    },
                    {
                        "order_id": "A-NO-NUM-MISMATCH", "recipient_name": "Casey", "address1": "Main Street",
                        "city": "Los Angeles", "province_code": "CA", "postal_code": "10001", "country_code": "US",
                    },
                    {
                        "order_id": "A-POBOX", "recipient_name": "Dana", "address1": "P.O. Box 884",
                        "city": "Austin", "province_code": "TX", "postal_code": "78701",
                        "country_code": "US", "is_oversize_or_heavy": True,
                    },
                ],
            }
        )
        self.assertEqual(out.clean_count, 1)
        self.assertEqual(out.flagged_count, 3)
        by_order = {f.order_id: f for f in out.findings}
        self.assertIn("MISSING_UNIT_OR_APT", by_order["A-UNIT"].issue_codes)
        self.assertIn("MISSING_STREET_NUMBER", by_order["A-NO-NUM-MISMATCH"].issue_codes)
        self.assertIn("POSTAL_COUNTRY_STATE_MISMATCH", by_order["A-NO-NUM-MISMATCH"].issue_codes)
        self.assertIn("OVERSIZE_PO_BOX_BLOCKED", by_order["A-POBOX"].issue_codes)
        self.assertEqual(by_order["A-POBOX"].propose_payload["action"], "HOLD_AND_FIX_SHIPPING_ADDRESS")

    def test_chargeback_anti_fabrication_hold_and_ready_pack(self) -> None:
        hold = build_chargeback_defense_pack(
            {
                "tenant_id": "t", "store_id": "s", "order_id": "ORD-CB-1",
                "dispute_reason": "FRAUDULENT", "dispute_amount": "249.00",
                "carrier_tracking_number": "1Z999AA10123456784",
                "carrier_delivered_timestamp": None,
                "checkout_policy_accepted_at": "2026-12-20T09:00:00Z",
                "avs_result": None,
                "ip_country_matches_shipping": None,
            }
        )
        self.assertEqual(hold.status, "INCOMPLETE_HOLD")
        self.assertIn("carrier_delivered_timestamp", hold.missing_evidence_items)
        self.assertIn("avs_result", hold.missing_evidence_items)
        self.assertIn("ip_country_matches_shipping", hold.missing_evidence_items)
        self.assertNotIn("carrier_delivered_timestamp", hold.collected_evidence)
        self.assertNotIn("avs_result", hold.collected_evidence)

        ready = build_chargeback_defense_pack(
            {
                "tenant_id": "t", "store_id": "s", "order_id": "ORD-CB-2",
                "dispute_reason": "FRAUDULENT", "dispute_amount": "249.00",
                "avs_result": "Y", "cvv_result": "M",
                "ip_country_matches_shipping": True, "device_fingerprint_verified": True,
                "carrier_tracking_number": "1Z999AA10123456784",
                "carrier_delivered_timestamp": "2026-12-23T16:12:00Z",
                "delivery_photo_or_weight_proof_ref": "POD-IMG-8821",
                "checkout_policy_accepted_at": "2026-12-20T09:00:00Z",
                "support_interaction_logs": ("Ticket #401: buyer confirmed receipt",),
            }
        )
        self.assertEqual(ready.status, "READY_TO_SUBMIT")
        self.assertEqual(ready.missing_evidence_items, ())
        self.assertEqual(ready.win_readiness_score, 100)


class TestWave10AbStatsAndAeoEntities(unittest.TestCase):
    def test_ab_srm_guard_and_four_valid_verdicts(self) -> None:
        # 1) SRM trap: 5400 vs 4600 split (p < 0.001) MUST invalidate even with huge apparent lift!
        srm = evaluate_ab_experiment(
            {
                "tenant_id": "t", "store_id": "s", "experiment_id": "EXP-SRM",
                "control_visitors": 4600, "control_conversions": 180,
                "variant_visitors": 5400, "variant_conversions": 380,
            }
        )
        self.assertFalse(srm.is_valid)
        self.assertTrue(srm.srm_detected)
        self.assertLess(srm.srm_p_value, 0.001)
        self.assertEqual(srm.verdict, "SRM_DETECTED_INVALID")

        # 2) Significant winner
        win = evaluate_ab_experiment(
            {
                "tenant_id": "t", "store_id": "s", "experiment_id": "EXP-WIN",
                "control_visitors": 5000, "control_conversions": 200,
                "variant_visitors": 5020, "variant_conversions": 270,
            }
        )
        self.assertTrue(win.is_valid)
        self.assertEqual(win.verdict, "SIGNIFICANT_WINNER")
        self.assertLess(win.p_value, 0.05)
        self.assertGreater(win.ci95_low, 0.0)

        # 3) Significant loser
        lose = evaluate_ab_experiment(
            {
                "tenant_id": "t", "store_id": "s", "experiment_id": "EXP-LOSE",
                "control_visitors": 5000, "control_conversions": 260,
                "variant_visitors": 4990, "variant_conversions": 180,
            }
        )
        self.assertEqual(lose.verdict, "SIGNIFICANT_LOSER_STOP")
        self.assertLess(lose.ci95_high, 0.0)

        # 4) Underpowered wait
        wait = evaluate_ab_experiment(
            {
                "tenant_id": "t", "store_id": "s", "experiment_id": "EXP-WAIT",
                "control_visitors": 300, "control_conversions": 12,
                "variant_visitors": 305, "variant_conversions": 15,
            }
        )
        self.assertEqual(wait.verdict, "UNDERPOWERED_WAIT")
        self.assertFalse(wait.is_powered)

        # 5) Inconclusive (powered, no significance)
        inc = evaluate_ab_experiment(
            {
                "tenant_id": "t", "store_id": "s", "experiment_id": "EXP-INC",
                "control_visitors": 45000, "control_conversions": 1800,
                "variant_visitors": 45050, "variant_conversions": 1810,
            }
        )
        self.assertEqual(inc.verdict, "INCONCLUSIVE_NO_SIGNIFICANCE")
        self.assertTrue(inc.is_powered)

        with self.assertRaises(ContractViolationError):
            evaluate_ab_experiment(
                {
                    "tenant_id": "t", "store_id": "s", "experiment_id": "BAD",
                    "control_visitors": 100, "control_conversions": 101,
                    "variant_visitors": 100, "variant_conversions": 10,
                }
            )

    def test_aeo_entity_anti_fabrication_and_schema_org_jsonld(self) -> None:
        base = {
            "tenant_id": "tnt_eval",
            "store_id": "str_eval",
            "sku": "SKU-ENTITY-01",
            "product_name": "Quiet Room Purifier",
            "brand_name": "CleanBrand",
            "description": "Verified lab-tested room purifier.",
            "product_url": "https://example.com/products/quiet-room-purifier",
            "price": "249.00",
            "currency": "USD",
            "gtin": "0123456789012",
            "image_urls": ("https://example.com/img/main.png",),
            "shipping_details": {
                "shipping_rate": "0.00", "currency": "USD",
                "origin_country": "US", "destination_country": "US",
                "handling_days_min": 1, "handling_days_max": 2,
                "transit_days_min": 3, "transit_days_max": 5,
            },
            "return_policy": {
                "applicable_country": "US", "return_days": 30,
                "return_method": "ReturnByMail", "return_fees": "FreeReturn",
            },
        }
        # Empty verified_specs -> HOLD (never fabricate!)
        hold_empty = build_aeo_product_entity(base, vertical_pack="home-appliances")
        self.assertEqual(hold_empty.status, "HOLD_MISSING_VERIFIED_SPECS")
        self.assertIsNone(hold_empty.json_ld)
        self.assertEqual(set(hold_empty.missing_specs), {"hepa_grade", "cadr_m3h"})

        # Complete verified specs -> READY + Schema.org Product JSON-LD with score 100
        ready = build_aeo_product_entity(
            {
                **base,
                "verified_specs": [
                    {"name": "hepa_grade", "value": "H13", "verified_source": "Lab Report #2026-01"},
                    {"name": "cadr_m3h", "value": "420", "unit_text": "m3/h", "verified_source": "Lab Report #2026-01"},
                ],
            },
            vertical_pack="home-appliances",
        )
        self.assertEqual(ready.status, "READY")
        self.assertEqual(ready.aeo_entity_score, 100)
        assert ready.json_ld is not None
        self.assertEqual(ready.json_ld["@type"], "Product")
        self.assertEqual(ready.json_ld["additionalProperty"][0]["@type"], "PropertyValue")
        self.assertEqual(ready.json_ld["offers"]["shippingDetails"]["@type"], "OfferShippingDetails")
        self.assertEqual(ready.json_ld["offers"]["hasMerchantReturnPolicy"]["@type"], "MerchantReturnPolicy")

        # Fail-closed on blank verified_source
        with self.assertRaises(ContractViolationError):
            build_aeo_product_entity(
                {**base, "verified_specs": [{"name": "hepa_grade", "value": "H13", "verified_source": "   "}]}
            )

    def test_all_six_operator_files_zero_brand_and_zero_forbidden_imports(self) -> None:
        files = (
            REPO_ROOT / "packages/operators/growth_inv_ops/leaked_discounts.py",
            REPO_ROOT / "packages/operators/finance_ops/creator_economics.py",
            REPO_ROOT / "packages/operators/fulfillment_returns_ops/supply_po.py",
            REPO_ROOT / "packages/operators/fulfillment_returns_ops/support_defense.py",
            REPO_ROOT / "packages/operators/visual_theme_ops/ab_stats.py",
            REPO_ROOT / "packages/operators/visual_theme_ops/aeo_entities.py",
        )
        forbidden = {"mcp", "mcp_gateway", "flask", "scipy"}
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(BACKEND_BRAND_RE.search(text), f"Brand leak in {path}")
            self.assertIsNone(KEY_EXT_RE.search(text), f"Key ext in {path}")
            tree = ast.parse(text, filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.split(".")[0], forbidden)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertNotIn(node.module.split(".")[0], forbidden)


if __name__ == "__main__":
    unittest.main()
