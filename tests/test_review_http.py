from __future__ import annotations

import copy
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from mas.core import ledger
from mas.review import app, store


class TestReviewHttp(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.object(store, "LOG", Path(self.tmp) / "decisions.jsonl"))
        self.enterContext(mock.patch.object(ledger, "RUN_LOG", Path(self.tmp) / "runs.jsonl"))
        self.enterContext(mock.patch.object(app, "PROXY_SECRET", "local-test-proxy"))
        self.enterContext(mock.patch.object(app, "ALLOWED_ORIGIN", "https://review.example.test"))
        self.enterContext(mock.patch.object(app, "_access_log"))
        self.product = {
            "id": "gid://shopify/Product/100", "title": "Momcozy Cotton Baby Blanket",
            "handle": "cotton-blanket", "status": "DRAFT", "vendor": "Momcozy",
            "productType": "Blanket", "descriptionHtml": "<p>Soft cotton blanket for everyday comfort.</p>",
            "tags": ["cotton"], "options": [],
            "variants": {"nodes": [{"title": "Default Title", "price": "29.99",
                                     "inventoryItem": {"sku": "MC-100"}, "selectedOptions": []}]},
            "media": {"nodes": [{"mediaContentType": "IMAGE"} for _ in range(3)]},
        }
        ledger.RUN_LOG.write_text(json.dumps({
            "agent": "listing", "tool": "create_draft_product", "ok": True,
            "product_id": self.product["id"], "task_id": "create-100",
        }) + "\n", encoding="utf-8")
        self.graphql = self.enterContext(mock.patch.object(app.shop, "graphql"))
        self.graphql.return_value = {"product": self.product}
        self.server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.H)
        self.worker = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.01}, daemon=True)
        self.worker.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.worker.join(timeout=2)
        self.server.server_close()

    def request(self, method: str, path: str, body: bytes | None = None,
                headers: dict[str, str] | None = None) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def decide(self, **overrides) -> tuple[int, dict]:
        body = {"product_id": self.product["id"], "decision": "approve", **overrides}
        return self.request("POST", "/api/decide", json.dumps(body).encode(), {
            "Content-Type": "application/json", "X-MAS-Proxy-Secret": "local-test-proxy",
            "Origin": "https://review.example.test", "Sec-Fetch-Site": "same-origin",
        })

    def test_valid_approval_only_appends_a_decision(self) -> None:
        code, result = self.decide(review_seconds=30, task_id="create-100", run_kind="real")
        self.assertEqual(code, 200)
        self.assertTrue(result["ok"])
        record = store.history(self.product["id"])[0]
        self.assertEqual(record["producing_agent"], "listing")
        self.assertEqual(record["decision"], "approve")
        self.assertEqual(record["review_seconds"], 30)
        self.assertEqual(record["rules_sha256"], app.precheck.rules_sha256())
        self.graphql.assert_called_once_with(app.Q_ONE, {"id": self.product["id"]})

    def test_proxy_and_cross_origin_rejections_do_not_read_shopify(self) -> None:
        body = json.dumps({"product_id": self.product["id"], "decision": "approve"}).encode()
        for headers in (
            {"Content-Type": "application/json"},
            {"Content-Type": "application/json", "X-MAS-Proxy-Secret": "local-test-proxy",
             "Origin": "https://other.example.test"},
            {"Content-Type": "application/json", "X-MAS-Proxy-Secret": "local-test-proxy",
             "Sec-Fetch-Site": "cross-site"},
        ):
            with self.subTest(headers=headers):
                code, _ = self.request("POST", "/api/decide", body, headers)
                self.assertEqual(code, 403)
        self.graphql.assert_not_called()
        self.assertFalse(store.LOG.exists())

    def test_malformed_request_is_rejected_without_external_access(self) -> None:
        headers = {"Content-Type": "application/json", "X-MAS-Proxy-Secret": "local-test-proxy"}
        for body in (b"{", b"[]", b'\x00'):
            with self.subTest(body=body):
                code, _ = self.request("POST", "/api/decide", body, headers)
                self.assertEqual(code, 400)
        code, _ = self.request("POST", "/api/decide", b"x" * (app.MAX_BODY + 1), headers)
        self.assertEqual(code, 413)
        code, _ = self.request("POST", "/api/decide", b"{}", {
            "Content-Type": "text/plain", "X-MAS-Proxy-Secret": "local-test-proxy",
        })
        self.assertEqual(code, 415)
        self.graphql.assert_not_called()
        self.assertFalse(store.LOG.exists())

    def test_non_draft_and_blocked_approval_do_not_append(self) -> None:
        for state in ("ACTIVE", "ARCHIVED"):
            with self.subTest(state=state):
                self.product["status"] = state
                code, _ = self.decide()
                self.assertEqual(code, 409)
        self.product["status"] = "DRAFT"
        self.product["descriptionHtml"] = "<p>Clinically proven to cure mastitis.</p>"
        code, result = self.decide()
        self.assertEqual(code, 409)
        self.assertTrue(result["findings"])
        self.assertFalse(store.LOG.exists())

    def test_blocked_draft_can_be_rejected_without_product_mutation(self) -> None:
        self.product["descriptionHtml"] = "<p>Clinically proven to cure mastitis.</p>"
        code, _ = self.decide(decision="reject", reject_reason_code="agent", review_seconds=20)
        self.assertEqual(code, 200)
        self.assertEqual(store.history(self.product["id"])[0]["decision"], "reject")
        self.graphql.assert_called_once_with(app.Q_ONE, {"id": self.product["id"]})

    def test_unknown_product_and_failed_read_do_not_append(self) -> None:
        self.graphql.return_value = {"product": None}
        code, _ = self.decide()
        self.assertEqual(code, 404)
        self.graphql.side_effect = RuntimeError("upstream detail must stay private")
        code, result = self.decide()
        self.assertEqual(code, 500)
        self.assertNotIn("upstream", json.dumps(result))
        self.assertFalse(store.LOG.exists())

    def test_queue_read_returns_complete_products(self) -> None:
        self.graphql.return_value = {"products": {
            "nodes": [copy.deepcopy(self.product)],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}
        code, result = self.request("GET", "/api/queue", headers={
            "X-MAS-Proxy-Secret": "local-test-proxy",
        })
        self.assertEqual(code, 200)
        self.assertEqual(result["items"][0]["id"], self.product["id"])
        self.assertTrue(result["items"][0]["precheck"]["ok"])

    def test_health_is_public_but_queue_requires_proxy(self) -> None:
        code, health = self.request("GET", "/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["rules_sha256"], app.precheck.rules_sha256())
        code, _ = self.request("GET", "/api/queue")
        self.assertEqual(code, 403)
        self.graphql.assert_not_called()


if __name__ == "__main__":
    unittest.main()
