"""Wave 5 release gates, container security baseline, PG16 migration, and 4-mode compliance tests."""

from __future__ import annotations

import ast
import atexit
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTROL_PLANE_ROOT = REPO_ROOT / "packages" / "control-plane"
APPS_ROOT = REPO_ROOT / "apps"
WORKBENCH_ROOT = APPS_ROOT / "workbench"
WORKBENCH_SRC = WORKBENCH_ROOT / "src"
WORKBENCH_COMPONENTS = WORKBENCH_SRC / "components"
TOKENS_CSS = WORKBENCH_SRC / "styles" / "tokens.css"
PUBLIC_PORTAL_INDEX = APPS_ROOT / "public-portal" / "index.html"
DEPLOY_V2_ROOT = REPO_ROOT / "deploy" / "v2"
COMPOSE_V2 = DEPLOY_V2_ROOT / "docker-compose.v2.yml"
NGINX_SSE_CONF = DEPLOY_V2_ROOT / "nginx-workbench-sse.conf"
EGRESS_ALLOWLIST_CONF = DEPLOY_V2_ROOT / "egress-allowlist.conf"
MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"

for _p in (str(REPO_ROOT), str(CONTROL_PLANE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from control_plane.db import connect_pg, find_pg16_binary, tenant_store_transaction  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402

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
APP_SERVICES = ("workbench", "control-plane", "orchestrator", "sandbox", "egress")
INFRA_SERVICES = ("pg16", "redis7")
EXPECTED_NETWORKS = ("edge_net", "internal_net", "egress_net")
RUNTIME_ROLE = "abi_app_runtime"
DB_NAME = "abi_w5_mig_test"

EXCLUDED_DIRS = {"node_modules", ".next", "out", "coverage", "__pycache__", ".git", ".venv", ".venv-v2", "venv"}
TEXT_SUFFIXES = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".css",
    ".html",
    ".json",
    ".md",
    ".svg",
    ".yml",
    ".yaml",
    ".conf",
}
SKIP_FILENAMES = {"package-lock.json", ".DS_Store"}

FORBIDDEN_STYLE_AND_TYPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hex-white-6", re.compile(r"#ffffff", re.IGNORECASE)),
    ("hex-white-3", re.compile(r"#fff(?![0-9a-fA-F])", re.IGNORECASE)),
    ("rgb-255", re.compile(r"rgb\(\s*255", re.IGNORECASE)),
    ("rgba-255", re.compile(r"rgba\(\s*255", re.IGNORECASE)),
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)),
    ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)),
    ("as-any", re.compile(r"\bas\s+any\b")),
)

FORBIDDEN_JARGON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Waitpoint", re.compile(r"Waitpoint", re.IGNORECASE)),
    ("SCQA", re.compile(r"SCQA", re.IGNORECASE)),
    ("幂等写入", re.compile(r"幂等写入")),
    ("OpenRefine", re.compile(r"OpenRefine")),
    ("Key Collision", re.compile(r"Key Collision")),
    ("Levenshtein", re.compile(r"Levenshtein")),
    ("PG16 RLS", re.compile(r"PG16 RLS")),
    ("policy_field_exceptions", re.compile(r"policy_field_exceptions")),
    ("KEK+DEK", re.compile(r"KEK\+DEK")),
    ("pgvector", re.compile(r"pgvector")),
    ("Cron:", re.compile(r"Cron:")),
)

LITERAL_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pem-ref", re.compile(r"\." + r"pem\b", re.IGNORECASE)),
    ("shpat-prefix", re.compile(r"shpat_", re.IGNORECASE)),
    ("shpss-prefix", re.compile(r"shpss_", re.IGNORECASE)),
    ("private-key-marker", re.compile(r"PRIVATE\s+KEY", re.IGNORECASE)),
)

