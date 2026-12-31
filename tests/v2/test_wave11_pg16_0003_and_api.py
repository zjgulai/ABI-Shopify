"""Wave 11 tests: PG16 0003 11/11 FORCE RLS, DELETE 55000, APIs, 46-tool MCP & hygiene."""

from __future__ import annotations

import ast
import asyncio
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKBENCH_SRC = REPO_ROOT / "apps" / "workbench" / "src"
WAVE11_BASE_COMMIT = "6e74fdd"

for _rel in (
    "", "packages/control-plane", "packages/operators", "packages/sandbox",
    "packages/orchestrator", "packages/connectors", "packages/mcp-gateway", "packages/modules",
):
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.db import connect_pg, find_pg16_binary  # noqa: E402
from control_plane.repository import (  # noqa: E402
    InMemoryControlPlaneRepository,
    PostgresControlPlaneRepository,
)
from mcp_gateway import (  # noqa: E402
    ALLOWED_MCP_TOOLS,
    FORBIDDEN_MCP_TOOLS,
    NarrowMcpGateway,
    build_fastmcp_server,
)
from modules.registry import EXPECTED_MODULE_IDS, get_default_module_registry  # noqa: E402

MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"
MIGRATION_0003 = REPO_ROOT / "migrations" / "pg16" / "0003_wave11_ai_traces_and_empirical_kb.sql"

ALL_11_RLS_TABLES = (
    "tenants", "brands", "stores", "ledger_mutations", "waitpoints",
    "policy_field_exceptions", "audit_denominator_ledger", "proposals",
    "proposal_review_notes", "ai_call_traces", "empirical_knowledge_entries",
)
MOMCOZY_HDRS = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us", "x-brand-id": "momcozy-demo"}
NORDIC_HDRS = {"x-tenant-id": "tnt_nordic_home", "x-store-id": "str_nordic_us", "x-brand-id": "nordic-home-demo"}
MIXED_HDRS = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_nordic_us"}
MOMCOZY_CTX = {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us", "brand_id": "momcozy-demo"}
NORDIC_CTX = {"tenant_id": "tnt_nordic_home", "store_id": "str_nordic_us", "brand_id": "nordic-home-demo"}

WAVE11_MCP_TOOLS = frozenset({
    "m90_run_controlled_copy_draft",
    "m90_get_intelligence_trace_summary",
    "m92_query_empirical_knowledge",
    "m92_export_override_eval_pack",
})

WAVE11_JARGON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("LLM", re.compile(r"\bLLM\b")),
    ("Prompt", re.compile(r"\bPrompt\b", re.IGNORECASE)),
    ("Tokens", re.compile(r"\bTokens\b", re.IGNORECASE)),
    ("Traces", re.compile(r"\bTraces\b", re.IGNORECASE)),
    ("E级", re.compile(r"E级")),
    ("R/E/M", re.compile(r"R/E/M")),
    ("SRM", re.compile(r"\bSRM\b")),
    ("Eval", re.compile(r"\bEval\b")),
    ("MCP", re.compile(r"\bMCP\b")),
    ("pgvector", re.compile(r"pgvector", re.IGNORECASE)),
)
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
STYLE_FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hex-white-6", re.compile(r"#ffffff", re.IGNORECASE)),
    ("hex-white-3", re.compile(r"#fff(?![0-9a-fA-F])", re.IGNORECASE)),
    ("rgb-255", re.compile(r"rgb\(\s*255", re.IGNORECASE)),
    ("rgba-255", re.compile(r"rgba\(\s*255", re.IGNORECASE)),
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)),
    ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)),
    ("as-any", re.compile(r"\bas\s+any\b")),
)
SECRET_LITERAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("key-ext", re.compile(r"\." + "pem\\b", re.IGNORECASE)),
    ("shpat", re.compile("shp" + "at_", re.IGNORECASE)),
    ("shpss", re.compile("shp" + "ss_", re.IGNORECASE)),
    ("private-key", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
    ("sk-token", re.compile(r"(?<![A-Za-z0-9])" + "sk" + r"-[A-Za-z0-9_-]{6,}")),
    ("bearer", re.compile("Bear" + r"er\s+")),
)


