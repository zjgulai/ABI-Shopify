"""Wave 1 foundation tests: contracts, PG16 DDL audit, tokens audit, ASGI smoke test."""

from __future__ import annotations

import ast
import asyncio
import importlib
import json
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from schemas.contracts import (
    AutonomyLevel,
    ChangeProposal,
    DenominatorAuditRecord,
    EvidenceGrade,
    EvidenceRef,
    FieldExceptionRule,
    GateCode,
    GateResult,
    StoreContext,
)

ALL_TABLES = (
    "tenants",
    "brands",
    "stores",
    "ledger_mutations",
    "waitpoints",
    "policy_field_exceptions",
    "audit_denominator_ledger",
)
STORE_SCOPED_TABLES = (
    "stores",
    "ledger_mutations",
    "waitpoints",
    "policy_field_exceptions",
    "audit_denominator_ledger",
)
REQUIRED_BRAND_COLORS = ("#006241", "#1E3932", "#27473F", "#F2F0EB", "#CBA258", "#BA1A1A")
REQUIRED_FONTS = ("Crimson Pro", "Merriweather Sans", "Source Code Pro")
EXPECTED_OPERATORS = (
    "finance_ops",
    "refine_ops",
    "compliance_ops",
    "visual_theme_ops",
    "growth_inv_ops",
    "voc_audit_ops",
)
FORBIDDEN_STYLE_PATTERNS = (
    ("hex-white-6", re.compile(r"#ffffff", re.IGNORECASE)),
    ("hex-white-3", re.compile(r"#fff(?![0-9a-fA-F])", re.IGNORECASE)),
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)),
    ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)),
)


def _all_passing_gates(*, fail_code: GateCode | None = None) -> list[GateResult]:
    return [
        GateResult(gate_code=code, passed=(code != fail_code), detail="checked")
        for code in GateCode
    ]


def _evidence(grade: EvidenceGrade) -> EvidenceRef:
    return EvidenceRef(
        evidence_id=f"ev-{grade.value.lower()}-001",
        grade=grade,
        source="unit-test",
        summary=f"{grade.value}-grade evidence",
    )


