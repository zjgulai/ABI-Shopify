"""Wave 8 tests: 3-layer brand decoupling, zero leakage (API/SSR/portal), dynamic floors, and PG16 RLS."""

from __future__ import annotations

import asyncio
import atexit
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKBENCH_DIR = REPO_ROOT / "apps" / "workbench"
PORTAL_BUILDER = REPO_ROOT / "scripts" / "v2" / "build_public_portal.py"
DOCKERFILES_DIR = REPO_ROOT / "deploy" / "v2" / "dockerfiles"
MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"
RUNTIME_ROLE = "abi_app_runtime"
PG16_DB_NAME = "abi_control_plane_w8"

PY_SUBPATHS = (
    "",
    "packages/control-plane",
    "packages/operators",
    "packages/sandbox",
    "packages/orchestrator",
    "packages/connectors",
    "packages/mcp-gateway",
)
for _rel in PY_SUBPATHS:
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.db import connect_pg, find_pg16_binary, tenant_store_transaction  # noqa: E402
from control_plane.repository import (  # noqa: E402
    InMemoryControlPlaneRepository,
    PostgresControlPlaneRepository,
)
from packages.operators.base import ContractViolationError  # noqa: E402
from packages.operators.compliance_ops import audit_product_compliance  # noqa: E402
from packages.operators.finance_ops import compute_cm_waterfall, simulate_promo_stacking  # noqa: E402
from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402
from packages.operators.strategy_media_ops import build_strategy_and_pricing_matrix  # noqa: E402

REF_TIME = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
FUTURE = REF_TIME + timedelta(days=180)

LEAK_TOKENS: tuple[str, ...] = (
    "Momcozy",
    "momcozy",
    "S12 Pro",
    "吸奶器",
    "鸭嘴阀",
    "母婴",
    "哺乳",
    "Elvie",
    "Willow",
)

COMPONENTS_BRAND_RE = re.compile(
    r"Momcozy|momcozy|S12 Pro|M9|M10|吸奶器|鸭嘴阀|母婴|哺乳|Elvie|Willow|28%|28\.0%"
)
BACKEND_BRAND_RE = re.compile(
    r"Momcozy|momcozy|S12 Pro|M9|M10|吸奶器|鸭嘴阀|母婴|哺乳|Elvie|Willow"
)
NORDIC_PACK_FORBIDDEN_RE = re.compile(
    r"Momcozy|momcozy|吸奶器|S12 Pro|M9|M10|鸭嘴阀|母婴|哺乳|Elvie|Willow|FDA|CPC|漏奶|断奶"
)
COMPAT_ALIAS_ALLOW_RE = re.compile(
    r"MomcozyDiagnosticBundle|load_momcozy_diagnostic_bundle"
)

REQUIRED_RLS_TABLES = (
    "tenants",
    "brands",
    "stores",
    "ledger_mutations",
    "waitpoints",
    "policy_field_exceptions",
    "audit_denominator_ledger",
    "proposals",
    "proposal_review_notes",
)

NORDIC_API_GET_ROUTES: tuple[str, ...] = (
    "/api/v2/stores",
    "/api/v2/cockpit/overview",
    "/api/v2/proposals",
    "/api/v2/ledger",
    "/api/v2/catalog/overview",
    "/api/v2/catalog/strategy-media",
    "/api/v2/growth/overview",
    "/api/v2/finance/reconciliation",
    "/api/v2/launchpad/state",
    "/api/v2/routines/overview",
    "/api/v2/fulfillment/overview",
    "/api/v2/retention/overview",
    "/api/v2/governance/overview",
    "/api/v2/governance/sop-search",
)

ALL_SSR_PAGES: tuple[str, ...] = (
    "/cockpit",
    "/approvals",
    "/catalog",
    "/growth",
    "/routines",
    "/governance",
    "/launchpad",
)


def _find_leaks(text: str) -> list[str]:
    return [tok for tok in LEAK_TOKENS if tok in text]


def _alloc_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return int(sock.getsockname()[1])


def _wait_ready(
    url: str,
    proc: subprocess.Popen[str],
    *,
    headers: dict[str, str] | None = None,
    timeout_sec: float = 35.0,
) -> None:
    deadline = time.monotonic() + timeout_sec
    last_err = ""
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"Process exited early (rc={proc.returncode}) for {url}:\n{out}")
        try:
            resp = httpx.get(url, headers=headers, timeout=2.5)
            if resp.status_code < 500:
                return
            last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as exc:
            last_err = repr(exc)
        time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for {url} (last_err={last_err})")


