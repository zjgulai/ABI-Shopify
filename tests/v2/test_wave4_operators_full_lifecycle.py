"""Wave 4 golden tests: finance_ops, launchpad_ops, fulfillment_returns_ops, retention_sub_ops."""

from __future__ import annotations

import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
OPERATORS_ROOT = REPO_ROOT / "packages" / "operators"
SANDBOX_ROOT = REPO_ROOT / "packages" / "sandbox"
for _path in (str(SANDBOX_ROOT), str(OPERATORS_ROOT), str(REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from packages.operators.base import ContractViolationError, OperatorContext  # noqa: E402
from packages.operators.finance_ops import (  # noqa: E402
    FinanceOpsOperator,
    compute_cm_waterfall,
    reconcile_dual_payments,
    simulate_promo_stacking,
)
from packages.operators.fulfillment_returns_ops import (  # noqa: E402
    FulfillmentReturnsOpsOperator,
    classify_returns_three_way,
    compute_clearance_pricing,
    detect_3pl_sla_breaches,
    score_order_fraud_risk,
)
from packages.operators.launchpad_ops import (  # noqa: E402
    LaunchpadOpsOperator,
    complete_launchpad_handoff,
    evaluate_launchpad_state,
    run_launchpad_step5_e2e,
    validate_redirect_rules_301,
)
from packages.operators.retention_sub_ops import (  # noqa: E402
    RetentionSubOpsOperator,
    audit_retention_flows_and_upsell,
    segment_maternal_cohorts,
)

REF_TIME = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
FUTURE = REF_TIME + timedelta(days=120)
US_CTX = OperatorContext(tenant_id="tnt_momcozy", store_id="str_momcozy_us", dry_run=True)


def _compliant_product(sku: str) -> dict[str, Any]:
    return {
        "tenant_id": "tnt_momcozy",
        "store_id": "str_momcozy_us",
        "sku": sku,
        "product_type": "Breast Pump",
        "title": f"Momcozy Wearable Breast Pump {sku}",
        "price": "139.99",
        "inventory_quantity": 45,
        "target_markets": ["US"],
        "certifications": [
            {
                "cert_type": "FDA",
                "certificate_id": f"FDA-{sku}",
                "expires_at": FUTURE.isoformat(),
                "market": "US",
            },
            {
                "cert_type": "CPC",
                "certificate_id": f"CPC-{sku}",
                "expires_at": FUTURE.isoformat(),
                "market": "US",
            },
        ],
        "specs": {"material": "Food-grade silicone", "bpa_free": True},
        "verified_spec_source": {"material": "Food-grade silicone", "bpa_free": True},
        "reference_time": REF_TIME.isoformat(),
        "description": "Hands-free wearable pump with 24mm flange sizing guide.",
    }


def _valid_launchpad_state(
    *,
    mode: str = "new_store",
    step5_report: dict[str, Any] | None = None,
    redirect_rules: list[dict[str, Any]] | None = None,
    known_target_paths: list[str] | None = None,
    product_count: int = 10,
    liquid_template: str = "<div>{{ product.title | escape }}</div>",
    tax_profile: str = "US_SALES_TAX",
    target_market: str = "US",
    policy_pages: tuple[str, ...] = ("privacy", "refund_30d", "warranty", "terms"),
    installed_plugins: tuple[str, ...] = ("reviews-lite", "analytics-lite"),
    cm3_floor_pct: str = "28.0",
) -> dict[str, Any]:
    return {
        "tenant_id": "tnt_momcozy",
        "store_id": "str_momcozy_us",
        "mode": mode,
        "step1": {
            "target_market": target_market,
            "category_positioning": "母婴电动吸奶器与产后护理",
            "cm3_floor_pct": cm3_floor_pct,
            "selected_hero_skus": ["SKU-MC-S12P", "SKU-MC-M5"],
        },
        "step2": {
            "liquid_template": liquid_template,
            "policy_pages": list(policy_pages),
            "installed_plugins": list(installed_plugins),
            "max_plugins": 6,
        },
        "step3": {
            "shopify_payments_enabled": True,
            "paypal_enabled": True,
            "shipping_table_configured": True,
            "tax_profile": tax_profile,
        },
        "step4": {
            "products": [_compliant_product(f"SKU-MC-{i:02d}") for i in range(1, product_count + 1)],
            "min_core_skus": 10,
            "media_warnings": ["建议补充主图使用场景副图"],
            "feed_warnings": ["Google 购物标题可补充 24mm 规格词"],
            "redirect_rules": redirect_rules or [],
            "known_target_paths": known_target_paths,
        },
        "step5_e2e_report": step5_report,
    }


class TestWave4FinanceOps(unittest.TestCase):
    def test_screen12_cm_waterfall_and_operator_compat(self) -> None:
        op = FinanceOpsOperator()
        desc = op.describe()
        self.assertEqual(desc.operator_id, "op.finance_ops.guardrail")
        self.assertEqual(desc.domain, "finance_ops")
        self.assertTrue(desc.read_only)

        wf = compute_cm_waterfall(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "currency": "USD",
                "period_label": "month",
                "net_revenue": "184920.00",
                "cogs": "66202.00",
                "fulfillment_and_packaging_cost": "28662.00",
                "payment_fee_cost": "5363.00",
                "ad_channel_spends": {"meta": "19176.00", "google": "13000.00"},
            }
        )
        self.assertEqual(wf.net_revenue, Decimal("184920.00"))
        self.assertEqual(wf.cm1_amount, Decimal("118718.00"))
        self.assertEqual(wf.cm1_pct, Decimal("64.2"))
        self.assertEqual(wf.cm2_amount, Decimal("84693.00"))
        self.assertEqual(wf.cm2_pct, Decimal("45.8"))
        self.assertEqual(wf.ad_spend_total, Decimal("32176.00"))
        self.assertEqual(wf.cm3_amount, Decimal("52517.00"))
        self.assertEqual(wf.cm3_pct, Decimal("28.4"))
        self.assertEqual(wf.cm3_floor_pct, Decimal("28.0"))
        self.assertTrue(wf.is_above_floor)
        self.assertEqual(wf.floor_gap_pct, Decimal("0.4"))
        self.assertEqual(len(wf.rows), 4)

        op_res = op.execute(
            US_CTX,
            {
                "operation": "cm_waterfall",
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "net_revenue": "10000.00",
                "cogs": "4000.00",
                "fulfillment_and_packaging_cost": "1500.00",
                "payment_fee_cost": "300.00",
                "ad_spend_total": "2500.00",
            },
        )
        self.assertEqual(op_res.status, "BLOCKED")
        self.assertFalse(op_res.payload["is_above_floor"])

        # Mismatched ad_spend_total vs channel sum fails closed
        with self.assertRaises(ContractViolationError):
            compute_cm_waterfall(
                {
                    "tenant_id": "tnt_momcozy",
                    "store_id": "str_momcozy_us",
                    "net_revenue": "1000.00",
                    "cogs": "300.00",
                    "fulfillment_and_packaging_cost": "100.00",
                    "payment_fee_cost": "30.00",
                    "ad_spend_total": "200.00",
                    "ad_channel_spends": {"meta": "100.00"},
                }
            )

    def test_promo_stacking_blocks_negative_and_floor_breach(self) -> None:
        res = simulate_promo_stacking(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "order_subtotal": "100.00",
                "order_cogs": "32.00",
                "order_fulfillment_cost": "12.00",
                "cm3_floor_pct": "28.0",
                "coupon_codes": [{"code": "VIP40", "discount_type": "PERCENT", "value": "40"}],
                "auto_discounts": [{"rule_id": "AUTO40", "label": "大促40%", "discount_type": "PERCENT", "value": "40"}],
                "member_discount_pct": "15",
                "bundle_discount_amount": "20.00",
                "free_gifts": [
                    {
                        "sku": "GIFT-01",
                        "title": "Flange Gift",
                        "unit_cogs": "5.00",
                        "unit_fulfillment_cost": "3.00",
                        "threshold_amount": "80.00",
                    }
                ],
            }
        )
        self.assertFalse(res.passed)
        self.assertIn("NEGATIVE_PAYABLE", res.block_codes)
        self.assertIn("CM3_FLOOR_BREACH", res.block_codes)
        self.assertGreater(res.negative_payable_count, 0)
        self.assertEqual(res.worst_case.final_payable, Decimal("-15.00"))
        self.assertEqual(res.worst_case.gift_cost_total, Decimal("8.00"))

        safe = simulate_promo_stacking(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "order_subtotal": "200.00",
                "order_cogs": "60.00",
                "order_fulfillment_cost": "20.00",
                "cm3_floor_pct": "28.0",
                "coupon_codes": [{"code": "WELCOME10", "discount_type": "PERCENT", "value": "10"}],
            }
        )
        self.assertTrue(safe.passed)
        self.assertEqual(safe.blocked_count, 0)

    def test_dual_payment_reconciliation_paypal_320(self) -> None:
        recon = reconcile_dual_payments(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "currency": "USD",
                "channels": [
                    {
                        "channel_name": "Shopify Payments",
                        "orders_captured": "128540.00",
                        "bank_settled": "124812.34",
                        "gateway_fee": "3727.66",
                    },
                    {
                        "channel_name": "PayPal",
                        "orders_captured": "36840.00",
                        "bank_settled": "36520.00",
                        "gateway_fee": "0.00",
                        "in_transit_refunds": "320.00",
                        "discrepancy_orders": [
                            {"order_id": "#MC-98104", "amount": "-180.00", "reason": "在途退款"},
                            {"order_id": "#MC-98119", "amount": "-140.00", "reason": "在途退款"},
                        ],
                    },
                    {
                        "channel_name": "BNPL/Local",
                        "orders_captured": "19540.00",
                        "bank_settled": "18856.10",
                        "gateway_fee": "683.90",
                    },
                ],
            }
        )
        self.assertTrue(recon.reconciled)
        self.assertEqual(recon.status, "EXPLAINED_TIMING_DIFF")
        self.assertEqual(recon.total_unexplained_variance, Decimal("0.00"))
        paypal = next(c for c in recon.channels if c.channel_name == "PayPal")
        self.assertEqual(paypal.variance, Decimal("-320.00"))
        self.assertEqual(paypal.unexplained_variance, Decimal("0.00"))
        self.assertEqual(len(paypal.discrepancy_orders), 2)

        unexplained = reconcile_dual_payments(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "channels": [
                    {
                        "channel_name": "PayPal",
                        "orders_captured": "36840.00",
                        "bank_settled": "36500.00",
                        "gateway_fee": "0.00",
                        "discrepancy_orders": [
                            {"order_id": "#MC-98104", "amount": "-180.00", "reason": "在途退款"},
                            {"order_id": "#MC-98119", "amount": "-140.00", "reason": "在途退款"},
                        ],
                    }
                ],
            }
        )
        self.assertFalse(unexplained.reconciled)
        self.assertEqual(unexplained.status, "UNEXPLAINED_VARIANCE")
        self.assertEqual(unexplained.channels[0].unexplained_variance, Decimal("-20.00"))
        self.assertIn("UNEXPLAINED_VARIANCE", unexplained.channels[0].flags)

    def test_finance_strict_contract_errors(self) -> None:
        op = FinanceOpsOperator()
        with self.assertRaises(ContractViolationError):
            compute_cm_waterfall({"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us"})
        with self.assertRaises(ContractViolationError):
            op.execute(
                US_CTX,
                {
                    "operation": "cm_waterfall",
                    "tenant_id": "tnt_momcozy",
                    "store_id": "str_momcozy_eu",
                    "net_revenue": "1000",
                    "cogs": "200",
                    "fulfillment_and_packaging_cost": "100",
                    "payment_fee_cost": "30",
                    "ad_spend_total": "100",
                },
            )
        with self.assertRaises(ContractViolationError):
            op.execute(US_CTX, {"operation": "unknown_op"})
        with self.assertRaises(ContractViolationError):
            compute_cm_waterfall(
                {
                    "tenant_id": " ",
                    "store_id": "str_momcozy_us",
                    "net_revenue": "1000",
                    "cogs": "200",
                    "fulfillment_and_packaging_cost": "100",
                    "payment_fee_cost": "30",
                    "ad_spend_total": "100",
                    "unknown": 123,
                }
            )


