"""Wave 6 native engines verification tests (dual-env: .venv-v2 native vs system python3 fallback)."""

from __future__ import annotations

import atexit
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
for _rel in ("", "packages/control-plane", "packages/operators", "packages/sandbox", "packages/orchestrator", "packages/connectors", "packages/mcp-gateway"):
    _entry = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

from connectors import OrderLakehouse, SilverOrderHeader, SilverOrderLine, detect_lake_engine  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.db import _apply_local_rls_context, connect_pg, find_pg16_binary, tenant_store_transaction  # noqa: E402
from control_plane.seed_data import MOMCOZY_BRAND_ID, MOMCOZY_DOMAIN, MOMCOZY_STORE_ID, MOMCOZY_TENANT_ID  # noqa: E402
from packages.operators.strategy_media_ops import build_launch_media_pack  # noqa: E402
from packages.operators.visual_theme_ops import audit_product_image  # noqa: E402
import sandbox.liquid_sandbox as pkg_liquid  # noqa: E402
from sandbox.checkout_e2e import RUNNER_LOCAL_HTTP, RUNNER_PLAYWRIGHT, CheckoutE2EScenario, detect_checkout_runner, run_checkout_e2e_verification  # noqa: E402
from sandbox.liquid_sandbox import ENGINE_PYTHON_FALLBACK, ENGINE_RUBY_STRICT2, audit_liquid_template, detect_liquid_engine  # noqa: E402

MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"
RUNTIME_ROLE = "abi_app_runtime"
DB_NAME = "abi_w6_native"

EXPECTED_RLS_TABLES = (
    "audit_denominator_ledger",
    "brands",
    "ledger_mutations",
    "policy_field_exceptions",
    "proposal_review_notes",
    "proposals",
    "stores",
    "tenants",
    "waitpoints",
)


def _require_native_engines() -> bool:
    return Path(sys.prefix).name == ".venv-v2" or os.getenv("ABI_REQUIRE_NATIVE_ENGINES") == "1"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I4s", len(data), chunk_type) + data + struct.pack(">I", crc)


def _make_png(width: int, height: int, border_rgb: tuple[int, int, int], center_rgb: tuple[int, int, int], border_px: int = 16) -> bytes:
    full_border = bytes(border_rgb) * width
    mid_row = bytes(border_rgb) * border_px + bytes(center_rgb) * (width - border_px * 2) + bytes(border_rgb) * border_px
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(full_border if (y < border_px or y >= height - border_px) else mid_row)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=1))
        + _png_chunk(b"IEND", b"")
    )


def _make_order(
    order_id: str, customer_id: str, y: int, m: int, d: int, net: str,
    *, subtotal: str | None = None, discount: str = "0.00", shipping: str = "0.00",
    tax: str = "0.00", refund: str = "0.00",
) -> SilverOrderHeader:
    return SilverOrderHeader(
        tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID, order_id=order_id,
        customer_id=customer_id, created_at=datetime(y, m, d, 0, 0, tzinfo=timezone.utc),
        currency="USD", subtotal_amount=Decimal(subtotal or net), discount_amount=Decimal(discount),
        shipping_amount=Decimal(shipping), tax_amount=Decimal(tax), refund_amount=Decimal(refund),
        net_revenue=Decimal(net), financial_status="PAID",
    )


def _pgcode(exc: Exception) -> str | None:
    return getattr(exc, "pgcode", None) or getattr(exc, "sqlstate", None)


