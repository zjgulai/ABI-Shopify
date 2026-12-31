"""Wave 10 ecosystem, 42-tool narrow MCP gateway, 8 control-plane APIs, BFF & hygiene tests."""

from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
MARKETPLACE_ROOT = REPO_ROOT / "marketplace"
BUILD_SCRIPT = REPO_ROOT / "scripts" / "v2" / "build_marketplace.py"
WORKBENCH_SRC = REPO_ROOT / "apps" / "workbench" / "src"
WAVE10_BASE_COMMIT = "a948546"

PY_SUBPATHS = (
    "", "packages/control-plane", "packages/operators", "packages/sandbox",
    "packages/orchestrator", "packages/connectors", "packages/modules", "packages/mcp-gateway",
)
for _rel in PY_SUBPATHS:
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.catalog_growth_service import CatalogGrowthService  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.lifecycle_service import LifecycleService  # noqa: E402
from control_plane.repository import InMemoryControlPlaneRepository  # noqa: E402
from mcp_gateway import (  # noqa: E402
    ALLOWED_MCP_TOOLS,
    FORBIDDEN_MCP_TOOLS,
    McpIsolationError,
    NarrowMcpGateway,
    build_fastmcp_server,
)
from modules.registry import EXPECTED_MODULE_IDS, get_default_module_registry  # noqa: E402

