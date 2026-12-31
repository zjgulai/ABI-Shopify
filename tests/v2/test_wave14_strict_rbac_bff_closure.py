"""Wave 14 (v2.0.0-rc2) regression tests: strict RBAC fine-grained matrix, BFF session closure, and hygiene."""

from __future__ import annotations

import ast
import asyncio
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
WAVE14_BASE_COMMIT = "8a6f839"

for _rel in (
    "", "packages/control-plane", "packages/operators", "packages/sandbox",
    "packages/orchestrator", "packages/connectors", "packages/mcp-gateway", "packages/modules",
):
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.rbac import OperatorRole, resolve_required_role  # noqa: E402
from control_plane.repository import InMemoryControlPlaneRepository  # noqa: E402

MOMCOZY_HDRS = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us", "x-brand-id": "momcozy-demo"}
JARGON_TOKENS = ("RBAC", "SoD", "SOD", "x-operator-role", "x-operator-id", "VIEWER", "OPERATOR", "APPROVER", "ADMIN")
COMPONENT_JARGON_RE = re.compile(r"\b(?:RBAC|SoD|x-operator-role|x-operator-id|Cookie|Header)\b")
BRAND_HARDCODE_RE = re.compile(r"\b(?:momcozy|nordicair|nordic[-_]home)\b", re.IGNORECASE)
PURE_WHITE_RE = re.compile(r"#ffffff\b", re.IGNORECASE)


async def _asgi_req(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers or {}, json=json_body)


def _assert_plain_chinese_detail(tc: unittest.TestCase, detail: str) -> None:
    tc.assertTrue(isinstance(detail, str) and len(detail.strip()) >= 8, f"Empty/short detail: {detail!r}")
    tc.assertRegex(detail, r"[\u4e00-\u9fff]", f"Expected plain Chinese detail, got: {detail!r}")
    for token in JARGON_TOKENS:
        tc.assertNotIn(token, detail, f"Technical jargon '{token}' leaked in detail: {detail!r}")


