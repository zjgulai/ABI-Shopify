"""Wave 9 unit tests: 14-domain selectively mountable narrow MCP gateway & isolation."""

from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
for _rel in (
    "",
    "packages/control-plane",
    "packages/operators",
    "packages/sandbox",
    "packages/orchestrator",
    "packages/connectors",
    "packages/modules",
    "packages/mcp-gateway",
):
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.catalog_growth_service import CatalogGrowthService  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.lifecycle_service import LifecycleService  # noqa: E402
from control_plane.repository import InMemoryControlPlaneRepository  # noqa: E402
from mcp_gateway import (  # noqa: E402
    ALLOWED_MCP_TOOLS,
    FORBIDDEN_MCP_TOOLS,
    LEGACY_WAVE5_MCP_TOOLS,
    McpForbiddenToolError,
    McpGatewayError,
    McpIsolationError,
    NarrowMcpGateway,
    SecurityPolicyError,
    build_fastmcp_server,
)
from modules.registry import EXPECTED_MODULE_IDS, get_default_module_registry  # noqa: E402

MOMCOZY_CTX: dict[str, str] = {
    "tenant_id": "tnt_momcozy",
    "store_id": "str_momcozy_us",
    "brand_id": "momcozy-demo",
}
NORDIC_CTX: dict[str, str] = {
    "tenant_id": "tnt_nordic_home",
    "store_id": "str_nordic_us",
    "brand_id": "nordic-home-demo",
}
NORDIC_LEAK_RE = re.compile(
    r"Momcozy|momcozy|S12\s*Pro|吸奶器|鸭嘴阀|母婴|哺乳|\bElvie\b|\bWillow\b"
)
KEY_EXT_RE = re.compile(r"\." + "pem\\b", re.IGNORECASE)


def _pythonpath_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        str((REPO_ROOT / rel).resolve()) if rel else str(REPO_ROOT)
        for rel in (
            "",
            "packages/control-plane",
            "packages/operators",
            "packages/sandbox",
            "packages/orchestrator",
            "packages/connectors",
            "packages/modules",
            "packages/mcp-gateway",
        )
    )
    return env