class TestWave4LaunchpadOps(unittest.TestCase):
    def test_301_redirects_cycles_dead_links_invalid_paths_and_chains(self) -> None:
        audit = validate_redirect_rules_301(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "known_target_paths": ["/products/s12-pro", "/b", "/c", "/p2", "/p3"],
                "rules": [
                    {"source_path": "products/no-slash", "target_path": "/products/s12-pro"},
                    {"source_path": "/ext", "target_path": "https://evil.example/steal"},
                    {"source_path": "/space path", "target_path": "/products/s12-pro"},
                    {"source_path": "/ctrl\npath", "target_path": "/products/s12-pro"},
                    {"source_path": "/self", "target_path": "/self"},
                    {"source_path": "/a", "target_path": "/b"},
                    {"source_path": "/b", "target_path": "/c"},
                    {"source_path": "/c", "target_path": "/a"},
                    {"source_path": "/dead", "target_path": "/products/gone"},
                    {"source_path": "/dup", "target_path": "/products/s12-pro"},
                    {"source_path": "/dup", "target_path": "/p3"},
                    {"source_path": "/p1", "target_path": "/p2"},
                    {"source_path": "/p2", "target_path": "/p3"},
                ],
            }
        )
        self.assertFalse(audit.passed)
        error_codes = {e.code for e in audit.errors}
        self.assertIn("INVALID_PATH", error_codes)
        self.assertIn("SELF_REDIRECT", error_codes)
        self.assertIn("REDIRECT_CYCLE", error_codes)
        self.assertIn("DEAD_TARGET_LINK", error_codes)
        self.assertIn("DUPLICATE_SOURCE_CONFLICT", error_codes)
        self.assertGreaterEqual(audit.multi_hop_chain_count, 1)
        self.assertTrue(any(w.code == "MULTI_HOP_CHAIN" for w in audit.warnings))

    def test_6_step_state_machine_and_real_checkout_e2e_unlock(self) -> None:
        # Before Step 5 E2E: Step 6 hard-locked
        locked_state = _valid_launchpad_state(mode="new_store", step5_report=None)
        handoff_locked = complete_launchpad_handoff(locked_state)
        self.assertFalse(handoff_locked.unlocked)
        self.assertEqual(handoff_locked.store_status, "PROVISIONING")
        self.assertEqual(handoff_locked.blocking_steps, (5,))
        self.assertEqual(len(handoff_locked.state.steps[3].warnings), 2)

        # Real checkout_e2e verification (zero network loopback)
        step5_pass = run_launchpad_step5_e2e(
            {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us"}
        )
        self.assertTrue(step5_pass.passed)
        self.assertEqual(step5_pass.cart_line_count, 3)

        unlocked_state = _valid_launchpad_state(
            mode="new_store",
            step5_report=step5_pass.model_dump(mode="json"),
        )
        handoff_ok = complete_launchpad_handoff(unlocked_state)
        self.assertTrue(handoff_ok.unlocked)
        self.assertTrue(handoff_ok.handoff_ready)
        self.assertEqual(handoff_ok.store_status, "LIVE_READY")
        self.assertEqual(handoff_ok.blocking_steps, ())

        # Fault-injected Step 5 keeps Step 6 locked
        step5_fail = run_launchpad_step5_e2e(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "simulate_discount_drift": True,
            }
        )
        self.assertFalse(step5_fail.passed)
        handoff_fail = complete_launchpad_handoff(
            _valid_launchpad_state(step5_report=step5_fail.model_dump(mode="json"))
        )
        self.assertFalse(handoff_fail.unlocked)
        self.assertEqual(handoff_fail.store_status, "PROVISIONING")

        # Migration mode enforces >0 clean 301 rules
        mig_empty = evaluate_launchpad_state(
            _valid_launchpad_state(mode="migration", step5_report=step5_pass.model_dump(mode="json"))
        )
        self.assertFalse(mig_empty.step6_unlocked)
        self.assertIn(4, mig_empty.blocking_steps)

        mig_ok = complete_launchpad_handoff(
            _valid_launchpad_state(
                mode="migration",
                step5_report=step5_pass.model_dump(mode="json"),
                redirect_rules=[
                    {"source_path": "/old/s12", "target_path": "/products/s12-pro"},
                ],
                known_target_paths=["/products/s12-pro"],
            )
        )
        self.assertTrue(mig_ok.unlocked)
        self.assertEqual(mig_ok.store_status, "LIVE_READY")

        # Liquid deprecated filter + EU tax mismatch + too many plugins block Steps 2 & 3
        bad = evaluate_launchpad_state(
            _valid_launchpad_state(
                liquid_template="{{ product.featured_image | img_url: 'master' }}",
                target_market="EU",
                tax_profile="US_SALES_TAX",
                installed_plugins=("p1", "p2", "p3", "p4", "p5", "p6", "p7"),
                cm3_floor_pct="24.0",
            )
        )
        self.assertEqual(bad.blocking_steps, (1, 2, 3, 5))

        op = LaunchpadOpsOperator()
        self.assertEqual(op.describe().operator_id, "op.launchpad_ops.wizard")
        res = op.execute(
            US_CTX,
            {"operation": "run_step5_e2e", "tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us"},
        )
        self.assertEqual(res.status, "PASS")


