"""Wave 4 multi-store isolation, API hardening, full-lifecycle routes, and PG16 RLS tests."""

from __future__ import annotations

import asyncio
import atexit
import os
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
for _path in (
    str(REPO_ROOT),
    str(REPO_ROOT / "packages" / "control-plane"),
    str(REPO_ROOT / "packages" / "operators"),
    str(REPO_ROOT / "packages" / "orchestrator"),
    str(REPO_ROOT / "packages" / "sandbox"),
):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.context import RequestTenantStoreContext, normalize_store_id  # noqa: E402
from control_plane.db import connect_pg, find_pg16_binary, tenant_store_transaction  # noqa: E402
from control_plane.repository import (  # noqa: E402
    InMemoryControlPlaneRepository,
    PostgresControlPlaneRepository,
)
from control_plane.seed_data import (  # noqa: E402
    MOMCOZY_CA_STORE_ID,
    MOMCOZY_EU_STORE_ID,
    MOMCOZY_TENANT_ID,
    MOMCOZY_UK_STORE_ID,
    MOMCOZY_US_STORE_ID,
)

MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"
RUNTIME_ROLE = "abi_app_runtime"
DB_NAME = "abi_control_plane_w4"

H_US = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_US_STORE_ID}
H_EU = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_EU_STORE_ID}
H_EU_SLUG = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": "momcozy-eu"}
H_UK = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_UK_STORE_ID}
H_CA = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_CA_STORE_ID}
H_UNKNOWN = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": "str_unknown_store"}
H_OTHER_TENANT = {"x-tenant-id": "tnt_other", "x-store-id": "momcozy-eu"}


