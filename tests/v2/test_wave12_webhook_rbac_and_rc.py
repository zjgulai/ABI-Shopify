"""Wave 12 (v2.0.0-rc1) tests: Shopify webhooks, 4-role RBAC/SoD, and RC1 hygiene."""

from __future__ import annotations

import ast
import asyncio
import base64
import hashlib
import hmac
import json
import re
import socketserver
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
WAVE12_BASE_COMMIT = "f1ccda1"

for _rel in (
    "", "packages/control-plane", "packages/operators", "packages/sandbox",
    "packages/orchestrator", "packages/connectors", "packages/mcp-gateway", "packages/modules",
):
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.lifecycle_service import LifecycleService  # noqa: E402
from control_plane.repository import InMemoryControlPlaneRepository  # noqa: E402
from control_plane.webhook_ingress import (  # noqa: E402
    InMemoryWebhookDedupStore,
    RedisRespWebhookDedupStore,
    SHOPIFY_TOPIC_TO_ROUTINE,
)

MOMCOZY_HDRS = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us", "x-brand-id": "momcozy-demo"}
NORDIC_HDRS = {"x-tenant-id": "tnt_nordic_home", "x-store-id": "str_nordic_us", "x-brand-id": "nordic-home-demo"}
MIXED_HDRS = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_nordic_us"}
TEST_WH_SECRET = "w12-unit-webhook-hmac-secret-value"

SECRET_LITERAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("key-ext", re.compile(r"\." + "pem\\b", re.IGNORECASE)),
    ("shpat", re.compile("shp" + "at_", re.IGNORECASE)),
    ("shpss", re.compile("shp" + "ss_", re.IGNORECASE)),
    ("private-key", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
    ("sk-token", re.compile(r"(?<![A-Za-z0-9])" + "sk" + r"-[A-Za-z0-9_-]{6,}")),
    ("bearer", re.compile("Bear" + r"er\s+")),
)


def _sign_hmac(secret: str, raw_body: bytes) -> str:
    return base64.b64encode(hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).digest()).decode("ascii")


async def _asgi_req(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    raw_content: bytes | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        if raw_content is not None:
            return await client.request(method, path, headers=headers or {}, content=raw_content)
        return await client.request(method, path, headers=headers or {}, json=json_body)


class _MockResp2Server:
    """Ephemeral pure-stdlib TCP RESP2 mock supporting AUTH, SELECT, and SET NX EX."""

    def __init__(self, expected_password: str = "mockpass") -> None:
        self.expected_password = expected_password
        self.keys: set[str] = set()
        self.commands: list[list[str]] = []
        self._lock = threading.Lock()
        parent = self

        class _Handler(socketserver.StreamRequestHandler):
            def _read_cmd(self) -> list[str] | None:
                head = self.rfile.readline()
                if not head or not head.startswith(b"*"):
                    return None
                argc = int(head[1:].strip())
                args: list[str] = []
                for _ in range(argc):
                    blen_line = self.rfile.readline()
                    if not blen_line.startswith(b"$"):
                        return None
                    blen = int(blen_line[1:].strip())
                    raw = self.rfile.read(blen + 2)[:blen]
                    args.append(raw.decode("utf-8"))
                return args

            def handle(self) -> None:
                while True:
                    cmd = self._read_cmd()
                    if not cmd:
                        break
                    with parent._lock:
                        parent.commands.append(cmd)
                        op = cmd[0].upper()
                        if op == "AUTH":
                            ok = len(cmd) >= 2 and cmd[-1] == parent.expected_password
                            self.wfile.write(b"+OK\r\n" if ok else b"-ERR invalid password\r\n")
                        elif op == "SELECT":
                            self.wfile.write(b"+OK\r\n")
                        elif op == "SET" and len(cmd) >= 3:
                            key = cmd[1]
                            if key in parent.keys:
                                self.wfile.write(b"$-1\r\n")
                            else:
                                parent.keys.add(key)
                                self.wfile.write(b"+OK\r\n")
                        else:
                            self.wfile.write(b"-ERR unknown command\r\n")
                    self.wfile.flush()

        self._srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Handler)
        self._srv.daemon_threads = True
        self.port = int(self._srv.server_address[1])
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)

    def __enter__(self) -> _MockResp2Server:
        self._thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self._srv.shutdown()
        self._srv.server_close()
        self._thread.join(timeout=2.0)