class TestWave4FulfillmentReturnsOps(unittest.TestCase):
    def test_fraud_scoring_sla_clearance_and_three_way_returns(self) -> None:
        fraud = score_order_fraud_risk(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "orders": [
                    {
                        "order_id": "#MC-1001",
                        "shipping_country": "US",
                        "card_issuer_country": "NG",
                        "device_attempt_count": 4,
                        "order_amount": "620.00",
                        "billing_avs_mismatch": True,
                    },
                    {
                        "order_id": "#MC-1002",
                        "shipping_country": "US",
                        "card_issuer_country": "GB",
                        "device_attempt_count": 1,
                        "order_amount": "120.00",
                        "billing_avs_mismatch": False,
                    },
                    {
                        "order_id": "#MC-1003",
                        "shipping_country": "US",
                        "card_issuer_country": "US",
                        "device_attempt_count": 1,
                        "order_amount": "99.00",
                        "billing_avs_mismatch": False,
                    },
                ],
            }
        )
        self.assertEqual(fraud.high_risk_count, 1)
        self.assertEqual(fraud.auto_hold_count, 1)
        self.assertEqual(fraud.scores[0].score, 120)
        self.assertTrue(fraud.scores[0].auto_hold)
        self.assertEqual(fraud.scores[0].recommendation, "挂起人工核实")
        self.assertEqual(fraud.scores[1].risk_level, "MEDIUM_RISK")
        self.assertEqual(fraud.scores[2].risk_level, "LOW_RISK")

        sla = detect_3pl_sla_breaches(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "reference_time": REF_TIME.isoformat(),
                "shipments": [
                    {
                        "order_id": "#MC-201",
                        "warehouse": "US-NJ-3PL",
                        "created_at": (REF_TIME - timedelta(hours=56)).isoformat(),
                        "carrier_picked_at": None,
                    },
                    {
                        "order_id": "#MC-202",
                        "warehouse": "US-NJ-3PL",
                        "created_at": (REF_TIME - timedelta(hours=70)).isoformat(),
                        "carrier_picked_at": (REF_TIME - timedelta(hours=40)).isoformat(),
                    },
                    {
                        "order_id": "#MC-203",
                        "warehouse": "US-CA-3PL",
                        "created_at": (REF_TIME - timedelta(hours=48)).isoformat(),
                        "carrier_picked_at": None,
                    },
                ],
            }
        )
        self.assertEqual(sla.breach_count, 1)
        self.assertEqual(sla.by_warehouse[0].warehouse, "US-NJ-3PL")
        self.assertEqual(sla.by_warehouse[0].order_ids, ("#MC-201",))

        # Naive datetime rejected
        with self.assertRaises(ContractViolationError):
            detect_3pl_sla_breaches(
                {
                    "tenant_id": "tnt_momcozy",
                    "store_id": "str_momcozy_us",
                    "reference_time": "2026-12-30T12:00:00",
                    "shipments": [],
                }
            )

        # (10 + 5) / (1 - 0.029) = 15.44799... -> ROUND_UP => 15.45
        clearance = compute_clearance_pricing(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "items": [
                    {
                        "sku": "SKU-OLD-01",
                        "title": "旧款吸奶配件包",
                        "inventory_age_days": 120,
                        "on_hand_qty": 100,
                        "unit_cogs": "10.00",
                        "unit_fulfillment_cost": "5.00",
                        "current_price": "20.00",
                        "payment_fee_rate": "0.029",
                        "target_discount_rate": "0.40",
                    },
                    {
                        "sku": "SKU-FRESH-02",
                        "title": "新品主机",
                        "inventory_age_days": 45,
                        "on_hand_qty": 50,
                        "unit_cogs": "40.00",
                        "unit_fulfillment_cost": "10.00",
                        "current_price": "139.99",
                    },
                ],
            }
        )
        self.assertEqual(clearance.eligible_count, 1)
        prop = clearance.proposals[0]
        self.assertEqual(prop.breakeven_floor, Decimal("15.45"))
        self.assertEqual(prop.suggested_price, Decimal("15.45"))
        self.assertTrue(prop.floor_protected)
        self.assertEqual(prop.recoverable_revenue, Decimal("1545.00"))

        ret = classify_returns_three_way(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "returns": [
                    {"return_id": "R1", "order_id": "O1", "sku": "S12P", "reason_text": "24mm flange size did not fit as expected", "refund_amount": "139.99"},
                    {"return_id": "R2", "order_id": "O2", "sku": "M5", "reason_text": "电机异响，漏奶严重故障", "refund_amount": "199.99"},
                    {"return_id": "R3", "order_id": "O3", "sku": "S12P", "reason_text": "empty box returned, suspected fraud", "refund_amount": "139.99"},
                    {"return_id": "R4", "order_id": "O4", "sku": "BAG", "reason_text": "No longer needed gift", "refund_amount": "24.99"},
                ],
            }
        )
        by_cat = {b.category: b for b in ret.buckets}
        self.assertEqual(by_cat["BUYER_MISUNDERSTANDING"].count, 1)
        self.assertEqual(by_cat["BUYER_MISUNDERSTANDING"].action_type, "PDP_REWRITE_PROPOSAL")
        self.assertEqual(by_cat["QUALITY_DEFECT"].count, 1)
        self.assertEqual(by_cat["QUALITY_DEFECT"].action_type, "SUPPLY_CHAIN_TICKET")
        self.assertEqual(by_cat["SUSPECTED_RETURN_ABUSE"].count, 1)
        self.assertEqual(by_cat["SUSPECTED_RETURN_ABUSE"].action_type, "RISK_WATCHLIST")
        self.assertEqual(by_cat["NORMAL_RETURN"].count, 1)
        self.assertEqual(by_cat["BUYER_MISUNDERSTANDING"].share_pct, Decimal("25.0"))

        op = FulfillmentReturnsOpsOperator()
        self.assertEqual(op.describe().operator_id, "op.fulfillment_returns_ops.center")