def _pgcode(exc: Exception) -> str | None:
    return getattr(exc, "pgcode", None) or getattr(exc, "sqlstate", None)


async def _asgi_req(
    app: Any, method: str, path: str, *, headers: dict[str, str] | None = None, json_body: dict[str, Any] | None = None
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers or {}, json=json_body)


class _Wave11PG16Cluster:
    """Ephemeral Unix-socket PG 16 cluster under /tmp/abi_pg16_w11_test_<pid>."""

    def __init__(self) -> None:
        self.base_dir = Path(f"/tmp/abi_pg16_w11_test_{os.getpid()}")
        self.data_dir = self.base_dir / "data"
        self.db_name = "abi_w11_test"
        self.started = False
        self._cleaned = False
        self.pg_ctl_bin = ""
        self.psql_bin = ""

    def _run(self, cmd: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(cmd, check=True, capture_output=True, text=True)

    @property
    def admin_dsn(self) -> str:
        return f"host={self.base_dir} dbname={self.db_name} user=postgres"

    @property
    def runtime_dsn(self) -> str:
        return f"host={self.base_dir} dbname={self.db_name} user=abi_app_runtime"

    def start(self) -> None:
        shutil.rmtree(self.base_dir, ignore_errors=True)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.base_dir, 0o700)
        atexit.register(self.cleanup)

        initdb_bin = find_pg16_binary("initdb")
        self.pg_ctl_bin = find_pg16_binary("pg_ctl")
        self.psql_bin = find_pg16_binary("psql")
        if " 16." not in self._run([self.psql_bin, "--version"]).stdout:
            raise RuntimeError("PostgreSQL 16 binary required")

        self._run([initdb_bin, "-D", str(self.data_dir), "-U", "postgres", "--auth=trust", "--encoding=UTF8", "--locale=C"])
        with (self.data_dir / "postgresql.conf").open("a", encoding="utf-8") as fh:
            fh.write(
                f"\nlisten_addresses = ''\nunix_socket_directories = '{self.base_dir}'\n"
                "fsync = off\nfull_page_writes = off\nsynchronous_commit = off\n"
            )
        self._run([self.pg_ctl_bin, "-D", str(self.data_dir), "-l", str(self.base_dir / "pg.log"), "-w", "start"])
        self.started = True
        self._run([self.psql_bin, "-h", str(self.base_dir), "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", f"CREATE DATABASE {self.db_name};"])

        # Apply 0001 + 0002 + 0003 TWICE with ON_ERROR_STOP=1
        for mig in (MIGRATION_0001, MIGRATION_0002, MIGRATION_0003) * 2:
            self._run([self.psql_bin, "-h", str(self.base_dir), "-U", "postgres", "-d", self.db_name, "-v", "ON_ERROR_STOP=1", "-f", str(mig)])

        conn = connect_pg(self.admin_dsn)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE ROLE abi_app_runtime LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
                    GRANT USAGE ON SCHEMA public TO abi_app_runtime;
                    GRANT SELECT, INSERT, UPDATE ON tenants, brands, stores, waitpoints, policy_field_exceptions, proposals TO abi_app_runtime;
                    GRANT SELECT, INSERT ON ledger_mutations, proposal_review_notes, audit_denominator_ledger TO abi_app_runtime;
                    GRANT SELECT, INSERT, UPDATE ON ai_call_traces, empirical_knowledge_entries TO abi_app_runtime;
                    """
                )
            conn.commit()
        finally:
            conn.close()

    def cleanup(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        if self.started and self.data_dir.exists() and self.pg_ctl_bin:
            subprocess.run([self.pg_ctl_bin, "-D", str(self.data_dir), "-m", "fast", "-w", "stop"], check=False, capture_output=True, text=True)
        shutil.rmtree(self.base_dir, ignore_errors=True)


class TestWave11PG16Migration0003AndApi(unittest.TestCase):
    """Real PG16 11/11 FORCE RLS, DELETE 55000, and full PG16 + InMemory Wave 11 API coverage."""

    cluster: _Wave11PG16Cluster
    pg_repo: PostgresControlPlaneRepository

    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = _Wave11PG16Cluster()
        cls.cluster.start()
        cls.pg_repo = PostgresControlPlaneRepository(cls.cluster.runtime_dsn)
        cls.pg_repo.seed_benchmark()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.cleanup()

    def test_01_eleven_tables_force_rls_physical_isolation_and_delete_55000(self) -> None:
        admin = connect_pg(self.cluster.admin_dsn)
        try:
            with admin.cursor() as cur:
                cur.execute(
                    "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND relname = ANY(%s) AND relrowsecurity AND relforcerowsecurity",
                    (list(ALL_11_RLS_TABLES),),
                )
                rls_tables = {str(r[0]) for r in cur.fetchall()}
                self.assertEqual(rls_tables, set(ALL_11_RLS_TABLES), f"Missing FORCE RLS: {set(ALL_11_RLS_TABLES) - rls_tables}")

                # Even as table owner, 0-row DELETE FROM ai_call_traces must raise SQLSTATE 55000
                with self.assertRaises(Exception) as owner_del:
                    cur.execute("DELETE FROM ai_call_traces WHERE trace_id = 'NONEXISTENT'")
                self.assertEqual(_pgcode(owner_del.exception), "55000")
                admin.rollback()

                cur.execute("GRANT DELETE ON ai_call_traces TO abi_app_runtime")
            admin.commit()
        finally:
            admin.close()

        rt = connect_pg(self.cluster.runtime_dsn)
        try:
            # Unset context -> INSERT fails with 42501; SELECT returns 0 rows
            with rt.cursor() as cur:
                with self.assertRaises(Exception) as ins_unset:
                    cur.execute(
                        "INSERT INTO ai_call_traces (trace_id, tenant_id, store_id, brand_id, module_id, provider, model, guardrail_verdict) "
                        "VALUES ('trc-unset', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'm03', 'offline', 'det', 'PASSED')"
                    )
                self.assertEqual(_pgcode(ins_unset.exception), "42501")
                rt.rollback()

                cur.execute("SELECT count(*) FROM ai_call_traces")
                self.assertEqual(int(cur.fetchone()[0]), 0)
                cur.execute("SELECT count(*) FROM empirical_knowledge_entries")
                self.assertEqual(int(cur.fetchone()[0]), 0)
            rt.commit()

            # Insert under Momcozy context
            with rt.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', 'tnt_momcozy', true), set_config('app.store_id', 'str_momcozy_us', true)")
                cur.execute(
                    "INSERT INTO ai_call_traces (trace_id, tenant_id, store_id, brand_id, module_id, provider, model, guardrail_verdict) "
                    "VALUES ('trc-mc-rls-1', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'm03', 'offline', 'det', 'PASSED')"
                )
                cur.execute(
                    "INSERT INTO empirical_knowledge_entries "
                    "(entry_id, tenant_id, store_id, brand_id, vertical_id, module_id, entry_type, evidence_grade, title_zh, actionable_rule) "
                    "VALUES ('emp-mc-rls-1', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'maternal-baby', 'm03', 'E_EMPIRICAL_SOP', 'E', 'MC rule', 'Lead with verified specs')"
                )
                # 0-row DELETE as runtime role (even with GRANT DELETE) must raise 55000
                with self.assertRaises(Exception) as rt_del0:
                    cur.execute("DELETE FROM ai_call_traces WHERE trace_id = 'NO-SUCH-ROW'")
                self.assertEqual(_pgcode(rt_del0.exception), "55000")
                rt.rollback()

            with rt.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', 'tnt_momcozy', true), set_config('app.store_id', 'str_momcozy_us', true)")
                cur.execute(
                    "INSERT INTO ai_call_traces (trace_id, tenant_id, store_id, brand_id, module_id, provider, model, guardrail_verdict) "
                    "VALUES ('trc-mc-rls-1', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'm03', 'offline', 'det', 'PASSED')"
                )
                cur.execute(
                    "INSERT INTO empirical_knowledge_entries "
                    "(entry_id, tenant_id, store_id, brand_id, vertical_id, module_id, entry_type, evidence_grade, title_zh, actionable_rule) "
                    "VALUES ('emp-mc-rls-1', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'maternal-baby', 'm03', 'E_EMPIRICAL_SOP', 'E', 'MC rule', 'Lead with verified specs')"
                )
                # Matching DELETE as runtime role (even with GRANT DELETE) must raise 55000
                with self.assertRaises(Exception) as rt_del:
                    cur.execute("DELETE FROM ai_call_traces WHERE trace_id = 'trc-mc-rls-1'")
                self.assertEqual(_pgcode(rt_del.exception), "55000")
            rt.rollback()

            # Re-insert cleanly and verify Nordic context sees 0 Momcozy rows and cannot insert Momcozy rows
            with rt.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', 'tnt_momcozy', true), set_config('app.store_id', 'str_momcozy_us', true)")
                cur.execute(
                    "INSERT INTO ai_call_traces (trace_id, tenant_id, store_id, brand_id, module_id, provider, model, guardrail_verdict) "
                    "VALUES ('trc-mc-rls-2', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'm03', 'offline', 'det', 'PASSED')"
                )
                cur.execute(
                    "INSERT INTO empirical_knowledge_entries "
                    "(entry_id, tenant_id, store_id, brand_id, vertical_id, module_id, entry_type, evidence_grade, title_zh, actionable_rule) "
                    "VALUES ('emp-mc-rls-2', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'maternal-baby', 'm03', 'E_EMPIRICAL_SOP', 'E', 'MC rule 2', 'Lead with FDA verified specs')"
                )
            rt.commit()

            with rt.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', 'tnt_nordic_home', true), set_config('app.store_id', 'str_nordic_us', true)")
                cur.execute("SELECT trace_id FROM ai_call_traces WHERE trace_id = 'trc-mc-rls-2'")
                self.assertEqual(cur.fetchall(), [])
                cur.execute("SELECT entry_id FROM empirical_knowledge_entries WHERE entry_id = 'emp-mc-rls-2'")
                self.assertEqual(cur.fetchall(), [])
                with self.assertRaises(Exception) as cross_ins:
                    cur.execute(
                        "INSERT INTO empirical_knowledge_entries "
                        "(entry_id, tenant_id, store_id, brand_id, vertical_id, module_id, entry_type, evidence_grade, title_zh, actionable_rule) "
                        "VALUES ('emp-cross-1', 'tnt_momcozy', 'str_momcozy_us', 'momcozy-demo', 'maternal-baby', 'm03', 'E_EMPIRICAL_SOP', 'E', 'Cross', 'Rule')"
                    )
                self.assertEqual(_pgcode(cross_ins.exception), "42501")
                rt.rollback()
        finally:
            rt.close()

    def _run_full_api_contract(self, repo: Any, *, is_pg16: bool) -> None:
        app = create_app(repository=repo)
        na_ctx = RequestTenantStoreContext(
            tenant_id="tnt_nordic_home", store_id="str_nordic_us",
            brand_id="nordic-home-demo", myshopify_domain="nordicair-us.myshopify.com",
        )
        # Create a fresh proposal linked to draft-copy so reject hook updates its trace
        gates = [{"gate_code": g, "passed": True, "detail": "w11"} for g in ("INTAKE_COMPLIANCE", "FINANCE_BOUNDARY", "SANDBOX_DIFF", "E2E_READBACK")]
        prop_id = "PROP-W11-PG-REJ" if is_pg16 else "PROP-W11-MEM-REJ"
        repo.create_proposal(
            na_ctx,
            {
                "proposal_id": prop_id,
                "entity_gid": "gid://shopify/Product/7731099",
                "title": "AirPure H13 Headline Draft",
                "autonomy_level": "L2",
                "dry_run_diff_json": {"op": "replace", "field": "title", "before": "Old", "after": "New"},
                "gate_results_json": gates,
                "evidences_json": [{"evidence_id": "ev-w11-r", "grade": "R", "source": "w11", "summary": "verified"}],
                "before_snapshot_json": {"sku": "SKU-NA-H13", "title": "Old"},
                "after_snapshot_json": {"sku": "SKU-NA-H13", "title": "New"},
            },
        )

        # 1. All 5 draft-copy verdicts: 200 PASSED, 422 HOLD_MISSING_EVIDENCE, 422 BLOCKED_NATIVE_QUALITY, 422 DOWNGRADED_PURE_M, 429 BLOCKED_BUDGET_CAP
        r_pass = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/draft-copy", headers=NORDIC_HDRS, json_body={
            "module_id": "m03", "use_store_verified_defaults": True, "proposal_id": prop_id,
        }))
        self.assertEqual((r_pass.status_code, r_pass.json()["guardrail_verdict"]), (200, "PASSED"), r_pass.text)
        passed_trace_id = r_pass.json()["trace"]["trace_id"]

        r_hold = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/draft-copy", headers=NORDIC_HDRS, json_body={
            "module_id": "m03", "verified_facts": [], "use_store_verified_defaults": False,
        }))
        self.assertEqual((r_hold.status_code, r_hold.json()["guardrail_verdict"]), (422, "HOLD_MISSING_EVIDENCE"))

        r_qual = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/draft-copy", headers=NORDIC_HDRS, json_body={
            "module_id": "m03", "use_store_verified_defaults": True,
            "candidate_copy_override": "SKU-NA-H13 rest assured to buy with very humanized design.",
        }))
        self.assertEqual((r_qual.status_code, r_qual.json()["guardrail_verdict"]), (422, "BLOCKED_NATIVE_QUALITY"))

        r_pure_m = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/draft-copy", headers=NORDIC_HDRS, json_body={
            "module_id": "m03", "autonomy_level": "L3",
            "verified_facts": [{"label": "Guess", "value": "380 m3/h", "grade": "M", "source": "model://m1"}],
        }))
        self.assertEqual((r_pure_m.status_code, r_pure_m.json()["guardrail_verdict"], r_pure_m.json()["effective_autonomy_level"]), (422, "DOWNGRADED_PURE_M", "L1"))

        r_budget = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/draft-copy", headers=NORDIC_HDRS, json_body={
            "module_id": "m03", "use_store_verified_defaults": True, "daily_budget_usd": 0.0,
        }))
        self.assertEqual((r_budget.status_code, r_budget.json()["guardrail_verdict"]), (429, "BLOCKED_BUDGET_CAP"))

        # 2. Reject proposal -> controlled UPDATE on ai_call_traces + INSERT HUMAN_OVERRIDE_EVAL
        r_rej = asyncio.run(_asgi_req(app, "POST", f"/api/v2/proposals/{prop_id}/reject", headers=NORDIC_HDRS, json_body={
            "mode": "RETURN_FOR_REWRITE",
            "comment": "禁止使用「magic air」夸大措辞",
            "actor_id": "ops_lead",
        }))
        self.assertEqual(r_rej.status_code, 200, r_rej.text)
        ovr = r_rej.json()["intelligence_override"]
        self.assertEqual(ovr["override_status"], "RETURNED_FOR_REWRITE")
        self.assertIn(passed_trace_id, ovr["updated_trace_ids"])
        self.assertEqual(ovr["learned_entry"]["entry_type"], "HUMAN_OVERRIDE_EVAL")

        if is_pg16:
            # Verify physical PG16 rows under Nordic RLS
            rt_conn = connect_pg(self.cluster.runtime_dsn)
            try:
                with rt_conn.cursor() as cur:
                    cur.execute("SELECT set_config('app.tenant_id', 'tnt_nordic_home', true), set_config('app.store_id', 'str_nordic_us', true)")
                    cur.execute("SELECT guardrail_verdict, human_override_status, human_override_reason FROM ai_call_traces WHERE trace_id = %s", (passed_trace_id,))
                    row = cur.fetchone()
                    self.assertIsNotNone(row)
                    self.assertEqual((row[0], row[1]), ("PASSED", "RETURNED_FOR_REWRITE"))
                    self.assertIn("magic air", row[2])
                    cur.execute("SELECT count(*) FROM ai_call_traces")
                    self.assertGreaterEqual(int(cur.fetchone()[0]), 5)
                    cur.execute(
                        "SELECT entry_type, source_proposal_id FROM empirical_knowledge_entries WHERE entry_id = %s",
                        (ovr["learned_entry"]["entry_id"],),
                    )
                    kb_row = cur.fetchone()
                    self.assertEqual(kb_row, ("HUMAN_OVERRIDE_EVAL", prop_id))
            finally:
                rt_conn.close()

        # 3. reverify-learn: SRM hold (0 writes), Winner (E_EMPIRICAL_SOP), Loser (AVOID_PATTERN + rollback)
        ov_before = asyncio.run(_asgi_req(app, "GET", "/api/v2/intelligence/overview", headers=NORDIC_HDRS)).json()
        r_srm = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/reverify-learn", headers=NORDIC_HDRS, json_body={
            "proposal_id": f"{prop_id}-SRM",
            "ab_experiment": {"control_visitors": 5000, "control_conversions": 150, "variant_visitors": 4200, "variant_conversions": 210},
        }))
        self.assertEqual((r_srm.status_code, r_srm.json()["status"], r_srm.json()["learned_entry"]), (200, "HOLD_SRM_INVALID", None))
        ov_after_srm = asyncio.run(_asgi_req(app, "GET", "/api/v2/intelligence/overview", headers=NORDIC_HDRS)).json()
        self.assertEqual(ov_after_srm["total_learned_count"], ov_before["total_learned_count"])

        r_win = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/reverify-learn", headers=NORDIC_HDRS, json_body={
            "proposal_id": f"{prop_id}-WIN", "mutation_id": "MUT-W11-WIN",
            "cvr_delta_pct": 2.2, "return_rate_delta_pct": -0.2,
            "ab_experiment": {"control_visitors": 5000, "control_conversions": 150, "variant_visitors": 5000, "variant_conversions": 230},
            "actionable_rule": "Lead AirPure copy with CADR and HEPA-13 filter spec.",
        }))
        self.assertEqual((r_win.status_code, r_win.json()["status"]), (200, "LEARNED_E_EMPIRICAL_SOP"), r_win.text)
        self.assertEqual(r_win.json()["learned_entry"]["entry_type"], "E_EMPIRICAL_SOP")

        r_lose = asyncio.run(_asgi_req(app, "POST", "/api/v2/intelligence/reverify-learn", headers=NORDIC_HDRS, json_body={
            "proposal_id": f"{prop_id}-LOSE", "cvr_delta_pct": -1.5,
            "ab_experiment": {"control_visitors": 5000, "control_conversions": 225, "variant_visitors": 5000, "variant_conversions": 140},
            "avoid_rule": "Avoid burying HEPA certification below fold.",
        }))
        self.assertEqual((r_lose.status_code, r_lose.json()["status"]), (200, "LEARNED_AVOID_PATTERN"), r_lose.text)
        self.assertEqual(r_lose.json()["learned_entry"]["entry_type"], "AVOID_PATTERN")
        self.assertIsNotNone(r_lose.json()["rollback_proposal"])

        # 4. eval-export & overview + 400 missing headers / 403 cross-brand headers
        r_exp = asyncio.run(_asgi_req(app, "GET", "/api/v2/intelligence/eval-export", headers=NORDIC_HDRS))
        self.assertEqual(r_exp.status_code, 200)
        self.assertEqual(r_exp.json()["brand_id"], "nordic-home-demo")
        self.assertGreaterEqual(r_exp.json()["case_count"], 1)
        self.assertTrue(any("magic air" in c["forbidden_terms"] for c in r_exp.json()["golden_cases"]))

        r_ov = asyncio.run(_asgi_req(app, "GET", "/api/v2/intelligence/overview", headers=NORDIC_HDRS))
        self.assertEqual(r_ov.status_code, 200)
        self.assertGreaterEqual(r_ov.json()["empirical_sop_count"], 1)
        self.assertGreaterEqual(r_ov.json()["human_override_count"], 1)
        self.assertGreaterEqual(r_ov.json()["avoid_pattern_count"], 1)

        for method, path, body in (
            ("GET", "/api/v2/intelligence/overview", None),
            ("POST", "/api/v2/intelligence/draft-copy", {"use_store_verified_defaults": True}),
            ("POST", "/api/v2/intelligence/reverify-learn", {"ab_experiment": {"control_visitors": 100, "control_conversions": 5, "variant_visitors": 100, "variant_conversions": 8}}),
            ("GET", "/api/v2/intelligence/eval-export", None),
        ):
            self.assertEqual(asyncio.run(_asgi_req(app, method, path, headers={}, json_body=body)).status_code, 400)
            self.assertEqual(asyncio.run(_asgi_req(app, method, path, headers=MIXED_HDRS, json_body=body)).status_code, 403)

    def test_02_wave11_apis_end_to_end_pg16_mode(self) -> None:
        self._run_full_api_contract(self.pg_repo, is_pg16=True)

    def test_03_wave11_apis_end_to_end_inmemory_mode(self) -> None:
        self._run_full_api_contract(InMemoryControlPlaneRepository(), is_pg16=False)


class TestWave11McpGatewayAndHygiene(unittest.TestCase):
    """Verify 46 narrow MCP tools, FastMCP parity, selective m90/m92 mount, and UI/code hygiene."""

    def test_narrow_mcp_gateway_46_tools_fastmcp_parity_and_selective_m90_m92(self) -> None:
        gw = NarrowMcpGateway()
        specs = gw.list_tool_specs()
        self.assertEqual(gw.list_mounted_modules(), EXPECTED_MODULE_IDS)
        self.assertEqual(len(specs), 46)
        self.assertEqual(sum(1 for s in specs if s.mode == "READ"), 30)
        self.assertEqual(sum(1 for s in specs if s.mode == "PROPOSE"), 16)
        self.assertTrue(ALLOWED_MCP_TOOLS.isdisjoint(FORBIDDEN_MCP_TOOLS))
        self.assertTrue(WAVE11_MCP_TOOLS.issubset(ALLOWED_MCP_TOOLS))

        server = build_fastmcp_server(gw)
        self.assertEqual({t.name for t in asyncio.run(server.list_tools())}, ALLOWED_MCP_TOOLS)

        for tool_name, payload in (
            ("m90_run_controlled_copy_draft", {**NORDIC_CTX, "use_store_verified_defaults": True}),
            ("m90_get_intelligence_trace_summary", {**NORDIC_CTX, "limit": 5}),
            ("m92_query_empirical_knowledge", {**NORDIC_CTX}),
            ("m92_export_override_eval_pack", {**NORDIC_CTX}),
        ):
            direct = gw.call_tool(tool_name, payload)
            _, via_mcp = asyncio.run(server.call_tool(tool_name, payload))
            self.assertEqual(direct["tenant_id"], "tnt_nordic_home")
            self.assertEqual(via_mcp["tenant_id"], "tnt_nordic_home")
            self.assertEqual(direct["status"], via_mcp["status"])

        sel = NarrowMcpGateway(enabled_modules=["m90", "m92"])
        expected_sel = {t.tool_name for t in get_default_module_registry().list_tools(module_ids=("m90", "m92"))}
        self.assertEqual(set(sel.list_tools()), expected_sel)
        self.assertEqual(len(expected_sel), 8)
        rej = sel.call_tool("m03_audit_catalog_compliance", dict(MOMCOZY_CTX))
        self.assertFalse(rej["ok"])
        self.assertEqual((rej["error_code"], rej["module_id"]), ("MODULE_NOT_ENABLED", "m03"))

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

    def test_frontend_ui_jargon_brand_style_tables_and_all_wave11_files_under_800l(self) -> None:
        app_shell = (WORKBENCH_SRC / "components" / "AppShell.tsx").read_text(encoding="utf-8")
        m_nav = re.search(r"const PRIMARY_NAV_ITEMS\s*:\s*NavItem\[\]\s*=\s*\[([\s\S]*?)\];", app_shell)
        self.assertIsNotNone(m_nav)
        nav_hrefs = re.findall(r'href:\s*"([^"]+)"', m_nav.group(1) if m_nav else "")
        self.assertEqual(nav_hrefs, ["/cockpit", "/approvals", "/catalog", "/growth", "/routines", "/governance"])

        ui_targets = (
            WORKBENCH_SRC / "components" / "EmpiricalLearningPanel.tsx",
            WORKBENCH_SRC / "components" / "GovernanceView.tsx",
            WORKBENCH_SRC / "lib" / "wave11Types.ts",
            WORKBENCH_SRC / "server" / "wave11IntelligenceLocal.ts",
            WORKBENCH_SRC / "server" / "wave11ProxyClient.ts",
            WORKBENCH_SRC / "app" / "api" / "v2" / "intelligence" / "overview" / "route.ts",
            WORKBENCH_SRC / "app" / "api" / "v2" / "intelligence" / "draft-copy" / "route.ts",
            WORKBENCH_SRC / "app" / "api" / "v2" / "intelligence" / "reverify-learn" / "route.ts",
            WORKBENCH_SRC / "app" / "api" / "v2" / "proposals" / "[proposalId]" / "reject" / "route.ts",
        )
        for fp in ui_targets:
            self.assertTrue(fp.is_file(), f"Missing Wave 11 UI file: {fp}")
            text = fp.read_text(encoding="utf-8")
            rel = fp.relative_to(REPO_ROOT).as_posix()
            for label, pat in (*WAVE11_JARGON_PATTERNS, *BRAND_HARDCODE_PATTERNS, *STYLE_FORBIDDEN_PATTERNS, *SECRET_LITERAL_PATTERNS):
                self.assertIsNone(pat.search(text), f"Violation {label} in {rel}")
            for idx, thead in enumerate(re.findall(r"<thead[\s\S]*?</thead>", text), start=1):
                self.assertLessEqual(len(re.findall(r"<th\b", thead)), 5, f"{rel} table #{idx} > 5 cols")

        candidates: set[str] = set()
        for cmd in (
            ["git", "diff", "--name-only", WAVE11_BASE_COMMIT, "--", "*.py", "*.ts", "*.tsx"],
            ["git", "ls-files", "--others", "--exclude-standard", "--", "*.py", "*.ts", "*.tsx"],
        ):
            res = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            if res.returncode == 0:
                candidates.update(line.strip() for line in res.stdout.splitlines() if line.strip())

        candidates.discard("scripts/v2/run_release_gates.py")
        oversized, ws_issues = [], []
        for rel in sorted(candidates):
            fp = REPO_ROOT / rel
            if not fp.is_file():
                continue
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
        self.assertEqual(oversized, [], f"Wave 11 files >= 800L: {oversized}")
        self.assertEqual(ws_issues, [], f"Whitespace/CRLF issues: {ws_issues}")
        self.assertLess(len(Path(__file__).read_text(encoding="utf-8").splitlines()), 620)


if __name__ == "__main__":
    unittest.main()