class TestWave9ModularMcpGateway(unittest.TestCase):
    def test_full_14_module_mount_all_31_tools_and_wal_roundtrip(self) -> None:
        repo = InMemoryControlPlaneRepository()
        gw = NarrowMcpGateway(
            repo=repo,
            catalog_growth=CatalogGrowthService(),
            lifecycle=LifecycleService(),
        )
        reg = get_default_module_registry()
        self.assertEqual(gw.list_mounted_modules(), EXPECTED_MODULE_IDS)
        self.assertEqual(len(gw.list_mounted_modules()), 14)

        tools = gw.list_tools()
        self.assertGreaterEqual(len(tools), 31)
        self.assertEqual(len(tools), len(reg.list_tools()))
        self.assertEqual(set(tools), ALLOWED_MCP_TOOLS)
        self.assertTrue(LEGACY_WAVE5_MCP_TOOLS.issubset(ALLOWED_MCP_TOOLS))
        self.assertTrue(ALLOWED_MCP_TOOLS.isdisjoint(FORBIDDEN_MCP_TOOLS))
        self.assertEqual(len(FORBIDDEN_MCP_TOOLS), 8)

        read_specs = [s for s in gw.list_tool_specs() if s.mode == "READ"]
        propose_specs = [s for s in gw.list_tool_specs() if s.mode == "PROPOSE"]
        self.assertGreaterEqual(len(read_specs), 18)
        self.assertGreaterEqual(len(propose_specs), 13)
        self.assertEqual(len(read_specs) + len(propose_specs), len(tools))

        # Every single tool (18 READ + 13 PROPOSE = 31) must be genuinely callable with non-hollow output
        tool_args: dict[str, dict[str, Any]] = {
            "m00_evaluate_onboarding_profile": {**MOMCOZY_CTX},
            "m00_propose_onboarding_activation": {**MOMCOZY_CTX},
            "m01_evaluate_pricing_matrix": {**MOMCOZY_CTX},
            "m01_propose_pricing_strategy": {**MOMCOZY_CTX},
            "m02_audit_launchpad_and_liquid": {**MOMCOZY_CTX},
            "m02_propose_migration_redirects": {**MOMCOZY_CTX},
            "m03_audit_catalog_compliance": {**MOMCOZY_CTX},
            "propose_draft_product": {**MOMCOZY_CTX, "sku": "SKU-MC-S12P"},
            "m03_propose_attribute_recipe": {**MOMCOZY_CTX},
            "m04_audit_media_and_storyboard": {**MOMCOZY_CTX},
            "m04_propose_media_bundle_draft": {**MOMCOZY_CTX},
            "m05_evaluate_ad_and_funnel_health": {**MOMCOZY_CTX},
            "propose_ad_action": {**MOMCOZY_CTX, "campaign_id": "CMP-META-089", "reason": "wave9 check"},
            "get_cockpit_overview": {**MOMCOZY_CTX},
            "m06_audit_cro_geo_and_webmcp": {**MOMCOZY_CTX, "run_checkout_e2e": False},
            "propose_voc_rewrite": {**MOMCOZY_CTX, "cluster_id": "VOC-S12P-SUCTION"},
            "m07_evaluate_cm_waterfall_and_reconcile": {**MOMCOZY_CTX, "period": "month"},
            "m07_propose_promo_guardrail_patch": {**MOMCOZY_CTX, "max_stacking_discount_pct": 10.0},
            "m08_inspect_fulfillment_and_returns": {**MOMCOZY_CTX},
            "m08_propose_clearance_or_return_route": {**MOMCOZY_CTX, "action_mode": "return_route"},
            "m09_analyze_lifecycle_cohorts": {**MOMCOZY_CTX},
            "m09_propose_retention_recall": {**MOMCOZY_CTX},
            "list_pending_proposals": {**MOMCOZY_CTX},
            "m10_inspect_routines_and_freshness": {**MOMCOZY_CTX},
            "m10_propose_routine_dry_run": {**MOMCOZY_CTX, "routine_id": "DL-02"},
            "m90_discover_module_capabilities": {**MOMCOZY_CTX},
            "m90_validate_rem_and_trace_contract": {**MOMCOZY_CTX},
            "m91_audit_graphql_and_security_baseline": {**MOMCOZY_CTX},
            "m91_propose_scoped_field_exception": {**MOMCOZY_CTX, "rule_code": "R001", "target_field": "title"},
            "search_sop_and_compliance": {**MOMCOZY_CTX, "q": "CE"},
            "m92_query_rag_kg_and_rework_rate": {**MOMCOZY_CTX, "top_k": 3},
        }
        self.assertTrue(set(tool_args.keys()).issubset(set(tools)))

        req_ctx = RequestTenantStoreContext(
            tenant_id=MOMCOZY_CTX["tenant_id"],
            store_id=MOMCOZY_CTX["store_id"],
            brand_id=MOMCOZY_CTX["brand_id"],
        )
        propose_ids: list[str] = []
        for idx, tool_name in enumerate(sorted(tool_args.keys())):
            spec = reg.get_tool(tool_name)
            with self.subTest(tool=tool_name, mode=spec.mode):
                result = gw.call_tool(tool_name, tool_args[tool_name])
                self.assertIsInstance(result, dict)
                self.assertGreater(len(result), 0)
                if spec.mode == "PROPOSE":
                    pid = result.get("proposal_id")
                    self.assertTrue(isinstance(pid, str) and pid, f"{tool_name} must return proposal_id")
                    propose_ids.append(pid)

                    # Confirm pending in repo, then approve + WAL rollback roundtrip
                    pending_ids = {
                        p["proposal_id"]
                        for p in repo.list_proposals(req_ctx, status="WAITING_APPROVAL")
                    }
                    self.assertIn(pid, pending_ids)

                    approved = repo.approve_proposal(
                        req_ctx,
                        pid,
                        idempotency_key=f"w9-approve-{idx}-{pid}",
                        actor_id="ops_lead",
                        comment="wave9 mcp wal test",
                    )
                    wal_entry = approved["mutation"]
                    self.assertEqual(approved["proposal"]["status"], "APPROVED_COMMITTED")
                    self.assertTrue(wal_entry["mutation_id"])

                    rolled = repo.rollback_mutation(
                        req_ctx,
                        wal_entry["mutation_id"],
                        idempotency_key=f"w9-rollback-{idx}-{pid}",
                        actor_id="ops_lead",
                        reason="wave9 wal rollback verification",
                    )
                    self.assertTrue(rolled["hash_verified"])
                    comp = rolled["rollback_mutation"]
                    self.assertEqual(comp["after_state_hash"], wal_entry["before_state_hash"])

        self.assertEqual(len(propose_ids), 13)
        self.assertEqual(sum(1 for e in gw.audit_events if e.outcome == "ALLOWED"), 31)

        # Full FastMCP server exposes all 31 tools and executes both legacy & modular calls
        server = build_fastmcp_server(gw)
        mcp_tools = asyncio.run(server.list_tools())
        self.assertEqual({t.name for t in mcp_tools}, ALLOWED_MCP_TOOLS)
        _, structured_legacy = asyncio.run(
            server.call_tool(
                "get_cockpit_overview",
                {"tenant_id": MOMCOZY_CTX["tenant_id"], "store_id": MOMCOZY_CTX["store_id"]},
            )
        )
        self.assertIn("context", structured_legacy)
        _, structured_mod = asyncio.run(
            server.call_tool("m90_discover_module_capabilities", dict(MOMCOZY_CTX))
        )
        self.assertEqual(structured_mod["module_count"], 14)

    def test_selective_mount_m03_m05_and_disabled_module_rejection(self) -> None:
        gw = NarrowMcpGateway(enabled_modules=["m03", "m05"])
        self.assertEqual(gw.list_mounted_modules(), ("m03", "m05"))

        reg = get_default_module_registry()
        expected_wave9_subset = {
            "m03_audit_catalog_compliance",
            "propose_draft_product",
            "m03_propose_attribute_recipe",
            "m05_evaluate_ad_and_funnel_health",
            "propose_ad_action",
        }
        expected_subset = {t.tool_name for t in reg.list_tools(module_ids=("m03", "m05"))}
        self.assertTrue(expected_wave9_subset.issubset(expected_subset))
        self.assertEqual(set(gw.list_tools()), expected_subset)

        # FastMCP server built with enabled_modules=["m03", "m05"] exposes ONLY those mounted tools
        server = build_fastmcp_server(enabled_modules=["m03", "m05"])
        mcp_tools = asyncio.run(server.list_tools())
        self.assertEqual({t.name for t in mcp_tools}, expected_subset)

        # Mounted m03 & m05 tools execute normally
        m03_res = gw.call_tool("m03_audit_catalog_compliance", dict(MOMCOZY_CTX))
        self.assertEqual(m03_res["status"], "OK")
        self.assertEqual(m03_res["rules_summary"]["total"], 84)

        m05_res = gw.call_tool("m05_evaluate_ad_and_funnel_health", dict(MOMCOZY_CTX))
        self.assertEqual(m05_res["cm3_floor_pct"], 28.0)

        # Calling unmounted m07 tool returns structured MODULE_NOT_ENABLED rejection + audit
        rej = gw.call_tool("m07_evaluate_cm_waterfall_and_reconcile", dict(MOMCOZY_CTX))
        self.assertFalse(rej["ok"])
        self.assertEqual(rej["status"], "REJECTED")
        self.assertEqual(rej["error_code"], "MODULE_NOT_ENABLED")
        self.assertEqual(rej["module_id"], "m07")
        self.assertEqual(rej["tool_name"], "m07_evaluate_cm_waterfall_and_reconcile")
        self.assertEqual(rej["enabled_modules"], ["m03", "m05"])
        self.assertIn("MODULE_NOT_ENABLED", rej["reason"])

        # Legacy tool belonging to disabled module m06 is also rejected cleanly
        rej_legacy = gw.call_tool("get_cockpit_overview", dict(MOMCOZY_CTX))
        self.assertEqual(rej_legacy["error_code"], "MODULE_NOT_ENABLED")
        self.assertEqual(rej_legacy["module_id"], "m06")

        disabled_events = [e for e in gw.audit_events if e.outcome == "BLOCKED_MODULE_DISABLED"]
        self.assertEqual(len(disabled_events), 2)
        self.assertEqual(disabled_events[0].module_id, "m07")

        # Unknown module ID raises McpGatewayError
        with self.assertRaises(McpGatewayError):
            NarrowMcpGateway(enabled_modules=["m03", "m99"])

    def test_dual_brand_isolation_cm3_30pct_certs_zero_leaks_and_mixed_context(self) -> None:
        gw = NarrowMcpGateway()

        # 1) m01: exact 30.0% CM3 -> passes momcozy (28.0% floor), blocks nordic (32.0% floor)
        pricing_30pct = {
            "sku": "SKU-CM3-30",
            "target_price": 100.0,
            "unit_cogs": 45.0,
            "fulfillment_cost": 15.0,
            "payment_fee_rate": 0.029,
            "ad_cost_rate": 0.071,
            "coupon_discount_pct": 0.0,
        }
        m01_mc = gw.call_tool("m01_evaluate_pricing_matrix", {**MOMCOZY_CTX, **pricing_30pct})
        m01_na = gw.call_tool("m01_evaluate_pricing_matrix", {**NORDIC_CTX, **pricing_30pct})
        self.assertEqual(m01_mc["cm3_floor_pct"], 28.0)
        self.assertAlmostEqual(m01_mc["main_cm3_pct"], 30.0, places=2)
        self.assertTrue(m01_mc["passed"])
        self.assertEqual(m01_mc["status"], "OK")

        self.assertEqual(m01_na["cm3_floor_pct"], 32.0)
        self.assertAlmostEqual(m01_na["main_cm3_pct"], 30.0, places=2)
        self.assertFalse(m01_na["passed"])
        self.assertEqual(m01_na["status"], "FLOOR_BREACH")
        self.assertIn("CM3_FLOOR_BREACH", m01_na["block_codes"])

        # 2) m05: exact 30.0% CM3 campaign -> OK on momcozy, FLOOR_ALERT on nordic
        campaign_30pct = [
            {
                "campaign_id": "CMP-30PCT-01",
                "channel": "Meta",
                "campaign_name": "30pct CM3 Probe",
                "sku": "SKU-CM3-30",
                "spend_7d_usd": 1200.0,
                "platform_roas": 3.5,
                "real_net_margin_ratio": 0.30,
                "inventory_days": 45.0,
                "stock_units": 500,
            }
        ]
        m05_mc = gw.call_tool("m05_evaluate_ad_and_funnel_health", {**MOMCOZY_CTX, "campaigns": campaign_30pct})
        m05_na = gw.call_tool("m05_evaluate_ad_and_funnel_health", {**NORDIC_CTX, "campaigns": campaign_30pct})
        self.assertEqual(m05_mc["cm3_floor_pct"], 28.0)
        self.assertTrue(m05_mc["all_above_floor"])
        self.assertEqual(m05_mc["status"], "OK")

        self.assertEqual(m05_na["cm3_floor_pct"], 32.0)
        self.assertFalse(m05_na["all_above_floor"])
        self.assertEqual(m05_na["below_floor_count"], 1)
        self.assertEqual(m05_na["status"], "FLOOR_ALERT")

        # 3) m07: exact 30.0% CM3 waterfall -> passes momcozy (28.0%), flags nordic (32.0%)
        waterfall_30pct = {
            "net_revenue": 1000.0,
            "cogs": 400.0,
            "fulfillment_and_packaging_cost": 150.0,
            "payment_fee_cost": 50.0,
            "ad_spend_total": 100.0,
        }
        m07_mc = gw.call_tool("m07_evaluate_cm_waterfall_and_reconcile", {**MOMCOZY_CTX, **waterfall_30pct})
        m07_na = gw.call_tool("m07_evaluate_cm_waterfall_and_reconcile", {**NORDIC_CTX, **waterfall_30pct})
        self.assertEqual(m07_mc["cm3_floor_pct"], 28.0)
        self.assertAlmostEqual(m07_mc["cm3_pct"], 30.0, places=2)
        self.assertTrue(m07_mc["is_above_floor"])

        self.assertEqual(m07_na["cm3_floor_pct"], 32.0)
        self.assertAlmostEqual(m07_na["cm3_pct"], 30.0, places=2)
        self.assertFalse(m07_na["is_above_floor"])
        self.assertIn("CM3_FLOOR_BREACH", m07_na["block_codes"])

        # 4) m03: vertical-specific certifications (FDA/CPC vs UL/FCC) + zero cross-brand copy leaks
        m03_mc = gw.call_tool("m03_audit_catalog_compliance", dict(MOMCOZY_CTX))
        m03_na = gw.call_tool("m03_audit_catalog_compliance", dict(NORDIC_CTX))
        self.assertIn("FDA", m03_mc["required_certs_by_market"]["US"])
        self.assertIn("UL", m03_na["required_certs_by_market"]["US"])
        self.assertNotIn("FDA", m03_na["required_certs_by_market"]["US"])

        m03_na_missing_ul = gw.call_tool(
            "m03_audit_catalog_compliance",
            {
                **NORDIC_CTX,
                "sku": "SKU-NA-TEST-01",
                "title": "NordicAir Bedroom Purifier",
                "description": "Low noise HEPA-13 bedroom unit.",
                "target_markets": ["US"],
                "certifications": [
                    {
                        "cert_type": "FDA",
                        "certificate_id": "FDA-WRONG-01",
                        "market": "US",
                        "expires_at": "2027-06-01T00:00:00+00:00",
                    }
                ],
            },
        )
        self.assertFalse(m03_na_missing_ul["passed"])
        self.assertEqual(m03_na_missing_ul["status"], "BLOCKED")

        # Assert 0 cross-brand copy leaks in all NordicAir responses
        cockpit_na = gw.call_tool(
            "get_cockpit_overview",
            {"tenant_id": NORDIC_CTX["tenant_id"], "store_id": NORDIC_CTX["store_id"]},
        )
        for label, payload in (
            ("m01", m01_na),
            ("m03", m03_na),
            ("m05", m05_na),
            ("m07", m07_na),
            ("cockpit", cockpit_na),
        ):
            serialized = json.dumps(payload, ensure_ascii=False)
            match = NORDIC_LEAK_RE.search(serialized)
            self.assertIsNone(match, f"Cross-brand leak in nordic {label}: {match.group(0) if match else ''}")

        # 5) Mixed / missing / unregistered isolation contexts must raise McpIsolationError
        bad_contexts = [
            # Mixed tenant + store
            ("m03_audit_catalog_compliance", {"tenant_id": "tnt_momcozy", "store_id": "str_nordic_us", "brand_id": "momcozy-demo"}),
            # Mixed brand_id
            ("m07_evaluate_cm_waterfall_and_reconcile", {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us", "brand_id": "nordic-home-demo"}),
            # Nordic tenant + Momcozy store
            ("m05_evaluate_ad_and_funnel_health", {"tenant_id": "tnt_nordic_home", "store_id": "str_momcozy_us", "brand_id": "nordic-home-demo"}),
            # Modular tool missing brand_id
            ("m01_evaluate_pricing_matrix", {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us"}),
            ("m03_audit_catalog_compliance", {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us", "brand_id": "   "}),
            # Legacy tool with mixed tenant/store or blank brand_id or unregistered tenant/store
            ("get_cockpit_overview", {"tenant_id": "tnt_momcozy", "store_id": "str_nordic_us"}),
            ("get_cockpit_overview", {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us", "brand_id": ""}),
            ("get_cockpit_overview", {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us", "brand_id": "nordic-home-demo"}),
            ("get_cockpit_overview", {"tenant_id": "tnt_unregistered", "store_id": "str_unregistered"}),
        ]
        for tool_name, bad_args in bad_contexts:
            with self.subTest(tool=tool_name, bad_args=bad_args):
                with self.assertRaises(McpIsolationError):
                    gw.call_tool(tool_name, bad_args)

        iso_events = [e for e in gw.audit_events if e.outcome == "BLOCKED_ISOLATION"]
        self.assertGreaterEqual(len(iso_events), len(bad_contexts))

    def test_forbidden_blacklist_and_direct_write_penetration(self) -> None:
        gw = NarrowMcpGateway()
        expected_eight = frozenset(
            {
                "delete_product",
                "publish_product",
                "create_refund",
                "modify_payment_gateway",
                "publish_theme",
                "update_ledger",
                "write_orders",
                "bulk_delete_variants",
            }
        )
        self.assertEqual(FORBIDDEN_MCP_TOOLS, expected_eight)
        self.assertTrue(issubclass(McpForbiddenToolError, SecurityPolicyError))

        for bad_tool in sorted(expected_eight):
            with self.subTest(forbidden=bad_tool):
                with self.assertRaises(SecurityPolicyError):
                    gw.call_tool(bad_tool, dict(MOMCOZY_CTX))
                with self.assertRaises(McpForbiddenToolError):
                    gw.register_tool(bad_tool)
                with self.assertRaises(SecurityPolicyError):
                    gw.register_module_spec(
                        {
                            "module_id": "m03",
                            "mcp_tools": [{"tool_name": bad_tool, "mode": "READ"}],
                        }
                    )

        # DIRECT_WRITE and arbitrary invalid execution modes blocked on both register_tool & register_module_spec
        for bad_mode in ("DIRECT_WRITE", "WRITE", "ADMIN", ""):
            with self.subTest(bad_mode=bad_mode):
                with self.assertRaises(SecurityPolicyError):
                    gw.register_tool("get_cockpit_overview", mode=bad_mode)
                with self.assertRaises(SecurityPolicyError):
                    gw.register_module_spec(
                        {
                            "module_id": "m03",
                            "mcp_tools": [{"tool_name": "m03_custom_tool", "mode": bad_mode}],
                        }
                    )

        # Attempting status="ACTIVE" on draft product proposal raises SecurityPolicyError + audits BLOCKED_FORBIDDEN
        with self.assertRaises(SecurityPolicyError):
            gw.call_tool(
                "propose_draft_product",
                {**MOMCOZY_CTX, "sku": "SKU-MC-S12P", "overrides": {"status": "ACTIVE"}},
            )

        blocked_forbidden = [e for e in gw.audit_events if e.outcome == "BLOCKED_FORBIDDEN"]
        self.assertGreaterEqual(len(blocked_forbidden), len(expected_eight) * 3 + 9)

    def test_cli_healthcheck_and_selective_list_tools_json(self) -> None:
        env = _pythonpath_env()
        reg = get_default_module_registry()
        all_reg_tools = reg.list_tools()
        reg_read_count = sum(1 for t in all_reg_tools if t.mode == "READ")
        reg_propose_count = sum(1 for t in all_reg_tools if t.mode == "PROPOSE")
        m03_m05_count = len(reg.list_tools(module_ids=("m03", "m05")))

        hc = subprocess.run(
            [sys.executable, "-m", "mcp_gateway", "--healthcheck"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(hc.returncode, 0, f"healthcheck failed: {hc.stderr}\n{hc.stdout}")
        hc_json = json.loads(hc.stdout)
        self.assertTrue(hc_json["ok"])
        self.assertEqual(hc_json["status"], "HEALTHY")
        self.assertEqual(hc_json["total_modules"], 14)
        self.assertEqual(hc_json["total_tools"], len(all_reg_tools))
        self.assertGreaterEqual(hc_json["total_tools"], 31)
        self.assertEqual(hc_json["read_tool_count"], reg_read_count)
        self.assertEqual(hc_json["propose_tool_count"], reg_propose_count)
        self.assertEqual(hc_json["forbidden_tool_count"], 8)
        self.assertEqual(hc_json["forbidden_tools_exposed"], 0)

        sel = subprocess.run(
            [sys.executable, "-m", "mcp_gateway", "--modules", "m03,m05", "--list-tools-json"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(sel.returncode, 0, f"list-tools-json failed: {sel.stderr}\n{sel.stdout}")
        sel_json = json.loads(sel.stdout)
        self.assertTrue(sel_json["ok"])
        self.assertEqual(sel_json["mounted_modules"], ["m03", "m05"])
        self.assertEqual(sel_json["tool_count"], m03_m05_count)
        self.assertGreaterEqual(sel_json["tool_count"], 5)
        self.assertNotIn("m07_evaluate_cm_waterfall_and_reconcile", sel_json["tool_names"])

        bad = subprocess.run(
            [sys.executable, "-m", "mcp_gateway", "--modules", "m99", "--list-tools-json"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(bad.returncode, 0)

    def test_ast_zero_mcp_imports_in_core_packages_and_gateway_hygiene(self) -> None:
        offenders: list[str] = []
        for rel_dir in ("packages/control-plane", "packages/operators", "packages/modules"):
            root = REPO_ROOT / rel_dir
            self.assertTrue(root.is_dir(), f"Missing core package directory: {root}")
            for py_file in sorted(root.rglob("*.py")):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            if top in ("mcp", "mcp_gateway"):
                                offenders.append(f"{py_file.relative_to(REPO_ROOT)}:import {alias.name}")
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        top = node.module.split(".")[0]
                        if top in ("mcp", "mcp_gateway"):
                            offenders.append(f"{py_file.relative_to(REPO_ROOT)}:from {node.module}")
        self.assertEqual(offenders, [], f"Forbidden MCP imports found: {offenders}")

        # Verify packages/mcp-gateway has zero key-extension literal hits
        gw_root = REPO_ROOT / "packages" / "mcp-gateway"
        key_hits: list[str] = []
        for file_path in sorted(gw_root.rglob("*")):
            if not file_path.is_file() or "__pycache__" in file_path.parts:
                continue
            text = file_path.read_text(encoding="utf-8")
            if KEY_EXT_RE.search(text):
                key_hits.append(str(file_path.relative_to(REPO_ROOT)))
        self.assertEqual(key_hits, [], f"Unexpected key-extension literal in mcp-gateway: {key_hits}")


if __name__ == "__main__":
    unittest.main()