def _stop_proc(proc: subprocess.Popen[str] | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)
    if proc.stdout is not None:
        proc.stdout.close()


def _pythonpath_value() -> str:
    return os.pathsep.join(
        str((REPO_ROOT / rel).resolve()) if rel else str(REPO_ROOT)
        for rel in PY_SUBPATHS
    )


async def _asgi_req(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str],
    json_body: Any = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers, json=json_body)


def _pgcode(exc: Exception) -> str | None:
    return getattr(exc, "pgcode", None) or getattr(exc, "sqlstate", None)


class _IsolatedPG16ClusterW8:
    """Ephemeral Unix-socket PG16 cluster under /tmp/abi_pg16_w8_<pid>."""

    def __init__(self) -> None:
        self.base_dir = Path(f"/tmp/abi_pg16_w8_{os.getpid()}")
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

        version_out = self._run([psql_bin, "--version"]).stdout.strip()
        if " 16." not in version_out:
            raise RuntimeError(f"Expected PostgreSQL 16 binary, got: {version_out}")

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
        with (self.data_dir / "postgresql.conf").open("a", encoding="utf-8") as fh:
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
                f"CREATE DATABASE {PG16_DB_NAME};",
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
                PG16_DB_NAME,
                "-v",
                "ON_ERROR_STOP=1",
                "-f",
                str(path),
            ]
        )

    def dsn(self, user: str) -> str:
        return f"host={self.base_dir} dbname={PG16_DB_NAME} user={user}"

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


class TestWave8StaticContaminationAndPackaging(unittest.TestCase):
    def test_components_operators_control_plane_and_packs_zero_brand_hardcoding(self) -> None:
        comp_hits: list[str] = []
        comp_root = WORKBENCH_DIR / "src" / "components"
        for path in sorted(comp_root.rglob("*")):
            if not path.is_file() or path.suffix not in {".ts", ".tsx"}:
                continue
            text = path.read_text(encoding="utf-8")
            for m in COMPONENTS_BRAND_RE.finditer(text):
                ln = text.count("\n", 0, m.start()) + 1
                comp_hits.append(f"{path.relative_to(REPO_ROOT)}:{ln}:{m.group(0)!r}")
        self.assertEqual(comp_hits, [], f"Brand hardcoding in components: {comp_hits}")

        op_hits: list[str] = []
        for path in sorted((REPO_ROOT / "packages" / "operators").rglob("*.py")):
            if "pack_registry" in path.parts:
                continue
            for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if COMPAT_ALIAS_ALLOW_RE.search(line):
                    continue
                m = BACKEND_BRAND_RE.search(line)
                if m:
                    op_hits.append(f"{path.relative_to(REPO_ROOT)}:{idx}:{m.group(0)!r}")
        self.assertEqual(op_hits, [], f"Brand hardcoding in operators: {op_hits}")

        cp_hits: list[str] = []
        cp_root = REPO_ROOT / "packages" / "control-plane" / "control_plane"
        for fname in (
            "app.py",
            "middleware.py",
            "context.py",
            "catalog_growth_service.py",
            "lifecycle_service.py",
        ):
            path = cp_root / fname
            text = path.read_text(encoding="utf-8")
            for m in BACKEND_BRAND_RE.finditer(text):
                ln = text.count("\n", 0, m.start()) + 1
                cp_hits.append(f"{path.relative_to(REPO_ROOT)}:{ln}:{m.group(0)!r}")
        self.assertEqual(cp_hits, [], f"Brand hardcoding in control-plane core: {cp_hits}")

        pack_hits: list[str] = []
        for folder in (
            REPO_ROOT / "packs" / "brands" / "nordic-home-demo",
            REPO_ROOT / "packs" / "verticals" / "home-appliances",
        ):
            self.assertTrue(folder.is_dir(), f"Missing pack directory: {folder}")
            for path in sorted(folder.rglob("*")):
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8")
                for m in NORDIC_PACK_FORBIDDEN_RE.finditer(text):
                    ln = text.count("\n", 0, m.start()) + 1
                    pack_hits.append(f"{path.relative_to(REPO_ROOT)}:{ln}:{m.group(0)!r}")
        self.assertEqual(pack_hits, [], f"Maternal terms leaked into Nordic/Home packs: {pack_hits}")

    def test_four_dockerfiles_copy_packs_without_legacy_copies(self) -> None:
        for svc in ("control-plane", "orchestrator", "sandbox"):
            text = (DOCKERFILES_DIR / f"{svc}.Dockerfile").read_text(encoding="utf-8")
            with self.subTest(dockerfile=f"{svc}.Dockerfile"):
                self.assertIn("COPY packs ./packs", text)
                self.assertLess(text.index("COPY packs ./packs"), text.index("chmod -R a+rX /app"))
                self.assertNotIn("COPY src", text)
                self.assertNotIn("COPY kb/site", text)

        wb_text = (DOCKERFILES_DIR / "workbench.Dockerfile").read_text(encoding="utf-8")
        self.assertIn("COPY packs /src/packs", wb_text)
        self.assertLess(wb_text.index("COPY packs /src/packs"), wb_text.index("npm run build"))
        self.assertIn("COPY --from=builder --chown=10001:10001 /src/packs /app/packs", wb_text)
        self.assertIn("ABI_PACKS_DIR=/app/packs", wb_text)
        self.assertNotIn("COPY src", wb_text)
        self.assertNotIn("COPY kb/site", wb_text)


