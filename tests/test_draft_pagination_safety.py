"""DRAFT 失败清理与商品分页的离线安全回归。"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

SRC_ROOT = Path(__file__).resolve().parent.parent / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from mas.core import draft, shopify  # noqa: E402
from mas.core.models import DraftProductInput, Media, Variant  # noqa: E402
from mas.review import precheck  # noqa: E402


class TestDraftCleanupSafety(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = DraftProductInput(
            pack_id="pack-cotton-blanket",
            title="Momcozy Cotton Baby Blanket",
            description_html="<p>Soft cotton blanket for everyday comfort.</p>",
            vendor="Momcozy",
            product_type="Blanket",
            tags=["blanket"],
            variants=[Variant(option_values=[], price="29.99", sku="MC-BK-01")],
            media=[
                Media(url="https://example.com/front.jpg", alt="front"),
                Media(url="https://example.com/side.jpg", alt="side"),
                Media(url="https://example.com/detail.jpg", alt="detail"),
            ],
        )
        self.assertEqual(precheck.run(draft.precheck_view(self.pack))["block_count"], 0)
        self.product_id = "gid://shopify/Product/100"
        self.variant_id = "gid://shopify/ProductVariant/101"
        self.created = {
            "productCreate": {
                "product": {
                    "id": self.product_id,
                    "handle": "cotton-baby-blanket",
                    "status": "DRAFT",
                },
                "userErrors": [],
            }
        }
        self.orphan = {
            "id": self.product_id,
            "status": "DRAFT",
            "variants": {"nodes": [{
                "id": self.variant_id,
                "price": "0.00",
                "inventoryItem": {"sku": ""},
            }]},
        }
        for name in ("graphql", "get_product", "log", "log_failure", "store_domain"):
            patcher = mock.patch.object(draft, name)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.graphql.side_effect = AssertionError("Unexpected Shopify write")
        self.get_product.side_effect = AssertionError("Unexpected Shopify read")
        self.store_domain.return_value = "offline.myshopify.com"
        network = mock.patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Real network calls are forbidden"),
        )
        network.start()
        self.addCleanup(network.stop)

    def test_create_never_deletes_non_draft_or_unknown_status(self) -> None:
        for status in ("ACTIVE", "ARCHIVED", "UNKNOWN", None, "", "missing"):
            with self.subTest(status=status):
                current = copy.deepcopy(self.orphan)
                if status == "missing":
                    current.pop("status")
                else:
                    current["status"] = status
                self.graphql.reset_mock()
                self.log.reset_mock()
                self.log_failure.reset_mock()
                self.graphql.side_effect = [self.created, {"productDelete": {"userErrors": []}}]
                self.get_product.side_effect = None
                self.get_product.return_value = current

                with self.assertRaisesRegex(RuntimeError, "期望 DRAFT"):
                    draft.create_draft(self.pack)

                self.assertEqual([c.args[0] for c in self.graphql.call_args_list], [draft.Q_CREATE])
                self.log_failure.assert_called_once()
                self.assertEqual(self.log_failure.call_args.kwargs["phase"], "write_variants")
                records = [c.args[0] for c in self.log.call_args_list
                           if c.args[0]["tool"] == "_discard_orphan"]
                self.assertEqual(len(records), 1)
                self.assertFalse(records[0]["ok"])
                self.assertEqual(records[0]["product_id"], self.product_id)

    def test_delete_user_errors_are_logged_without_hiding_variant_failure(self) -> None:
        failure = RuntimeError("variant write failed")
        self.graphql.side_effect = [
            self.created,
            failure,
            {"productDelete": {
                "deletedProductId": None,
                "userErrors": [{"field": ["id"], "message": "Delete denied"}],
            }},
        ]
        self.get_product.side_effect = None
        self.get_product.return_value = self.orphan

        with self.assertRaises(RuntimeError) as raised:
            draft.create_draft(self.pack)

        self.assertIs(raised.exception, failure)
        self.assertEqual([c.args[0] for c in self.graphql.call_args_list],
                         [draft.Q_CREATE, draft.Q_UPDATE_VARIANTS, draft.Q_DELETE])
        self.log_failure.assert_called_once()
        record = self.log.call_args.args[0]
        self.assertEqual(record["tool"], "_discard_orphan")
        self.assertFalse(record["ok"])
        self.assertEqual(record["reason"], "cleanup_failed")
        self.assertIn("productDelete userErrors", record["error"])
        self.assertIn("Delete denied", record["error"])
        self.assertFalse(any(c.args[0].get("ok") for c in self.log.call_args_list))

    def test_failed_variant_write_deletes_draft_orphan(self) -> None:
        failure = RuntimeError("variant write failed")
        self.graphql.side_effect = [
            self.created,
            failure,
            {"productDelete": {"deletedProductId": self.product_id, "userErrors": []}},
        ]
        self.get_product.side_effect = None
        self.get_product.return_value = self.orphan

        with self.assertRaises(RuntimeError) as raised:
            draft.create_draft(self.pack)

        self.assertIs(raised.exception, failure)
        self.assertEqual([c.args[0] for c in self.graphql.call_args_list],
                         [draft.Q_CREATE, draft.Q_UPDATE_VARIANTS, draft.Q_DELETE])
        self.assertEqual(self.graphql.call_args.args[1], {"input": {"id": self.product_id}})
        self.log.assert_called_once_with({
            "tool": "_discard_orphan", "ok": True, "product_id": self.product_id,
        })
        self.log_failure.assert_called_once()
        self.assertIs(self.log_failure.call_args.args[1], failure)

    def test_failed_variant_write_keeps_modified_drafts(self) -> None:
        default = self.orphan["variants"]["nodes"][0]
        changed_variants = {
            "sku": [{**default, "inventoryItem": {"sku": "MANUAL-SKU"}}],
            "price": [{**default, "price": "29.99"}],
            "multiple": [default, {**default, "id": "gid://shopify/ProductVariant/102"}],
            "empty": [],
        }
        for change, variants in changed_variants.items():
            with self.subTest(change=change):
                current = {**self.orphan, "variants": {"nodes": variants}}
                failure = RuntimeError("variant write failed")
                self.graphql.reset_mock()
                self.log.reset_mock()
                self.graphql.side_effect = [self.created, failure]
                self.get_product.side_effect = [self.orphan, self.orphan, current]

                with self.assertRaises(RuntimeError) as raised:
                    draft.create_draft(self.pack)

                self.assertIs(raised.exception, failure)
                self.assertEqual([c.args[0] for c in self.graphql.call_args_list],
                                 [draft.Q_CREATE, draft.Q_UPDATE_VARIANTS])
                self.log.assert_called_once_with({
                    "tool": "_discard_orphan", "ok": False, "reason": "not_orphan",
                    "product_id": self.product_id, "variant_count": len(variants),
                })

    def test_cleanup_read_failure_keeps_product_and_original_error(self) -> None:
        failure = RuntimeError("variant write failed")
        self.graphql.side_effect = [self.created, failure]
        self.get_product.side_effect = [
            self.orphan, self.orphan, RuntimeError("read unavailable"),
        ]

        with self.assertRaises(RuntimeError) as raised:
            draft.create_draft(self.pack)

        self.assertIs(raised.exception, failure)
        self.assertEqual([c.args[0] for c in self.graphql.call_args_list],
                         [draft.Q_CREATE, draft.Q_UPDATE_VARIANTS])
        self.log.assert_called_once()
        record = self.log.call_args.args[0]
        self.assertFalse(record["ok"])
        self.assertEqual(record["reason"], "cleanup_failed")
        self.assertIn("read unavailable", record["error"])

    def test_clean_pack_creates_variants_reads_back_draft_and_logs(self) -> None:
        variant = {
            "id": self.variant_id, "price": "29.99", "inventoryItem": {"sku": "MC-BK-01"},
        }
        self.graphql.side_effect = [self.created, {
            "productVariantsBulkUpdate": {"productVariants": [variant], "userErrors": []},
        }]
        self.get_product.side_effect = [
            self.orphan, self.orphan, {**self.orphan, "variants": {"nodes": [variant]}},
        ]
        calls = mock.Mock()
        for name in ("graphql", "get_product", "log"):
            calls.attach_mock(getattr(self, name), name)

        result = draft.create_draft(self.pack)

        self.assertEqual([c[0] for c in calls.mock_calls],
                         ["graphql", "get_product", "get_product", "graphql", "get_product", "log"])
        self.assertEqual([c.args[0] for c in self.graphql.call_args_list],
                         [draft.Q_CREATE, draft.Q_UPDATE_VARIANTS])
        self.assertEqual(self.graphql.call_args_list[0].args[1]["product"]["status"], "DRAFT")
        self.assertEqual(self.graphql.call_args_list[1].args[1], {
            "productId": self.product_id, "variants": [variant],
        })
        self.assertEqual(result["product_id"], self.product_id)
        self.assertEqual(result["status"], "DRAFT")
        self.assertEqual(result["variants_created"], 1)
        record = self.log.call_args.args[0]
        self.assertTrue(record["ok"])
        self.assertEqual(record["outcome"], "created")
        self.assertEqual(record["status_readback"], "DRAFT")
        self.assertEqual(record["variants_written"], 1)
        self.assertEqual(record["variant_count"], 1)
        self.assertEqual(record["task_id"], result["task_id"])
        self.assertEqual(record["pack_id"], "pack-cotton-blanket")
        self.log_failure.assert_not_called()

    def test_blocked_pack_makes_zero_shopify_calls(self) -> None:
        self.pack.description_html = "<p>Clinically proven to cure postpartum pain and mastitis.</p>"

        result = draft.create_draft(self.pack)

        self.graphql.assert_not_called()
        self.get_product.assert_not_called()
        self.store_domain.assert_not_called()
        self.log_failure.assert_not_called()
        self.assertTrue(result["blocked"])
        self.assertFalse(result["created"])
        self.assertFalse(result["ok"])
        self.assertGreater(result["block_count"], 0)
        self.log.assert_called_once()
        record = self.log.call_args.args[0]
        self.assertTrue(record["ok"])
        self.assertEqual(record["outcome"], "blocked")
        self.assertEqual(record["phase"], "intake_gate")
        self.assertEqual(record["task_id"], result["task_id"])
        self.assertEqual(record["pack_id"], "pack-cotton-blanket")

    def test_cleanup_rechecks_status_after_variant_write_failure(self) -> None:
        for status in ("ACTIVE", "ARCHIVED", None):
            with self.subTest(status=status):
                failure = RuntimeError("variant write failed")
                self.graphql.reset_mock()
                self.log.reset_mock()
                self.graphql.side_effect = [self.created, failure]
                self.get_product.side_effect = [
                    self.orphan, self.orphan, {**self.orphan, "status": status},
                ]

                with self.assertRaises(RuntimeError) as raised:
                    draft.create_draft(self.pack)

                self.assertIs(raised.exception, failure)
                self.assertEqual([c.args[0] for c in self.graphql.call_args_list],
                                 [draft.Q_CREATE, draft.Q_UPDATE_VARIANTS])
                self.log.assert_called_once_with({
                    "tool": "_discard_orphan", "ok": False, "reason": "not_draft",
                    "product_id": self.product_id, "status_readback": status,
                })


class TestProductPaginationSafety(unittest.TestCase):
    def setUp(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(411)]

        def fake_graphql(query: str, variables: dict):
            start = int(variables["after"]) if variables["after"] is not None else 0
            nodes = self.items[start:start + variables["first"]]
            end = start + len(nodes)
            return {"products": {
                "nodes": nodes,
                "pageInfo": {
                    "hasNextPage": end < len(self.items),
                    "endCursor": str(end) if end < len(self.items) else None,
                },
            }}

        patcher = mock.patch.object(shopify, "graphql", side_effect=fake_graphql)
        self.graphql = patcher.start()
        self.addCleanup(patcher.stop)
        network = mock.patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Real network calls are forbidden"),
        )
        network.start()
        self.addCleanup(network.stop)

    def test_10001_products_exceed_default_page_budget_and_raise(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10001)]

        with self.assertRaisesRegex(RuntimeError, "max_pages"):
            shopify.paginate_products("id")

        self.assertEqual(self.graphql.call_count, 40)
        self.assertEqual(self.graphql.call_args.args[1]["after"], "9750")

    def test_incomplete_page_metadata_or_empty_page_raises(self) -> None:
        nodes = [{"id": "gid://shopify/Product/1"}]
        cases = (
            ("missing_cursor", {"nodes": nodes, "pageInfo": {"hasNextPage": True}}, "endCursor"),
            ("null_cursor", {"nodes": nodes, "pageInfo": {
                "hasNextPage": True, "endCursor": None,
            }}, "endCursor"),
            ("empty_cursor", {"nodes": nodes, "pageInfo": {
                "hasNextPage": True, "endCursor": "",
            }}, "endCursor"),
            ("empty_page", {"nodes": [], "pageInfo": {
                "hasNextPage": True, "endCursor": "next",
            }}, "empty page"),
            ("missing_nodes", {"pageInfo": {
                "hasNextPage": True, "endCursor": "next",
            }}, "empty page"),
            ("missing_page_info", {"nodes": nodes}, "hasNextPage"),
            ("missing_has_next", {"nodes": nodes, "pageInfo": {"endCursor": "next"}}, "hasNextPage"),
        )
        for name, connection, error in cases:
            with self.subTest(case=name):
                self.graphql.reset_mock()
                self.graphql.side_effect = None
                self.graphql.return_value = {"products": connection}

                with self.assertRaisesRegex(RuntimeError, error):
                    shopify.paginate_products("id")

                self.graphql.assert_called_once()

    def test_repeated_or_cyclic_cursor_raises_before_another_request(self) -> None:
        for cursors in (("opaque-A", "opaque-A"), ("opaque-A", "opaque-B", "opaque-A")):
            with self.subTest(cursors=cursors):
                self.graphql.reset_mock()
                self.graphql.side_effect = [
                    {"products": {
                        "nodes": [{"id": f"gid://shopify/Product/{i}"}],
                        "pageInfo": {"hasNextPage": True, "endCursor": cursor},
                    }} for i, cursor in enumerate(cursors)
                ] + [{"products": {"nodes": [], "pageInfo": {"hasNextPage": False}}}]

                with self.assertRaisesRegex(RuntimeError, "endCursor"):
                    shopify.paginate_products("id")

                self.assertEqual(self.graphql.call_count, len(cursors))

    def test_fetches_all_411_products_until_confirmed_final_page(self) -> None:
        for limit in (None, 1000):
            with self.subTest(limit=limit):
                self.graphql.reset_mock()

                result = shopify.paginate_products("id", query="status:draft", limit=limit)

                self.assertEqual(len(result), 411)
                self.assertEqual(result, self.items)
                self.assertEqual([c.args[1] for c in self.graphql.call_args_list], [
                    {"first": 250, "after": None, "query": "status:draft"},
                    {"first": 250, "after": "250", "query": "status:draft"},
                ])

    def test_exactly_10000_products_complete_on_last_allowed_page(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10000)]

        result = shopify.paginate_products("id")

        self.assertEqual(len(result), 10000)
        self.assertEqual(result, self.items)
        self.assertEqual(self.graphql.call_count, 40)

    def test_empty_store_with_no_next_page_returns_empty_list(self) -> None:
        self.items = []

        self.assertEqual(shopify.paginate_products("id"), [])

        self.graphql.assert_called_once()

    def test_explicit_limit_returns_early_including_last_allowed_page(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10001)]
        for limit, calls, last_size in ((120, 1, 120), (300, 2, 50), (10000, 40, 250)):
            with self.subTest(limit=limit):
                self.graphql.reset_mock()

                result = shopify.paginate_products("id", limit=limit)

                self.assertEqual(len(result), limit)
                self.assertEqual(result, self.items[:limit])
                self.assertEqual(self.graphql.call_count, calls)
                self.assertEqual(self.graphql.call_args.args[1]["first"], last_size)

    def test_unreached_explicit_limit_does_not_hide_page_budget_exhaustion(self) -> None:
        self.items = [{"id": f"gid://shopify/Product/{i}"} for i in range(10001)]

        with self.assertRaisesRegex(RuntimeError, "max_pages"):
            shopify.paginate_products("id", limit=10001)

        self.assertEqual(self.graphql.call_count, 40)

    def test_reached_explicit_limit_does_not_require_next_cursor(self) -> None:
        self.graphql.side_effect = None
        self.graphql.return_value = {"products": {
            "nodes": [{"id": "first"}, {"id": "second"}],
            "pageInfo": {"hasNextPage": True},
        }}

        result = shopify.paginate_products("id", limit=2, max_pages=1)

        self.assertEqual(result, [{"id": "first"}, {"id": "second"}])
        self.graphql.assert_called_once()


if __name__ == "__main__":
    unittest.main()