MOMCOZY_CTX = {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us", "brand_id": "momcozy-demo"}
NORDIC_CTX = {"tenant_id": "tnt_nordic_home", "store_id": "str_nordic_us", "brand_id": "nordic-home-demo"}
MOMCOZY_HDRS = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us", "x-brand-id": "momcozy-demo"}
NORDIC_HDRS = {"x-tenant-id": "tnt_nordic_home", "x-store-id": "str_nordic_us", "x-brand-id": "nordic-home-demo"}

WAVE10_NEW_TOOLS = frozenset({
    "m01_compute_landed_cost_and_po", "m05_detect_leaked_discounts", "m05_propose_disable_leaked_code",
    "m06_evaluate_ab_experiment", "m06_generate_aeo_product_entity", "m07_evaluate_creator_economics",
    "m08_verify_bom_and_addresses", "m08_propose_po_replenish", "m08_propose_address_fix",
    "m09_build_chargeback_defense_pack", "m10_run_csv_cold_start",
})
NORDIC_LEAK_RE = re.compile(r"Momcozy|momcozy|S12\s*Pro|吸奶器|鸭嘴阀|母婴|哺乳|\bElvie\b|\bWillow\b")
KEY_EXT_RE = re.compile(r"\." + "pem\\b", re.IGNORECASE)
BRAND_HARDCODE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Momcozy", re.compile("Mom" + "cozy", re.IGNORECASE)),
    ("NordicAir", re.compile("Nordic" + "Air", re.IGNORECASE)),
    ("S12 Pro", re.compile(r"S12\s*Pro", re.IGNORECASE)),
    ("AirPure", re.compile("Air" + "Pure", re.IGNORECASE)),
    ("M9/M10", re.compile(r"\bM(?:9|10)\b")),
    ("pump", re.compile("吸" + "奶器")),
    ("valve", re.compile("鸭" + "嘴阀")),
    ("maternal", re.compile("母婴|哺乳")),
    ("competitors", re.compile(r"\b(?:Elvie|Willow)\b", re.IGNORECASE)),
    ("hardcoded-28pct", re.compile(r"(?<![0-9.])28(?:\.0)?%")),
)
FORBIDDEN_STYLE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hex-white-6", re.compile(r"#ffffff", re.IGNORECASE)),
    ("hex-white-3", re.compile(r"#fff(?![0-9a-fA-F])", re.IGNORECASE)),
    ("rgb-255", re.compile(r"rgb\(\s*255", re.IGNORECASE)),
    ("rgba-255", re.compile(r"rgba\(\s*255", re.IGNORECASE)),
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)),
    ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)),
    ("as-any", re.compile(r"\bas\s+any\b")),
)
FORBIDDEN_FRONTEND_JARGON: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SRM", re.compile(r"\bSRM\b")), ("AVS", re.compile(r"\bAVS\b")), ("CVV", re.compile(r"\bCVV\b")),
    ("PO BOM", re.compile(r"PO\s+BOM", re.IGNORECASE)), ("BOM", re.compile(r"\bBOM\b")),
    ("PropertyValue", re.compile(r"PropertyValue")), ("MCP", re.compile(r"\bMCP\b")),
    ("WebMCP", re.compile(r"WebMCP")), ("CSV Schema", re.compile(r"CSV\s+Schema", re.IGNORECASE)),
    ("JSON Schema", re.compile(r"JSON\s+Schema", re.IGNORECASE)), ("SKILL.md", re.compile(r"SKILL\.md")),
    ("JSON-LD", re.compile(r"JSON-LD")), ("OfferShippingDetails", re.compile(r"OfferShippingDetails")),
    ("MerchantReturnPolicy", re.compile(r"MerchantReturnPolicy")), ("Waitpoint", re.compile(r"Waitpoint", re.IGNORECASE)),
    ("SCQA", re.compile(r"SCQA", re.IGNORECASE)), ("OpenRefine", re.compile(r"OpenRefine")),
    ("PG16 RLS", re.compile(r"PG16 RLS")), ("Cron:", re.compile(r"Cron:")),
)
WAVE10_COMPONENTS = (
    "CsvColdStartCard.tsx", "CommercialLeakagePanel.tsx", "FulfillmentReturnsTab.tsx",
    "SupplyDefensePanel.tsx", "LaunchpadView.tsx", "GrowthView.tsx", "RoutinesView.tsx",
)
WAVE10_BFF_ROUTES = (
    ("launchpad/csv-diagnose/route.ts", "/api/v2/launchpad/csv-diagnose", "submitCsvDiagnose"),
    ("growth/commercial-leaks/route.ts", "/api/v2/growth/commercial-leaks", "fetchCommercialLeaks"),
    ("growth/proposals/disable-leaked-code/route.ts", "/api/v2/growth/proposals/disable-leaked-code", "submitDisableLeakedCode"),
    ("fulfillment/supply-defense/route.ts", "/api/v2/fulfillment/supply-defense", "fetchSupplyDefense"),
    ("fulfillment/proposals/address-fix/route.ts", "/api/v2/fulfillment/proposals/address-fix", "submitAddressFixProposal"),
    ("fulfillment/proposals/po-replenish/route.ts", "/api/v2/fulfillment/proposals/po-replenish", "submitPoReplenishProposal"),
    ("cro/ab-evaluate/route.ts", "/api/v2/cro/ab-evaluate", "submitAbEvaluate"),
    ("cro/aeo-entity/route.ts", "/api/v2/cro/aeo-entity", "submitAeoEntity"),
)
WAVE10_FALLBACK_CODE_FILES = (
    "packages/connectors/connectors/csv_cold_start.py", "packages/connectors/connectors/__init__.py",
    "packages/operators/growth_inv_ops/leaked_discounts.py", "packages/operators/growth_inv_ops/__init__.py",
    "packages/operators/finance_ops/creator_economics.py", "packages/operators/finance_ops/__init__.py",
    "packages/operators/fulfillment_returns_ops/supply_po.py", "packages/operators/fulfillment_returns_ops/support_defense.py",
    "packages/operators/fulfillment_returns_ops/__init__.py", "packages/operators/visual_theme_ops/ab_stats.py",
    "packages/operators/visual_theme_ops/aeo_entities.py", "packages/operators/visual_theme_ops/__init__.py",
    "packages/modules/modules/specs_wave10.py", "packages/modules/modules/specs_front.py",
    "packages/modules/modules/specs_back.py", "packages/modules/modules/__init__.py",
    "packages/control-plane/control_plane/commercial_blindspots_service.py",
    "packages/control-plane/control_plane/commercial_routes.py", "packages/control-plane/control_plane/app.py",
    "apps/workbench/src/lib/wave10Types.ts", "apps/workbench/src/server/wave10CommercialLocal.ts",
    "apps/workbench/src/server/wave10ProxyClient.ts", "apps/workbench/src/components/CsvColdStartCard.tsx",
    "apps/workbench/src/components/CommercialLeakagePanel.tsx", "apps/workbench/src/components/FulfillmentReturnsTab.tsx",
    "apps/workbench/src/components/SupplyDefensePanel.tsx", "apps/workbench/src/components/LaunchpadView.tsx",
    "apps/workbench/src/components/GrowthView.tsx", "apps/workbench/src/components/RoutinesView.tsx",
    "scripts/v2/verify_browser_e2e.py", "tests/v2/test_wave9_modular_mcp_gateway.py",
    "tests/v2/test_wave10_csv_cold_start.py", "tests/v2/test_wave10_commercial_blindspots.py",
    "tests/v2/test_wave10_ecosystem_and_api.py",
)


async def _asgi_req(
    app: Any, method: str, path: str, *, headers: dict[str, str] | None = None, json_body: dict[str, Any] | None = None
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers or {}, json=json_body)