class _CountingLifecycleService(LifecycleService):
    """Wraps LifecycleService to count actual sentinel dry-run invocations."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[tuple[str, str, str]] = []

    def dry_run_routine(self, ctx: Any, repo: Any, routine_id: str, *, sample_payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append((ctx.tenant_id, ctx.store_id, routine_id))
        return super().dry_run_routine(ctx, repo, routine_id, sample_payload=sample_payload)


class TestWave12ShopifyWebhookIngress(unittest.TestCase):
    """Verify HMAC 401, domain lock 403, Redis/memory dedup, 4 topics, and isolated DLQ."""

    def test_hmac_401_and_registered_domain_dual_lock_403(self) -> None:
        raw = json.dumps({"id": 1001, "title": "Unit"}).encode("utf-8")
        valid_sig = _sign_hmac(TEST_WH_SECRET, raw)

        app_no_secret = create_app(webhook_secret="", redis_url="")
        r0 = asyncio.run(_asgi_req(app_no_secret, "POST", "/api/v2/webhooks/shopify", headers={
            "x-shopify-hmac-sha256": valid_sig, "x-shopify-shop-domain": "momcozy-us.myshopify.com",
            "x-shopify-topic": "products/update", "x-shopify-webhook-id": "wh-no-sec",
        }, raw_content=raw))
        self.assertEqual((r0.status_code, r0.json()["error_code"]), (401, "WEBHOOK_HMAC_INVALID"))

        app = create_app(webhook_secret=TEST_WH_SECRET, redis_url="")
        r_missing = asyncio.run(_asgi_req(app, "POST", "/api/v2/webhooks/shopify", headers={
            "x-shopify-shop-domain": "momcozy-us.myshopify.com", "x-shopify-topic": "products/update",
        }, raw_content=raw))
        self.assertEqual((r_missing.status_code, r_missing.json()["error_code"]), (401, "WEBHOOK_HMAC_INVALID"))

        r_bad = asyncio.run(_asgi_req(app, "POST", "/api/v2/webhooks/shopify", headers={
            "x-shopify-hmac-sha256": "invalid-base64-sig==",
            "x-shopify-shop-domain": "momcozy-us.myshopify.com", "x-shopify-topic": "products/update",
        }, raw_content=raw))
        self.assertEqual((r_bad.status_code, r_bad.json()["error_code"]), (401, "WEBHOOK_HMAC_INVALID"))

        r_dom = asyncio.run(_asgi_req(app, "POST", "/api/v2/webhooks/shopify", headers={
            "x-shopify-hmac-sha256": valid_sig, "x-shopify-shop-domain": "evil-unregistered.myshopify.com",
            "x-shopify-topic": "products/update", "x-shopify-webhook-id": "wh-dom-1",
        }, raw_content=raw))
        self.assertEqual((r_dom.status_code, r_dom.json()["error_code"]), (403, "WEBHOOK_DOMAIN_FORBIDDEN"))

    def test_four_topics_dual_brand_isolation_and_memory_plus_redis_resp2_dedup(self) -> None:
        # 1. Direct InMemoryWebhookDedupStore check + app routing across all 4 topics
        mem_store = InMemoryWebhookDedupStore()
        self.assertEqual(mem_store.claim("k1", 60), (True, "memory"))
        self.assertEqual(mem_store.claim("k1", 60), (False, "memory"))

        lc_mem = _CountingLifecycleService()
        app_mem = create_app(lifecycle_service=lc_mem, webhook_secret=TEST_WH_SECRET, redis_url="")
        for idx, (topic, expected_rt) in enumerate(SHOPIFY_TOPIC_TO_ROUTINE.items(), start=1):
            domain = "momcozy-us.myshopify.com" if idx % 2 else "nordicair-us.myshopify.com"
            exp_tenant = "tnt_momcozy" if idx % 2 else "tnt_nordic_home"
            raw = json.dumps({"event_seq": idx, "topic": topic}).encode("utf-8")
            hdrs = {
                "x-shopify-hmac-sha256": _sign_hmac(TEST_WH_SECRET, raw),
                "x-shopify-shop-domain": domain, "x-shopify-topic": topic,
                "x-shopify-webhook-id": f"wh-mem-{idx}",
            }
            r1 = asyncio.run(_asgi_req(app_mem, "POST", "/api/v2/webhooks/shopify", headers=hdrs, raw_content=raw))
            self.assertEqual(r1.status_code, 200, r1.text)
            b1 = r1.json()
            self.assertEqual((b1["routine_id"], b1["tenant_id"], b1["duplicate_ignored"], b1["sentinel_triggered"], b1["dedup_backend"]), (expected_rt, exp_tenant, False, True, "memory"))
        calls_before = len(lc_mem.calls)
        raw_rep = json.dumps({"event_seq": 1, "topic": "products/update"}).encode("utf-8")
        r_dup = asyncio.run(_asgi_req(app_mem, "POST", "/api/v2/webhooks/shopify", headers={
            "x-shopify-hmac-sha256": _sign_hmac(TEST_WH_SECRET, raw_rep),
            "x-shopify-shop-domain": "momcozy-us.myshopify.com", "x-shopify-topic": "products/update",
            "x-shopify-webhook-id": "wh-mem-1",
        }, raw_content=raw_rep))
        self.assertEqual((r_dup.status_code, r_dup.json()["duplicate_ignored"], r_dup.json()["sentinel_triggered"], len(lc_mem.calls)), (200, True, False, calls_before))

        # 2. RedisRespWebhookDedupStore against ephemeral TCP RESP2 mock server
        with _MockResp2Server(expected_password="mockpass") as mock_redis:
            r_url = f"redis://:mockpass@127.0.0.1:{mock_redis.port}/2"
            rstore = RedisRespWebhookDedupStore(r_url)
            self.assertEqual(rstore.claim("direct-key", 120), (True, "redis"))
            self.assertEqual(rstore.claim("direct-key", 120), (False, "redis"))
            self.assertTrue(any(c[0] == "AUTH" for c in mock_redis.commands))
            self.assertTrue(any(c == ["SELECT", "2"] for c in mock_redis.commands))

            lc_red = _CountingLifecycleService()
            app_red = create_app(lifecycle_service=lc_red, webhook_secret=TEST_WH_SECRET, redis_url=r_url)
            raw_r = json.dumps({"sku": "SKU-NA-H13"}).encode("utf-8")
            hdrs_r = {
                "x-shopify-hmac-sha256": _sign_hmac(TEST_WH_SECRET, raw_r),
                "x-shopify-shop-domain": "nordicair-us.myshopify.com",
                "x-shopify-topic": "orders/create", "x-shopify-webhook-id": "wh-redis-99",
            }
            first = asyncio.run(_asgi_req(app_red, "POST", "/api/v2/webhooks/shopify", headers=hdrs_r, raw_content=raw_r))
            self.assertEqual((first.status_code, first.json()["routine_id"], first.json()["dedup_backend"], first.json()["duplicate_ignored"]), (200, "RT-02", "redis", False))
            calls_after_first = len(lc_red.calls)
            self.assertGreaterEqual(calls_after_first, 1)

            replay = asyncio.run(_asgi_req(app_red, "POST", "/api/v2/webhooks/shopify", headers=hdrs_r, raw_content=raw_r))
            self.assertEqual((replay.status_code, replay.json()["duplicate_ignored"], replay.json()["sentinel_triggered"], replay.json()["dedup_backend"]), (200, True, False, "redis"))
            self.assertEqual(len(lc_red.calls), calls_after_first, "Redis replay must trigger 0 extra sentinel calls")

    def test_malformed_json_and_unknown_topic_isolated_dlq_with_cross_brand_403(self) -> None:
        app = create_app(webhook_secret=TEST_WH_SECRET, redis_url="")
        bad_json = b"{broken-json"
        r_mal = asyncio.run(_asgi_req(app, "POST", "/api/v2/webhooks/shopify", headers={
            "x-shopify-hmac-sha256": _sign_hmac(TEST_WH_SECRET, bad_json),
            "x-shopify-shop-domain": "momcozy-us.myshopify.com",
            "x-shopify-topic": "products/update", "x-shopify-webhook-id": "wh-dlq-mc-1",
        }, raw_content=bad_json))
        self.assertEqual((r_mal.status_code, r_mal.json()["dlq_queued"], r_mal.json()["reason"]), (202, True, "MALFORMED_JSON"))

        unk_body = json.dumps({"customer_id": 7}).encode("utf-8")
        r_unk = asyncio.run(_asgi_req(app, "POST", "/api/v2/webhooks/shopify", headers={
            "x-shopify-hmac-sha256": _sign_hmac(TEST_WH_SECRET, unk_body),
            "x-shopify-shop-domain": "nordicair-us.myshopify.com",
            "x-shopify-topic": "customers/delete", "x-shopify-webhook-id": "wh-dlq-na-1",
        }, raw_content=unk_body))
        self.assertEqual((r_unk.status_code, r_unk.json()["dlq_queued"], r_unk.json()["reason"]), (202, True, "UNSUPPORTED_TOPIC"))

        mc_dlq = asyncio.run(_asgi_req(app, "GET", "/api/v2/webhooks/dlq", headers=MOMCOZY_HDRS))
        na_dlq = asyncio.run(_asgi_req(app, "GET", "/api/v2/webhooks/dlq", headers=NORDIC_HDRS))
        self.assertEqual((mc_dlq.status_code, mc_dlq.json()["total"]), (200, 1))
        self.assertEqual(mc_dlq.json()["items"][0]["webhook_id"], "wh-dlq-mc-1")
        self.assertEqual((na_dlq.status_code, na_dlq.json()["total"]), (200, 1))
        self.assertEqual(na_dlq.json()["items"][0]["webhook_id"], "wh-dlq-na-1")

        self.assertEqual(asyncio.run(_asgi_req(app, "GET", "/api/v2/webhooks/dlq", headers={})).status_code, 400)
        self.assertEqual(asyncio.run(_asgi_req(app, "GET", "/api/v2/webhooks/dlq", headers=MIXED_HDRS)).status_code, 403)


class TestWave12RbacFourRolesAndSod(unittest.TestCase):
    """Verify strict 4-role RBAC matrix, SoD self-approval 403, and audit attribution."""

    def test_four_role_rbac_matrix_and_strict_mode_enforcement(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(), enforce_strict_rbac=True)
        # Strict GET & stateless read-only POST /onboarding/recommend allowed as VIEWER
        r_get = asyncio.run(_asgi_req(app, "GET", "/api/v2/proposals", headers=MOMCOZY_HDRS))
        self.assertEqual(r_get.status_code, 200)
        pending_pid = r_get.json()["items"][0]["proposal_id"]
        r_rec = asyncio.run(_asgi_req(app, "POST", "/api/v2/onboarding/recommend", headers=MOMCOZY_HDRS, json_body={
            "store_stage": "LAUNCHING_0_TO_1", "business_model": "CONSUMABLE_REPEAT", "autonomy_preference": "HUMAN_APPROVAL_FIRST",
        }))
        self.assertEqual(r_rec.status_code, 200, r_rec.text)
        r_apply_no_hdr = asyncio.run(_asgi_req(app, "POST", "/api/v2/onboarding/apply", headers=MOMCOZY_HDRS, json_body={
            "store_stage": "LAUNCHING_0_TO_1", "business_model": "CONSUMABLE_REPEAT", "autonomy_preference": "HUMAN_APPROVAL_FIRST",
        }))
        self.assertEqual((r_apply_no_hdr.status_code, r_apply_no_hdr.json()["error_code"]), (403, "RBAC_FORBIDDEN"))

        # Strict POST without operator headers -> 403 RBAC_FORBIDDEN
        r_no_hdr = asyncio.run(_asgi_req(app, "POST", "/api/v2/growth/proposals/disable-leaked-code", headers=MOMCOZY_HDRS, json_body={"code": "MC-VIP25"}))
        self.assertEqual((r_no_hdr.status_code, r_no_hdr.json()["error_code"]), (403, "RBAC_FORBIDDEN"))

        # VIEWER blocked on OPERATOR POST
        viewer_h = {**MOMCOZY_HDRS, "x-operator-role": "VIEWER", "x-operator-id": "v_read"}
        r_vw = asyncio.run(_asgi_req(app, "POST", "/api/v2/growth/proposals/disable-leaked-code", headers=viewer_h, json_body={"code": "MC-VIP25"}))
        self.assertEqual((r_vw.status_code, r_vw.json()["error_code"]), (403, "RBAC_FORBIDDEN"))

        # OPERATOR allowed on draft proposal, blocked 403 on approve/reject/rollback/l3/exceptions
        op_h = {**MOMCOZY_HDRS, "x-operator-role": "OPERATOR", "x-operator-id": "op_kate"}
        r_op_ok = asyncio.run(_asgi_req(app, "POST", "/api/v2/growth/proposals/disable-leaked-code", headers=op_h, json_body={"code": "MC-VIP25"}))
        self.assertEqual(r_op_ok.status_code, 201, r_op_ok.text)
        for path, body in (
            (f"/api/v2/proposals/{pending_pid}/approve", {"idempotency_key": "k-op-app", "actor_id": "op_kate"}),
            (f"/api/v2/proposals/{pending_pid}/reject", {"mode": "REJECT", "comment": "no", "actor_id": "op_kate"}),
            ("/api/v2/ledger/mut-1/rollback", {"idempotency_key": "k-op-rb", "actor_id": "op_kate"}),
            ("/api/v2/proposals/l3-auto-execute", {"idempotency_key": "k-op-l3", "action_type": "ORDER_RISK_TAG"}),
            ("/api/v2/governance/exceptions", {"scope_label": "Gift", "field_rule": "price=0", "expires_at": "2027-06-01"}),
        ):
            res = asyncio.run(_asgi_req(app, "POST", path, headers=op_h, json_body=body))
            self.assertEqual((res.status_code, res.json()["error_code"]), (403, "RBAC_FORBIDDEN"), path)

        # APPROVER allowed on approve/reject/rollback, blocked 403 on governance/exceptions & l3-auto-execute
        appr_h = {**MOMCOZY_HDRS, "x-operator-role": "APPROVER", "x-operator-id": "appr_sam"}
        for path, body in (
            ("/api/v2/governance/exceptions", {"scope_label": "Gift", "field_rule": "price=0", "expires_at": "2027-06-01"}),
            ("/api/v2/proposals/l3-auto-execute", {"idempotency_key": "k-ap-l3", "action_type": "ORDER_RISK_TAG"}),
        ):
            res = asyncio.run(_asgi_req(app, "POST", path, headers=appr_h, json_body=body))
            self.assertEqual((res.status_code, res.json()["error_code"]), (403, "RBAC_FORBIDDEN"), path)

        r_ap_app = asyncio.run(_asgi_req(app, "POST", f"/api/v2/proposals/{r_op_ok.json()['proposal_id']}/approve", headers=appr_h, json_body={"idempotency_key": "k-ap-ok", "actor_id": "ops_lead"}))
        self.assertEqual(r_ap_app.status_code, 200, r_ap_app.text)
        mut_id = r_ap_app.json()["mutation"]["mutation_id"]
        r_ap_rb = asyncio.run(_asgi_req(app, "POST", f"/api/v2/ledger/{mut_id}/rollback", headers=appr_h, json_body={"idempotency_key": "k-ap-rb", "actor_id": "ops_lead", "reason": "w12"}))
        self.assertEqual((r_ap_rb.status_code, r_ap_rb.json()["hash_verified"]), (200, True))
        r_ap_rej = asyncio.run(_asgi_req(app, "POST", f"/api/v2/proposals/{pending_pid}/reject", headers=appr_h, json_body={"mode": "REJECT", "comment": "audit", "actor_id": "ops_lead"}))
        self.assertEqual(r_ap_rej.status_code, 200, r_ap_rej.text)

        # ADMIN allowed on governance/exceptions
        admin_h = {**MOMCOZY_HDRS, "x-operator-role": "ADMIN", "x-operator-id": "adm_root"}
        r_adm = asyncio.run(_asgi_req(app, "POST", "/api/v2/governance/exceptions", headers=admin_h, json_body={
            "entity_selector": {"sku": "SKU-MC-G04"},
            "rule_code": "PRICE_NON_POSITIVE",
            "target_field": "price",
            "reason_code": "GIFT_PROMO",
            "approved_by": "adm_root",
            "expires_at": "2027-06-01T00:00:00Z",
        }))
        self.assertEqual(r_adm.status_code, 200, r_adm.text)

    def test_sod_self_approval_blocked_and_distinct_approver_audited(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(), enforce_strict_rbac=True)
        alice_op = {**MOMCOZY_HDRS, "x-operator-role": "OPERATOR", "x-operator-id": "op_alice"}
        r_draft = asyncio.run(_asgi_req(app, "POST", "/api/v2/growth/proposals/disable-leaked-code", headers=alice_op, json_body={"code": "MC-VIP25", "reason": "sod test"}))
        self.assertEqual(r_draft.status_code, 201, r_draft.text)
        pid = r_draft.json()["proposal_id"]

        # op_alice cannot approve own proposal even when escalated to APPROVER or ADMIN
        for elevated_role in ("APPROVER", "ADMIN"):
            alice_self = {**MOMCOZY_HDRS, "x-operator-role": elevated_role, "x-operator-id": "op_alice"}
            r_self = asyncio.run(_asgi_req(app, "POST", f"/api/v2/proposals/{pid}/approve", headers=alice_self, json_body={"idempotency_key": f"sod-{elevated_role}", "actor_id": "op_alice"}))
            self.assertEqual((r_self.status_code, r_self.json()["error_code"]), (403, "SOD_SELF_APPROVAL_FORBIDDEN"))

        ledger_before = asyncio.run(_asgi_req(app, "GET", f"/api/v2/ledger?proposal_id={pid}", headers=MOMCOZY_HDRS)).json()
        self.assertEqual(ledger_before["total"], 0, "Blocked SoD self-approval must produce 0 ledger writes")

        # Distinct appr_bob (APPROVER) succeeds and records appr_bob:APPROVER in ledger + rbac-audit
        bob_appr = {**MOMCOZY_HDRS, "x-operator-role": "APPROVER", "x-operator-id": "appr_bob"}
        r_ok = asyncio.run(_asgi_req(app, "POST", f"/api/v2/proposals/{pid}/approve", headers=bob_appr, json_body={"idempotency_key": "sod-bob-ok", "actor_id": "fallback"}))
        self.assertEqual(r_ok.status_code, 200, r_ok.text)
        self.assertEqual(r_ok.json()["mutation"]["actor_id"], "appr_bob:APPROVER")

        ledger_after = asyncio.run(_asgi_req(app, "GET", f"/api/v2/ledger?proposal_id={pid}", headers=MOMCOZY_HDRS)).json()
        self.assertGreaterEqual(ledger_after["total"], 1)
        self.assertTrue(all(m["actor_id"] == "appr_bob:APPROVER" for m in ledger_after["items"]))

        mc_audit = asyncio.run(_asgi_req(app, "GET", "/api/v2/governance/rbac-audit", headers=MOMCOZY_HDRS)).json()
        na_audit = asyncio.run(_asgi_req(app, "GET", "/api/v2/governance/rbac-audit", headers=NORDIC_HDRS)).json()
        self.assertTrue(any(e["decision"] == "DENIED_SOD_SELF_APPROVAL" and e["proposal_id"] == pid for e in mc_audit["items"]))
        self.assertTrue(any(e["decision"] == "ALLOWED" and e["actor_id"] == "appr_bob:APPROVER" and e["proposal_id"] == pid for e in mc_audit["items"]))
        self.assertEqual(na_audit["total"], 0, "RBAC audit trail must stay strictly isolated per store")


class TestWave12HygieneAndRc1Contract(unittest.TestCase):
    """Verify AST zero forbidden imports, immutable SQL, LICENSE sync, and file line budgets."""

    def test_ast_imports_immutable_sql_license_sync_and_line_limits(self) -> None:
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

        sql_diff = subprocess.run(
            ["git", "diff", "--name-only", WAVE12_BASE_COMMIT, "--",
             "migrations/pg16/0001_core_control_plane.sql",
             "migrations/pg16/0002_wave2_control_plane_proposals_and_wal.sql",
             "migrations/pg16/0003_wave11_ai_traces_and_empirical_kb.sql"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
        self.assertEqual(sql_diff, "", f"PG16 0001-0003 modified since {WAVE12_BASE_COMMIT}: {sql_diff}")

        license_path = REPO_ROOT / "LICENSE"
        self.assertTrue(license_path.is_file(), "LICENSE missing")
        origin_lic = subprocess.run(["git", "show", "origin/main:LICENSE"], cwd=REPO_ROOT, capture_output=True, check=True).stdout
        self.assertEqual(license_path.read_bytes(), origin_lic, "LICENSE must match origin/main:LICENSE byte-for-byte")

        candidates: set[str] = set()
        for cmd in (
            ["git", "diff", "--name-only", WAVE12_BASE_COMMIT, "--", "*.py", "*.ts", "*.tsx"],
            ["git", "ls-files", "--others", "--exclude-standard", "--", "*.py", "*.ts", "*.tsx"],
        ):
            r = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            if r.returncode == 0:
                candidates.update(ln.strip() for ln in r.stdout.splitlines() if ln.strip())
        candidates.discard("scripts/v2/run_release_gates.py")

        oversized, ws_issues, secret_hits = [], [], []
        for rel in sorted(candidates):
            fp = REPO_ROOT / rel
            if not fp.is_file():
                continue
            raw = fp.read_bytes()
            if b"\r\n" in raw:
                ws_issues.append(f"{rel}:CRLF")
            text = raw.decode("utf-8")
            lines = text.splitlines()
            if len(lines) >= 800:
                oversized.append(f"{rel}:{len(lines)}L")
            for idx, ln in enumerate(lines, start=1):
                if ln.endswith((" ", "\t")):
                    ws_issues.append(f"{rel}:{idx}:trailing-ws")
                    break
            for lbl, pat in SECRET_LITERAL_PATTERNS:
                if pat.search(text):
                    secret_hits.append(f"{rel}:{lbl}")
        self.assertEqual(oversized, [], f"Wave 12 files >= 800L: {oversized}")
        self.assertEqual(ws_issues, [], f"Whitespace/CRLF issues: {ws_issues}")
        self.assertEqual(secret_hits, [], f"Secret literals: {secret_hits}")
        self.assertLess(len(Path(__file__).read_text(encoding="utf-8").splitlines()), 500)


if __name__ == "__main__":
    unittest.main()