class TestWave14StrictRbacFineGrainedMatrix(unittest.TestCase):
    """Verify strict-mode stateless VIEWER POSTs, OPERATOR/APPROVER/ADMIN gating, and SoD."""

    def test_viewer_and_no_header_stateless_posts_allowed_writes_blocked(self) -> None:
        with mock.patch.dict(os.environ, {"ENFORCE_STRICT_RBAC": "true"}):
            app = create_app(repository=InMemoryControlPlaneRepository())
            self.assertEqual(app.version, "2.0.0-rc3")

            for path in (
                "/api/v2/launchpad/csv-diagnose",
                "/api/v2/cro/ab-evaluate",
                "/api/v2/cro/aeo-entity",
                "/api/v2/onboarding/recommend",
            ):
                self.assertEqual(resolve_required_role("POST", path), OperatorRole.VIEWER, path)

            viewer_variants = (
                ("no-hdr", MOMCOZY_HDRS),
                ("viewer", {**MOMCOZY_HDRS, "x-operator-role": "VIEWER", "x-operator-id": "v_audit"}),
            )
            for label, hdrs in viewer_variants:
                for get_path in ("/api/v2/proposals", "/api/v2/cockpit/overview", "/api/v2/governance/rbac-audit"):
                    r_get = asyncio.run(_asgi_req(app, "GET", get_path, headers=hdrs))
                    self.assertEqual(r_get.status_code, 200, (label, get_path, r_get.text))

                r_csv = asyncio.run(_asgi_req(
                    app, "POST", "/api/v2/launchpad/csv-diagnose", headers=hdrs, json_body={"use_sample": True},
                ))
                self.assertEqual(r_csv.status_code, 200, (label, "csv-diagnose", r_csv.text))

                r_ab = asyncio.run(_asgi_req(
                    app, "POST", "/api/v2/cro/ab-evaluate", headers=hdrs, json_body={
                        "experiment_id": "exp-w14",
                        "control_visitors": 1200, "control_conversions": 36,
                        "variant_visitors": 1200, "variant_conversions": 62,
                    },
                ))
                self.assertEqual(r_ab.status_code, 200, (label, "ab-evaluate", r_ab.text))

                r_aeo = asyncio.run(_asgi_req(
                    app, "POST", "/api/v2/cro/aeo-entity", headers=hdrs, json_body={
                        "sku": "SKU-MC-01",
                        "product_name": "Core Hands-Free Pump",
                        "description": "Verified food-grade silicone specification.",
                        "product_url": "https://example.test/products/core-pump",
                        "price": "159.00",
                        "verified_specs": [
                            {"name": "material", "value": "food-grade silicone", "verified_source": "lab-cert-01"},
                        ],
                    },
                ))
                self.assertEqual(r_aeo.status_code, 200, (label, "aeo-entity", r_aeo.text))

                r_rec = asyncio.run(_asgi_req(
                    app, "POST", "/api/v2/onboarding/recommend", headers=hdrs, json_body={
                        "store_stage": "LAUNCHING_0_TO_1",
                        "business_model": "CONSUMABLE_REPEAT",
                        "autonomy_preference": "HUMAN_APPROVAL_FIRST",
                    },
                ))
                self.assertEqual(r_rec.status_code, 200, (label, "onboarding/recommend", r_rec.text))

                # Write proposals must still be blocked 403 with plain-Chinese detail
                r_write = asyncio.run(_asgi_req(
                    app, "POST", "/api/v2/growth/proposals/disable-leaked-code",
                    headers=hdrs, json_body={"code": "MC-VIP25"},
                ))
                self.assertEqual((r_write.status_code, r_write.json()["error_code"]), (403, "RBAC_FORBIDDEN"), label)
                _assert_plain_chinese_detail(self, r_write.json()["detail"])

    def test_operator_approver_admin_sod_and_plain_chinese_details(self) -> None:
        with mock.patch.dict(os.environ, {"ENFORCE_STRICT_RBAC": "true"}):
            app = create_app(repository=InMemoryControlPlaneRepository())
            op_lin = {**MOMCOZY_HDRS, "x-operator-role": "OPERATOR", "x-operator-id": "op_lin"}
            appr_zhou = {**MOMCOZY_HDRS, "x-operator-role": "APPROVER", "x-operator-id": "appr_zhou"}
            admin_chen = {**MOMCOZY_HDRS, "x-operator-role": "ADMIN", "x-operator-id": "admin_chen"}

            # 1. OPERATOR (op_lin) can draft/submit proposal, blocked 403 on approve/rollback/admin
            r_draft = asyncio.run(_asgi_req(
                app, "POST", "/api/v2/growth/proposals/disable-leaked-code",
                headers=op_lin, json_body={"code": "MC-VIP25", "reason": "wave14 rbac test"},
            ))
            self.assertEqual(r_draft.status_code, 201, r_draft.text)
            lin_pid = r_draft.json()["proposal_id"]

            r_op_approve = asyncio.run(_asgi_req(
                app, "POST", f"/api/v2/proposals/{lin_pid}/approve",
                headers=op_lin, json_body={"idempotency_key": "w14-op-app", "actor_id": "op_lin"},
            ))
            self.assertEqual((r_op_approve.status_code, r_op_approve.json()["error_code"]), (403, "RBAC_FORBIDDEN"))
            _assert_plain_chinese_detail(self, r_op_approve.json()["detail"])

            r_op_admin = asyncio.run(_asgi_req(
                app, "POST", "/api/v2/governance/sync-sources", headers=op_lin, json_body={},
            ))
            self.assertEqual((r_op_admin.status_code, r_op_admin.json()["error_code"]), (403, "RBAC_FORBIDDEN"))
            _assert_plain_chinese_detail(self, r_op_admin.json()["detail"])

            # 2. APPROVER (appr_zhou) approves op_lin's proposal (200) & rolls back (200)
            r_appr_ok = asyncio.run(_asgi_req(
                app, "POST", f"/api/v2/proposals/{lin_pid}/approve",
                headers=appr_zhou, json_body={"idempotency_key": "w14-zhou-app", "actor_id": "appr_zhou"},
            ))
            self.assertEqual(r_appr_ok.status_code, 200, r_appr_ok.text)
            self.assertEqual(r_appr_ok.json()["mutation"]["actor_id"], "appr_zhou:APPROVER")
            mut_id = r_appr_ok.json()["mutation"]["mutation_id"]

            r_rb_ok = asyncio.run(_asgi_req(
                app, "POST", f"/api/v2/ledger/{mut_id}/rollback",
                headers=appr_zhou, json_body={"idempotency_key": "w14-zhou-rb", "actor_id": "appr_zhou", "reason": "w14"},
            ))
            self.assertEqual((r_rb_ok.status_code, r_rb_ok.json()["hash_verified"]), (200, True))

            # 3. APPROVER (appr_zhou) self-draft -> self-approve triggers 403 SOD_SELF_APPROVAL_FORBIDDEN
            r_zhou_draft = asyncio.run(_asgi_req(
                app, "POST", "/api/v2/fulfillment/proposals/po-replenish",
                headers=appr_zhou, json_body={"sku": "SKU-MC-01", "po_qty": 200, "actor_id": "appr_zhou"},
            ))
            self.assertEqual(r_zhou_draft.status_code, 201, r_zhou_draft.text)
            zhou_pid = r_zhou_draft.json()["proposal_id"]

            r_sod = asyncio.run(_asgi_req(
                app, "POST", f"/api/v2/proposals/{zhou_pid}/approve",
                headers=appr_zhou, json_body={"idempotency_key": "w14-zhou-self", "actor_id": "appr_zhou"},
            ))
            self.assertEqual((r_sod.status_code, r_sod.json()["error_code"]), (403, "SOD_SELF_APPROVAL_FORBIDDEN"))
            _assert_plain_chinese_detail(self, r_sod.json()["detail"])
            self.assertIn("不能审批自己提交的申请", r_sod.json()["detail"])

            ledger_zhou = asyncio.run(_asgi_req(
                app, "GET", f"/api/v2/ledger?proposal_id={zhou_pid}", headers=MOMCOZY_HDRS,
            )).json()
            self.assertEqual(ledger_zhou["total"], 0)

            # 4. APPROVER blocked on ADMIN route; ADMIN succeeds
            r_appr_adm = asyncio.run(_asgi_req(
                app, "POST", "/api/v2/governance/sync-sources", headers=appr_zhou, json_body={},
            ))
            self.assertEqual((r_appr_adm.status_code, r_appr_adm.json()["error_code"]), (403, "RBAC_FORBIDDEN"))
            _assert_plain_chinese_detail(self, r_appr_adm.json()["detail"])

            r_adm_ok = asyncio.run(_asgi_req(
                app, "POST", "/api/v2/governance/sync-sources", headers=admin_chen, json_body={},
            ))
            self.assertEqual(r_adm_ok.status_code, 200, r_adm_ok.text)

    def test_ad_action_frontend_alias_strict_rbac_lifecycle_and_fail_closed_422(self) -> None:
        with mock.patch.dict(os.environ, {"ENFORCE_STRICT_RBAC": "true"}):
            app = create_app(repository=InMemoryControlPlaneRepository())
            op_lin = {**MOMCOZY_HDRS, "x-operator-role": "OPERATOR", "x-operator-id": "op_lin"}
            appr_zhou = {**MOMCOZY_HDRS, "x-operator-role": "APPROVER", "x-operator-id": "appr_zhou"}

            # Standard frontend payload {ad_group_id, action: "pause", actor_id} -> 200/201 -> queue -> approve -> rollback
            r_ad = asyncio.run(_asgi_req(
                app, "POST", "/api/v2/growth/proposals/ad-action", headers=op_lin,
                json_body={"ad_group_id": "CMP-META-089", "action": "pause", "actor_id": "op_lin"},
            ))
            self.assertIn(r_ad.status_code, (200, 201), r_ad.text)
            ad_body = r_ad.json()
            self.assertEqual((ad_body["campaign_id"], ad_body["action_code"]), ("CMP-META-089", "PAUSE"))
            ad_pid = ad_body["proposal_id"]

            r_q = asyncio.run(_asgi_req(app, "GET", f"/api/v2/proposals/{ad_pid}", headers=MOMCOZY_HDRS))
            self.assertEqual((r_q.status_code, r_q.json()["status"]), (200, "WAITING_APPROVAL"))

            r_app = asyncio.run(_asgi_req(
                app, "POST", f"/api/v2/proposals/{ad_pid}/approve", headers=appr_zhou,
                json_body={"idempotency_key": "rc3-ad-app", "actor_id": "appr_zhou"},
            ))
            self.assertEqual(r_app.status_code, 200, r_app.text)
            mut_id = r_app.json()["mutation"]["mutation_id"]

            r_rb = asyncio.run(_asgi_req(
                app, "POST", f"/api/v2/ledger/{mut_id}/rollback", headers=appr_zhou,
                json_body={"idempotency_key": "rc3-ad-rb", "actor_id": "appr_zhou", "reason": "rc3"},
            ))
            self.assertEqual((r_rb.status_code, r_rb.json()["hash_verified"]), (200, True))

            # Verify reduce/scale aliases and Fail-Closed 422 on missing id, invalid action, extra field, or conflict
            r_red = asyncio.run(_asgi_req(
                app, "POST", "/api/v2/growth/proposals/ad-action", headers=op_lin,
                json_body={"ad_group_id": "CMP-GOOGLE-S12P", "action": "reduce"},
            ))
            self.assertEqual((r_red.status_code, r_red.json()["action_code"]), (200, "CUT_30"))

            for bad_payload in (
                {"action": "pause"},
                {"campaign_id": "   ", "action": "pause"},
                {"ad_group_id": "CMP-META-089", "action": "delete_all"},
                {"ad_group_id": "CMP-META-089", "action": "pause", "rogue_field": 1},
                {"campaign_id": "CMP-META-089", "ad_group_id": "CMP-TIKTOK-M9", "action": "pause"},
                {"ad_group_id": "CMP-META-089", "action": "pause", "action_override": "SCALE_UP"},
            ):
                r_bad = asyncio.run(_asgi_req(
                    app, "POST", "/api/v2/growth/proposals/ad-action", headers=op_lin, json_body=bad_payload,
                ))
                self.assertEqual(r_bad.status_code, 422, f"Expected 422 for {bad_payload}, got {r_bad.status_code}")