class TestWave4RetentionSubOps(unittest.TestCase):
    def test_maternal_cohorts_opt_out_and_upsell_audit(self) -> None:
        cohorts = segment_maternal_cohorts(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "reference_time": REF_TIME.isoformat(),
                "customers": [
                    {
                        "customer_id": "C1",
                        "last_purchase_at": (REF_TIME - timedelta(days=45)).isoformat(),
                        "primary_product_category": "BREAST_PUMP",
                        "weaned_opt_out": False,
                        "lifecycle_stage": "POSTPARTUM_0_3M",
                        "estimated_recall_value": "35.50",
                    },
                    {
                        "customer_id": "C2_WEANED",
                        "last_purchase_at": (REF_TIME - timedelta(days=40)).isoformat(),
                        "primary_product_category": "BREAST_PUMP",
                        "weaned_opt_out": True,
                        "lifecycle_stage": "POSTPARTUM_0_3M",
                        "is_subscriber": True,
                        "consecutive_skipped_deliveries": 3,
                    },
                    {
                        "customer_id": "C3_OUT_WINDOW",
                        "last_purchase_at": (REF_TIME - timedelta(days=75)).isoformat(),
                        "primary_product_category": "BREAST_PUMP",
                        "lifecycle_stage": "POSTPARTUM_3_6M",
                    },
                    {
                        "customer_id": "C4_LATE_PREG",
                        "last_purchase_at": (REF_TIME - timedelta(days=12)).isoformat(),
                        "primary_product_category": "PREGNANCY_GEAR",
                        "lifecycle_stage": "LATE_PREGNANCY",
                    },
                    {
                        "customer_id": "C5_SKIP",
                        "last_purchase_at": (REF_TIME - timedelta(days=25)).isoformat(),
                        "primary_product_category": "ACCESSORY",
                        "is_subscriber": True,
                        "consecutive_skipped_deliveries": 2,
                        "estimated_recall_value": "48.00",
                    },
                ],
            }
        )
        by_code = {c.cohort_code: c for c in cohorts.cohorts}
        valve = by_code["VALVE_MEMBRANE_REPLACEMENT_30_60D"]
        self.assertEqual(valve.customer_ids, ("C1",))
        self.assertEqual(valve.excluded_weaned_count, 1)
        self.assertEqual(valve.recall_revenue, Decimal("35.50"))

        vip = by_code["LATE_PREG_TO_POSTPARTUM_VIP"]
        self.assertEqual(vip.customer_ids, ("C1", "C4_LATE_PREG"))
        self.assertEqual(vip.recall_revenue, Decimal("99.50"))  # 35.50 + default 64.00

        skip = by_code["SUBSCRIBER_CONSECUTIVE_SKIP_RISK"]
        self.assertEqual(skip.customer_ids, ("C5_SKIP",))
        self.assertEqual(skip.recall_revenue, Decimal("48.00"))
        self.assertEqual(cohorts.excluded_weaned_total, 1)
        self.assertEqual(cohorts.unique_targeted_customer_count, 3)

        audit = audit_retention_flows_and_upsell(
            {
                "tenant_id": "tnt_momcozy",
                "store_id": "str_momcozy_us",
                "flows": [
                    {
                        "flow_id": "FL-CART",
                        "flow_type": "ABANDONED_CART",
                        "enabled": True,
                        "sent_count": 1000,
                        "converted_count": 62,
                        "revenue_attributed": "8120.50",
                        "benchmark_conversion_pct": "5.0",
                    },
                    {
                        "flow_id": "FL-ANTILEAK",
                        "flow_type": "POST_PURCHASE_ANTI_LEAK",
                        "enabled": False,
                        "sent_count": 0,
                        "converted_count": 0,
                        "revenue_attributed": "0.00",
                    },
                ],
                "cart_upsell": {
                    "eligible_orders": 500,
                    "upsell_attached_orders": 45,
                    "baseline_aov": "120.00",
                    "upsell_aov": "144.00",
                    "target_attach_rate_pct": "12.0",
                },
            }
        )
        self.assertTrue(audit.abandoned_cart_healthy)
        self.assertFalse(audit.anti_leak_guide_healthy)
        self.assertEqual(audit.upsell_attach_rate_pct, Decimal("9.0"))
        self.assertEqual(audit.aov_lift_amount, Decimal("24.00"))
        self.assertEqual(audit.aov_lift_pct, Decimal("20.0"))
        self.assertGreaterEqual(len(audit.optimization_proposals), 2)

        op = RetentionSubOpsOperator()
        self.assertEqual(op.describe().operator_id, "op.retention_sub_ops.lifecycle")
        with self.assertRaises(ContractViolationError):
            op.execute(US_CTX, {"operation": "segment_cohorts", "extra": 1})

    def test_all_new_packages_support_extended_sys_path(self) -> None:
        cmd = [
            sys.executable,
            "-c",
            (
                "import sys; sys.path.insert(0, 'packages/operators'); "
                "from finance_ops import compute_cm_waterfall; "
                "from launchpad_ops import validate_redirect_rules_301; "
                "from fulfillment_returns_ops import score_order_fraud_risk; "
                "from retention_sub_ops import segment_maternal_cohorts; "
                "assert all(callable(f) for f in (compute_cm_waterfall, validate_redirect_rules_301, score_order_fraud_risk, segment_maternal_cohorts))"
            ),
        ]
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}")


if __name__ == "__main__":
    unittest.main()