REAL_SECRET_TOKEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("shopify-admin-token", re.compile(r"shpat_[A-Za-z0-9]{8,}")),
    ("shopify-shared-secret", re.compile(r"shpss_[A-Za-z0-9]{8,}")),
    ("api-sk-token", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("pem-private-key-block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
)


def _iter_text_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if path.name in SKIP_FILENAMES:
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        files.append(path)
    return files


def _is_non_root_user(user_spec: Any) -> bool:
    if not isinstance(user_spec, str) or not user_spec.strip():
        return False
    uid_part = user_spec.strip().split(":", 1)[0].strip()
    if not uid_part or uid_part.lower() == "root":
        return False
    if uid_part.isdigit():
        return int(uid_part) > 0
    return True


def _service_networks(service_cfg: dict[str, Any]) -> set[str]:
    nets = service_cfg.get("networks")
    if isinstance(nets, list):
        return {str(n) for n in nets}
    if isinstance(nets, dict):
        return {str(n) for n in nets.keys()}
    return set()


def detect_ui_verifier_engine() -> str:
    """Auto-detect Playwright honestly; otherwise report static SSR contract mode."""
    if importlib.util.find_spec("playwright") is not None:
        return "playwright_headless"
    return "static_ssr_contract_verifier"


class _EphemeralPG16Cluster:
    """Isolated Unix-socket PostgreSQL 16 cluster under /tmp/abi_pg16_w5_mig_*."""

    def __init__(self, prefix: str = "abi_pg16_w5_mig") -> None:
        self.base_dir = Path(f"/tmp/{prefix}_{os.getpid()}")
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
                f"CREATE DATABASE {DB_NAME};",
            ]
        )

    def apply_sql_file(self, path: Path) -> subprocess.CompletedProcess[str]:
        psql_bin = find_pg16_binary("psql")
        return self._run(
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


class TestWave5ContainerHardening(unittest.TestCase):
    def test_docker_compose_v2_security_baseline(self) -> None:
        self.assertTrue(COMPOSE_V2.is_file(), f"Missing {COMPOSE_V2}")
        raw = COMPOSE_V2.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)
        self.assertIsInstance(data, dict)

        services = data.get("services")
        self.assertIsInstance(services, dict)
        for svc in APP_SERVICES + INFRA_SERVICES:
            with self.subTest(service=svc):
                self.assertIn(svc, services, f"Missing compose service: {svc}")

        for svc in APP_SERVICES:
            cfg = services[svc]
            with self.subTest(hardened_service=svc):
                self.assertTrue(
                    _is_non_root_user(cfg.get("user")),
                    f"{svc} must specify non-root user, got {cfg.get('user')!r}",
                )
                self.assertIs(cfg.get("read_only"), True, f"{svc} must set read_only: true")
                cap_drop = cfg.get("cap_drop") or []
                self.assertIn("ALL", [str(c).upper() for c in cap_drop], f"{svc} missing cap_drop: [ALL]")
                sec_opt = [str(s) for s in (cfg.get("security_opt") or [])]
                self.assertTrue(
                    any("no-new-privileges:true" in s for s in sec_opt),
                    f"{svc} missing security_opt no-new-privileges:true, got {sec_opt}",
                )
                tmpfs = cfg.get("tmpfs") or []
                if isinstance(tmpfs, str):
                    tmpfs = [tmpfs]
                self.assertTrue(
                    any(str(t).split(":", 1)[0] == "/tmp" for t in tmpfs),
                    f"{svc} should mount tmpfs at /tmp, got {tmpfs}",
                )

        networks = data.get("networks")
        self.assertIsInstance(networks, dict)
        for net in EXPECTED_NETWORKS:
            with self.subTest(network=net):
                self.assertIn(net, networks, f"Missing network: {net}")

        internal_net = networks["internal_net"]
        self.assertIsInstance(internal_net, dict)
        self.assertIs(internal_net.get("internal"), True, "internal_net must set internal: true")

        attached_to_egress_net = [
            svc_name
            for svc_name, svc_cfg in services.items()
            if isinstance(svc_cfg, dict) and "egress_net" in _service_networks(svc_cfg)
        ]
        self.assertEqual(
            attached_to_egress_net,
            ["egress"],
            f"Only 'egress' may attach to egress_net, got {attached_to_egress_net}",
        )

        # Ensure no plaintext secrets or hardcoded password literals appear in compose.
        for label, pattern in LITERAL_SECRET_PATTERNS:
            self.assertIsNone(pattern.search(raw), f"Forbidden secret reference [{label}] in compose")
        for line in raw.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if "POSTGRES_PASSWORD" in stripped:
                self.assertIn("${", stripped, f"Hardcoded POSTGRES_PASSWORD detected: {stripped}")

    def test_nginx_sse_and_egress_allowlist_configs(self) -> None:
        self.assertTrue(NGINX_SSE_CONF.is_file(), f"Missing {NGINX_SSE_CONF}")
        nginx_text = NGINX_SSE_CONF.read_text(encoding="utf-8")
        self.assertRegex(nginx_text, r"proxy_buffering\s+off\s*;")
        self.assertRegex(nginx_text, r"X-Accel-Buffering[\"']?\s+[\"']?no[\"']?")
        self.assertRegex(nginx_text, r"proxy_cache\s+off\s*;")
        self.assertRegex(nginx_text, r"proxy_http_version\s+1\.1\s*;")

        self.assertTrue(EGRESS_ALLOWLIST_CONF.is_file(), f"Missing {EGRESS_ALLOWLIST_CONF}")
        egress_text = EGRESS_ALLOWLIST_CONF.read_text(encoding="utf-8")
        self.assertIn(".myshopify.com", egress_text)
        for keyword_group in (
            ("facebook", "meta"),
            ("google", "ga4"),
            ("tiktok",),
            ("feishu", "lark"),
        ):
            self.assertTrue(
                any(k in egress_text.lower() for k in keyword_group),
                f"Egress allowlist missing official endpoint matching {keyword_group}",
            )
        self.assertRegex(
            egress_text,
            re.compile(r"(DEFAULT_POLICY\s*=\s*DENY|deny\s+all|policy\s*[:=]\s*deny)", re.IGNORECASE),
        )