class TestWave8DynamicFloorComplianceAndPortal(unittest.TestCase):
    def test_30pct_cm3_passes_momcozy_and_blocks_nordic_in_finance_and_strategy(self) -> None:
        registry = get_default_pack_registry()
        momcozy = registry.get_brand_pack("momcozy-demo")
        nordic = registry.get_brand_pack("nordic-home-demo")

        # 1) finance_ops.compute_cm_waterfall: net_revenue=1000, costs=700 -> CM3 = 30.0%
        wf_payload = {
            "tenant_id": "tnt_eval",
            "store_id": "str_eval",
            "net_revenue": "1000.00",
            "cogs": "400.00",
            "fulfillment_and_packaging_cost": "100.00",
            "payment_fee_cost": "50.00",
            "ad_spend_total": "150.00",
        }
        wf_mc = compute_cm_waterfall(wf_payload, brand_pack=momcozy)
        wf_na = compute_cm_waterfall(wf_payload, brand_pack=nordic)
        self.assertEqual(wf_mc.cm3_pct, Decimal("30.0"))
        self.assertEqual(wf_mc.cm3_floor_pct, Decimal("28.0"))
        self.assertTrue(wf_mc.is_above_floor)
        self.assertEqual(wf_na.cm3_pct, Decimal("30.0"))
        self.assertEqual(wf_na.cm3_floor_pct, Decimal("32.0"))
        self.assertFalse(wf_na.is_above_floor)

        # 2) finance_ops.simulate_promo_stacking: subtotal=100, cogs=45, fulfill=10, fee=5%, ad=10 -> CM3 = 30.0%
        promo_payload = {
            "tenant_id": "tnt_eval",
            "store_id": "str_eval",
            "order_subtotal": "100.00",
            "order_cogs": "45.00",
            "order_fulfillment_cost": "10.00",
            "payment_fee_rate": "0.05",
            "ad_cost_allocated": "10.00",
            "coupon_codes": [],
            "auto_discounts": [],
        }
        pr_mc = simulate_promo_stacking(promo_payload, brand_pack=momcozy)
        pr_na = simulate_promo_stacking(promo_payload, brand_pack=nordic)
        self.assertTrue(pr_mc.passed)
        self.assertNotIn("CM3_FLOOR_BREACH", pr_mc.block_codes)
        self.assertFalse(pr_na.passed)
        self.assertIn("CM3_FLOOR_BREACH", pr_na.block_codes)

        # 3) strategy_media_ops.build_strategy_and_pricing_matrix: exact 30.0% after-coupon CM3
        # target=100, coupon=0%, var_rate=0.029+0.071=0.10, fixed=60 -> CM3 = 30.0%
        sm_payload = {
            "tenant_id": "tnt_eval",
            "store_id": "str_eval",
            "sku": "SKU-EVAL-30",
            "product_name": "AirPure Eval Unit",
            "core_selling_point": "CADR 420 静音节能净化",
            "enforce_floor": True,
            "sku_roles": [
                {
                    "role": "MAIN",
                    "role_label": "主推单品",
                    "sku": "SKU-EVAL-30",
                    "title": "主推机型",
                    "unit_cogs": "45.00",
                    "fulfillment_cost": "15.00",
                    "target_price": "100.00",
                    "coupon_discount_pct": "0.0",
                },
                {
                    "role": "BUNDLE",
                    "role_label": "组合套装",
                    "sku": "SKU-EVAL-BND",
                    "title": "整机含滤芯套装",
                    "unit_cogs": "80.00",
                    "fulfillment_cost": "20.00",
                    "target_price": "200.00",
                    "coupon_discount_pct": "0.0",
                },
                {
                    "role": "GIFT",
                    "role_label": "随单赠品",
                    "sku": "SKU-EVAL-GIFT",
                    "title": "香薰片随单礼",
                    "unit_cogs": "4.00",
                    "fulfillment_cost": "2.00",
                    "target_price": "0.00",
                    "coupon_discount_pct": "0.0",
                },
                {
                    "role": "ACCESSORY",
                    "role_label": "替换配件",
                    "sku": "SKU-EVAL-FLT",
                    "title": "HEPA-13 替换滤芯",
                    "unit_cogs": "15.00",
                    "fulfillment_cost": "5.00",
                    "target_price": "60.00",
                    "coupon_discount_pct": "0.0",
                },
            ],
        }
        sm_mc = build_strategy_and_pricing_matrix(sm_payload, brand_pack=momcozy)
        self.assertEqual(sm_mc.cm3_floor_pct, Decimal("28.0"))
        self.assertFalse(sm_mc.any_below_floor)
        main_row = next(r for r in sm_mc.rows if r.role == "MAIN")
        self.assertEqual(main_row.after_coupon_cm3_pct, Decimal("30.0"))

        with self.assertRaises(ContractViolationError) as cm:
            build_strategy_and_pricing_matrix(sm_payload, brand_pack=nordic)
        self.assertIn("CM3_FLOOR_BREACH", str(cm.exception))

    def test_compliance_ops_nordic_requires_ul_fcc_ce_rohs_not_fda_cpc(self) -> None:
        registry = get_default_pack_registry()
        nordic = registry.get_brand_pack("nordic-home-demo")

        base_payload: dict[str, Any] = {
            "tenant_id": "tnt_nordic_home",
            "store_id": "str_nordic_us",
            "sku": "SKU-NA-H13",
            "entity_gid": "gid://shopify/Product/8801001",
            "product_type": "HEPA Air Purifier",
            "title": "NordicAir AirPure H13 Silent Air Purifier",
            "description": "True HEPA-13 filtration compatible with standard 110V home outlets.",
            "price": "239.99",
            "inventory_quantity": 64,
            "target_markets": ["US", "EU"],
            "certifications": [
                {"cert_type": "UL", "certificate_id": "UL-2026-001", "market": "US", "expires_at": FUTURE.isoformat()},
                {"cert_type": "FCC", "certificate_id": "FCC-2026-001", "market": "US", "expires_at": FUTURE.isoformat()},
                {"cert_type": "CE", "certificate_id": "CE-2026-001", "market": "EU", "expires_at": FUTURE.isoformat()},
                {"cert_type": "ROHS", "certificate_id": "ROHS-2026-001", "market": "EU", "expires_at": FUTURE.isoformat()},
            ],
            "specs": {"hepa_grade": "H13", "cadr_m3h": 420},
            "verified_spec_source": {"hepa_grade": "H13", "cadr_m3h": 420},
            "metafields": [{"namespace": "custom", "key": "spec_sheet", "value": {"cadr_m3h": 420}}],
            "reference_time": REF_TIME.isoformat(),
        }

        ok_res = audit_product_compliance(base_payload, brand_pack=nordic)
        self.assertTrue(ok_res.passed, f"Expected Nordic compliance pass without FDA/CPC: {ok_res.blocking_violations}")

        # Missing US UL & EU ROHS must block; must never demand FDA/CPC.
        missing_certs = dict(base_payload)
        missing_certs["certifications"] = [
            {"cert_type": "FCC", "certificate_id": "FCC-2026-001", "market": "US", "expires_at": FUTURE.isoformat()},
            {"cert_type": "CE", "certificate_id": "CE-2026-001", "market": "EU", "expires_at": FUTURE.isoformat()},
        ]
        miss_res = audit_product_compliance(missing_certs, brand_pack=nordic)
        self.assertFalse(miss_res.passed)
        miss_msgs = " | ".join(v.message for v in miss_res.blocking_violations)
        self.assertIn("UL", miss_msgs)
        self.assertIn("ROHS", miss_msgs)
        self.assertNotIn("FDA", miss_msgs)
        self.assertNotIn("CPC", miss_msgs)

        # Home-appliance forbidden medical/exaggerated claim must block.
        claim_bad = dict(base_payload)
        claim_bad["description"] = "Proven to cure asthma and 治愈哮喘 in every bedroom."
        claim_res = audit_product_compliance(claim_bad, brand_pack=nordic)
        self.assertFalse(claim_res.passed)
        self.assertTrue(any("CLAIM" in v.rule_code for v in claim_res.blocking_violations))

    def test_public_portal_brand_pack_nordic_zero_leak_and_momcozy_check(self) -> None:
        check_proc = subprocess.run(
            [sys.executable, str(PORTAL_BUILDER), "--check"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(check_proc.returncode, 0, check_proc.stderr)
        self.assertIn("PORTAL_CHECK_OK", check_proc.stdout)

        with tempfile.TemporaryDirectory(prefix="abi_w8_portal_") as td:
            out_html = Path(td) / "index.html"
            build_proc = subprocess.run(
                [
                    sys.executable,
                    str(PORTAL_BUILDER),
                    "--brand-pack",
                    "nordic-home-demo",
                    "--output",
                    str(out_html),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(build_proc.returncode, 0, build_proc.stderr)
            html_text = out_html.read_text(encoding="utf-8")
            self.assertIn("NordicAir", html_text)
            self.assertIn("<svg", html_text)
            self.assertIn('[data-theme="dark"]', html_text)
            self.assertEqual(_find_leaks(html_text), [], f"Portal leak: {_find_leaks(html_text)}")

            bad_proc = subprocess.run(
                [
                    sys.executable,
                    str(PORTAL_BUILDER),
                    "--brand-pack",
                    "missing-brand-pack",
                    "--output",
                    str(Path(td) / "missing.html"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bad_proc.returncode, 2)


class TestWave8ApiSsrAndDualModeZeroLeak(unittest.TestCase):
    def test_all_14_control_plane_api_routes_zero_leak_for_nordic_us_and_eu(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(seed_momcozy=True))

        async def _run() -> None:
            for store_id in ("str_nordic_us", "str_nordic_eu"):
                headers = {
                    "x-brand-id": "nordic-home-demo",
                    "x-tenant-id": "tnt_nordic_home",
                    "x-store-id": store_id,
                }
                for route in NORDIC_API_GET_ROUTES:
                    resp = await _asgi_req(app, "GET", route, headers=headers)
                    with self.subTest(store_id=store_id, route=route):
                        self.assertEqual(resp.status_code, 200, f"{store_id} {route}: {resp.text[:300]}")
                        leaks = _find_leaks(resp.text)
                        self.assertEqual(leaks, [], f"Leak {leaks} on {store_id} {route}")
                        if route == "/api/v2/stores":
                            self.assertEqual(resp.json()["total"], 2)

        asyncio.run(_run())

    def test_nordic_screen14_dual_mode_zero_drift_and_all_7_ssr_pages_zero_leak(self) -> None:
        build_id = WORKBENCH_DIR / ".next" / "BUILD_ID"
        self.assertTrue(build_id.is_file(), f"Missing {build_id}. Run `cd apps/workbench && npm run build` first.")
        next_bin = WORKBENCH_DIR / "node_modules" / ".bin" / "next"
        self.assertTrue(next_bin.is_file(), f"Missing Next CLI at {next_bin}")

        cp_port, sa_port, lp_port = _alloc_free_port(), _alloc_free_port(), _alloc_free_port()
        cp_proc: subprocess.Popen[str] | None = None
        sa_proc: subprocess.Popen[str] | None = None
        lp_proc: subprocess.Popen[str] | None = None

        try:
            cp_env = {**os.environ, "PYTHONPATH": _pythonpath_value()}
            cp_env.pop("DATABASE_URL", None)
            cp_proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "control_plane.app:app", "--host", "127.0.0.1", "--port", str(cp_port), "--log-level", "warning"],
                cwd=str(REPO_ROOT), env=cp_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )

            sa_env = {**os.environ, "PORT": str(sa_port), "HOSTNAME": "127.0.0.1"}
            sa_env.pop("CONTROL_PLANE_URL", None)
            sa_proc = subprocess.Popen(
                [str(next_bin), "start", "-H", "127.0.0.1", "-p", str(sa_port)],
                cwd=str(WORKBENCH_DIR), env=sa_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )

            lp_env = {**os.environ, "CONTROL_PLANE_URL": f"http://127.0.0.1:{cp_port}", "PORT": str(lp_port), "HOSTNAME": "127.0.0.1"}
            lp_proc = subprocess.Popen(
                [str(next_bin), "start", "-H", "127.0.0.1", "-p", str(lp_port)],
                cwd=str(WORKBENCH_DIR), env=lp_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )

            nordic_us_hdrs = {
                "x-brand-id": "nordic-home-demo",
                "x-tenant-id": "tnt_nordic_home",
                "x-store-id": "str_nordic_us",
            }
            _wait_ready(f"http://127.0.0.1:{cp_port}/healthz", cp_proc)
            _wait_ready(f"http://127.0.0.1:{sa_port}/api/v2/catalog/strategy-media", sa_proc, headers=nordic_us_hdrs)
            _wait_ready(f"http://127.0.0.1:{lp_port}/api/v2/catalog/strategy-media", lp_proc, headers=nordic_us_hdrs)

            with httpx.Client(timeout=15.0) as client:
                # 1) Dual-brand Screen 14 STANDALONE vs LIVE_PROXY 0.0pp / $0.00 zero drift
                dual_brand_stores = (
                    ("nordic-home-demo", "tnt_nordic_home", "str_nordic_us", "USD", "$", 32.0, 37.1),
                    ("nordic-home-demo", "tnt_nordic_home", "str_nordic_eu", "EUR", "€", 32.0, 37.1),
                    ("momcozy-demo", "tnt_momcozy", "str_momcozy_us", "USD", "$", 28.0, 29.4),
                )
                for brand_id, tenant_id, store_id, cur_code, cur_sym, floor_pct, main_margin in dual_brand_stores:
                    hdrs = {"x-brand-id": brand_id, "x-tenant-id": tenant_id, "x-store-id": store_id}
                    sa_r = client.get(f"http://127.0.0.1:{sa_port}/api/v2/catalog/strategy-media", headers=hdrs)
                    lp_r = client.get(f"http://127.0.0.1:{lp_port}/api/v2/catalog/strategy-media", headers=hdrs)
                    self.assertEqual(sa_r.status_code, 200, sa_r.text[:250])
                    self.assertEqual(lp_r.status_code, 200, lp_r.text[:250])
                    sa, lp = sa_r.json(), lp_r.json()
                    with self.subTest(brand_id=brand_id, store_id=store_id):
                        self.assertEqual(sa["context"]["currency_code"], cur_code)
                        self.assertEqual(lp["context"]["currency_code"], cur_code)
                        self.assertEqual(sa["context"]["currency_symbol"], cur_sym)
                        self.assertEqual(lp["context"]["currency_symbol"], cur_sym)
                        self.assertEqual(sa["decision_cards"]["cm3_floor_pct"], floor_pct)
                        self.assertEqual(lp["decision_cards"]["cm3_floor_pct"], floor_pct)
                        for k in (
                            "opportunity_band_display",
                            "breakeven_and_target_display",
                            "breakeven_price",
                            "target_price",
                            "cm3_floor_pct",
                        ):
                            self.assertEqual(sa["decision_cards"][k], lp["decision_cards"][k], f"{store_id}.{k}")
                        for k in (
                            "sample_count",
                            "top_band_share_pct",
                            "hhi_index",
                            "opportunity_band_label",
                            "opportunity_band_min",
                            "opportunity_band_max",
                            "recommended_price",
                            "bands",
                        ):
                            self.assertEqual(sa["valley_analysis"][k], lp["valley_analysis"][k], f"{store_id}.valley.{k}")
                        self.assertEqual(len(sa["pricing_matrix"]), 4)
                        self.assertEqual(len(lp["pricing_matrix"]), 4)
                        for idx, (sa_row, lp_row) in enumerate(zip(sa["pricing_matrix"], lp["pricing_matrix"])):
                            for rk in (
                                "role",
                                "sku",
                                "cost_and_fulfillment_display",
                                "breakeven_display",
                                "target_price_display",
                                "after_coupon_price_display",
                                "net_margin_pct",
                                "net_margin_display",
                                "below_floor",
                            ):
                                self.assertEqual(sa_row[rk], lp_row[rk], f"{store_id}.row[{idx}].{rk}")
                        self.assertEqual(sa["pricing_matrix"][0]["net_margin_pct"], main_margin)
                        self.assertEqual(lp["pricing_matrix"][0]["net_margin_pct"], main_margin)
                        if brand_id == "nordic-home-demo":
                            self.assertEqual(_find_leaks(sa_r.text), [])
                            self.assertEqual(_find_leaks(lp_r.text), [])

                # NordicAir package-draft guardrails (32.0% floor breach & appliance forbidden claim -> 422)
                for bad_body in ({"target_price": 199.99}, {"video_scripts": ["可以治愈哮喘"]}):
                    for mode_name, port in (("STANDALONE", sa_port), ("LIVE_PROXY", lp_port)):
                        bad_r = client.post(
                            f"http://127.0.0.1:{port}/api/v2/catalog/strategy-media/package-draft",
                            headers=nordic_us_hdrs,
                            json=bad_body,
                        )
                        self.assertEqual(bad_r.status_code, 422, f"{mode_name} {bad_body}: {bad_r.text[:200]}")

                for mode_name, port in (("STANDALONE", sa_port), ("LIVE_PROXY", lp_port)):
                    ok_r = client.post(
                        f"http://127.0.0.1:{port}/api/v2/catalog/strategy-media/package-draft",
                        headers=nordic_us_hdrs,
                        json={},
                    )
                    self.assertEqual(ok_r.status_code, 200, f"{mode_name}: {ok_r.text[:200]}")
                    self.assertEqual(ok_r.json()["draft_status"], "DRAFT")
                    self.assertEqual(_find_leaks(ok_r.text), [])

                # 2) All 7 Next.js SSR pages under BOTH STANDALONE & LIVE_PROXY for NordicAir -> 0 leaks!
                nordic_cookie = "abi_brand_id=nordic-home-demo; abi_tenant_id=tnt_nordic_home; abi_store_id=str_nordic_us"
                ssr_headers = {**nordic_us_hdrs, "cookie": nordic_cookie}
                for mode_name, port in (("STANDALONE", sa_port), ("LIVE_PROXY", lp_port)):
                    for page in ALL_SSR_PAGES:
                        resp = client.get(f"http://127.0.0.1:{port}{page}", headers=ssr_headers)
                        with self.subTest(mode=mode_name, page=page):
                            self.assertEqual(resp.status_code, 200, f"{mode_name} {page}: rc={resp.status_code}")
                            self.assertIn("NordicAir", resp.text)
                            leaks = _find_leaks(resp.text)
                            self.assertEqual(leaks, [], f"SSR leak {leaks} on {mode_name} {page}")
        finally:
            _stop_proc(lp_proc)
            _stop_proc(sa_proc)
            _stop_proc(cp_proc)


class TestWave8Pg16CrossBrandRlsAnd403Isolation(unittest.TestCase):
    cluster: _IsolatedPG16ClusterW8
    admin_dsn: str
    runtime_dsn: str
    pg_repo: PostgresControlPlaneRepository
    pg_app: Any

    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = _IsolatedPG16ClusterW8()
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
                        GRANT USAGE ON SCHEMA public TO {RUNTIME_ROLE};
                        GRANT SELECT, INSERT, UPDATE ON
                            tenants, brands, stores, waitpoints, policy_field_exceptions, proposals
                            TO {RUNTIME_ROLE};
                        GRANT SELECT, INSERT ON
                            ledger_mutations, proposal_review_notes, audit_denominator_ledger
                            TO {RUNTIME_ROLE};
                        """
                    )
                conn.commit()
            finally:
                conn.close()

            cls.pg_repo = PostgresControlPlaneRepository(cls.runtime_dsn)
            # Idempotent dual-brand benchmark seed (run twice to verify zero-error idempotency).
            cls.pg_repo.seed_benchmark()
            cls.pg_repo.seed_benchmark()
            cls.pg_app = create_app(repository=cls.pg_repo)
        except Exception:
            cls.cluster.cleanup()
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        base_dir = cls.cluster.base_dir
        cls.cluster.cleanup()
        if base_dir.exists():
            shutil.rmtree(base_dir, ignore_errors=True)

    def test_force_rls_enforced_and_cross_brand_read_write_blocked(self) -> None:
        # 1) Verify all 9 tables have ENABLE + FORCE ROW LEVEL SECURITY.
        admin_conn = connect_pg(self.admin_dsn)
        try:
            with admin_conn.cursor() as cur:
                cur.execute(
                    "SELECT relname, relrowsecurity, relforcerowsecurity "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND relname = ANY(%s)",
                    (list(REQUIRED_RLS_TABLES),),
                )
                rls_map = {r[0]: (bool(r[1]), bool(r[2])) for r in cur.fetchall()}
        finally:
            admin_conn.close()
        self.assertEqual(set(rls_map.keys()), set(REQUIRED_RLS_TABLES))
        for tbl, (enabled, forced) in rls_map.items():
            self.assertTrue(enabled and forced, f"Table {tbl} missing FORCE RLS: {(enabled, forced)}")

        ctx_mc = RequestTenantStoreContext(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            brand_id="momcozy-demo",
            myshopify_domain="momcozy-us.myshopify.com",
        )
        ctx_na = RequestTenantStoreContext(
            tenant_id="tnt_nordic_home",
            store_id="str_nordic_us",
            brand_id="nordic-home-demo",
            myshopify_domain="nordicair-us.myshopify.com",
        )

        # 2) Read isolation under non-superuser runtime role.
        mc_stores = self.pg_repo.list_stores(ctx_mc)
        na_stores = self.pg_repo.list_stores(ctx_na)
        self.assertEqual(len(mc_stores), 4)
        self.assertEqual(len(na_stores), 2)
        self.assertTrue(all(s["tenant_id"] == "tnt_momcozy" for s in mc_stores))
        self.assertTrue(all(s["tenant_id"] == "tnt_nordic_home" for s in na_stores))

        mc_props = self.pg_repo.list_proposals(ctx_mc)
        na_props = self.pg_repo.list_proposals(ctx_na)
        self.assertGreaterEqual(len(mc_props), 1)
        self.assertGreaterEqual(len(na_props), 1)
        self.assertTrue(all(p["tenant_id"] == "tnt_momcozy" for p in mc_props))
        self.assertTrue(all(p["tenant_id"] == "tnt_nordic_home" for p in na_props))
        self.assertEqual(_find_leaks(json.dumps(na_props, ensure_ascii=False)), [])

        # 3) Direct cross-brand INSERT attempts blocked by PG16 RLS WITH CHECK (SQLSTATE 42501).
        rt_conn = connect_pg(self.runtime_dsn)
        try:
            for active_ctx, forged_tenant, forged_store, pid in (
                (ctx_na, "tnt_momcozy", "str_momcozy_us", "PROP-FORGED-MC-01"),
                (ctx_mc, "tnt_nordic_home", "str_nordic_us", "PROP-FORGED-NA-01"),
            ):
                with self.subTest(active=active_ctx.tenant_id, forged=forged_tenant):
                    with self.assertRaises(Exception) as exc_ctx:
                        with tenant_store_transaction(rt_conn, active_ctx) as cur:
                            cur.execute(
                                "INSERT INTO proposals (tenant_id, store_id, proposal_id, entity_gid, "
                                "title, autonomy_level, status, dry_run_diff_json, gate_results_json, evidences_json) "
                                "VALUES (%s, %s, %s, 'gid://shopify/Product/999', 'Forged Cross-Tenant Write', "
                                "'L2', 'WAITING_APPROVAL', '{}'::jsonb, '[]'::jsonb, '[]'::jsonb)",
                                (forged_tenant, forged_store, pid),
                            )
                    self.assertEqual(_pgcode(exc_ctx.exception), "42501")
                    rt_conn.rollback()
        finally:
            rt_conn.close()

    def test_cross_brand_mixed_headers_return_http_403(self) -> None:
        mixed_cases = (
            {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_nordic_us"},
            {"x-tenant-id": "tnt_nordic_home", "x-store-id": "str_momcozy_us"},
            {
                "x-brand-id": "nordic-home-demo",
                "x-tenant-id": "tnt_momcozy",
                "x-store-id": "str_momcozy_us",
            },
            {
                "x-brand-id": "momcozy-demo",
                "x-tenant-id": "tnt_nordic_home",
                "x-store-id": "str_nordic_us",
            },
            {"x-tenant-id": "tnt_momcozy", "x-store-id": "nordicair-us"},
            {"x-tenant-id": "tnt_nordic_home", "x-store-id": "momcozy-us"},
        )

        async def _run() -> None:
            for hdrs in mixed_cases:
                for route in ("/api/v2/stores", "/api/v2/cockpit/overview", "/api/v2/proposals"):
                    resp = await _asgi_req(self.pg_app, "GET", route, headers=hdrs)
                    with self.subTest(headers=hdrs, route=route):
                        self.assertEqual(resp.status_code, 403, f"Expected 403 for {hdrs} {route}: {resp.text}")

            # Valid NordicAir request against PG16-backed FastAPI app succeeds with 2 stores & 0 leaks.
            ok_resp = await _asgi_req(
                self.pg_app,
                "GET",
                "/api/v2/stores",
                headers={
                    "x-brand-id": "nordic-home-demo",
                    "x-tenant-id": "tnt_nordic_home",
                    "x-store-id": "str_nordic_us",
                },
            )
            self.assertEqual(ok_resp.status_code, 200, ok_resp.text)
            self.assertEqual(ok_resp.json()["total"], 2)
            self.assertEqual(_find_leaks(ok_resp.text), [])

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
