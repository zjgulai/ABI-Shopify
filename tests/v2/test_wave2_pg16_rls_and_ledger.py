"""Wave 2 real PostgreSQL 16 RLS, immutability, WAL, and FastAPI control-plane integration tests."""

from __future__ import annotations

import asyncio
import atexit
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTROL_PLANE_ROOT = REPO_ROOT / "packages" / "control-plane"
for _path in (str(REPO_ROOT), str(CONTROL_PLANE_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app
from control_plane.context import RequestTenantStoreContext
from control_plane.db import (
    canonical_state_hash,
    connect_pg,
    find_pg16_binary,
    tenant_store_transaction,
)
from control_plane.repository import (
    InMemoryControlPlaneRepository,
    PostgresControlPlaneRepository,
)
from control_plane.seed_data import (
    MOMCOZY_BRAND_ID,
    MOMCOZY_DOMAIN,
    MOMCOZY_STORE_ID,
    MOMCOZY_TENANT_ID,
)

MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"
RUNTIME_ROLE = "abi_app_runtime"
DB_NAME = "abi_control_plane"

CTX_US = RequestTenantStoreContext(
    tenant_id=MOMCOZY_TENANT_ID,
    store_id=MOMCOZY_STORE_ID,
    brand_id=MOMCOZY_BRAND_ID,
    myshopify_domain=MOMCOZY_DOMAIN,
)
CTX_EU = RequestTenantStoreContext(
    tenant_id=MOMCOZY_TENANT_ID,
    store_id="str_momcozy_eu",
    brand_id=MOMCOZY_BRAND_ID,
    myshopify_domain="momcozy-eu.myshopify.com",
)
CTX_OTHER = RequestTenantStoreContext(
    tenant_id="tnt_other",
    store_id="str_other_us",
    brand_id="brd_other",
    myshopify_domain="other-brand.myshopify.com",
)


def _headers(ctx: RequestTenantStoreContext) -> dict[str, str]:
    return {
        "x-tenant-id": ctx.tenant_id,
        "x-store-id": ctx.store_id,
    }


def _all_gates_json(*, fail_code: str | None = None) -> list[dict[str, Any]]:
    codes = ("INTAKE_COMPLIANCE", "FINANCE_BOUNDARY", "SANDBOX_DIFF", "E2E_READBACK")
    return [
        {"gate_code": code, "passed": (code != fail_code), "detail": "wave2-test"}
        for code in codes
    ]


def _pgcode(exc: Exception) -> str | None:
    return getattr(exc, "pgcode", None) or getattr(exc, "sqlstate", None)


async def _request(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers, json=json_body)


class _IsolatedPG16Cluster:
    """Ephemeral Unix-socket PostgreSQL 16 cluster (never touches port 5432)."""

    def __init__(self) -> None:
        self.base_dir = Path(f"/tmp/abi_pg16_w2_{os.getpid()}")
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

        conf = self.data_dir / "postgresql.conf"
        with conf.open("a", encoding="utf-8") as fh:
            fh.write(
                f"\nlisten_addresses = ''\n"
                f"unix_socket_directories = '{self.base_dir}'\n"
                f"fsync = off\n"
                f"full_page_writes = off\n"
                f"synchronous_commit = off\n"
            )

        self._run(
            [
                pg_ctl_bin,
                "-D",
                str(self.data_dir),
                "-l",
                str(self.log_file),
                "-w",
                "start",
            ]
        )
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


class TestWave2Pg16RlsAndLedger(unittest.TestCase):
    cluster: _IsolatedPG16Cluster
    admin_dsn: str
    runtime_dsn: str
    pg_repo: PostgresControlPlaneRepository
    pg_app: Any

    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = _IsolatedPG16Cluster()
        cls.cluster.start()
        try:
            # Verify idempotency by executing BOTH 0001 and 0002 twice.
            cls.cluster.apply_sql_file(MIGRATION_0001)
            cls.cluster.apply_sql_file(MIGRATION_0001)
            cls.cluster.apply_sql_file(MIGRATION_0002)
            cls.cluster.apply_sql_file(MIGRATION_0002)

            cls.admin_dsn = cls.cluster.dsn("postgres")
            cls.runtime_dsn = cls.cluster.dsn(RUNTIME_ROLE)
            cls._setup_runtime_role_and_fixtures()

            cls.pg_repo = PostgresControlPlaneRepository(cls.runtime_dsn)
            cls.pg_repo.seed_benchmark_store()
            cls.pg_app = create_app(repository=cls.pg_repo)
        except Exception:
            cls.cluster.cleanup()
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.cleanup()

    @classmethod
    def _setup_runtime_role_and_fixtures(cls) -> None:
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

        # Seed EU store (same tenant as US) and Tenant B store using runtime role under RLS.
        admin_repo = PostgresControlPlaneRepository(cls.runtime_dsn)
        admin_repo.seed_benchmark_store()

        conn = connect_pg(cls.runtime_dsn)
        try:
            with tenant_store_transaction(conn, CTX_US) as cur:
                cur.execute(
                    """
                    INSERT INTO policy_field_exceptions (
                        tenant_id, store_id, entity_selector_json, rule_code,
                        target_field, reason_code, approved_by, expires_at
                    )
                    VALUES (%s, %s, '{"sku":"FLANGE-KIT-GIFT"}'::jsonb, 'PRICE_NON_POSITIVE',
                            'price', 'GIFT_R042', 'ops_lead', now() + interval '30 days')
                    """,
                    (CTX_US.tenant_id, CTX_US.store_id),
                )
                cur.execute(
                    """
                    INSERT INTO ledger_mutations (
                        tenant_id, store_id, proposal_id, actor_type, actor_id,
                        autonomy_level, idempotency_key, entity_gid,
                        before_snapshot_json, after_snapshot_json,
                        before_state_hash, after_state_hash,
                        diff_patch_json, verify_status
                    )
                    VALUES (
                        %s, %s, NULL, 'ROUTINE', 'seed_bot',
                        'L3', 'seed-us-baseline-001', 'gid://shopify/Product/100001',
                        '{"title":"US"}'::jsonb, '{"title":"US-v2"}'::jsonb,
                        %s, %s,
                        '{"title":{"before":"US","after":"US-v2"}}'::jsonb, 'VERIFIED'
                    )
                    """,
                    (
                        CTX_US.tenant_id,
                        CTX_US.store_id,
                        canonical_state_hash({"title": "US"}),
                        canonical_state_hash({"title": "US-v2"}),
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO proposal_review_notes (
                        tenant_id, store_id, proposal_id, action, actor_id, comment
                    )
                    VALUES (%s, %s, 'PROP-2026-0842', 'APPROVE', 'seed_auditor', 'us baseline note')
                    """,
                    (CTX_US.tenant_id, CTX_US.store_id),
                )

            with tenant_store_transaction(conn, CTX_EU) as cur:
                cur.execute(
                    """
                    INSERT INTO stores (
                        store_id, tenant_id, brand_id, myshopify_domain, display_name,
                        encrypted_credentials_blob, dek_key_id, store_status,
                        timezone, currency_code, is_benchmark_store
                    )
                    VALUES (%s, %s, %s, %s, 'Momcozy EU Store', %s, 'kms-eu-v1', 'ACTIVE', 'Europe/Berlin', 'EUR', FALSE)
                    ON CONFLICT (store_id) DO NOTHING
                    """,
                    (CTX_EU.store_id, CTX_EU.tenant_id, CTX_EU.brand_id, CTX_EU.myshopify_domain, b"\x02eu-blob"),
                )
                cls._insert_proposal(
                    cur,
                    ctx=CTX_EU,
                    proposal_id="PROP-EU-0001",
                    entity_gid="gid://shopify/Product/200001",
                    title="EU baseline proposal",
                    autonomy_level="L2",
                    gates=_all_gates_json(),
                    evidences=[{"evidence_id": "ev-eu-r", "grade": "R", "source": "eu", "summary": "ok"}],
                )
                cur.execute(
                    """
                    INSERT INTO waitpoints (tenant_id, store_id, proposal_id, waitpoint_type, status, expires_at)
                    VALUES (%s, %s, 'PROP-EU-0001', 'APPROVAL', 'WAITING', now() + interval '24 hours')
                    """,
                    (CTX_EU.tenant_id, CTX_EU.store_id),
                )
                cur.execute(
                    """
                    INSERT INTO policy_field_exceptions (
                        tenant_id, store_id, entity_selector_json, rule_code,
                        target_field, reason_code, approved_by, expires_at
                    )
                    VALUES (%s, %s, '{"sku":"EU-GIFT"}'::jsonb, 'PRICE_NON_POSITIVE',
                            'price', 'EU_PROMO', 'eu_ops', now() + interval '14 days')
                    """,
                    (CTX_EU.tenant_id, CTX_EU.store_id),
                )
                cur.execute(
                    """
                    INSERT INTO ledger_mutations (
                        tenant_id, store_id, proposal_id, actor_type, actor_id,
                        autonomy_level, idempotency_key, entity_gid,
                        before_snapshot_json, after_snapshot_json,
                        before_state_hash, after_state_hash,
                        diff_patch_json, verify_status
                    )
                    VALUES (
                        %s, %s, 'PROP-EU-0001', 'HUMAN', 'eu_ops',
                        'L2', 'seed-eu-001', 'gid://shopify/Product/200001',
                        '{"title":"EU"}'::jsonb, '{"title":"EU-v2"}'::jsonb,
                        %s, %s,
                        '{"title":{"before":"EU","after":"EU-v2"}}'::jsonb, 'VERIFIED'
                    )
                    """,
                    (
                        CTX_EU.tenant_id,
                        CTX_EU.store_id,
                        canonical_state_hash({"title": "EU"}),
                        canonical_state_hash({"title": "EU-v2"}),
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO proposal_review_notes (
                        tenant_id, store_id, proposal_id, action, actor_id, comment
                    )
                    VALUES (%s, %s, 'PROP-EU-0001', 'APPROVE', 'eu_ops', 'eu note')
                    """,
                    (CTX_EU.tenant_id, CTX_EU.store_id),
                )

            with tenant_store_transaction(conn, CTX_OTHER) as cur:
                cur.execute(
                    """
                    INSERT INTO tenants (tenant_id, tenant_slug, display_name, status)
                    VALUES (%s, 'other-brand', 'Other Tenant', 'ACTIVE')
                    ON CONFLICT (tenant_id) DO NOTHING
                    """,
                    (CTX_OTHER.tenant_id,),
                )
                cur.execute(
                    """
                    INSERT INTO brands (brand_id, tenant_id, brand_code, display_name, is_flagship, status)
                    VALUES (%s, %s, 'other', 'Other Brand', TRUE, 'ACTIVE')
                    ON CONFLICT (brand_id) DO NOTHING
                    """,
                    (CTX_OTHER.brand_id, CTX_OTHER.tenant_id),
                )
                cur.execute(
                    """
                    INSERT INTO stores (
                        store_id, tenant_id, brand_id, myshopify_domain, display_name,
                        encrypted_credentials_blob, dek_key_id, store_status,
                        timezone, currency_code, is_benchmark_store
                    )
                    VALUES (%s, %s, %s, %s, 'Other US Store', %s, 'kms-other-v1', 'ACTIVE', 'UTC', 'USD', FALSE)
                    ON CONFLICT (store_id) DO NOTHING
                    """,
                    (
                        CTX_OTHER.store_id,
                        CTX_OTHER.tenant_id,
                        CTX_OTHER.brand_id,
                        CTX_OTHER.myshopify_domain,
                        b"\x03other-blob",
                    ),
                )
                cls._insert_proposal(
                    cur,
                    ctx=CTX_OTHER,
                    proposal_id="PROP-B-0001",
                    entity_gid="gid://shopify/Product/300001",
                    title="Tenant B proposal",
                    autonomy_level="L2",
                    gates=_all_gates_json(),
                    evidences=[{"evidence_id": "ev-b-r", "grade": "R", "source": "b", "summary": "ok"}],
                )
                cur.execute(
                    """
                    INSERT INTO waitpoints (tenant_id, store_id, proposal_id, waitpoint_type, status, expires_at)
                    VALUES (%s, %s, 'PROP-B-0001', 'APPROVAL', 'WAITING', now() + interval '24 hours')
                    """,
                    (CTX_OTHER.tenant_id, CTX_OTHER.store_id),
                )
                cur.execute(
                    """
                    INSERT INTO policy_field_exceptions (
                        tenant_id, store_id, entity_selector_json, rule_code,
                        target_field, reason_code, approved_by, expires_at
                    )
                    VALUES (%s, %s, '{"sku":"B-GIFT"}'::jsonb, 'PRICE_NON_POSITIVE',
                            'price', 'B_PROMO', 'b_ops', now() + interval '14 days')
                    """,
                    (CTX_OTHER.tenant_id, CTX_OTHER.store_id),
                )
                cur.execute(
                    """
                    INSERT INTO ledger_mutations (
                        tenant_id, store_id, proposal_id, actor_type, actor_id,
                        autonomy_level, idempotency_key, entity_gid,
                        before_snapshot_json, after_snapshot_json,
                        before_state_hash, after_state_hash,
                        diff_patch_json, verify_status
                    )
                    VALUES (
                        %s, %s, 'PROP-B-0001', 'HUMAN', 'b_ops',
                        'L2', 'seed-b-001', 'gid://shopify/Product/300001',
                        '{"title":"B"}'::jsonb, '{"title":"B-v2"}'::jsonb,
                        %s, %s,
                        '{"title":{"before":"B","after":"B-v2"}}'::jsonb, 'VERIFIED'
                    )
                    """,
                    (
                        CTX_OTHER.tenant_id,
                        CTX_OTHER.store_id,
                        canonical_state_hash({"title": "B"}),
                        canonical_state_hash({"title": "B-v2"}),
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO proposal_review_notes (
                        tenant_id, store_id, proposal_id, action, actor_id, comment
                    )
                    VALUES (%s, %s, 'PROP-B-0001', 'APPROVE', 'b_ops', 'tenant b note')
                    """,
                    (CTX_OTHER.tenant_id, CTX_OTHER.store_id),
                )
        finally:
            conn.close()

    @staticmethod
    def _insert_proposal(
        cur: Any,
        *,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        entity_gid: str,
        title: str,
        autonomy_level: str,
        gates: list[dict[str, Any]],
        evidences: list[dict[str, Any]],
    ) -> None:
        cur.execute(
            """
            INSERT INTO proposals (
                tenant_id, store_id, proposal_id, entity_gid, title,
                autonomy_level, status, dry_run_diff_json, gate_results_json,
                evidences_json, before_snapshot_json, after_snapshot_json
            )
            VALUES (
                %s, %s, %s, %s, %s,
                %s, 'WAITING_APPROVAL',
                '{"title":{"before":"Old","after":"New"}}'::jsonb,
                %s::jsonb, %s::jsonb,
                '{"title":"Old"}'::jsonb, '{"title":"New"}'::jsonb
            )
            ON CONFLICT (tenant_id, store_id, proposal_id) DO NOTHING
            """,
            (
                ctx.tenant_id,
                ctx.store_id,
                proposal_id,
                entity_gid,
                title,
                autonomy_level,
                json.dumps(gates),
                json.dumps(evidences),
            ),
        )

    def test_01_pg16_version_and_triggers_present(self) -> None:
        conn = connect_pg(self.admin_dsn)
        try:
            with conn.cursor() as cur:
                cur.execute("SHOW server_version;")
                version = cur.fetchone()[0]
                self.assertTrue(version.startswith("16."), f"Expected PG 16, got {version}")
                cur.execute(
                    """
                    SELECT tgname FROM pg_trigger
                    WHERE tgname IN ('trg_ledger_mutations_immutable', 'trg_proposal_review_notes_immutable')
                      AND NOT tgisinternal
                    ORDER BY tgname
                    """
                )
                triggers = [r[0] for r in cur.fetchall()]
                self.assertEqual(
                    triggers,
                    ["trg_ledger_mutations_immutable", "trg_proposal_review_notes_immutable"],
                )
        finally:
            conn.close()

    def test_02_dual_key_rls_isolation_across_all_five_tables(self) -> None:
        tables = (
            "proposals",
            "ledger_mutations",
            "waitpoints",
            "policy_field_exceptions",
            "proposal_review_notes",
        )
        conn = connect_pg(self.runtime_dsn)
        try:
            for ctx, forbidden_pairs in (
                (CTX_US, [(CTX_EU.tenant_id, CTX_EU.store_id), (CTX_OTHER.tenant_id, CTX_OTHER.store_id)]),
                (CTX_EU, [(CTX_US.tenant_id, CTX_US.store_id), (CTX_OTHER.tenant_id, CTX_OTHER.store_id)]),
                (CTX_OTHER, [(CTX_US.tenant_id, CTX_US.store_id), (CTX_EU.tenant_id, CTX_EU.store_id)]),
            ):
                for table in tables:
                    with tenant_store_transaction(conn, ctx) as cur:
                        cur.execute(f"SELECT DISTINCT tenant_id, store_id FROM {table}")
                        pairs = set(cur.fetchall())
                        self.assertEqual(
                            pairs,
                            {(ctx.tenant_id, ctx.store_id)},
                            f"{table} leaked rows under {ctx.tenant_id}/{ctx.store_id}: {pairs}",
                        )
                    for bad_t, bad_s in forbidden_pairs:
                        with self.subTest(ctx=ctx.store_id, table=table, bad=(bad_t, bad_s)):
                            with self.assertRaises(Exception) as cm:
                                with tenant_store_transaction(conn, ctx) as cur:
                                    if table == "proposals":
                                        cur.execute(
                                            """
                                            INSERT INTO proposals (
                                                tenant_id, store_id, proposal_id, entity_gid, title,
                                                autonomy_level, dry_run_diff_json, gate_results_json, evidences_json
                                            )
                                            VALUES (%s, %s, 'PROP-X-ATTACK', 'gid://shopify/Product/999',
                                                    'attack', 'L2', '{"a":{"before":1,"after":2}}'::jsonb,
                                                    '[]'::jsonb, '[]'::jsonb)
                                            """,
                                            (bad_t, bad_s),
                                        )
                                    elif table == "ledger_mutations":
                                        cur.execute(
                                            """
                                            INSERT INTO ledger_mutations (
                                                tenant_id, store_id, actor_type, actor_id,
                                                autonomy_level, idempotency_key, entity_gid,
                                                before_snapshot_json, after_snapshot_json,
                                                diff_patch_json, verify_status
                                            )
                                            VALUES (%s, %s, 'HUMAN', 'atk', 'L2', 'atk-key-999',
                                                    'gid://shopify/Product/999', '{}'::jsonb, '{}'::jsonb,
                                                    '{}'::jsonb, 'PENDING')
                                            """,
                                            (bad_t, bad_s),
                                        )
                                    elif table == "waitpoints":
                                        cur.execute(
                                            """
                                            INSERT INTO waitpoints (
                                                tenant_id, store_id, proposal_id, waitpoint_type, status, expires_at
                                            )
                                            VALUES (%s, %s, 'PROP-ATK', 'APPROVAL', 'WAITING', now() + interval '1 hour')
                                            """,
                                            (bad_t, bad_s),
                                        )
                                    elif table == "policy_field_exceptions":
                                        cur.execute(
                                            """
                                            INSERT INTO policy_field_exceptions (
                                                tenant_id, store_id, entity_selector_json, rule_code,
                                                target_field, reason_code, approved_by, expires_at
                                            )
                                            VALUES (%s, %s, '{"sku":"X"}'::jsonb, 'R1', 'price',
                                                    'ATK', 'atk', now() + interval '1 day')
                                            """,
                                            (bad_t, bad_s),
                                        )
                                    elif table == "proposal_review_notes":
                                        cur.execute(
                                            """
                                            INSERT INTO proposal_review_notes (
                                                tenant_id, store_id, proposal_id, action, actor_id, comment
                                            )
                                            VALUES (%s, %s, 'PROP-ATK', 'REJECT', 'atk', 'atk')
                                            """,
                                            (bad_t, bad_s),
                                        )
                            self.assertEqual(_pgcode(cm.exception), "42501")
        finally:
            conn.close()

    def test_03_missing_context_fail_closed_and_no_pool_leak(self) -> None:
        conn = connect_pg(self.runtime_dsn)
        try:
            # Blank/missing context rejected in Python before SQL execution.
            for bad_ctx in (
                {"tenant_id": "", "store_id": "str_x"},
                {"tenant_id": "tnt_x", "store_id": "   "},
                {"tenant_id": None, "store_id": "str_x"},
            ):
                with self.assertRaises(ValueError):
                    with tenant_store_transaction(conn, bad_ctx):
                        pass

            # Without SET LOCAL, SELECT returns 0 rows and INSERT fails with 42501.
            for table in (
                "proposals",
                "ledger_mutations",
                "waitpoints",
                "policy_field_exceptions",
                "proposal_review_notes",
            ):
                with conn.cursor() as cur:
                    cur.execute(f"SELECT count(*) FROM {table}")
                    self.assertEqual(cur.fetchone()[0], 0, f"{table} returned rows without RLS context")
                conn.rollback()

            with self.assertRaises(Exception) as cm:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO proposals (
                            tenant_id, store_id, proposal_id, entity_gid, title,
                            autonomy_level, dry_run_diff_json, gate_results_json, evidences_json
                        )
                        VALUES ('tnt_momcozy', 'str_momcozy_us', 'PROP-NO-CTX', 'gid://shopify/Product/1',
                                'no ctx', 'L2', '{"a":{"before":1,"after":2}}'::jsonb,
                                '[]'::jsonb, '[]'::jsonb)
                        """
                    )
            conn.rollback()
            self.assertEqual(_pgcode(cm.exception), "42501")

            # After transaction exit (commit path AND rollback path), SET LOCAL is wiped on same connection.
            with tenant_store_transaction(conn, CTX_US) as cur:
                cur.execute("SELECT count(*) FROM proposals")
                self.assertGreaterEqual(cur.fetchone()[0], 5)

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT NULLIF(current_setting('app.tenant_id', true), ''), "
                    "NULLIF(current_setting('app.store_id', true), '')"
                )
                self.assertEqual(cur.fetchone(), (None, None))
                cur.execute("SELECT count(*) FROM proposals")
                self.assertEqual(cur.fetchone()[0], 0)
            conn.rollback()

            with self.assertRaises(RuntimeError):
                with tenant_store_transaction(conn, CTX_EU) as cur:
                    cur.execute("SELECT count(*) FROM proposals")
                    self.assertEqual(cur.fetchone()[0], 1)
                    raise RuntimeError("boom")

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT NULLIF(current_setting('app.tenant_id', true), ''), "
                    "NULLIF(current_setting('app.store_id', true), '')"
                )
                self.assertEqual(cur.fetchone(), (None, None))
                cur.execute("SELECT count(*) FROM proposals")
                self.assertEqual(cur.fetchone()[0], 0)
            conn.rollback()
        finally:
            conn.close()

    def test_04_immutability_triggers_raise_55000(self) -> None:
        # Runtime role is also blocked by least-privilege grants (42501).
        rt_conn = connect_pg(self.runtime_dsn)
        try:
            with self.assertRaises(Exception) as cm:
                with tenant_store_transaction(rt_conn, CTX_US) as cur:
                    cur.execute("DELETE FROM ledger_mutations WHERE false")
            self.assertEqual(_pgcode(cm.exception), "42501")
        finally:
            rt_conn.close()

        # Table owner / superuser bypasses GRANT checks, proving BEFORE UPDATE OR DELETE trigger raises 55000
        # unconditionally even on 0-row matches for both immutable tables.
        admin_conn = connect_pg(self.admin_dsn)
        try:
            for table, stmt in (
                ("ledger_mutations", "UPDATE ledger_mutations SET actor_id = 'tampered' WHERE false"),
                ("ledger_mutations", "DELETE FROM ledger_mutations WHERE false"),
                ("proposal_review_notes", "UPDATE proposal_review_notes SET comment = 'tampered' WHERE false"),
                ("proposal_review_notes", "DELETE FROM proposal_review_notes WHERE false"),
            ):
                with self.subTest(table=table, stmt=stmt):
                    with self.assertRaises(Exception) as cm:
                        with admin_conn.cursor() as cur:
                            cur.execute(stmt)
                    admin_conn.rollback()
                    self.assertEqual(_pgcode(cm.exception), "55000")
        finally:
            admin_conn.close()

    def test_05_fastapi_pg16_full_approval_wal_reject_and_rollback_loop(self) -> None:
        # Add two synthetic edge-case proposals under US store for 409 gate and 422 pure-M L3 tests.
        conn = connect_pg(self.runtime_dsn)
        try:
            with tenant_store_transaction(conn, CTX_US) as cur:
                self._insert_proposal(
                    cur,
                    ctx=CTX_US,
                    proposal_id="PROP-FAIL-GATE",
                    entity_gid="gid://shopify/Product/990001",
                    title="Failed gate test proposal",
                    autonomy_level="L2",
                    gates=_all_gates_json(fail_code="FINANCE_BOUNDARY"),
                    evidences=[{"evidence_id": "ev-r", "grade": "R", "source": "t", "summary": "r"}],
                )
                self._insert_proposal(
                    cur,
                    ctx=CTX_US,
                    proposal_id="PROP-PURE-M-L3",
                    entity_gid="gid://shopify/Product/990002",
                    title="Pure M-grade L3 blocked test",
                    autonomy_level="L3",
                    gates=_all_gates_json(),
                    evidences=[{"evidence_id": "ev-m", "grade": "M", "source": "llm", "summary": "guess"}],
                )
        finally:
            conn.close()

        async def _scenario() -> None:
            # Backward-compatible Wave 1 routes
            health = await _request(self.pg_app, "GET", "/healthz")
            self.assertEqual(health.status_code, 200)
            missing_ctx = await _request(self.pg_app, "GET", "/api/v2/context")
            self.assertEqual(missing_ctx.status_code, 400)
            ctx_resp = await _request(self.pg_app, "GET", "/api/v2/context", headers=_headers(CTX_US))
            self.assertEqual(ctx_resp.status_code, 200)
            self.assertEqual(ctx_resp.json()["tenant_id"], CTX_US.tenant_id)

            # Screen 1 overview benchmark assertions
            ov = await _request(self.pg_app, "GET", "/api/v2/cockpit/overview", headers=_headers(CTX_US))
            self.assertEqual(ov.status_code, 200)
            ov_data = ov.json()
            self.assertEqual(ov_data["kpis"]["net_revenue"]["value"], "$184,920.50")
            self.assertEqual(ov_data["kpis"]["net_revenue"]["gmv"], "$201,400")
            self.assertEqual(ov_data["kpis"]["margins"]["cm3_pct"], "28.4%")
            self.assertEqual(ov_data["kpis"]["audit_360"]["tech_cro_score"], 84)
            self.assertEqual(ov_data["kpis"]["audit_360"]["seo_aeo_geo_score"], 76)
            self.assertEqual(ov_data["denominator_audit"]["current_open_count"], 58)
            self.assertTrue(ov_data["denominator_audit"]["is_balanced"])
            self.assertEqual(ov_data["scqa_total_usd"], 92650)
            self.assertEqual(len(ov_data["scqa_overview"]), 8)
            self.assertEqual(len(ov_data["competitor_geo"]), 10)
            self.assertEqual(ov_data["competitor_geo_summary"]["industry_avg_pct"], 24.8)
            self.assertEqual(len(ov_data["today_events"]), 3)
            self.assertEqual(len(ov_data["metrics_dictionary"]), 30)
            self.assertEqual(len(ov_data["g1_g11_matrix"]), 11)

            # Cross-store isolation on proposal detail
            cross = await _request(
                self.pg_app, "GET", "/api/v2/proposals/PROP-2026-0842", headers=_headers(CTX_EU)
            )
            self.assertEqual(cross.status_code, 404)

            # 409 on failed gate
            fail_gate = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-FAIL-GATE/approve",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-fail-gate"},
            )
            self.assertEqual(fail_gate.status_code, 409)

            # 422 on pure M-grade requesting L3
            pure_m = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-PURE-M-L3/approve",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-pure-m"},
            )
            self.assertEqual(pure_m.status_code, 422)

            # Approve PROP-2026-0842 -> PRE_COMMIT + READBACK_PASSED + 48h DELAY_REVERIFY
            approve = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-2026-0842/approve",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-0842-commit", "actor_id": "ops_chen", "comment": "ok #R-042"},
            )
            self.assertEqual(approve.status_code, 200, approve.text)
            ap_data = approve.json()
            self.assertFalse(ap_data["idempotent_replay"])
            self.assertEqual(ap_data["proposal"]["status"], "APPROVED_COMMITTED")
            pre_mut = ap_data["pre_commit_mutation"]
            rb_mut = ap_data["mutation"]
            self.assertEqual(pre_mut["verify_status"], "PRE_COMMIT")
            self.assertEqual(pre_mut["idempotency_key"], "idem-0842-commit:pre_commit")
            self.assertEqual(rb_mut["verify_status"], "READBACK_PASSED")
            self.assertEqual(rb_mut["parent_mutation_id"], pre_mut["mutation_id"])
            self.assertEqual(
                rb_mut["after_state_hash"],
                canonical_state_hash(rb_mut["after_snapshot_json"]),
            )
            delay_wp = ap_data["delay_reverify_waitpoint"]
            self.assertEqual(delay_wp["waitpoint_type"], "DELAY_REVERIFY")
            self.assertEqual(delay_wp["status"], "WAITING")
            delta = datetime.fromisoformat(delay_wp["expires_at"]) - datetime.fromisoformat(delay_wp["created_at"])
            self.assertGreaterEqual(delta, timedelta(hours=47, minutes=55))
            self.assertLessEqual(delta, timedelta(hours=48, minutes=5))

            # Verify APPROVAL waitpoint resumed
            detail = await _request(
                self.pg_app, "GET", "/api/v2/proposals/PROP-2026-0842", headers=_headers(CTX_US)
            )
            wp_statuses = {(w["waitpoint_type"], w["status"]) for w in detail.json()["waitpoints"]}
            self.assertIn(("APPROVAL", "RESUMED"), wp_statuses)
            self.assertIn(("DELAY_REVERIFY", "WAITING"), wp_statuses)

            # Idempotent replay returns original committed snapshot
            replay = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-2026-0842/approve",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-0842-commit"},
            )
            self.assertEqual(replay.status_code, 200)
            self.assertTrue(replay.json()["idempotent_replay"])
            self.assertEqual(replay.json()["mutation"]["mutation_id"], rb_mut["mutation_id"])

            # Reusing same idempotency_key on different proposal -> 409
            reused = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-2026-0843/approve",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-0842-commit"},
            )
            self.assertEqual(reused.status_code, 409)

            # Ledger count before reject
            ledger_before = (
                await _request(self.pg_app, "GET", "/api/v2/ledger", headers=_headers(CTX_US))
            ).json()["total"]

            # RETURN_FOR_REWRITE requires non-blank comment -> 422
            bad_rewrite = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-2026-0843/reject",
                headers=_headers(CTX_US),
                json_body={"mode": "RETURN_FOR_REWRITE", "comment": "   "},
            )
            self.assertEqual(bad_rewrite.status_code, 422)

            # Valid RETURN_FOR_REWRITE persists note without touching ledger_mutations
            rewrite = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-2026-0843/reject",
                headers=_headers(CTX_US),
                json_body={"mode": "RETURN_FOR_REWRITE", "comment": "请补齐临床来源链接", "actor_id": "ops_chen"},
            )
            self.assertEqual(rewrite.status_code, 200)
            self.assertEqual(rewrite.json()["proposal"]["status"], "RETURNED_FOR_REWRITE")
            self.assertEqual(rewrite.json()["review_note"]["action"], "RETURN_FOR_REWRITE")

            # Valid REJECT without touching ledger_mutations
            rej = await _request(
                self.pg_app,
                "POST",
                "/api/v2/proposals/PROP-2026-0844/reject",
                headers=_headers(CTX_US),
                json_body={"mode": "REJECT", "comment": "本周期暂缓尺码切换", "actor_id": "ops_chen"},
            )
            self.assertEqual(rej.status_code, 200)
            self.assertEqual(rej.json()["proposal"]["status"], "REJECTED")

            ledger_after_reject = (
                await _request(self.pg_app, "GET", "/api/v2/ledger", headers=_headers(CTX_US))
            ).json()["total"]
            self.assertEqual(ledger_before, ledger_after_reject)

            # Append-only compensating rollback with exact SHA-256 hash match
            rb_resp = await _request(
                self.pg_app,
                "POST",
                f"/api/v2/ledger/{rb_mut['mutation_id']}/rollback",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-0842-rb", "actor_id": "ops_chen", "reason": "canary drift"},
            )
            self.assertEqual(rb_resp.status_code, 200, rb_resp.text)
            rb_data = rb_resp.json()
            self.assertFalse(rb_data["idempotent_replay"])
            self.assertTrue(rb_data["hash_verified"])
            comp = rb_data["rollback_mutation"]
            self.assertEqual(comp["parent_mutation_id"], rb_mut["mutation_id"])
            self.assertEqual(comp["verify_status"], "ROLLED_BACK")
            self.assertEqual(comp["after_state_hash"], rb_mut["before_state_hash"])
            self.assertEqual(comp["before_state_hash"], rb_mut["after_state_hash"])

            # Double rollback with new key -> 409
            dbl_rb = await _request(
                self.pg_app,
                "POST",
                f"/api/v2/ledger/{rb_mut['mutation_id']}/rollback",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-0842-rb-second"},
            )
            self.assertEqual(dbl_rb.status_code, 409)

            # Replay rollback with same key -> 200 idempotent_replay=True
            rb_replay = await _request(
                self.pg_app,
                "POST",
                f"/api/v2/ledger/{rb_mut['mutation_id']}/rollback",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "idem-0842-rb"},
            )
            self.assertEqual(rb_replay.status_code, 200)
            self.assertTrue(rb_replay.json()["idempotent_replay"])

            # Original ledger row remained immutable (total increased by 1 compensating row).
            ledger_final = (
                await _request(self.pg_app, "GET", "/api/v2/ledger", headers=_headers(CTX_US))
            ).json()
            self.assertEqual(ledger_final["total"], ledger_after_reject + 1)
            by_id = {row["mutation_id"]: row for row in ledger_final["items"]}
            self.assertEqual(by_id[rb_mut["mutation_id"]]["verify_status"], "READBACK_PASSED")
            self.assertEqual(by_id[comp["mutation_id"]]["verify_status"], "ROLLED_BACK")

        asyncio.run(_scenario())

    def test_06_in_memory_repository_parity_offline(self) -> None:
        repo = InMemoryControlPlaneRepository()
        app = create_app(repository=repo)

        async def _scenario() -> None:
            proposals = await _request(app, "GET", "/api/v2/proposals", headers=_headers(CTX_US))
            self.assertEqual(proposals.status_code, 200)
            items = proposals.json()["items"]
            self.assertEqual(len(items), 5)
            self.assertEqual(sum(1 for i in items if i["autonomy_level"] == "L2"), 4)
            self.assertEqual(sum(1 for i in items if i["autonomy_level"] == "L3"), 1)
            self.assertEqual(items[0]["exception_rule_ref"], "#R-042")

            cross = await _request(app, "GET", "/api/v2/proposals/PROP-2026-0842", headers=_headers(CTX_EU))
            self.assertEqual(cross.status_code, 404)

            ok = await _request(
                app,
                "POST",
                "/api/v2/proposals/PROP-2026-0846/approve",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "mem-0846"},
            )
            self.assertEqual(ok.status_code, 200)
            mut_id = ok.json()["mutation"]["mutation_id"]

            rb = await _request(
                app,
                "POST",
                f"/api/v2/ledger/{mut_id}/rollback",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "mem-0846-rb"},
            )
            self.assertEqual(rb.status_code, 200)
            self.assertTrue(rb.json()["hash_verified"])

            dbl = await _request(
                app,
                "POST",
                f"/api/v2/ledger/{mut_id}/rollback",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": "mem-0846-rb-2"},
            )
            self.assertEqual(dbl.status_code, 409)

        asyncio.run(_scenario())


if __name__ == "__main__":
    unittest.main()