class TestWave5PG16ExpandContractMigration(unittest.TestCase):
    cluster: _EphemeralPG16Cluster
    admin_dsn: str
    runtime_dsn: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = _EphemeralPG16Cluster(prefix="abi_pg16_w5_mig")
        cls.cluster.start()
        cls.admin_dsn = cls.cluster.dsn("postgres")
        cls.runtime_dsn = cls.cluster.dsn(RUNTIME_ROLE)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.cleanup()

    def test_dual_idempotent_migration_with_seeded_data_and_rls(self) -> None:
        # First pass: apply 0001 + 0002.
        self.assertEqual(self.cluster.apply_sql_file(MIGRATION_0001).returncode, 0)
        self.assertEqual(self.cluster.apply_sql_file(MIGRATION_0002).returncode, 0)

        # Create non-superuser runtime role and seed rows across all 9 RLS tables for 2 stores + 1 other tenant.
        conn = connect_pg(self.admin_dsn)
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
                cur.execute(
                    "INSERT INTO tenants (tenant_id, tenant_slug, display_name) VALUES "
                    "('tnt_momcozy', 'momcozy', 'Momcozy'), ('tnt_other', 'other', 'Other')"
                )
                cur.execute(
                    "INSERT INTO brands (brand_id, tenant_id, brand_code, display_name) VALUES "
                    "('brd_momcozy', 'tnt_momcozy', 'MC', 'Momcozy'), "
                    "('brd_other', 'tnt_other', 'OT', 'Other')"
                )
                cur.execute(
                    "INSERT INTO stores (store_id, tenant_id, brand_id, myshopify_domain, display_name, "
                    "encrypted_credentials_blob, dek_key_id, store_status, currency_code) VALUES "
                    "('str_momcozy_us', 'tnt_momcozy', 'brd_momcozy', 'momcozy-us.myshopify.com', 'Momcozy US', "
                    "decode('01020304', 'hex'), 'dek_us_v1', 'ACTIVE', 'USD'), "
                    "('str_momcozy_eu', 'tnt_momcozy', 'brd_momcozy', 'momcozy-eu.myshopify.com', 'Momcozy EU', "
                    "decode('05060708', 'hex'), 'dek_eu_v1', 'ACTIVE', 'EUR'), "
                    "('str_other_us', 'tnt_other', 'brd_other', 'other-us.myshopify.com', 'Other US', "
                    "decode('090a0b0c', 'hex'), 'dek_ot_v1', 'ACTIVE', 'USD')"
                )
                for tid, sid, suffix in (
                    ("tnt_momcozy", "str_momcozy_us", "us"),
                    ("tnt_momcozy", "str_momcozy_eu", "eu"),
                    ("tnt_other", "str_other_us", "ot"),
                ):
                    pid = f"PROP-MIG-{suffix.upper()}"
                    cur.execute(
                        "INSERT INTO proposals (tenant_id, store_id, proposal_id, entity_gid, title, "
                        "autonomy_level, status, dry_run_diff_json, gate_results_json, evidences_json) "
                        "VALUES (%s, %s, %s, 'gid://shopify/Product/1001', 'Migration Seed', 'L2', "
                        "'WAITING_APPROVAL', '{\"field\":\"title\"}'::jsonb, '[]'::jsonb, '[]'::jsonb)",
                        (tid, sid, pid),
                    )
                    cur.execute(
                        "INSERT INTO proposal_review_notes (tenant_id, store_id, proposal_id, action, actor_id, comment) "
                        "VALUES (%s, %s, %s, 'APPROVE', 'mig_checker', 'seeded')",
                        (tid, sid, pid),
                    )
                    cur.execute(
                        "INSERT INTO ledger_mutations (tenant_id, store_id, actor_type, actor_id, autonomy_level, "
                        "idempotency_key, entity_gid, before_snapshot_json, after_snapshot_json, diff_patch_json, "
                        "verify_status, proposal_id) VALUES (%s, %s, 'ROUTINE', 'w5_mig', 'L3', %s, "
                        "'gid://shopify/Order/98421', '{\"tag\":\"none\"}'::jsonb, '{\"tag\":\"risk\"}'::jsonb, "
                        "'{\"op\":\"replace\"}'::jsonb, 'READBACK_PASSED', %s) RETURNING mutation_id",
                        (tid, sid, f"idem-mig-{suffix}", pid),
                    )
                    mut_id = cur.fetchone()[0]
                    cur.execute(
                        "INSERT INTO waitpoints (tenant_id, store_id, proposal_id, mutation_id, waitpoint_type, "
                        "status, expires_at) VALUES (%s, %s, %s, %s, 'DELAY_REVERIFY', 'WAITING', now() + interval '48 hours')",
                        (tid, sid, pid, mut_id),
                    )
                    cur.execute(
                        "INSERT INTO policy_field_exceptions (tenant_id, store_id, entity_selector_json, rule_code, "
                        "target_field, reason_code, approved_by, expires_at) VALUES (%s, %s, "
                        "'{\"sku\":\"SKU-MC-M10\"}'::jsonb, 'RULE-COPY-01', 'description', 'TEST_MIG', "
                        "'ops_lead', now() + interval '30 days')",
                        (tid, sid),
                    )
                    cur.execute(
                        "INSERT INTO audit_denominator_ledger (tenant_id, store_id, audit_scope, baseline_count, "
                        "scope_excluded_count, true_remediated_count, newly_introduced_count, current_open_count) "
                        "VALUES (%s, %s, 'catalog_governance', 100, 10, 20, 5, 75)",
                        (tid, sid),
                    )
            conn.commit()
        finally:
            conn.close()

        def _snapshot_counts() -> dict[str, int]:
            c = connect_pg(self.admin_dsn)
            try:
                with c.cursor() as cur:
                    counts: dict[str, int] = {}
                    for tbl in REQUIRED_RLS_TABLES:
                        cur.execute(f"SELECT count(*) FROM {tbl}")
                        counts[tbl] = int(cur.fetchone()[0])
                    return counts
            finally:
                c.close()

        before_counts = _snapshot_counts()
        self.assertEqual(before_counts["tenants"], 2)
        self.assertEqual(before_counts["stores"], 3)
        self.assertEqual(before_counts["proposals"], 3)

        # Second pass: re-apply 0001 + 0002 over populated tables (Expand-and-Contract idempotency).
        self.assertEqual(self.cluster.apply_sql_file(MIGRATION_0001).returncode, 0)
        self.assertEqual(self.cluster.apply_sql_file(MIGRATION_0002).returncode, 0)

        after_counts = _snapshot_counts()
        self.assertEqual(after_counts, before_counts, "Row counts drifted after second migration pass")

        # Verify ENABLE + FORCE ROW LEVEL SECURITY on all 9 tables.
        c = connect_pg(self.admin_dsn)
        try:
            with c.cursor() as cur:
                cur.execute(
                    "SELECT relname, relrowsecurity, relforcerowsecurity "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND relname = ANY(%s) ORDER BY relname",
                    (list(REQUIRED_RLS_TABLES),),
                )
                rows = {r[0]: (bool(r[1]), bool(r[2])) for r in cur.fetchall()}
        finally:
            c.close()

        self.assertEqual(set(rows.keys()), set(REQUIRED_RLS_TABLES))
        for tbl, (enabled, forced) in rows.items():
            with self.subTest(table=tbl):
                self.assertTrue(enabled, f"RLS not enabled on {tbl}")
                self.assertTrue(forced, f"FORCE ROW LEVEL SECURITY missing on {tbl}")

        # Verify cross-store RLS block and fail-closed empty context under non-superuser runtime role.
        ctx_us = RequestTenantStoreContext(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            brand_id="brd_momcozy",
            myshopify_domain="momcozy-us.myshopify.com",
        )
        rt_conn = connect_pg(self.runtime_dsn)
        try:
            with tenant_store_transaction(rt_conn, ctx_us) as cur:
                for tbl in (
                    "stores",
                    "ledger_mutations",
                    "waitpoints",
                    "policy_field_exceptions",
                    "audit_denominator_ledger",
                    "proposals",
                    "proposal_review_notes",
                ):
                    cur.execute(f"SELECT DISTINCT tenant_id, store_id FROM {tbl}")
                    visible = cur.fetchall()
                    with self.subTest(rls_table=tbl):
                        self.assertEqual(
                            visible,
                            [("tnt_momcozy", "str_momcozy_us")],
                            f"Cross-store leak detected on {tbl}: {visible}",
                        )
            # Without app.tenant_id / app.store_id, runtime role sees 0 rows (fail-closed).
            with rt_conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM proposals")
                self.assertEqual(cur.fetchone()[0], 0)
            rt_conn.rollback()
        finally:
            rt_conn.close()