async def _req(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    raw_content: bytes | str | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        if raw_content is not None:
            merged_headers = {"content-type": "application/json", **(headers or {})}
            return await client.request(method, path, headers=merged_headers, content=raw_content)
        return await client.request(method, path, headers=headers, json=json_body)


class _IsolatedPG16ClusterW4:
    """Ephemeral Unix-socket PG16 cluster under /tmp/abi_pg16_w4_<pid>."""

    def __init__(self) -> None:
        self.base_dir = Path(f"/tmp/abi_pg16_w4_{os.getpid()}")
        self.data_dir = self.base_dir / "data"
        self.log_file = self.base_dir / "postgres.log"
        self.started = False
        self._cleaned = False

    def _run(self, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, check=check, capture_output=True, text=True)

    def start(self) -> None:
        if self.base_dir.exists():
            shutil.rmtree(self.base_dir, ignore_errors=True)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.base_dir, 0o700)
        atexit.register(self.cleanup)

        initdb_bin = find_pg16_binary("initdb")
        pg_ctl_bin = find_pg16_binary("pg_ctl")
        psql_bin = find_pg16_binary("psql")

        self._run(
            [
                initdb_bin,
                "-D",
                str(self.data_dir),
                "-U",
                "postgres",
                "--auth=trust",
                "--encoding=UTF8",
                "--locale=C",
            ]
        )
        conf = self.data_dir / "postgresql.conf"
        with conf.open("a", encoding="utf-8") as fh:
            fh.write(
                f"\nlisten_addresses = ''\n"
                f"unix_socket_directories = '{self.base_dir}'\n"
                f"fsync = off\n"
                f"full_page_writes = off\n"
                f"synchronous_commit = off\n"
            )
        self._run([pg_ctl_bin, "-D", str(self.data_dir), "-l", str(self.log_file), "-w", "start"])
        self.started = True
        self._run(
            [
                psql_bin,
                "-h",
                str(self.base_dir),
                "-U",
                "postgres",
                "-d",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f"CREATE DATABASE {DB_NAME};",
            ]
        )

    def apply_sql_file(self, path: Path) -> None:
        psql_bin = find_pg16_binary("psql")
        self._run(
            [
                psql_bin,
                "-h",
                str(self.base_dir),
                "-U",
                "postgres",
                "-d",
                DB_NAME,
                "-v",
                "ON_ERROR_STOP=1",
                "-f",
                str(path),
            ]
        )

    def dsn(self, user: str) -> str:
        return f"host={self.base_dir} dbname={DB_NAME} user={user}"

    def cleanup(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        if self.started and self.data_dir.exists():
            try:
                pg_ctl_bin = find_pg16_binary("pg_ctl")
                res = self._run(
                    [pg_ctl_bin, "-D", str(self.data_dir), "-m", "fast", "-w", "stop"],
                    check=False,
                )
                if res.returncode != 0:
                    self._run(
                        [pg_ctl_bin, "-D", str(self.data_dir), "-m", "immediate", "-w", "stop"],
                        check=False,
                    )
            except Exception:
                pass
            self.started = False
        shutil.rmtree(self.base_dir, ignore_errors=True)


class TestWave4MultiStoreInMemoryAndApi(unittest.TestCase):
    def test_slug_alias_normalization_only_for_momcozy_tenant(self) -> None:
        self.assertEqual(normalize_store_id("tnt_momcozy", "momcozy-us"), MOMCOZY_US_STORE_ID)
        self.assertEqual(normalize_store_id("tnt_momcozy", "momcozy-eu"), MOMCOZY_EU_STORE_ID)
        self.assertEqual(normalize_store_id("tnt_momcozy", "momcozy-uk"), MOMCOZY_UK_STORE_ID)
        self.assertEqual(normalize_store_id("tnt_momcozy", "momcozy-ca"), MOMCOZY_CA_STORE_ID)
        self.assertEqual(normalize_store_id("tnt_momcozy", "str_unknown_store"), "str_unknown_store")
        self.assertEqual(normalize_store_id("tnt_other", "momcozy-eu"), "momcozy-eu")

        ctx_slug = RequestTenantStoreContext(tenant_id="tnt_momcozy", store_id="momcozy-ca")
        self.assertEqual(ctx_slug.store_id, MOMCOZY_CA_STORE_ID)
        ctx_other = RequestTenantStoreContext(tenant_id="tnt_other", store_id="momcozy-eu")
        self.assertEqual(ctx_other.store_id, "momcozy-eu")

    def test_four_stores_currency_isolation_and_eu_ce_gate(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(seed_momcozy=True))

        async def _run() -> None:
            stores_resp = await _req(app, "GET", "/api/v2/stores", headers=H_EU_SLUG)
            self.assertEqual(stores_resp.status_code, 200)
            s_data = stores_resp.json()
            self.assertEqual(s_data["current_store_id"], MOMCOZY_EU_STORE_ID)
            self.assertEqual(s_data["total"], 4)
            by_id = {item["store_id"]: item for item in s_data["stores"]}
            self.assertEqual(by_id[MOMCOZY_US_STORE_ID]["currency_code"], "USD")
            self.assertEqual(by_id[MOMCOZY_US_STORE_ID]["badge"], "运行中")
            self.assertEqual(by_id[MOMCOZY_US_STORE_ID]["product_count"], 1284)
            self.assertEqual(by_id[MOMCOZY_EU_STORE_ID]["currency_symbol"], "€")
            self.assertEqual(by_id[MOMCOZY_EU_STORE_ID]["badge"], "准备就绪")
            self.assertEqual(by_id[MOMCOZY_EU_STORE_ID]["product_count"], 846)
            self.assertEqual(by_id[MOMCOZY_UK_STORE_ID]["store_status"], "READ_ONLY")
            self.assertEqual(by_id[MOMCOZY_UK_STORE_ID]["currency_symbol"], "£")
            self.assertEqual(by_id[MOMCOZY_UK_STORE_ID]["product_count"], 512)
            self.assertEqual(by_id[MOMCOZY_CA_STORE_ID]["store_status"], "PROVISIONING")
            self.assertEqual(by_id[MOMCOZY_CA_STORE_ID]["currency_symbol"], "CA$")
            self.assertEqual(by_id[MOMCOZY_CA_STORE_ID]["badge"], "筹备中")
            self.assertTrue(s_data["isolation_banner"])

            # Other tenant passing momcozy-eu stays raw and sees 0 stores
            other_stores = await _req(app, "GET", "/api/v2/stores", headers=H_OTHER_TENANT)
            self.assertEqual(other_stores.status_code, 200)
            self.assertEqual(other_stores.json()["current_store_id"], "momcozy-eu")
            self.assertEqual(other_stores.json()["total"], 0)

            # Cockpit store awareness (US keeps exact Wave 2 benchmark strings!)
            us_ck = (await _req(app, "GET", "/api/v2/cockpit/overview", headers=H_US)).json()
            self.assertEqual(us_ck["kpis"]["net_revenue"]["gmv"], "$201,400")
            self.assertEqual(us_ck["kpis"]["net_revenue"]["value"], "$184,920.50")

            eu_ck = (await _req(app, "GET", "/api/v2/cockpit/overview", headers=H_EU_SLUG)).json()
            self.assertEqual(eu_ck["context"]["currency_code"], "EUR")
            self.assertIn("€", eu_ck["kpis"]["net_revenue"]["value"])

            uk_ck = (await _req(app, "GET", "/api/v2/cockpit/overview", headers=H_UK)).json()
            self.assertEqual(uk_ck["context"]["currency_code"], "GBP")
            self.assertIn("£", uk_ck["kpis"]["net_revenue"]["value"])

            ca_ck = (await _req(app, "GET", "/api/v2/cockpit/overview", headers=H_CA)).json()
            self.assertEqual(ca_ck["context"]["currency_code"], "CAD")
            self.assertIn("CA$", ca_ck["kpis"]["net_revenue"]["value"])

            # EU catalog audits (DE FAQ/plug warning, FR missing CE blocked, pan-EU ready)
            eu_cat = (await _req(app, "GET", "/api/v2/catalog/overview", headers=H_EU)).json()
            eu_skus = {item["sku"]: item for item in eu_cat["sku_audits"]}
            self.assertEqual(set(eu_skus.keys()), {"SKU-EU-S12P", "SKU-EU-WM02", "SKU-EU-B12"})
            self.assertEqual(eu_skus["SKU-EU-S12P"]["price_label"], "€139.00")
            self.assertEqual(eu_skus["SKU-EU-WM02"]["catalog_status"], "BLOCKED")
            self.assertEqual(eu_skus["SKU-EU-B12"]["price_label"], "€189.00")
            self.assertEqual(eu_skus["SKU-EU-B12"]["catalog_status"], "READY_TO_DRAFT")

            wm02_block = await _req(
                app,
                "POST",
                "/api/v2/catalog/products/SKU-EU-WM02/draft-proposal",
                headers=H_EU,
                json_body={},
            )
            self.assertEqual(wm02_block.status_code, 422)
            b12_ok = await _req(
                app,
                "POST",
                "/api/v2/catalog/products/SKU-EU-B12/draft-proposal",
                headers=H_EU,
                json_body={},
            )
            self.assertEqual(b12_ok.status_code, 200)
            self.assertEqual(b12_ok.json()["proposal"]["store_id"], MOMCOZY_EU_STORE_ID)

            # Growth isolation
            eu_growth = (await _req(app, "GET", "/api/v2/growth/overview", headers=H_EU)).json()
            self.assertEqual(eu_growth["context"]["currency_code"], "EUR")
            self.assertIn("€", eu_growth["ad_campaigns"][0]["spend_7d_label"])
            uk_growth = (await _req(app, "GET", "/api/v2/growth/overview", headers=H_UK)).json()
            self.assertEqual(uk_growth["context"]["currency_code"], "GBP")
            ca_growth = (await _req(app, "GET", "/api/v2/growth/overview", headers=H_CA)).json()
            self.assertEqual(ca_growth["context"]["currency_code"], "CAD")

            # Unknown store stays isolated and empty
            unk_cat = (await _req(app, "GET", "/api/v2/catalog/overview", headers=H_UNKNOWN)).json()
            self.assertEqual(unk_cat["sku_audits"], [])
            unk_growth = (await _req(app, "GET", "/api/v2/growth/overview", headers=H_UNKNOWN)).json()
            self.assertEqual(unk_growth["ad_campaigns"], [])

        asyncio.run(_run())

    def test_approve_and_rollback_http_400_hardening(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(seed_momcozy=True))

        async def _run() -> None:
            bad_bodies: list[bytes | str] = [
                "",
                "{bad-json",
                "[]",
                '"hello"',
                "null",
                "123",
                "{}",
                '{"idempotency_key": 123}',
                '{"idempotency_key": null}',
                '{"idempotency_key": true}',
                '{"idempotency_key": "   "}',
            ]
            for body in bad_bodies:
                with self.subTest(endpoint="approve", body=body):
                    resp = await _req(
                        app,
                        "POST",
                        "/api/v2/proposals/PROP-2026-0842/approve",
                        headers=H_US,
                        raw_content=body,
                    )
                    self.assertEqual(resp.status_code, 400, f"body={body!r} -> {resp.status_code} {resp.text}")
                    self.assertIn("detail", resp.json())

            ok = await _req(
                app,
                "POST",
                "/api/v2/proposals/PROP-2026-0842/approve",
                headers=H_US,
                json_body={"idempotency_key": "w4-approve-0842"},
            )
            self.assertEqual(ok.status_code, 200)
            mut_id = ok.json()["mutation"]["mutation_id"]

            for body in bad_bodies:
                with self.subTest(endpoint="rollback", body=body):
                    resp = await _req(
                        app,
                        "POST",
                        f"/api/v2/ledger/{mut_id}/rollback",
                        headers=H_US,
                        raw_content=body,
                    )
                    self.assertEqual(resp.status_code, 400, f"body={body!r} -> {resp.status_code} {resp.text}")
                    self.assertIn("detail", resp.json())

            # Existing 422 check for RETURN_FOR_REWRITE blank comment remains intact
            bad_rw = await _req(
                app,
                "POST",
                "/api/v2/proposals/PROP-2026-0843/reject",
                headers=H_US,
                json_body={"mode": "RETURN_FOR_REWRITE", "comment": "   "},
            )
            self.assertEqual(bad_rw.status_code, 422)

        asyncio.run(_run())

    def test_finance_launchpad_routines_fulfillment_retention_governance_loop(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(seed_momcozy=True))

        async def _run() -> None:
            # 1) Finance reconciliation (Screen 12 exact golden numbers + EU/UK isolation)
            for period in ("today", "7d", "month"):
                resp = await _req(app, "GET", f"/api/v2/finance/reconciliation?period={period}", headers=H_US)
                self.assertEqual(resp.status_code, 200)
            fin_us = (await _req(app, "GET", "/api/v2/finance/reconciliation?period=month", headers=H_US)).json()
            self.assertEqual(fin_us["waterfall"]["net_revenue"], "184920.00")
            self.assertEqual(fin_us["waterfall"]["cm1_amount"], "118718.00")
            self.assertEqual(fin_us["waterfall"]["cm1_pct"], "64.2")
            self.assertEqual(fin_us["waterfall"]["cm2_amount"], "84693.00")
            self.assertEqual(fin_us["waterfall"]["cm2_pct"], "45.8")
            self.assertEqual(fin_us["waterfall"]["cm3_amount"], "52517.00")
            self.assertEqual(fin_us["waterfall"]["cm3_pct"], "28.4")
            self.assertEqual(fin_us["payment_reconciliation"]["total_unexplained_variance"], "0.00")
            pp = next(c for c in fin_us["payment_reconciliation"]["channels"] if c["channel_name"] == "PayPal")
            self.assertEqual(pp["variance"], "-320.00")
            self.assertEqual(len(pp["discrepancy_orders"]), 2)
            self.assertGreater(fin_us["promo_stacking"]["blocked_count"], 0)
            self.assertEqual(
                (await _req(app, "GET", "/api/v2/finance/reconciliation?period=month", headers=H_EU)).json()["currency_code"],
                "EUR",
            )
            self.assertEqual(
                (await _req(app, "GET", "/api/v2/finance/reconciliation?period=invalid", headers=H_US)).status_code,
                422,
            )

            # 2) Launchpad hard gate: complete before Step 5 -> 409; migration validates 142 301s; E2E unlocks ACTIVE
            lp0 = (await _req(app, "GET", "/api/v2/launchpad/state", headers=H_CA)).json()
            self.assertFalse(lp0["step6_unlocked"])
            self.assertEqual(lp0["db_store_status"], "PROVISIONING")

            blocked = await _req(app, "POST", "/api/v2/launchpad/complete", headers=H_CA)
            self.assertEqual(blocked.status_code, 409)

            mig = await _req(app, "POST", "/api/v2/launchpad/mode", headers=H_CA, json_body={"mode": "migration"})
            self.assertEqual(mig.status_code, 200)
            self.assertEqual(mig.json()["redirect_audit"]["rule_count"], 142)
            self.assertTrue(mig.json()["redirect_audit"]["passed"])

            e2e = await _req(app, "POST", "/api/v2/launchpad/run-step5-e2e", headers=H_CA)
            self.assertEqual(e2e.status_code, 200)
            self.assertTrue(e2e.json()["step5_e2e_report"]["passed"])
            self.assertEqual(e2e.json()["step5_e2e_report"]["runner"], "local_http_verifier")

            done = await _req(app, "POST", "/api/v2/launchpad/complete", headers=H_CA)
            self.assertEqual(done.status_code, 200)
            self.assertTrue(done.json()["unlocked"])
            self.assertEqual(done.json()["store_status"], "ACTIVE")
            self.assertEqual(done.json()["badge"], "运行中")

            ca_after = (await _req(app, "GET", "/api/v2/stores", headers=H_CA)).json()
            ca_store = next(s for s in ca_after["stores"] if s["store_id"] == MOMCOZY_CA_STORE_ID)
            self.assertEqual(ca_store["store_status"], "ACTIVE")

            # 3) Routines (24 = 4+9+7+4), store-isolated toggle, dry-run & reverify tick round-trip
            rt = (await _req(app, "GET", "/api/v2/routines/overview", headers=H_US)).json()
            self.assertEqual(rt["total"], 24)
            self.assertEqual(
                rt["counts_by_tier"],
                {"REALTIME": 4, "DAILY": 9, "WEEKLY": 7, "MONTHLY_QUARTERLY": 4},
            )
            self.assertEqual(len(rt["freshness"]["sources"]), 5)
            self.assertEqual(len(rt["reverify_waitpoints"]), 7)

            tog = await _req(app, "POST", "/api/v2/routines/RT-01/toggle", headers=H_US, json_body={"enabled": False})
            self.assertEqual(tog.status_code, 200)
            self.assertFalse(tog.json()["enabled"])
            eu_rt01 = next(
                r for r in (await _req(app, "GET", "/api/v2/routines/overview", headers=H_EU)).json()["routines"]
                if r["routine_id"] == "RT-01"
            )
            self.assertTrue(eu_rt01["enabled"])

            dr = await _req(app, "POST", "/api/v2/routines/RT-03/dry-run", headers=H_US, json_body={})
            self.assertEqual(dr.status_code, 200)
            self.assertEqual(dr.json()["status"], "PROPOSAL_READY")
            rt_prop_id = dr.json()["created_proposal_id"]
            self.assertIsNotNone(rt_prop_id)

            tick = await _req(
                app,
                "POST",
                "/api/v2/routines/reverify/tick",
                headers=H_US,
                json_body={
                    "advance_hours": 24,
                    "observations": {
                        "WP-REV-002": {
                            "cvr_delta_pct": "-1.2",
                            "return_rate_delta_pct": "1.0",
                            "page_error_count": 2,
                            "notes_plain": "德语 FAQ 上线后报错且转化下滑",
                        }
                    },
                },
            )
            self.assertEqual(tick.status_code, 200)
            t_data = tick.json()
            self.assertEqual(t_data["conservation_error"], 0)
            self.assertEqual(t_data["degraded_count"], 1)
            self.assertGreaterEqual(t_data["settled_count"], 1)
            self.assertEqual(len(t_data["persisted_rollback_proposal_ids"]), 1)
            self.assertEqual(
                t_data["updated_denominator"]["true_remediated_count"],
                142 + t_data["credited_remediation_delta"],
            )
            self.assertEqual(
                t_data["updated_denominator"]["current_open_count"],
                58 - t_data["credited_remediation_delta"],
            )
            rb_id = t_data["persisted_rollback_proposal_ids"][0]
            rb_prop = await _req(app, "GET", f"/api/v2/proposals/{rb_id}", headers=H_US)
            self.assertEqual(rb_prop.status_code, 200)
            self.assertTrue(rb_prop.json()["title"].startswith("一键补偿撤回："))
            us_ck_after = (await _req(app, "GET", "/api/v2/cockpit/overview", headers=H_US)).json()
            self.assertEqual(
                us_ck_after["denominator_audit"]["current_open_count"],
                t_data["updated_denominator"]["current_open_count"],
            )

            # 4) Fulfillment & 3-way returns round-trip
            ff = (await _req(app, "GET", "/api/v2/fulfillment/overview", headers=H_US)).json()
            self.assertGreaterEqual(ff["fraud"]["high_risk_count"], 1)
            self.assertGreaterEqual(ff["sla_breaches"]["breach_count"], 1)
            encoded_oid = quote("#US-98421", safe="")
            ord_act = await _req(
                app,
                "POST",
                f"/api/v2/fulfillment/orders/{encoded_oid}/action",
                headers=H_US,
                json_body={"action": "HOLD", "note": "风控挂起人工复核"},
            )
            self.assertEqual(ord_act.status_code, 200)
            self.assertEqual(ord_act.json()["action"], "HOLD")

            clr_prop = await _req(
                app,
                "POST",
                "/api/v2/fulfillment/clearance/SKU-MC-W03/propose",
                headers=H_US,
            )
            self.assertEqual(clr_prop.status_code, 200)
            clr_prop_id = clr_prop.json()["proposal_id"]

            ret_mis = await _req(
                app,
                "POST",
                "/api/v2/fulfillment/returns/BUYER_MISUNDERSTANDING/route",
                headers=H_US,
            )
            self.assertEqual(ret_mis.status_code, 200)
            ret_prop_id = ret_mis.json()["proposal_id"]
            self.assertIsNotNone(ret_prop_id)

            ret_qual = await _req(
                app,
                "POST",
                "/api/v2/fulfillment/returns/QUALITY_DEFECT/route",
                headers=H_US,
            )
            self.assertEqual(ret_qual.status_code, 200)
            self.assertEqual(ret_qual.json()["action_type"], "SUPPLY_CHAIN_TICKET")
            self.assertIsNone(ret_qual.json()["proposal_id"])

            # 5) Retention cohorts (weaned excluded) & action proposal
            rtn = (await _req(app, "GET", "/api/v2/retention/overview", headers=H_US)).json()
            self.assertEqual(rtn["cohorts"]["excluded_weaned_total"], 1)
            rtn_act = await _req(
                app,
                "POST",
                "/api/v2/retention/actions",
                headers=H_US,
                json_body={"action_key": "ENABLE_VALVE_RECALL_FLOW"},
            )
            self.assertEqual(rtn_act.status_code, 200)
            rtn_prop_id = rtn_act.json()["proposal_id"]

            # Confirm all emitted proposals round-tripped into /api/v2/proposals
            all_ids = {
                item["proposal_id"]
                for item in (await _req(app, "GET", "/api/v2/proposals", headers=H_US)).json()["items"]
            }
            for pid in (rt_prop_id, rb_id, clr_prop_id, ret_prop_id, rtn_prop_id):
                self.assertIn(pid, all_ids)

            # 6) Governance exceptions validation, sync-sources, and SOP search (14 + 13 = 27, 100%)
            future_iso = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            past_iso = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
            for bad_exc in (
                {"entity_selector": {"sku": "X"}, "rule_code": "R1", "target_field": "*", "reason_code": "T", "expires_at": future_iso},
                {"entity_selector": {"sku": "X"}, "rule_code": "R1", "target_field": "all", "reason_code": "T", "expires_at": future_iso},
                {"entity_selector": {"sku": "X"}, "rule_code": "R1", "target_field": "ALL", "reason_code": "T", "expires_at": future_iso},
                {"entity_selector": {"sku": "X"}, "rule_code": "R1", "target_field": "price", "reason_code": "T"},
                {"entity_selector": {"sku": "X"}, "rule_code": "R1", "target_field": "price", "reason_code": "T", "expires_at": past_iso},
                {"entity_selector": {"sku": "X"}, "rule_code": "R1", "target_field": "price", "reason_code": "T", "expires_at": "infinity"},
            ):
                bad_resp = await _req(app, "POST", "/api/v2/governance/exceptions", headers=H_US, json_body=bad_exc)
                self.assertIn(bad_resp.status_code, (400, 422))

            good_exc = await _req(
                app,
                "POST",
                "/api/v2/governance/exceptions",
                headers=H_US,
                json_body={
                    "entity_selector": {"sku": "SKU-MC-G04"},
                    "rule_code": "PRICE_NON_POSITIVE",
                    "target_field": "price",
                    "reason_code": "GIFT_PROMO",
                    "approved_by": "ops_lead",
                    "expires_at": future_iso,
                },
            )
            self.assertEqual(good_exc.status_code, 200)

            synced = await _req(app, "POST", "/api/v2/governance/sync-sources", headers=H_US)
            self.assertEqual(synced.status_code, 200)
            self.assertTrue(synced.json()["all_fresh"])

            sop = await _req(app, "GET", "/api/v2/governance/sop-search?q=&group=", headers=H_US)
            self.assertEqual(sop.status_code, 200)
            sop_data = sop.json()
            self.assertEqual(sop_data["node_count"], 14)
            self.assertEqual(sop_data["loop_count"], 13)
            self.assertEqual(sop_data["total_items"], 27)
            self.assertEqual(sop_data["total_markdown_files"], 73)
            self.assertEqual(sop_data["coverage_pct"], 100.0)
            self.assertEqual(sop_data["basis_summary"]["total_basis_count"], 265)
            self.assertTrue(sop_data["read_only"])

        asyncio.run(_run())


class TestWave4MultiStorePg16(unittest.TestCase):
    cluster: _IsolatedPG16ClusterW4
    admin_dsn: str
    runtime_dsn: str
    pg_repo: PostgresControlPlaneRepository
    pg_app: Any

    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = _IsolatedPG16ClusterW4()
        cls.cluster.start()
        try:
            cls.cluster.apply_sql_file(MIGRATION_0001)
            cls.cluster.apply_sql_file(MIGRATION_0002)
            cls.admin_dsn = cls.cluster.dsn("postgres")
            cls.runtime_dsn = cls.cluster.dsn(RUNTIME_ROLE)

            conn = connect_pg(cls.admin_dsn)
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        f"""
                        DO $$
                        BEGIN
                            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{RUNTIME_ROLE}') THEN
                                CREATE ROLE {RUNTIME_ROLE} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
                            END IF;
                        END;
                        $$;
                        """
                    )
                    cur.execute(f"GRANT USAGE ON SCHEMA public TO {RUNTIME_ROLE};")
                    cur.execute(
                        f"GRANT SELECT, INSERT, UPDATE ON "
                        f"tenants, brands, stores, waitpoints, policy_field_exceptions, proposals "
                        f"TO {RUNTIME_ROLE};"
                    )
                    cur.execute(
                        f"GRANT SELECT, INSERT ON "
                        f"ledger_mutations, proposal_review_notes, audit_denominator_ledger "
                        f"TO {RUNTIME_ROLE};"
                    )
                conn.commit()
            finally:
                conn.close()

            cls.pg_repo = PostgresControlPlaneRepository(cls.runtime_dsn)
            cls.pg_repo.seed_benchmark_store(include_regional_stores=True)
            cls.pg_app = create_app(repository=cls.pg_repo)
        except Exception:
            cls.cluster.cleanup()
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.cleanup()

    def test_pg16_multistore_rls_exceptions_denominator_and_launchpad(self) -> None:
        async def _run() -> None:
            # 1) All 4 stores visible under tnt_momcozy; unknown store returns 404 on launchpad/state
            stores = await _req(self.pg_app, "GET", "/api/v2/stores", headers=H_EU_SLUG)
            self.assertEqual(stores.status_code, 200)
            self.assertEqual(stores.json()["total"], 4)
            self.assertEqual(stores.json()["current_store_id"], MOMCOZY_EU_STORE_ID)
            self.assertEqual(
                (await _req(self.pg_app, "GET", "/api/v2/launchpad/state", headers=H_UNKNOWN)).status_code,
                404,
            )

            # 2) policy_field_exceptions validation & PG16 RLS isolation (US vs EU)
            future_iso = (datetime.now(timezone.utc) + timedelta(days=14)).isoformat()
            past_iso = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
            for bad_payload in (
                {"entity_selector": {"sku": "A"}, "rule_code": "R1", "target_field": "*", "reason_code": "X", "expires_at": future_iso},
                {"entity_selector": {"sku": "A"}, "rule_code": "R1", "target_field": "all", "reason_code": "X", "expires_at": future_iso},
                {"entity_selector": {"sku": "A"}, "rule_code": "R1", "target_field": "price", "reason_code": "X", "expires_at": past_iso},
                {"entity_selector": {"sku": "A"}, "rule_code": "R1", "target_field": "price", "reason_code": "X", "expires_at": "infinity"},
            ):
                resp = await _req(self.pg_app, "POST", "/api/v2/governance/exceptions", headers=H_US, json_body=bad_payload)
                self.assertEqual(resp.status_code, 422)

            us_exc = await _req(
                self.pg_app,
                "POST",
                "/api/v2/governance/exceptions",
                headers=H_US,
                json_body={
                    "entity_selector": {"sku": "FLANGE-KIT-GIFT"},
                    "rule_code": "PRICE_NON_POSITIVE",
                    "target_field": "price",
                    "reason_code": "US_ONLY_GIFT",
                    "approved_by": "ops_us",
                    "expires_at": future_iso,
                },
            )
            self.assertEqual(us_exc.status_code, 200)
            us_exc_id = us_exc.json()["exception_id"]

            eu_exc = await _req(
                self.pg_app,
                "POST",
                "/api/v2/governance/exceptions",
                headers=H_EU,
                json_body={
                    "entity_selector": {"sku": "SKU-EU-S12P"},
                    "rule_code": "LOCAL_FAQ_GRACE",
                    "target_field": "faq_jsonld",
                    "reason_code": "EU_ONLY_GRACE",
                    "approved_by": "ops_eu",
                    "expires_at": future_iso,
                },
            )
            self.assertEqual(eu_exc.status_code, 200)
            eu_exc_id = eu_exc.json()["exception_id"]

            us_gov = (await _req(self.pg_app, "GET", "/api/v2/governance/overview", headers=H_US)).json()
            eu_gov = (await _req(self.pg_app, "GET", "/api/v2/governance/overview", headers=H_EU)).json()
            self.assertIn(us_exc_id, {e["exception_id"] for e in us_gov["exceptions"]})
            self.assertNotIn(eu_exc_id, {e["exception_id"] for e in us_gov["exceptions"]})
            self.assertIn(eu_exc_id, {e["exception_id"] for e in eu_gov["exceptions"]})
            self.assertNotIn(us_exc_id, {e["exception_id"] for e in eu_gov["exceptions"]})

            # 3) Reverify tick persists balanced denominator & degraded rollback proposal under US RLS only
            tick = await _req(
                self.pg_app,
                "POST",
                "/api/v2/routines/reverify/tick",
                headers=H_US,
                json_body={
                    "advance_hours": 24,
                    "observations": {
                        "WP-REV-002": {
                            "cvr_delta_pct": "-0.9",
                            "return_rate_delta_pct": "0.8",
                            "page_error_count": 1,
                        }
                    },
                },
            )
            self.assertEqual(tick.status_code, 200)
            t_data = tick.json()
            self.assertEqual(t_data["conservation_error"], 0)
            rb_id = t_data["persisted_rollback_proposal_ids"][0]
            self.assertEqual((await _req(self.pg_app, "GET", f"/api/v2/proposals/{rb_id}", headers=H_US)).status_code, 200)
            self.assertEqual((await _req(self.pg_app, "GET", f"/api/v2/proposals/{rb_id}", headers=H_EU)).status_code, 404)

            us_ck = (await _req(self.pg_app, "GET", "/api/v2/cockpit/overview", headers=H_US)).json()
            eu_ck = (await _req(self.pg_app, "GET", "/api/v2/cockpit/overview", headers=H_EU)).json()
            self.assertEqual(
                us_ck["denominator_audit"]["current_open_count"],
                t_data["updated_denominator"]["current_open_count"],
            )
            self.assertEqual(eu_ck["denominator_audit"]["current_open_count"], 37)

            # 4) Launchpad Step 5 -> complete updates CA row in PG16 stores to ACTIVE without touching US/EU/UK
            self.assertEqual((await _req(self.pg_app, "POST", "/api/v2/launchpad/complete", headers=H_CA)).status_code, 409)
            self.assertEqual((await _req(self.pg_app, "POST", "/api/v2/launchpad/run-step5-e2e", headers=H_CA)).status_code, 200)
            done = await _req(self.pg_app, "POST", "/api/v2/launchpad/complete", headers=H_CA)
            self.assertEqual(done.status_code, 200)
            self.assertEqual(done.json()["store_status"], "ACTIVE")

            conn = connect_pg(self.runtime_dsn)
            try:
                for sid, expected in (
                    (MOMCOZY_US_STORE_ID, "ACTIVE"),
                    (MOMCOZY_EU_STORE_ID, "ACTIVE"),
                    (MOMCOZY_UK_STORE_ID, "READ_ONLY"),
                    (MOMCOZY_CA_STORE_ID, "ACTIVE"),
                ):
                    with tenant_store_transaction(conn, {"tenant_id": MOMCOZY_TENANT_ID, "store_id": sid}) as cur:
                        cur.execute("SELECT store_status FROM stores WHERE store_id = %s", (sid,))
                        self.assertEqual(cur.fetchone()[0], expected)
            finally:
                conn.close()

            # 5) Clearance, return routing, retention, stale-source gate + sync recovery + routine dry-run persist into PG16 proposals
            clr = await _req(self.pg_app, "POST", "/api/v2/fulfillment/clearance/SKU-MC-W03/propose", headers=H_US)
            ret = await _req(self.pg_app, "POST", "/api/v2/fulfillment/returns/BUYER_MISUNDERSTANDING/route", headers=H_US)
            rtn = await _req(self.pg_app, "POST", "/api/v2/retention/actions", headers=H_US, json_body={"action_key": "SKIP_SAVE"})
            dry_blocked = await _req(self.pg_app, "POST", "/api/v2/routines/RT-03/dry-run", headers=H_US, json_body={})
            self.assertEqual(dry_blocked.status_code, 200)
            self.assertEqual(dry_blocked.json()["status"], "BLOCKED_STALE_SOURCE")
            self.assertIsNone(dry_blocked.json()["created_proposal_id"])
            synced = await _req(self.pg_app, "POST", "/api/v2/governance/sync-sources", headers=H_US)
            self.assertEqual(synced.status_code, 200)
            self.assertTrue(synced.json()["all_fresh"])
            dry = await _req(self.pg_app, "POST", "/api/v2/routines/RT-03/dry-run", headers=H_US, json_body={})
            for resp in (clr, ret, rtn, dry):
                self.assertEqual(resp.status_code, 200, resp.text)
            self.assertEqual(dry.json()["status"], "PROPOSAL_READY")
            self.assertIsNotNone(dry.json()["created_proposal_id"])
            for pid in (
                clr.json()["proposal_id"],
                ret.json()["proposal_id"],
                rtn.json()["proposal_id"],
                dry.json()["created_proposal_id"],
            ):
                self.assertEqual((await _req(self.pg_app, "GET", f"/api/v2/proposals/{pid}", headers=H_US)).status_code, 200)
                self.assertEqual((await _req(self.pg_app, "GET", f"/api/v2/proposals/{pid}", headers=H_EU)).status_code, 404)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