def _extract_table_block(sql: str, table: str) -> str:
    pattern = re.compile(
        rf"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:public\.)?{re.escape(table)}\s*\((.*?)\n\s*\)\s*;",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(sql)
    if not match:
        raise AssertionError(f"Table definition not found for '{table}'")
    return match.group(1)


def _contains_key_or_value(node: Any, target: str) -> bool:
    if isinstance(node, dict):
        return any(
            key == target or _contains_key_or_value(value, target)
            for key, value in node.items()
        )
    if isinstance(node, list):
        return any(_contains_key_or_value(item, target) for item in node)
    return node == target


async def _asgi_get(
    app: Any,
    path: str,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": b"",
        "headers": raw_headers,
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
    }
    sent_request = False
    status_code = 0
    response_headers: dict[str, str] = {}
    body_chunks: list[bytes] = []

    async def receive() -> dict[str, Any]:
        nonlocal sent_request
        if not sent_request:
            sent_request = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
            for key, value in message.get("headers", []):
                response_headers[key.decode("latin-1").lower()] = value.decode("latin-1")
        elif message["type"] == "http.response.body":
            body_chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    return status_code, response_headers, b"".join(body_chunks)


class TestWave1Contracts(unittest.TestCase):
    def test_store_context_valid_invalid_extra_and_immutable(self) -> None:
        ctx = StoreContext(
            tenant_id="  tnt_momcozy  ",
            brand_id="brd_momcozy",
            store_id="str_momcozy_us",
            myshopify_domain="momcozy-us.myshopify.com",
        )
        self.assertEqual(ctx.tenant_id, "tnt_momcozy")
        self.assertEqual(ctx.myshopify_domain, "momcozy-us.myshopify.com")

        with self.assertRaises(ValidationError):
            ctx.store_id = "other"  # type: ignore[misc]

        for bad_domain in ("momcozy.example.com", "UPPER.myshopify.com", "-lead.myshopify.com", ""):
            with self.subTest(bad_domain=bad_domain):
                with self.assertRaises(ValidationError):
                    StoreContext(
                        tenant_id="tnt_momcozy",
                        brand_id="brd_momcozy",
                        store_id="str_momcozy_us",
                        myshopify_domain=bad_domain,
                    )

        with self.assertRaises(ValidationError):
            StoreContext(
                tenant_id="tnt_momcozy",
                brand_id="brd_momcozy",
                store_id="str_momcozy_us",
                myshopify_domain="momcozy-us.myshopify.com",
                unexpected="field",  # type: ignore[call-arg]
            )

    def test_denominator_audit_record_conservation(self) -> None:
        record = DenominatorAuditRecord(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            baseline_count=468,
            scope_excluded_count=284,
            true_remediated_count=142,
            newly_introduced_count=16,
            current_open_count=58,
        )
        self.assertTrue(record.is_balanced)
        self.assertEqual(record.audit_scope, "catalog_governance")

        with self.assertRaises(ValidationError):
            DenominatorAuditRecord(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                baseline_count=468,
                scope_excluded_count=284,
                true_remediated_count=142,
                newly_introduced_count=16,
                current_open_count=59,
            )

        with self.assertRaises(ValidationError):
            DenominatorAuditRecord(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                baseline_count=468,
                scope_excluded_count=284,
                true_remediated_count=142,
                newly_introduced_count=16,
                current_open_count=58,
                is_balanced=False,
            )

    def test_change_proposal_evidence_gates_and_gid(self) -> None:
        base_kwargs: dict[str, Any] = {
            "proposal_id": "prop_001",
            "tenant_id": "tnt_momcozy",
            "store_id": "str_momcozy_us",
            "entity_gid": "gid://shopify/Product/1234567890",
            "dry_run_diff": {"title": {"before": "Old", "after": "New"}},
            "gate_results": _all_passing_gates(),
        }

        with self.assertRaisesRegex(
            ValidationError,
            "Pure M-grade evidence cannot request L3 autonomous execution",
        ):
            ChangeProposal(
                **base_kwargs,
                autonomy_level=AutonomyLevel.L3,
                evidences=[_evidence(EvidenceGrade.M)],
            )

        l2_proposal = ChangeProposal(
            **base_kwargs,
            autonomy_level=AutonomyLevel.L2,
            evidences=[_evidence(EvidenceGrade.M)],
        )
        self.assertEqual(l2_proposal.autonomy_level, AutonomyLevel.L2)

        for strong_grade in (EvidenceGrade.R, EvidenceGrade.E):
            with self.subTest(grade=strong_grade):
                proposal = ChangeProposal(
                    **base_kwargs,
                    autonomy_level=AutonomyLevel.L3,
                    evidences=[_evidence(strong_grade)],
                )
                self.assertEqual(proposal.autonomy_level, AutonomyLevel.L3)

        with self.assertRaises(ValidationError):
            ChangeProposal(
                **{**base_kwargs, "gate_results": _all_passing_gates(fail_code=GateCode.SANDBOX_DIFF)},
                autonomy_level=AutonomyLevel.L3,
                evidences=[_evidence(EvidenceGrade.R)],
            )

        with self.assertRaises(ValidationError):
            ChangeProposal(
                **{**base_kwargs, "gate_results": _all_passing_gates()[:3]},
                autonomy_level=AutonomyLevel.L2,
                evidences=[_evidence(EvidenceGrade.R)],
            )

        duplicate_gates = _all_passing_gates()[:3] + [
            GateResult(gate_code=GateCode.INTAKE_COMPLIANCE, passed=True, detail="dup")
        ]
        with self.assertRaises(ValidationError):
            ChangeProposal(
                **{**base_kwargs, "gate_results": duplicate_gates},
                autonomy_level=AutonomyLevel.L2,
                evidences=[_evidence(EvidenceGrade.R)],
            )

        with self.assertRaises(ValidationError):
            ChangeProposal(
                **{**base_kwargs, "entity_gid": "https://momcozy-us.myshopify.com/products/1"},
                autonomy_level=AutonomyLevel.L2,
                evidences=[_evidence(EvidenceGrade.R)],
            )

        with self.assertRaises(ValidationError):
            ChangeProposal(
                **{**base_kwargs, "entity_gid": "gid://shopify/"},
                autonomy_level=AutonomyLevel.L2,
                evidences=[_evidence(EvidenceGrade.R)],
            )

    def test_field_exception_rule_validation(self) -> None:
        future_utc = datetime.now(timezone.utc) + timedelta(days=7)
        valid_rule = FieldExceptionRule(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            entity_selector={"product_type": "Breast Pump"},
            rule_code="COPY_TONE_001",
            target_field="seo.description",
            reason_code="APPROVED_CAMPAIGN",
            approved_by="ops_lead",
            expires_at=future_utc,
        )
        self.assertEqual(valid_rule.target_field, "seo.description")

        for bad_target in ("*", "all", "ALL", "  All  ", ""):
            with self.subTest(bad_target=bad_target):
                with self.assertRaises(ValidationError):
                    FieldExceptionRule(
                        tenant_id="tnt_momcozy",
                        store_id="str_momcozy_us",
                        entity_selector={"product_type": "Breast Pump"},
                        rule_code="COPY_TONE_001",
                        target_field=bad_target,
                        reason_code="APPROVED_CAMPAIGN",
                        approved_by="ops_lead",
                        expires_at=future_utc,
                    )

        naive_future = (datetime.now(timezone.utc) + timedelta(days=7)).replace(tzinfo=None)
        with self.assertRaises(ValidationError):
            FieldExceptionRule(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                entity_selector={"product_type": "Breast Pump"},
                rule_code="COPY_TONE_001",
                target_field="title",
                reason_code="APPROVED_CAMPAIGN",
                approved_by="ops_lead",
                expires_at=naive_future,
            )

        past_utc = datetime.now(timezone.utc) - timedelta(minutes=5)
        with self.assertRaises(ValidationError):
            FieldExceptionRule(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                entity_selector={"product_type": "Breast Pump"},
                rule_code="COPY_TONE_001",
                target_field="title",
                reason_code="APPROVED_CAMPAIGN",
                approved_by="ops_lead",
                expires_at=past_utc,
            )


class TestWave1Pg16StaticAudit(unittest.TestCase):
    def test_core_control_plane_ddl_invariants(self) -> None:
        ddl_path = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
        self.assertTrue(ddl_path.is_file(), f"Missing DDL file: {ddl_path}")
        sql = ddl_path.read_text(encoding="utf-8")

        for table in ALL_TABLES:
            with self.subTest(table=table):
                _extract_table_block(sql, table)
                self.assertRegex(
                    sql,
                    re.compile(
                        rf"ALTER\s+TABLE\s+(?:public\.)?{re.escape(table)}\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY\s*;",
                        re.IGNORECASE,
                    ),
                )
                self.assertRegex(
                    sql,
                    re.compile(
                        rf"ALTER\s+TABLE\s+(?:public\.)?{re.escape(table)}\s+FORCE\s+ROW\s+LEVEL\s+SECURITY\s*;",
                        re.IGNORECASE,
                    ),
                )

                policy_matches = re.findall(
                    rf"CREATE\s+POLICY\s+\w+\s+ON\s+(?:public\.)?{re.escape(table)}\b[^;]*;",
                    sql,
                    flags=re.IGNORECASE | re.DOTALL,
                )
                self.assertTrue(policy_matches, f"Missing CREATE POLICY for table '{table}'")
                combined_policies = "\n".join(policy_matches)
                self.assertIn("current_setting('app.tenant_id', true)", combined_policies)
                if table in STORE_SCOPED_TABLES:
                    self.assertIn("current_setting('app.store_id', true)", combined_policies)

        trigger_match = re.search(
            r"CREATE\s+TRIGGER\s+\w+\s+BEFORE\s+UPDATE\s+OR\s+DELETE\s+ON\s+"
            r"(?:public\.)?ledger_mutations\b[^;]*?EXECUTE\s+(?:FUNCTION|PROCEDURE)\s+"
            r"(?:public\.)?(\w+)\s*\(",
            sql,
            flags=re.IGNORECASE | re.DOTALL,
        )
        self.assertIsNotNone(trigger_match, "Missing BEFORE UPDATE OR DELETE trigger on ledger_mutations")
        trigger_fn = trigger_match.group(1)
        fn_match = re.search(
            rf"CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+(?:public\.)?{re.escape(trigger_fn)}\b.*?"
            r"(\$\w*\$).*?\1",
            sql,
            flags=re.IGNORECASE | re.DOTALL,
        )
        self.assertIsNotNone(fn_match, f"Trigger function '{trigger_fn}' body not found")
        self.assertRegex(fn_match.group(0), re.compile(r"RAISE\s+EXCEPTION", re.IGNORECASE))

        denom_block = _extract_table_block(sql, "audit_denominator_ledger")
        normalized_denom = re.sub(r"\s+", " ", denom_block.lower())
        self.assertIn("current_open_count", normalized_denom)
        self.assertIn(
            "baseline_count - scope_excluded_count - true_remediated_count + newly_introduced_count",
            normalized_denom,
        )

        exc_block = _extract_table_block(sql, "policy_field_exceptions")
        self.assertRegex(
            exc_block,
            re.compile(r"expires_at\s+TIMESTAMPTZ\s+NOT\s+NULL", re.IGNORECASE),
        )
        self.assertRegex(
            exc_block,
            re.compile(r"isfinite\s*\(\s*expires_at\s*\)", re.IGNORECASE),
        )


class TestWave1DesignTokenAudit(unittest.TestCase):
    def test_stitch_tokens_and_no_forbidden_white_or_gradients(self) -> None:
        tokens_css = REPO_ROOT / "apps" / "workbench" / "src" / "styles" / "tokens.css"
        workbench_src = REPO_ROOT / "apps" / "workbench" / "src"
        public_portal_html = REPO_ROOT / "apps" / "public-portal" / "index.html"

        self.assertTrue(tokens_css.is_file(), f"Missing tokens.css: {tokens_css}")
        self.assertTrue(public_portal_html.is_file(), f"Missing portal index.html: {public_portal_html}")

        tokens_text = tokens_css.read_text(encoding="utf-8")
        for color in REQUIRED_BRAND_COLORS:
            with self.subTest(color=color):
                self.assertIn(color.lower(), tokens_text.lower())
        for font in REQUIRED_FONTS:
            with self.subTest(font=font):
                self.assertIn(font, tokens_text)

        scan_files = sorted(
            path
            for path in workbench_src.rglob("*")
            if path.is_file() and path.suffix in {".css", ".ts", ".tsx", ".js", ".jsx", ".html", ".mjs"}
        )
        scan_files.append(public_portal_html)

        violations: list[str] = []
        for file_path in scan_files:
            content = file_path.read_text(encoding="utf-8")
            for label, pattern in FORBIDDEN_STYLE_PATTERNS:
                if pattern.search(content):
                    violations.append(f"{file_path.relative_to(REPO_ROOT)}: {label}")
        self.assertEqual(violations, [], f"Forbidden style tokens detected: {violations}")


class TestWave1ControlPlaneAndRegistry(unittest.TestCase):
    def test_control_plane_asgi_smoke(self) -> None:
        control_plane_root = REPO_ROOT / "packages" / "control-plane"
        self.assertTrue(control_plane_root.is_dir(), f"Missing control-plane dir: {control_plane_root}")
        if str(control_plane_root) not in sys.path:
            sys.path.insert(0, str(control_plane_root))

        module = importlib.import_module("control_plane.app")
        app = module.app

        async def _run() -> tuple[tuple[int, dict[str, str], bytes], ...]:
            health = await _asgi_get(app, "/healthz")
            missing = await _asgi_get(app, "/api/v2/context")
            echoed = await _asgi_get(
                app,
                "/api/v2/context",
                headers={
                    "x-tenant-id": "tnt_momcozy",
                    "x-store-id": "str_momcozy_us",
                },
            )
            return health, missing, echoed

        health_resp, missing_resp, echoed_resp = asyncio.run(_run())
        self.assertEqual(health_resp[0], 200)
        self.assertEqual(missing_resp[0], 400)
        self.assertEqual(echoed_resp[0], 200)
        payload = json.loads(echoed_resp[2].decode("utf-8"))
        candidate_dicts = [payload] + [
            value for value in payload.values() if isinstance(value, dict)
        ] if isinstance(payload, dict) else []
        self.assertTrue(
            any(
                item.get("tenant_id") == "tnt_momcozy"
                and item.get("store_id") == "str_momcozy_us"
                for item in candidate_dicts
            ),
            f"Expected echoed tenant_id/store_id context, got: {payload}",
        )

    def test_control_plane_never_imports_mcp(self) -> None:
        control_plane_root = REPO_ROOT / "packages" / "control-plane"
        py_files = sorted(control_plane_root.rglob("*.py"))
        self.assertTrue(py_files, "No Python files found under packages/control-plane")

        offenders: list[str] = []
        for py_file in py_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name == "mcp" or alias.name.startswith("mcp."):
                            offenders.append(f"{py_file.relative_to(REPO_ROOT)}: import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if node.module == "mcp" or node.module.startswith("mcp."):
                        offenders.append(f"{py_file.relative_to(REPO_ROOT)}: from {node.module}")
        self.assertEqual(offenders, [], f"Forbidden mcp imports found: {offenders}")

    def test_operators_subpackages_present(self) -> None:
        operators_root = REPO_ROOT / "packages" / "operators"
        self.assertTrue(operators_root.is_dir(), f"Missing operators dir: {operators_root}")
        for name in EXPECTED_OPERATORS:
            with self.subTest(operator=name):
                pkg_dir = operators_root / name
                self.assertTrue(pkg_dir.is_dir(), f"Missing operator subpackage: {pkg_dir}")
                self.assertTrue((pkg_dir / "__init__.py").is_file())
                self.assertTrue((pkg_dir / "operator.py").is_file())

    def test_metrics_registry_yaml_contract(self) -> None:
        metrics_path = REPO_ROOT / "metrics_registry" / "metrics_v1.yaml"
        self.assertTrue(metrics_path.is_file(), f"Missing metrics registry: {metrics_path}")
        data = yaml.safe_load(metrics_path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)
        for token in ("CM1", "CM2", "CM3", "denominator_conservation"):
            with self.subTest(token=token):
                self.assertTrue(
                    _contains_key_or_value(data, token),
                    f"Missing '{token}' in metrics_registry/metrics_v1.yaml",
                )


if __name__ == "__main__":
    unittest.main()