class TestWave5DualEndpoint4ModeAndCompliance(unittest.TestCase):
    def test_four_mode_contract_verifier(self) -> None:
        engine = detect_ui_verifier_engine()
        self.assertIn(engine, {"playwright_headless", "static_ssr_contract_verifier"})

        # Light + Dark tokens in tokens.css
        css = TOKENS_CSS.read_text(encoding="utf-8")
        self.assertIn(":root", css)
        self.assertIn('[data-theme="dark"]', css)
        for token in ("#F2F0EB", "#04201A", "#1E3932", "#27473F", "#006241", "#CBA258"):
            self.assertIn(token, css)
        self.assertIn("overflow-x: hidden", css)

        # Responsive shell & mobile nav
        shell = (WORKBENCH_COMPONENTS / "AppShell.tsx").read_text(encoding="utf-8")
        self.assertIn("md:pl-[232px]", shell)
        self.assertIn("MobileBottomNav", shell)
        self.assertIn("overflow-x-auto", shell)
        self.assertTrue((WORKBENCH_COMPONENTS / "MobileBottomNav.tsx").is_file())

        # Screen 14: 4 tabs + 50px pill button
        catalog_view = (WORKBENCH_COMPONENTS / "CatalogView.tsx").read_text(encoding="utf-8")
        strategy_panel_path = WORKBENCH_COMPONENTS / "StrategyMediaPanel.tsx"
        self.assertTrue(strategy_panel_path.is_file(), "Missing StrategyMediaPanel.tsx")
        strategy_panel = strategy_panel_path.read_text(encoding="utf-8")
        combined_s14 = catalog_view + "\n" + strategy_panel
        for tab_label in ("商品体检与上架", "重复属性合并", "选品策略与定价", "主图与短视频工厂"):
            self.assertIn(tab_label, combined_s14, f"Screen 14 missing tab {tab_label}")
        self.assertIn("h-[50px]", strategy_panel)
        self.assertIn("rounded-pill", strategy_panel)
        self.assertIn("打包图文视频并生成上架草稿", strategy_panel)

        # Screen 07 public portal: viewport + noindex,nofollow + inline <svg>
        self.assertTrue(PUBLIC_PORTAL_INDEX.is_file(), f"Missing {PUBLIC_PORTAL_INDEX}")
        portal_html = PUBLIC_PORTAL_INDEX.read_text(encoding="utf-8")
        self.assertIn('name="viewport"', portal_html)
        self.assertRegex(portal_html, re.compile(r'name=["\']robots["\']\s+content=["\']noindex,\s*nofollow["\']', re.IGNORECASE))
        self.assertIn("<svg", portal_html)
        self.assertNotIn("<form", portal_html.lower())
        self.assertNotIn("<button", portal_html.lower())

    def test_apps_zero_white_gradient_as_any_and_jargon(self) -> None:
        all_app_files = _iter_text_files(APPS_ROOT)
        self.assertTrue(all_app_files)
        style_violations: list[str] = []
        secret_violations: list[str] = []

        for path in all_app_files:
            rel = path.relative_to(REPO_ROOT)
            text = path.read_text(encoding="utf-8")
            for label, pattern in FORBIDDEN_STYLE_AND_TYPE_PATTERNS:
                for m in pattern.finditer(text):
                    line_no = text.count("\n", 0, m.start()) + 1
                    style_violations.append(f"{rel}:{line_no} [{label}]")
            for label, pattern in LITERAL_SECRET_PATTERNS:
                for m in pattern.finditer(text):
                    line_no = text.count("\n", 0, m.start()) + 1
                    secret_violations.append(f"{rel}:{line_no} [{label}]")

        self.assertEqual(style_violations, [], f"Forbidden style/type tokens: {style_violations}")
        self.assertEqual(secret_violations, [], f"Forbidden secret markers in apps/: {secret_violations}")

        jargon_targets = [
            p
            for p in sorted(WORKBENCH_COMPONENTS.rglob("*"))
            if p.is_file() and p.suffix in {".ts", ".tsx"}
        ]
        if PUBLIC_PORTAL_INDEX.is_file():
            jargon_targets.append(PUBLIC_PORTAL_INDEX)

        jargon_violations: list[str] = []
        for path in jargon_targets:
            rel = path.relative_to(REPO_ROOT)
            text = path.read_text(encoding="utf-8")
            for label, pattern in FORBIDDEN_JARGON_PATTERNS:
                for m in pattern.finditer(text):
                    line_no = text.count("\n", 0, m.start()) + 1
                    jargon_violations.append(f"{rel}:{line_no} [{label}]")
        self.assertEqual(jargon_violations, [], f"Backend jargon found: {jargon_violations}")

    def test_control_plane_zero_mcp_imports_and_no_pem_files(self) -> None:
        cp_violations: list[str] = []
        for py_file in sorted(CONTROL_PLANE_ROOT.rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name == "mcp" or alias.name.startswith(("mcp.", "mcp_gateway")):
                            cp_violations.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno} import {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    if mod == "mcp" or mod.startswith(("mcp.", "mcp_gateway")):
                        cp_violations.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno} from {mod}")
        self.assertEqual(cp_violations, [], f"MCP imports forbidden in control-plane: {cp_violations}")

        pem_files = [
            str(p.relative_to(REPO_ROOT))
            for p in REPO_ROOT.rglob("*." + "pem")
            if not any(part in EXCLUDED_DIRS for part in p.parts)
        ]
        self.assertEqual(pem_files, [], f"PEM files forbidden in repository: {pem_files}")

        # Verify no real secret token literals exist in changed/new Wave 5 code directories.
        scan_violations: list[str] = []
        for folder in (REPO_ROOT / "deploy" / "v2", REPO_ROOT / "scripts" / "v2"):
            for path in _iter_text_files(folder):
                text = path.read_text(encoding="utf-8")
                for label, pattern in REAL_SECRET_TOKEN_PATTERNS:
                    if pattern.search(text):
                        scan_violations.append(f"{path.relative_to(REPO_ROOT)} [{label}]")
        self.assertEqual(scan_violations, [], f"Real secret tokens detected: {scan_violations}")


if __name__ == "__main__":
    unittest.main()