class TestWave14BffSessionContractAndHygiene(unittest.TestCase):
    """Verify rc3 version, BFF operator session contract, zero UI jargon, line limits, and AST purity."""

    def test_rc3_version_and_bff_operator_session_contract(self) -> None:
        app_py = (REPO_ROOT / "packages/control-plane/control_plane/app.py").read_text(encoding="utf-8")
        self.assertIn('version="2.0.0-rc3"', app_py)

        session_ts = REPO_ROOT / "apps/workbench/src/server/operatorSession.ts"
        route_ts = REPO_ROOT / "apps/workbench/src/app/api/v2/session/operator/route.ts"
        compose_yml = REPO_ROOT / "deploy/v2/docker-compose.v2.yml"
        self.assertTrue(session_ts.is_file(), "operatorSession.ts missing")
        self.assertTrue(route_ts.is_file(), "session/operator/route.ts missing")

        session_src = session_ts.read_text(encoding="utf-8")
        self.assertLess(len(session_src.splitlines()), 260)
        for required_tok in (
            '"op_lin"', '"OPERATOR"', '"appr_zhou"', '"APPROVER"', '"admin_chen"', '"ADMIN"',
            "DEFAULT_OPERATOR: OperatorProfile = OPERATOR_ROSTER[0]",
            'createHmac("sha256"', "timingSafeEqual", "httpOnly: true", 'sameSite: "lax"',
            "x-forwarded-user", "x-remote-user", "x-operator-id", "x-operator-role",
        ):
            self.assertIn(required_tok, session_src, f"Missing '{required_tok}' in operatorSession.ts")
        self.assertNotIn('DEFAULT_OPERATOR: OperatorProfile = OPERATOR_ROSTER[2]', session_src)

        route_src = route_ts.read_text(encoding="utf-8")
        for required_tok in ("export async function GET", "export async function POST", "createSignedOperatorCookieValue", "response.cookies.set"):
            self.assertIn(required_tok, route_src, f"Missing '{required_tok}' in session/operator/route.ts")

        self.assertIn("SHADOW_READONLY_MODE", compose_yml.read_text(encoding="utf-8"))

    def test_frontend_components_hygiene_wave14_line_budgets_and_control_plane_ast(self) -> None:
        comp_dir = REPO_ROOT / "apps/workbench/src/components"
        jargon_hits, as_any_hits, white_hits, brand_hits = [], [], [], []
        for fp in sorted(comp_dir.rglob("*")):
            if fp.suffix not in {".ts", ".tsx"} or not fp.is_file():
                continue
            rel = str(fp.relative_to(REPO_ROOT))
            txt = fp.read_text(encoding="utf-8")
            if m := COMPONENT_JARGON_RE.search(txt):
                jargon_hits.append(f"{rel}:{m.group(0)}")
            if "as any" in txt:
                as_any_hits.append(rel)
            if PURE_WHITE_RE.search(txt):
                white_hits.append(rel)
            if m := BRAND_HARDCODE_RE.search(txt):
                brand_hits.append(f"{rel}:{m.group(0)}")
        self.assertEqual(jargon_hits, [], f"Frontend jargon found: {jargon_hits}")
        self.assertEqual(as_any_hits, [], f"'as any' found in components: {as_any_hits}")
        self.assertEqual(white_hits, [], f"#FFFFFF found in components: {white_hits}")
        self.assertEqual(brand_hits, [], f"Brand hardcode found in components: {brand_hits}")

        # Control-plane AST zero mcp / mcp_gateway / flask imports
        forbidden_imports: list[str] = []
        for py_file in sorted((REPO_ROOT / "packages/control-plane").rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.split(".")[0] in ("mcp", "mcp_gateway", "flask"):
                            forbidden_imports.append(f"{py_file.relative_to(REPO_ROOT)}:{alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if node.module.split(".")[0] in ("mcp", "mcp_gateway", "flask"):
                        forbidden_imports.append(f"{py_file.relative_to(REPO_ROOT)}:{node.module}")
        self.assertEqual(forbidden_imports, [], f"Forbidden imports: {forbidden_imports}")

        # All Wave 14 modified/new code files < 800L, no CRLF, no trailing whitespace
        candidates: set[str] = set()
        for cmd in (
            ["git", "diff", "--name-only", WAVE14_BASE_COMMIT, "--", "*.py", "*.ts", "*.tsx"],
            ["git", "ls-files", "--others", "--exclude-standard", "--", "*.py", "*.ts", "*.tsx"],
        ):
            res = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            if res.returncode == 0:
                candidates.update(ln.strip() for ln in res.stdout.splitlines() if ln.strip())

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
            for idx, ln in enumerate(lines, start=1):
                if ln.endswith((" ", "\t")):
                    ws_issues.append(f"{rel}:{idx}:trailing-ws")
                    break
        self.assertEqual(oversized, [], f"Wave 14 files >= 800L: {oversized}")
        self.assertEqual(ws_issues, [], f"Whitespace/CRLF issues: {ws_issues}")
        self.assertLess(len(Path(__file__).read_text(encoding="utf-8").splitlines()), 400)


if __name__ == "__main__":
    unittest.main()