class _Wave6PG16Cluster:
    """Ephemeral Unix-socket PG 16 cluster under /tmp/abi_pg16_w6_native_<pid>."""

    def __init__(self) -> None:
        self.base_dir = Path(f"/tmp/abi_pg16_w6_native_{os.getpid()}")
        self.data_dir = self.base_dir / "data"
        self.log_file = self.base_dir / "postgres.log"
        self.started = False
        self._cleaned = False

    def _run(self, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, check=check, capture_output=True, text=True)

    def start(self) -> None:
        shutil.rmtree(self.base_dir, ignore_errors=True)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.base_dir, 0o700)
        atexit.register(self.cleanup)

        initdb_bin = find_pg16_binary("initdb")
        pg_ctl_bin = find_pg16_binary("pg_ctl")
        psql_bin = find_pg16_binary("psql")

        self._run([initdb_bin, "-D", str(self.data_dir), "-U", "postgres", "--auth=trust", "--encoding=UTF8", "--locale=C"])
        with (self.data_dir / "postgresql.conf").open("a", encoding="utf-8") as fh:
            fh.write(
                f"\nlisten_addresses = ''\nunix_socket_directories = '{self.base_dir}'\n"
                "fsync = off\nfull_page_writes = off\nsynchronous_commit = off\n"
            )
        self._run([pg_ctl_bin, "-D", str(self.data_dir), "-l", str(self.log_file), "-w", "start"])
        self.started = True
        self._run([psql_bin, "-h", str(self.base_dir), "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", f"CREATE DATABASE {DB_NAME};"])

    def apply_sql_file(self, path: Path) -> None:
        psql_bin = find_pg16_binary("psql")
        self._run([psql_bin, "-h", str(self.base_dir), "-U", "postgres", "-d", DB_NAME, "-v", "ON_ERROR_STOP=1", "-f", str(path)])

    def dsn(self, user: str) -> str:
        return f"host={self.base_dir} dbname={DB_NAME} user={user}"

    def cleanup(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        if self.started and self.data_dir.exists():
            try:
                pg_ctl = find_pg16_binary("pg_ctl")
                if self._run([pg_ctl, "-D", str(self.data_dir), "-m", "fast", "-w", "stop"], check=False).returncode != 0:
                    self._run([pg_ctl, "-D", str(self.data_dir), "-m", "immediate", "-w", "stop"], check=False)
            except Exception:
                pass
            self.started = False
        shutil.rmtree(self.base_dir, ignore_errors=True)


class TestWave6NativeEngines(unittest.TestCase):
    def test_01_order_lakehouse_duckdb_sql_and_fallback_parity(self) -> None:
        expected_engine = "duckdb_parquet" if importlib.util.find_spec("duckdb") is not None else "stdlib_jsonl_archive"
        if _require_native_engines():
            self.assertEqual(expected_engine, "duckdb_parquet")
        self.assertEqual(detect_lake_engine(), expected_engine)

        with tempfile.TemporaryDirectory() as tmp:
            lake = OrderLakehouse(tmp)
            self.assertEqual(lake.lake_engine, expected_engine)

            as_of = datetime(2026, 12, 30, 0, 0, tzinfo=timezone.utc)
            orders = [
                _make_order("O-OLD", "C-OLD", 2026, 5, 1, "999.00"),
                _make_order("O-JUL-1", "C-A", 2026, 7, 10, "150.00", subtotal="160.00", discount="20.00", shipping="10.00", tax="5.00", refund="5.00"),
                _make_order("O-AUG-1", "C-A", 2026, 8, 12, "80.00"),
                _make_order("O-SEP-1", "C-B", 2026, 9, 15, "120.00"),
                _make_order("O-OCT-1", "C-C", 2026, 10, 18, "60.00"),
                _make_order("O-NOV-1", "C-A", 2026, 11, 20, "90.00"),
                _make_order("O-DEC-1", "C-C", 2026, 12, 22, "70.00"),
            ]
            lines = [
                SilverOrderLine(
                    tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID, order_id="O-JUL-1", line_id=f"L-{idx}",
                    sku=f"SKU-{idx}", title=f"Item {idx}", quantity=1, unit_price=Decimal("50.00"),
                    line_discount=Decimal("0.00"), custom_attributes_json=json.dumps({"flange": "24mm"}),
                )
                for idx in (1, 2, 3)
            ]
            lake.upsert_orders(orders, lines)
            # Idempotent duplicate upsert must still count O-JUL-1 revenue 1x.
            lake.upsert_orders([orders[1]], [lines[0]])

            ext = "parquet" if expected_engine == "duckdb_parquet" else "jsonl"
            jul_part = lake.partition_dir(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, "2026-07")
            self.assertTrue((jul_part / f"silver_orders.{ext}").is_file())
            self.assertTrue((jul_part / f"silver_order_lines.{ext}").is_file())

            def _run_queries() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
                return (
                    lake.aggregate_net_revenue(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID, start_at="2026-07-01T00:00:00Z", end_at="2026-07-31T23:59:59Z"),
                    lake.query_orders_window(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID, window_days=180, as_of=as_of),
                    lake.analyze_180d_repeat_cohorts(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID, window_days=180, as_of=as_of),
                )

            if expected_engine == "duckdb_parquet":
                import duckdb  # type: ignore[import-not-found]

                with mock.patch.object(duckdb, "connect", wraps=duckdb.connect) as connect_spy:
                    jul_rev, win, cohorts = _run_queries()
                    self.assertGreaterEqual(connect_spy.call_count, 3)
            else:
                jul_rev, win, cohorts = _run_queries()

            self.assertEqual(jul_rev["order_count"], 1)
            self.assertEqual(jul_rev["subtotal_amount"], Decimal("160.00"))
            self.assertEqual(jul_rev["discount_amount"], Decimal("20.00"))
            self.assertEqual(jul_rev["shipping_amount"], Decimal("10.00"))
            self.assertEqual(jul_rev["tax_amount"], Decimal("5.00"))
            self.assertEqual(jul_rev["refund_amount"], Decimal("5.00"))
            self.assertEqual(jul_rev["net_revenue"], Decimal("150.00"))
            self.assertEqual(jul_rev["currencies"], {"USD": "150.00"})

            self.assertEqual(win["partition_count"], 6)
            self.assertEqual(win["order_count"], 6)
            self.assertEqual(win["net_revenue"], Decimal("570.00"))
            self.assertNotIn("O-OLD", {o["order_id"] for o in win["orders"]})

            self.assertEqual(cohorts["partition_count"], 6)
            self.assertEqual(cohorts["total_customers"], 3)
            self.assertEqual(cohorts["repeat_customers"], 2)
            self.assertEqual(cohorts["total_net_revenue"], Decimal("570.00"))
            by_ym = {c["cohort_ym"]: c for c in cohorts["cohorts"]}
            self.assertEqual(by_ym["2026-07"]["retention_by_month_offset"], {"M0": 1, "M1": 1, "M4": 1})
            self.assertEqual(by_ym["2026-10"]["retention_by_month_offset"], {"M0": 1, "M2": 1})

    def test_02_pillow_vs_stdlib_image_backend_across_nine_1600px_pngs(self) -> None:
        expected_backend = "pillow" if importlib.util.find_spec("PIL") is not None else "stdlib_png"
        if _require_native_engines():
            self.assertEqual(expected_backend, "pillow")

        png_1600 = _make_png(1600, 1600, (255, 255, 255), (30, 57, 50), border_px=16)
        single = audit_product_image({"image_bytes": png_1600, "min_width": 1600, "min_height": 1600})
        self.assertTrue(single.passed)
        self.assertEqual(single.image_backend, expected_backend)
        self.assertEqual((single.width, single.height), (1600, 1600))

        images = [
            {"slot": i, "title": f"主图 {i}", "scene_label": "标准图", "image_bytes": png_1600, "min_width": 1600, "min_height": 1600}
            for i in range(1, 10)
        ]
        videos = [
            {
                "video_id": f"VID-{i}", "title": "静音吸乳实测", "aspect_ratio": "9:16", "strict": True,
                "segments": [
                    {"phase": "hook", "time_range_label": "0–3s", "duration_sec": 3.0, "visual_note": "42dB 分贝仪", "voiceover_script": "半夜吸奶怕吵醒宝宝？"},
                    {"phase": "comparison", "time_range_label": "4–10s", "duration_sec": 7.0, "visual_note": "曲线对比", "voiceover_script": "轻音运行，微震贴合更舒适。"},
                    {"phase": "cta", "time_range_label": "11–15s", "duration_sec": 5.0, "visual_note": "尺码卡", "voiceover_script": "点击查看五档尺码表。"},
                ],
            }
            for i in range(1, 4)
        ]
        pack = build_launch_media_pack(
            {
                "tenant_id": MOMCOZY_TENANT_ID, "store_id": MOMCOZY_STORE_ID, "sku": "SKU-MC-M10",
                "product_name": "M10 静音吸奶器", "core_selling_point": "42dB 图书馆级轻音",
                "valley_request": {
                    "competitor_prices": [69, 79, 99, 109, 129, 159, 189],
                    "breakeven_price": "94.20",
                    "bands": [{"low": "59", "high": "89"}, {"low": "89", "high": "119"}, {"low": "119", "high": "149"}, {"low": "149", "high": "179"}, {"low": "179", "high": "209"}],
                },
                "sku_roles": [
                    {"role": "MAIN", "role_label": "主推单品", "sku": "SKU-MC-M10", "title": "M10", "unit_cogs": "53.86", "fulfillment_cost": "18.20", "target_price": "139.99", "coupon_discount_pct": "15.0"},
                    {"role": "BUNDLE", "role_label": "双边套装", "sku": "SKU-MC-M10-BND", "title": "M10 双边", "unit_cogs": "82.50", "fulfillment_cost": "21.50", "target_price": "209.99", "coupon_discount_pct": "15.0"},
                    {"role": "GIFT", "role_label": "随单赠品", "sku": "SKU-MC-G04", "title": "赠品", "unit_cogs": "6.50", "fulfillment_cost": "3.20", "target_price": "0.00", "coupon_discount_pct": "0.0"},
                    {"role": "ACCESSORY", "role_label": "配件", "sku": "SKU-MC-V24", "title": "鸭嘴阀", "unit_cogs": "7.80", "fulfillment_cost": "4.20", "target_price": "29.99", "coupon_discount_pct": "10.0"},
                ],
                "main_images": images,
                "videos": videos,
            }
        )
        self.assertEqual(pack.draft_status, "DRAFT")
        self.assertEqual(len(pack.main_images), 9)
        self.assertTrue(all(img.image_backend == expected_backend and img.resolution == "1600x1600" for img in pack.main_images))

    def test_03_pg16_psycopg3_and_psycopg2_dual_driver_and_nine_table_force_rls(self) -> None:
        # Verify _apply_local_rls_context SQL dialect switch for psycopg v3 vs psycopg2.
        calls_v3: list[tuple[str, tuple[str, ...]]] = []
        calls_v2: list[tuple[str, tuple[str, ...]]] = []

        FakePsycopg3Cur = type("Cursor", (), {"__module__": "psycopg.cursor", "execute": lambda self, sql, params: calls_v3.append((sql, params))})
        FakePsycopg2Cur = type("cursor", (), {"__module__": "psycopg2.extensions", "execute": lambda self, sql, params: calls_v2.append((sql, params))})

        _apply_local_rls_context(FakePsycopg3Cur(), MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID)
        _apply_local_rls_context(FakePsycopg2Cur(), MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID)

        self.assertEqual(len(calls_v3), 1)
        self.assertIn("set_config('app.tenant_id', %s, true)", calls_v3[0][0])
        self.assertIn("set_config('app.store_id', %s, true)", calls_v3[0][0])
        self.assertEqual([c[0] for c in calls_v2], ["SET LOCAL app.tenant_id = %s", "SET LOCAL app.store_id = %s"])

        has_psycopg3 = importlib.util.find_spec("psycopg") is not None
        if _require_native_engines():
            self.assertTrue(has_psycopg3, "Expected psycopg v3 inside .venv-v2")

        cluster = _Wave6PG16Cluster()
        cluster.start()
        try:
            cluster.apply_sql_file(MIGRATION_0001)
            cluster.apply_sql_file(MIGRATION_0002)

            admin_conn = connect_pg(cluster.dsn("postgres"))
            try:
                if has_psycopg3:
                    self.assertTrue(admin_conn.__class__.__module__.startswith("psycopg"))
                    self.assertFalse(admin_conn.__class__.__module__.startswith("psycopg2"))
                else:
                    self.assertTrue(admin_conn.__class__.__module__.startswith("psycopg2"))

                with admin_conn.cursor() as cur:
                    cur.execute("SHOW server_version;")
                    self.assertTrue(str(cur.fetchone()[0]).startswith("16."))
                    cur.execute(
                        """
                        SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                        FROM pg_class c
                        JOIN pg_namespace n ON n.oid = c.relnamespace
                        WHERE n.nspname = 'public' AND c.relkind = 'r'
                        ORDER BY c.relname
                        """
                    )
                    rows = cur.fetchall()
                    self.assertEqual([r[0] for r in rows], list(EXPECTED_RLS_TABLES))
                    self.assertEqual(len(rows), 9)
                    self.assertTrue(all(r[1] and r[2] for r in rows), f"Missing ENABLE/FORCE RLS: {rows}")

                    cur.execute(f"CREATE ROLE {RUNTIME_ROLE} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;")
                    cur.execute(f"GRANT USAGE ON SCHEMA public TO {RUNTIME_ROLE};")
                    cur.execute(f"GRANT SELECT, INSERT, UPDATE ON tenants, brands, stores, waitpoints, policy_field_exceptions, proposals TO {RUNTIME_ROLE};")
                    cur.execute(f"GRANT SELECT, INSERT ON ledger_mutations, proposal_review_notes, audit_denominator_ledger TO {RUNTIME_ROLE};")
                admin_conn.commit()
            finally:
                admin_conn.close()

            ctx_us = RequestTenantStoreContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID, brand_id=MOMCOZY_BRAND_ID, myshopify_domain=MOMCOZY_DOMAIN)
            ctx_eu = RequestTenantStoreContext(tenant_id=MOMCOZY_TENANT_ID, store_id="str_momcozy_eu", brand_id=MOMCOZY_BRAND_ID, myshopify_domain="momcozy-eu.myshopify.com")
            rt_conn = connect_pg(cluster.dsn(RUNTIME_ROLE))
            try:
                with tenant_store_transaction(rt_conn, ctx_us) as cur:
                    cur.execute("INSERT INTO tenants (tenant_id, tenant_slug, display_name) VALUES (%s, 'momcozy', 'Momcozy')", (ctx_us.tenant_id,))
                    cur.execute("INSERT INTO brands (brand_id, tenant_id, brand_code, display_name) VALUES (%s, %s, 'momcozy', 'Momcozy')", (ctx_us.brand_id, ctx_us.tenant_id))
                    cur.execute("INSERT INTO stores (store_id, tenant_id, brand_id, myshopify_domain, display_name, encrypted_credentials_blob, dek_key_id, store_status) VALUES (%s, %s, %s, %s, 'US', %s, 'k1', 'ACTIVE')", (ctx_us.store_id, ctx_us.tenant_id, ctx_us.brand_id, ctx_us.myshopify_domain, b"\x01us"))
                    cur.execute("INSERT INTO proposals (tenant_id, store_id, proposal_id, entity_gid, title, autonomy_level, dry_run_diff_json, gate_results_json, evidences_json) VALUES (%s, %s, 'PROP-US-1', 'gid://shopify/Product/1', 'US', 'L2', '{\"a\":{\"before\":1,\"after\":2}}'::jsonb, '[]'::jsonb, '[]'::jsonb)", (ctx_us.tenant_id, ctx_us.store_id))

                with tenant_store_transaction(rt_conn, ctx_eu) as cur:
                    cur.execute("INSERT INTO stores (store_id, tenant_id, brand_id, myshopify_domain, display_name, encrypted_credentials_blob, dek_key_id, store_status) VALUES (%s, %s, %s, %s, 'EU', %s, 'k1', 'ACTIVE')", (ctx_eu.store_id, ctx_eu.tenant_id, ctx_eu.brand_id, ctx_eu.myshopify_domain, b"\x02eu"))
                    cur.execute("SELECT store_id FROM proposals")
                    self.assertEqual(cur.fetchall(), [])

                with self.assertRaises(Exception) as cm:
                    with tenant_store_transaction(rt_conn, ctx_eu) as cur:
                        cur.execute("INSERT INTO proposals (tenant_id, store_id, proposal_id, entity_gid, title, autonomy_level, dry_run_diff_json, gate_results_json, evidences_json) VALUES (%s, %s, 'PROP-ATK', 'gid://shopify/Product/2', 'ATK', 'L2', '{\"a\":{\"before\":1,\"after\":2}}'::jsonb, '[]'::jsonb, '[]'::jsonb)", (ctx_us.tenant_id, ctx_us.store_id))
                self.assertEqual(_pgcode(cm.exception), "42501")

                with rt_conn.cursor() as cur:
                    cur.execute("SELECT count(*) FROM proposals")
                    self.assertEqual(cur.fetchone()[0], 0)
                rt_conn.rollback()
            finally:
                rt_conn.close()
        finally:
            cluster.cleanup()
        self.assertFalse(cluster.base_dir.exists())

    def test_04_checkout_e2e_real_playwright_chromium_and_fallback(self) -> None:
        expected_runner = RUNNER_PLAYWRIGHT if importlib.util.find_spec("playwright") is not None else RUNNER_LOCAL_HTTP
        if _require_native_engines():
            self.assertEqual(expected_runner, RUNNER_PLAYWRIGHT)
        self.assertEqual(detect_checkout_runner(), expected_runner)

        report = run_checkout_e2e_verification()
        self.assertTrue(report.passed, msg=f"Unexpected E2E issues: {report.issues}")
        self.assertEqual(report.runner, expected_runner)
        sku_lines = [line for line in report.cart_lines if line.get("sku") == "SKU-MC-S12P"]
        self.assertEqual([line["properties"] for line in sku_lines], [{"Flange": "24mm"}, {"Flange": "27mm"}])
        self.assertEqual(report.pricing_summary["total_error"], 0.0)
        self.assertEqual(report.pricing_summary["js_error_count"], 0)
        self.assertTrue(report.pricing_summary["jsonld_product"])
        self.assertTrue(report.pricing_summary["jsonld_faq"])
        self.assertTrue(report.pricing_summary["webmcp_detected"])

        js_err_report = run_checkout_e2e_verification(CheckoutE2EScenario(simulate_js_error=True))
        self.assertFalse(js_err_report.passed)
        self.assertEqual(js_err_report.runner, expected_runner)
        self.assertGreaterEqual(js_err_report.pricing_summary["js_error_count"], 1)

    def test_05_liquid_sandbox_honest_probe_and_strict2_semantics(self) -> None:
        expected_engine = ENGINE_RUBY_STRICT2 if pkg_liquid._probe_ruby_liquid() is not None else ENGINE_PYTHON_FALLBACK
        self.assertEqual(detect_liquid_engine(), expected_engine)

        valid_shopify_tpl = """
        {% section 'hero-banner' %}
        {% form 'product', product %}
          <h1>{{ product.title | escape }}</h1>
        {% endform %}
        {% schema %}{"name": "Hero"}{% endschema %}
        """
        ok_report = audit_liquid_template(valid_shopify_tpl)
        self.assertTrue(ok_report.passed, msg=f"Unexpected Liquid issues: {ok_report.issues}")
        self.assertEqual(ok_report.engine, expected_engine)

        bad_syntax = audit_liquid_template("{{ product.title | }}")
        self.assertFalse(bad_syntax.passed)
        self.assertIn("LIQUID_SYNTAX_ERROR", {i.code for i in bad_syntax.issues})

        unknown_tag = audit_liquid_template("{% magic_unknown_tag foo %}")
        self.assertFalse(unknown_tag.passed)
        self.assertIn("LIQUID_SYNTAX_ERROR", {i.code for i in unknown_tag.issues})


if __name__ == "__main__":
    unittest.main()