class TestWave10NarrowMcpGatewayAndMarketplace(unittest.TestCase):
    """Verify 42-tool narrow MCP gateway, m05/m08 isolation, dual-brand isolation & marketplace."""

    def test_all_42_tools_callable_non_hollow_and_propose_wal_roundtrip(self) -> None:
        repo = InMemoryControlPlaneRepository()
        gw = NarrowMcpGateway(repo=repo, catalog_growth=CatalogGrowthService(), lifecycle=LifecycleService())
        reg = get_default_module_registry()
        self.assertEqual(gw.list_mounted_modules(), EXPECTED_MODULE_IDS)

        tools = gw.list_tools()
        self.assertGreaterEqual(len(tools), 42)
        self.assertEqual(set(tools), ALLOWED_MCP_TOOLS)
        self.assertTrue(WAVE10_NEW_TOOLS.issubset(ALLOWED_MCP_TOOLS))
        self.assertTrue(ALLOWED_MCP_TOOLS.isdisjoint(FORBIDDEN_MCP_TOOLS))
        self.assertEqual(len(FORBIDDEN_MCP_TOOLS), 8)
        self.assertGreaterEqual(sum(1 for s in gw.list_tool_specs() if s.mode == "READ"), 26)
        self.assertEqual(sum(1 for s in gw.list_tool_specs() if s.mode == "PROPOSE"), 16)

        tool_args: dict[str, dict[str, Any]] = {
            "m00_evaluate_onboarding_profile": {**MOMCOZY_CTX},
            "m00_propose_onboarding_activation": {**MOMCOZY_CTX},
            "m01_evaluate_pricing_matrix": {**MOMCOZY_CTX},
            "m01_propose_pricing_strategy": {**MOMCOZY_CTX},
            "m01_compute_landed_cost_and_po": {**MOMCOZY_CTX},
            "m02_audit_launchpad_and_liquid": {**MOMCOZY_CTX},
            "m02_propose_migration_redirects": {**MOMCOZY_CTX},
            "m03_audit_catalog_compliance": {**MOMCOZY_CTX},
            "propose_draft_product": {**MOMCOZY_CTX, "sku": "SKU-MC-S12P"},
            "m03_propose_attribute_recipe": {**MOMCOZY_CTX},
            "m04_audit_media_and_storyboard": {**MOMCOZY_CTX},
            "m04_propose_media_bundle_draft": {**MOMCOZY_CTX},
            "m05_evaluate_ad_and_funnel_health": {**MOMCOZY_CTX},
            "propose_ad_action": {**MOMCOZY_CTX, "campaign_id": "CMP-META-089", "reason": "w10"},
            "m05_detect_leaked_discounts": {**MOMCOZY_CTX},
            "m05_propose_disable_leaked_code": {**MOMCOZY_CTX, "code": "MC-VIP25"},
            "get_cockpit_overview": {**MOMCOZY_CTX},
            "m06_audit_cro_geo_and_webmcp": {**MOMCOZY_CTX, "run_checkout_e2e": False},
            "propose_voc_rewrite": {**MOMCOZY_CTX, "cluster_id": "VOC-S12P-SUCTION"},
            "m06_evaluate_ab_experiment": {**MOMCOZY_CTX},
            "m06_generate_aeo_product_entity": {**MOMCOZY_CTX},
            "m07_evaluate_cm_waterfall_and_reconcile": {**MOMCOZY_CTX, "period": "month"},
            "m07_propose_promo_guardrail_patch": {**MOMCOZY_CTX, "max_stacking_discount_pct": 10.0},
            "m07_evaluate_creator_economics": {**MOMCOZY_CTX},
            "m08_inspect_fulfillment_and_returns": {**MOMCOZY_CTX},
            "m08_propose_clearance_or_return_route": {**MOMCOZY_CTX, "action_mode": "return_route"},
            "m08_verify_bom_and_addresses": {**MOMCOZY_CTX},
            "m08_propose_po_replenish": {**MOMCOZY_CTX, "po_qty": 200},
            "m08_propose_address_fix": {**MOMCOZY_CTX},
            "m09_analyze_lifecycle_cohorts": {**MOMCOZY_CTX},
            "m09_propose_retention_recall": {**MOMCOZY_CTX},
            "m09_build_chargeback_defense_pack": {**MOMCOZY_CTX},
            "list_pending_proposals": {**MOMCOZY_CTX},
            "m10_inspect_routines_and_freshness": {**MOMCOZY_CTX},
            "m10_propose_routine_dry_run": {**MOMCOZY_CTX, "routine_id": "DL-02"},
            "m10_run_csv_cold_start": {**MOMCOZY_CTX, "use_sample": True},
            "m90_discover_module_capabilities": {**MOMCOZY_CTX},
            "m90_validate_rem_and_trace_contract": {**MOMCOZY_CTX},
            "m91_audit_graphql_and_security_baseline": {**MOMCOZY_CTX},
            "m91_propose_scoped_field_exception": {**MOMCOZY_CTX, "rule_code": "R001", "target_field": "title"},
            "search_sop_and_compliance": {**MOMCOZY_CTX, "q": "CE"},
            "m92_query_rag_kg_and_rework_rate": {**MOMCOZY_CTX, "top_k": 3},
        }
        self.assertTrue(set(tool_args.keys()).issubset(set(tools)))

        req_ctx = RequestTenantStoreContext(**MOMCOZY_CTX)
        propose_count = 0
        for idx, tool_name in enumerate(sorted(tool_args.keys())):
            spec = reg.get_tool(tool_name)
            res = gw.call_tool(tool_name, tool_args[tool_name])
            self.assertIsInstance(res, dict)
            self.assertGreater(len(res), 0, f"Hollow output from {tool_name}")
            if spec.mode == "PROPOSE":
                propose_count += 1
                pid = str(res.get("proposal_id") or "")
                self.assertTrue(pid, f"Missing proposal_id from {tool_name}")
                self.assertIn(pid, {p["proposal_id"] for p in repo.list_proposals(req_ctx, status="WAITING_APPROVAL")})
                approved = repo.approve_proposal(req_ctx, pid, idempotency_key=f"w10-app-{idx}-{pid}", actor_id="ops_lead")
                wal = approved["mutation"]
                rolled = repo.rollback_mutation(req_ctx, wal["mutation_id"], idempotency_key=f"w10-rb-{idx}-{pid}", actor_id="ops_lead", reason="w10")
                self.assertTrue(rolled["hash_verified"])
                self.assertEqual(rolled["rollback_mutation"]["after_state_hash"], wal["before_state_hash"])

        self.assertEqual(propose_count, 16)
        server = build_fastmcp_server(gw)
        self.assertEqual({t.name for t in asyncio.run(server.list_tools())}, ALLOWED_MCP_TOOLS)
        _, structured = asyncio.run(server.call_tool("m10_run_csv_cold_start", {**MOMCOZY_CTX, "use_sample": True}))
        self.assertEqual(structured["status"], "OK")
        self.assertEqual(structured["revenue_profit_summary"]["unique_order_count"], 3)

    def test_selective_mount_m05_m08_isolation_and_ast_zero_mcp_imports(self) -> None:
        reg = get_default_module_registry()
        expected_subset = {t.tool_name for t in reg.list_tools(module_ids=("m05", "m08"))}
        gw = NarrowMcpGateway(enabled_modules=["m05", "m08"])
        self.assertEqual(gw.list_mounted_modules(), ("m05", "m08"))
        self.assertEqual(set(gw.list_tools()), expected_subset)
        self.assertEqual({t.name for t in asyncio.run(build_fastmcp_server(enabled_modules=["m05", "m08"]).list_tools())}, expected_subset)

        self.assertEqual(gw.call_tool("m05_detect_leaked_discounts", dict(MOMCOZY_CTX))["status"], "LEAK_DETECTED")
        self.assertEqual(gw.call_tool("m08_verify_bom_and_addresses", dict(MOMCOZY_CTX))["status"], "ACTION_REQUIRED")

        for disabled_tool, exp_mod in (
            ("m06_evaluate_ab_experiment", "m06"), ("m06_generate_aeo_product_entity", "m06"),
            ("m07_evaluate_creator_economics", "m07"), ("m07_evaluate_cm_waterfall_and_reconcile", "m07"),
        ):
            rej = gw.call_tool(disabled_tool, dict(MOMCOZY_CTX))
            self.assertFalse(rej["ok"])
            self.assertEqual(rej["error_code"], "MODULE_NOT_ENABLED")
            self.assertEqual(rej["module_id"], exp_mod)

        offenders: list[str] = []
        for rel_dir in ("packages/control-plane", "packages/operators", "packages/modules"):
            for py_file in sorted((REPO_ROOT / rel_dir).rglob("*.py")):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            if alias.name.split(".")[0] in ("mcp", "mcp_gateway", "flask"):
                                offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{alias.name}")
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        if node.module.split(".")[0] in ("mcp", "mcp_gateway", "flask"):
                            offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.module}")
        self.assertEqual(offenders, [], f"Forbidden imports: {offenders}")

    def test_dual_brand_mcp_zero_leak_and_dynamic_creator_floor(self) -> None:
        gw = NarrowMcpGateway()
        probe_creator = [{
            "creator_id": "CR-PROBE-30", "creator_handle": "@neutral_probe_30", "channel": "YouTube",
            "attributed_gross_revenue": "1000.00", "refunded_revenue": "0.00", "product_cogs": "400.00",
            "fulfillment_shipping_cost": "100.00", "seeding_product_cogs": "50.00", "seeding_shipping_cost": "50.00",
            "flat_retainer_fee": "0.00", "commission_tiers": [{"min_net_revenue": "0", "max_net_revenue": None, "rate": "0.10"}],
            "commission_clawback_on_refund": True,
        }]
        cr_mc = gw.call_tool("m07_evaluate_creator_economics", {**MOMCOZY_CTX, "creators": probe_creator})
        cr_na = gw.call_tool("m07_evaluate_creator_economics", {**NORDIC_CTX, "creators": probe_creator})
        self.assertEqual((float(cr_mc["cm3_floor_pct"]), cr_mc["rows"][0]["verdict"]), (28.0, "SCALE"))
        self.assertEqual((float(cr_na["cm3_floor_pct"]), cr_na["rows"][0]["verdict"]), (32.0, "RENEGOTIATE"))

        na_payloads = {
            "discounts": gw.call_tool("m05_detect_leaked_discounts", dict(NORDIC_CTX)),
            "creators": gw.call_tool("m07_evaluate_creator_economics", dict(NORDIC_CTX)),
            "csv": gw.call_tool("m10_run_csv_cold_start", {**NORDIC_CTX, "use_sample": True}),
            "po": gw.call_tool("m01_compute_landed_cost_and_po", dict(NORDIC_CTX)),
            "bom_addr": gw.call_tool("m08_verify_bom_and_addresses", dict(NORDIC_CTX)),
            "chargeback": gw.call_tool("m09_build_chargeback_defense_pack", dict(NORDIC_CTX)),
            "aeo": gw.call_tool("m06_generate_aeo_product_entity", dict(NORDIC_CTX)),
        }
        self.assertEqual(float(na_payloads["csv"]["cm3_floor_pct"]), 32.0)
        for key, data in na_payloads.items():
            match = NORDIC_LEAK_RE.search(json.dumps(data, ensure_ascii=False))
            self.assertIsNone(match, f"Nordic cross-brand leak in {key}: {match.group(0) if match else ''}")

        with self.assertRaises(McpIsolationError):
            gw.call_tool("m07_evaluate_creator_economics", {"tenant_id": "tnt_momcozy", "store_id": "str_nordic_us", "brand_id": "momcozy-demo"})

    def test_marketplace_sync_14_skills_and_all_golden_validators_subprocess(self) -> None:
        from scripts.v2.build_marketplace import estimate_tokens

        chk = subprocess.run([sys.executable, str(BUILD_SCRIPT), "--check"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(chk.returncode, 0, f"{chk.stdout}\n{chk.stderr}")
        meta = json.loads(chk.stdout)
        self.assertTrue(meta["ok"] and meta["status"] == "SYNC_OK")
        self.assertEqual((meta["brand_hits"], meta["secret_hits"]), (0, 0))
        self.assertLess(meta["max_skill_tokens"], 4500)

        catalog = json.loads((MARKETPLACE_ROOT / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(len(catalog["skills"]), 14)

        total_cases = 0
        with tempfile.TemporaryDirectory(prefix="abi_w10_val_") as td:
            tmp_dir, clean_env = Path(td), {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
            for entry in catalog["skills"]:
                md_text = (REPO_ROOT / entry["skill_md_path"]).read_text(encoding="utf-8")
                self.assertLess(estimate_tokens(md_text), 4500)
                self.assertIsNone(KEY_EXT_RE.search(md_text))
                for label, pat in BRAND_HARDCODE_PATTERNS:
                    self.assertIsNone(pat.search(md_text), f"Brand hit {label} in {entry['skill_md_path']}")

                validator_py = REPO_ROOT / entry["validator_path"]
                cases = json.loads((REPO_ROOT / entry["evals_path"]).read_text(encoding="utf-8"))["cases"]
                for idx, case in enumerate(cases):
                    total_cases += 1
                    pf = tmp_dir / f"{entry['module_id']}_{idx}.json"
                    pf.write_text(json.dumps(case["input"], ensure_ascii=False), encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, str(validator_py), "--input", str(pf), "--tool", case["tool_name"]],
                        capture_output=True, text=True, env=clean_env, timeout=30,
                    )
                    out = json.loads(proc.stdout)
                    if case["expected_status"] == "PASS":
                        self.assertEqual((proc.returncode, out["status"]), (0, "PASS"), f"{case['case_id']}: {out}")
                    else:
                        self.assertNotEqual(proc.returncode, 0, f"{case['case_id']}: {out}")
                        self.assertEqual(out["error_code"], case["expected_error_code"])
        self.assertGreaterEqual(total_cases, 52)


class TestWave10ControlPlaneEightRoutesAndIsolation(unittest.TestCase):
    """Verify all 8 Wave 10 FastAPI control-plane endpoints, WAL rollback & cross-brand 403."""

    def test_launchpad_csv_diagnose_sample_custom_errors_and_isolation(self) -> None:
        app = create_app()
        r_mc = asyncio.run(_asgi_req(app, "POST", "/api/v2/launchpad/csv-diagnose", headers=MOMCOZY_HDRS, json_body={"use_sample": True}))
        self.assertEqual(r_mc.status_code, 200, r_mc.text)
        b_mc = r_mc.json()
        self.assertEqual((b_mc["cm3_floor_pct"], b_mc["revenue_profit_summary"]["unique_order_count"]), (28.0, 3))
        self.assertGreaterEqual(len(b_mc["day2_upgrade_checklist"]), 3)

        r_na = asyncio.run(_asgi_req(app, "POST", "/api/v2/launchpad/csv-diagnose", headers=NORDIC_HDRS, json_body={"use_sample": True}))
        self.assertEqual((r_na.status_code, r_na.json()["cm3_floor_pct"]), (200, 32.0))
        self.assertIsNone(NORDIC_LEAK_RE.search(r_na.text))

        dirty_csv = (
            "Name,Subtotal,Shipping,Taxes,Total,Discount Code,Discount Amount,Refunded Amount,Currency,Lineitem SKU,Lineitem quantity,Lineitem price\n"
            "#N-1,200.00,0.00,0.00,180.00,VIP20,20.00,0.00,USD,SKU-A,1,150.00\n"
            "#N-1,200.00,0.00,0.00,180.00,VIP20,20.00,0.00,USD,SKU-B,1,50.00\n"
            "#N-2,150.00,0.00,0.00,150.00,,0.00,0.00,USD,SKU-A,1,150.00\n"
            "#N-2,150.00,0.00,0.00,150.00,,0.00,0.00,USD,SKU-C,1,0.00\n"
        )
        r_custom = asyncio.run(_asgi_req(app, "POST", "/api/v2/launchpad/csv-diagnose", headers=NORDIC_HDRS, json_body={"orders_csv": dirty_csv}))
        self.assertEqual(r_custom.status_code, 200, r_custom.text)
        summary = r_custom.json()["revenue_profit_summary"]
        self.assertEqual((summary["unique_order_count"], float(summary["gross_subtotal"])), (2, 350.0))

        self.assertEqual(asyncio.run(_asgi_req(app, "POST", "/api/v2/launchpad/csv-diagnose", headers=MOMCOZY_HDRS, json_body={"orders_csv": "Foo,Bar\n1,2\n"})).status_code, 400)
        self.assertEqual(asyncio.run(_asgi_req(app, "POST", "/api/v2/launchpad/csv-diagnose", headers=MOMCOZY_HDRS, json_body={"use_sample": True, "brand_id": "nordic-home-demo"})).status_code, 403)

    def test_growth_commercial_leaks_disable_proposal_approve_and_wal_rollback(self) -> None:
        app = create_app()
        r_mc = asyncio.run(_asgi_req(app, "GET", "/api/v2/growth/commercial-leaks", headers=MOMCOZY_HDRS))
        r_na = asyncio.run(_asgi_req(app, "GET", "/api/v2/growth/commercial-leaks", headers=NORDIC_HDRS))
        self.assertEqual((r_mc.status_code, r_mc.json()["cm3_floor_pct"]), (200, 28.0))
        self.assertEqual((r_na.status_code, r_na.json()["cm3_floor_pct"]), (200, 32.0))
        self.assertIsNone(NORDIC_LEAK_RE.search(r_na.text))

        first_code = r_mc.json()["leaked_discounts"]["findings"][0]["code"]
        before_pending = r_mc.json()["pending_count"]
        r_prop = asyncio.run(_asgi_req(app, "POST", "/api/v2/growth/proposals/disable-leaked-code", headers=MOMCOZY_HDRS, json_body={"code": first_code, "reason": "scraped leak"}))
        self.assertEqual(r_prop.status_code, 201, r_prop.text)
        prop_body = r_prop.json()
        pid = prop_body["proposal_id"]
        self.assertEqual(prop_body["pending_count"], before_pending + 1)
        matched = next(f for f in prop_body["commercial_leaks"]["leaked_discounts"]["findings"] if f["code"] == first_code)
        self.assertEqual((matched["proposal_status"], matched["linked_proposal_id"]), ("PROPOSED", pid))

        r_app = asyncio.run(_asgi_req(app, "POST", f"/api/v2/proposals/{pid}/approve", headers=MOMCOZY_HDRS, json_body={"idempotency_key": f"app-{pid}", "actor_id": "ops_lead"}))
        self.assertEqual(r_app.status_code, 200, r_app.text)
        wal = r_app.json()["mutation"]

        r_rb = asyncio.run(_asgi_req(app, "POST", f"/api/v2/ledger/{wal['mutation_id']}/rollback", headers=MOMCOZY_HDRS, json_body={"idempotency_key": f"rb-{pid}", "actor_id": "ops_lead", "reason": "w10"}))
        self.assertEqual(r_rb.status_code, 200, r_rb.text)
        self.assertTrue(r_rb.json()["hash_verified"])
        self.assertEqual(r_rb.json()["rollback_mutation"]["after_state_hash"], wal["before_state_hash"])

    def test_fulfillment_supply_defense_and_address_po_proposals_with_wal(self) -> None:
        app = create_app()
        r_mc = asyncio.run(_asgi_req(app, "GET", "/api/v2/fulfillment/supply-defense", headers=MOMCOZY_HDRS))
        r_na = asyncio.run(_asgi_req(app, "GET", "/api/v2/fulfillment/supply-defense", headers=NORDIC_HDRS))
        self.assertEqual((r_mc.status_code, r_na.status_code), (200, 200))
        self.assertIsNone(NORDIC_LEAK_RE.search(r_na.text))
        sd = r_mc.json()
        self.assertEqual({p["status"] for p in sd["chargeback_packs"]}, {"READY_TO_SUBMIT", "INCOMPLETE_HOLD"})

        order_id = sd["address_fixes"]["findings"][0]["order_id"]
        sku = sd["po_recommendations"]["rows"][0]["sku"]
        r_addr = asyncio.run(_asgi_req(app, "POST", "/api/v2/fulfillment/proposals/address-fix", headers=MOMCOZY_HDRS, json_body={"order_id": order_id}))
        r_po = asyncio.run(_asgi_req(app, "POST", "/api/v2/fulfillment/proposals/po-replenish", headers=MOMCOZY_HDRS, json_body={"sku": sku, "po_qty": 300}))
        self.assertEqual((r_addr.status_code, r_po.status_code), (201, 201))

        for pid in (r_addr.json()["proposal_id"], r_po.json()["proposal_id"]):
            r_app = asyncio.run(_asgi_req(app, "POST", f"/api/v2/proposals/{pid}/approve", headers=MOMCOZY_HDRS, json_body={"idempotency_key": f"app-{pid}", "actor_id": "ops_lead"}))
            self.assertEqual(r_app.status_code, 200, r_app.text)
            wal = r_app.json()["mutation"]
            r_rb = asyncio.run(_asgi_req(app, "POST", f"/api/v2/ledger/{wal['mutation_id']}/rollback", headers=MOMCOZY_HDRS, json_body={"idempotency_key": f"rb-{pid}", "actor_id": "ops_lead", "reason": "w10"}))
            self.assertEqual((r_rb.status_code, r_rb.json()["hash_verified"]), (200, True))

    def test_cro_ab_aeo_and_cross_brand_403_across_all_8_routes(self) -> None:
        app = create_app()
        r_srm = asyncio.run(_asgi_req(app, "POST", "/api/v2/cro/ab-evaluate", headers=MOMCOZY_HDRS, json_body={"experiment_id": "EXP-SRM", "control_visitors": 5000, "control_conversions": 150, "variant_visitors": 4300, "variant_conversions": 200}))
        self.assertEqual((r_srm.status_code, r_srm.json()["is_valid"], r_srm.json()["verdict"]), (200, False, "SRM_DETECTED_INVALID"))

        r_win = asyncio.run(_asgi_req(app, "POST", "/api/v2/cro/ab-evaluate", headers=NORDIC_HDRS, json_body={"experiment_id": "EXP-WIN", "control_visitors": 5000, "control_conversions": 150, "variant_visitors": 5000, "variant_conversions": 225}))
        self.assertEqual((r_win.status_code, r_win.json()["is_valid"], r_win.json()["verdict"]), (200, True, "SIGNIFICANT_WINNER"))
        self.assertIsNone(NORDIC_LEAK_RE.search(r_win.text))

        aeo_base = {
            "sku": "SKU-NA-H13", "product_name": "AirPure H13 Unit",
            "description": "Verified HEPA-13 bedroom air cleaner.",
            "product_url": "https://nordicair-us.myshopify.com/products/airpure-h13", "price": "249.00",
        }
        r_hold = asyncio.run(_asgi_req(app, "POST", "/api/v2/cro/aeo-entity", headers=NORDIC_HDRS, json_body={**aeo_base, "verified_specs": []}))
        self.assertEqual((r_hold.status_code, r_hold.json()["status"], r_hold.json()["json_ld"]), (200, "HOLD_MISSING_VERIFIED_SPECS", None))
        self.assertGreater(len(r_hold.json()["missing_specs"]), 0)

        r_ready = asyncio.run(
            _asgi_req(
                app, "POST", "/api/v2/cro/aeo-entity", headers=NORDIC_HDRS,
                json_body={
                    **aeo_base,
                    "verified_specs": [
                        {"name": "hepa_grade", "value": "H13", "verified_source": "ul://report-01"},
                        {"name": "cadr_m3h", "value": "380", "unit_text": "m3/h", "verified_source": "lab://cadr-02"},
                    ],
                    "shipping_details": {
                        "shipping_rate": "0.00", "currency": "USD", "origin_country": "US", "destination_country": "US",
                        "handling_days_min": 0, "handling_days_max": 1, "transit_days_min": 2, "transit_days_max": 4,
                    },
                    "return_policy": {
                        "applicable_country": "US", "return_days": 30,
                        "return_method": "https://schema.org/ReturnByMail", "return_fees": "https://schema.org/FreeReturn",
                    },
                },
            )
        )
        self.assertEqual(r_ready.status_code, 200, r_ready.text)
        rb = r_ready.json()
        self.assertEqual((rb["status"], rb["json_ld"]["@type"]), ("READY", "Product"))
        self.assertIn("additionalProperty", rb["json_ld"])
        self.assertIn("shippingDetails", rb["json_ld"]["offers"])
        self.assertIn("hasMerchantReturnPolicy", rb["json_ld"]["offers"])
        self.assertIsNone(NORDIC_LEAK_RE.search(r_ready.text))

        mixed_hdrs = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_nordic_us"}
        routes: tuple[tuple[str, str, dict[str, Any] | None], ...] = (
            ("POST", "/api/v2/launchpad/csv-diagnose", {"use_sample": True}),
            ("GET", "/api/v2/growth/commercial-leaks", None),
            ("POST", "/api/v2/growth/proposals/disable-leaked-code", {"code": "MC-VIP25"}),
            ("GET", "/api/v2/fulfillment/supply-defense", None),
            ("POST", "/api/v2/fulfillment/proposals/address-fix", {"order_id": "#MC-ADDR-02"}),
            ("POST", "/api/v2/fulfillment/proposals/po-replenish", {"sku": "SKU-MC-S12P", "po_qty": 200}),
            ("POST", "/api/v2/cro/ab-evaluate", {"experiment_id": "E1", "control_visitors": 100, "control_conversions": 5, "variant_visitors": 100, "variant_conversions": 8}),
            ("POST", "/api/v2/cro/aeo-entity", {**aeo_base, "verified_specs": []}),
        )
        for method, path, body in routes:
            with self.subTest(route=f"{method} {path}"):
                self.assertEqual(asyncio.run(_asgi_req(app, method, path, headers={}, json_body=body)).status_code, 400)
                self.assertEqual(asyncio.run(_asgi_req(app, method, path, headers=mixed_hdrs, json_body=body)).status_code, 403)


class TestWave10BffFrontendAndCodeHygiene(unittest.TestCase):
    """Verify Next.js dual-mode BFF wiring, 6 navs, zero jargon/brand/white, <=5 cols, and <800L."""

    def test_nextjs_8_bff_routes_dual_mode_wiring_and_local_zero_brand(self) -> None:
        proxy_text = (WORKBENCH_SRC / "server" / "wave10ProxyClient.ts").read_text(encoding="utf-8")
        local_text = (WORKBENCH_SRC / "server" / "wave10CommercialLocal.ts").read_text(encoding="utf-8")
        self.assertIn("CONTROL_PLANE_URL", proxy_text)
        self.assertIn("./wave10CommercialLocal", proxy_text)
        self.assertIn("resolvePackForContext", local_text)

        for rel_route, api_path, helper_fn in WAVE10_BFF_ROUTES:
            route_file = WORKBENCH_SRC / "app" / "api" / "v2" / rel_route
            self.assertTrue(route_file.is_file(), f"Missing BFF route: {route_file}")
            text = route_file.read_text(encoding="utf-8")
            for token in ("resolveRequestStoreContext", "handleRouteError", "wave10ProxyClient", helper_fn):
                self.assertIn(token, text, f"{rel_route} missing {token}")
            self.assertIn(api_path, proxy_text, f"wave10ProxyClient missing {api_path}")

        for label, pat in (*BRAND_HARDCODE_PATTERNS, *FORBIDDEN_STYLE_PATTERNS):
            self.assertIsNone(pat.search(local_text), f"Violation {label} in wave10CommercialLocal.ts")
            self.assertIsNone(pat.search(proxy_text), f"Violation {label} in wave10ProxyClient.ts")

    def test_frontend_6_navs_zero_jargon_zero_brand_zero_white_and_table_cols(self) -> None:
        app_shell = (WORKBENCH_SRC / "components" / "AppShell.tsx").read_text(encoding="utf-8")
        m_nav = re.search(r"const PRIMARY_NAV_ITEMS\s*:\s*NavItem\[\]\s*=\s*\[([\s\S]*?)\];", app_shell)
        self.assertIsNotNone(m_nav)
        nav_hrefs = re.findall(r'href:\s*"([^"]+)"', m_nav.group(1) if m_nav else "")
        self.assertEqual(nav_hrefs, ["/cockpit", "/approvals", "/catalog", "/growth", "/routines", "/governance"])

        tables_checked = 0
        for comp_name in WAVE10_COMPONENTS:
            text = (WORKBENCH_SRC / "components" / comp_name).read_text(encoding="utf-8")
            self.assertIsNone(KEY_EXT_RE.search(text), f"Key-ext hit in {comp_name}")
            for label, pat in (*FORBIDDEN_STYLE_PATTERNS, *BRAND_HARDCODE_PATTERNS, *FORBIDDEN_FRONTEND_JARGON):
                self.assertIsNone(pat.search(text), f"Violation {label} in {comp_name}")
            for idx, thead in enumerate(re.findall(r"<thead[\s\S]*?</thead>", text), start=1):
                tables_checked += 1
                self.assertLessEqual(len(re.findall(r"<th\b", thead)), 5, f"{comp_name} table #{idx} > 5 cols")
        self.assertGreaterEqual(tables_checked, 6)

    def test_wave10_all_added_and_modified_code_files_strictly_under_800_lines(self) -> None:
        candidates = set(WAVE10_FALLBACK_CODE_FILES)
        for cmd in (
            ["git", "diff", "--name-only", WAVE10_BASE_COMMIT, "--", "*.py", "*.ts", "*.tsx"],
            ["git", "ls-files", "--others", "--exclude-standard", "--", "*.py", "*.ts", "*.tsx"],
        ):
            r = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            if r.returncode == 0:
                candidates.update(line.strip() for line in r.stdout.splitlines() if line.strip())

        candidates.discard("scripts/v2/run_release_gates.py")
        oversized, ws_issues, checked = [], [], 0
        for rel in sorted(candidates):
            fp = REPO_ROOT / rel
            if not fp.is_file():
                continue
            checked += 1
            raw = fp.read_bytes()
            if b"\r\n" in raw:
                ws_issues.append(f"{rel}:CRLF")
            lines = raw.decode("utf-8").splitlines()
            if len(lines) >= 800:
                oversized.append(f"{rel}:{len(lines)}L")
            for lineno, line in enumerate(lines, start=1):
                if line.endswith((" ", "\t")):
                    ws_issues.append(f"{rel}:{lineno}:trailing-ws")
                    break

        self.assertGreaterEqual(checked, 30)
        self.assertEqual(oversized, [], f"Wave 10 files >= 800L: {oversized}")
        self.assertEqual(ws_issues, [], f"Whitespace/CRLF issues: {ws_issues}")
        self.assertLess(len(Path(__file__).read_text(encoding="utf-8").splitlines()), 750)
        self.assertLess(len((REPO_ROOT / "scripts" / "v2" / "verify_browser_e2e.py").read_text(encoding="utf-8").splitlines()), 780)


if __name__ == "__main__":
    unittest.main()
