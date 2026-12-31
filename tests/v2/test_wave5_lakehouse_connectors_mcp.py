"""Wave 5 unit tests: order lakehouse, hardened Shopify connector, WebMCP probe, and narrow MCP gateway."""

from __future__ import annotations

import ast
import asyncio
import concurrent.futures
import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
for _pkg in (
    REPO_ROOT,
    REPO_ROOT / "packages" / "control-plane",
    REPO_ROOT / "packages" / "operators",
    REPO_ROOT / "packages" / "sandbox",
    REPO_ROOT / "packages" / "orchestrator",
    REPO_ROOT / "packages" / "connectors",
    REPO_ROOT / "packages" / "mcp-gateway",
):
    if str(_pkg) not in sys.path:
        sys.path.insert(0, str(_pkg))

import connectors
from connectors import (
    DB_WRITE_LOCK,
    MAX_GRAPHQL_PAGE_SIZE,
    CredentialEnvelope,
    CursorPage,
    CursorPageInfo,
    DomainLockError,
    EnvelopeCipher,
    EnvelopeCipherError,
    EnvelopeDecryptor,
    FailClosedEnvelopeDecryptor,
    GraphQLGateRejectedError,
    OrderLakehouse,
    QueryCostTokenBucket,
    ShopifyAdminClient,
    ShopifyAdminGraphQLTransport,
    SilverOrderHeader,
    SilverOrderLine,
    detect_lake_engine,
    iterate_cursor_pages,
    parse_bulk_operations_jsonl,
    probe_storefront_webmcp,
    ym_partition_for,
)
from control_plane.catalog_growth_service import CatalogGrowthService
from control_plane.lifecycle_service import LifecycleService
from control_plane.repository import InMemoryControlPlaneRepository
from mcp_gateway import (
    ALLOWED_MCP_TOOLS,
    FORBIDDEN_MCP_TOOLS,
    LEGACY_WAVE5_MCP_TOOLS,
    McpForbiddenToolError,
    McpIsolationError,
    NarrowMcpGateway,
    build_fastmcp_server,
)
from sandbox.graphql_validator import FORBIDDEN_MUTATIONS

PRODUCTS_QUERY = (
    REPO_ROOT / "schemas" / "shopify-graphql" / "products_cursor_page.graphql"
).read_text(encoding="utf-8")

FORBIDDEN_MUTATION_SAMPLES: dict[str, str] = {
    "productDelete": (
        'mutation { productDelete(input: { id: "gid://shopify/Product/1" }) '
        "{ deletedProductId userErrors { field message } } }"
    ),
    "productDeleteAsync": (
        'mutation { productDeleteAsync(productId: "gid://shopify/Product/1") '
        "{ deleteProductId job { id done } userErrors { field message } } }"
    ),
    "productVariantsBulkDelete": (
        'mutation { productVariantsBulkDelete(productId: "gid://shopify/Product/1", '
        'variantsIds: ["gid://shopify/ProductVariant/1"]) { userErrors { field message } } }'
    ),
    "orderDelete": (
        'mutation { orderDelete(orderId: "gid://shopify/Order/1") '
        "{ deletedId userErrors { field message } } }"
    ),
    "orderCancel": (
        'mutation { orderCancel(orderId: "gid://shopify/Order/1", reason: "OTHER", '
        "refund: false, restock: false) { job { id done } userErrors { field message } } }"
    ),
    "refundCreate": (
        'mutation { refundCreate(input: { orderId: "gid://shopify/Order/1" }) '
        "{ refund { id } userErrors { field message } } }"
    ),
    "publishablePublish": (
        'mutation { publishablePublish(id: "gid://shopify/Product/1", '
        'input: [{ publicationId: "gid://shopify/Publication/1" }]) { userErrors { field message } } }'
    ),
    "publishablePublishToCurrentChannel": (
        'mutation { publishablePublishToCurrentChannel(id: "gid://shopify/Product/1") '
        "{ userErrors { field message } } }"
    ),
    "themePublish": (
        'mutation { themePublish(id: "gid://shopify/OnlineStoreTheme/1") '
        "{ theme { id role } userErrors { field message } } }"
    ),
    "themeDelete": (
        'mutation { themeDelete(id: "gid://shopify/OnlineStoreTheme/1") '
        "{ deletedThemeId userErrors { field message } } }"
    ),
}


class _RecordingTransport:
    def __init__(self, responses: list[dict[str, Any]] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._responses = list(responses or [])

    def execute_query(
        self,
        *,
        tenant_id: str,
        store_id: str,
        query: str,
        variables: dict[str, Any],
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "tenant_id": tenant_id,
                "store_id": store_id,
                "query": query,
                "variables": variables,
            }
        )
        if self._responses:
            return self._responses.pop(0)
        return {"data": {"shop": {"name": "Momcozy US"}}}


def _make_header(
    *,
    order_id: str,
    customer_id: str,
    created_at: datetime,
    net_revenue: str,
    tenant_id: str = "tnt_momcozy",
    store_id: str = "str_momcozy_us",
    currency: str = "USD",
) -> SilverOrderHeader:
    amt = Decimal(net_revenue)
    return SilverOrderHeader(
        tenant_id=tenant_id,
        store_id=store_id,
        order_id=order_id,
        customer_id=customer_id,
        created_at=created_at,
        currency=currency,
        subtotal_amount=amt,
        discount_amount=Decimal("0.00"),
        shipping_amount=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        refund_amount=Decimal("0.00"),
        net_revenue=amt,
        financial_status="PAID",
    )


def _make_line(
    *,
    order_id: str,
    line_id: str,
    sku: str,
    quantity: int,
    unit_price: str,
    custom_attributes: Any,
    tenant_id: str = "tnt_momcozy",
    store_id: str = "str_momcozy_us",
) -> SilverOrderLine:
    return SilverOrderLine(
        tenant_id=tenant_id,
        store_id=store_id,
        order_id=order_id,
        line_id=line_id,
        sku=sku,
        title=f"Item {sku}",
        quantity=quantity,
        unit_price=Decimal(unit_price),
        line_discount=Decimal("0.00"),
        custom_attributes_json=json.dumps(custom_attributes, ensure_ascii=False),
    )


class TestOrderLakehouse(unittest.TestCase):
    def test_honest_engine_detection_and_strict_models(self) -> None:
        expected = "duckdb_parquet" if importlib.util.find_spec("duckdb") is not None else "stdlib_jsonl_archive"
        self.assertEqual(detect_lake_engine(), expected)
        self.assertIsNotNone(DB_WRITE_LOCK)

        with tempfile.TemporaryDirectory() as tmp:
            lake = OrderLakehouse(tmp)
            self.assertEqual(lake.lake_engine, expected)
            self.assertTrue(bool(lake.engine_note))

        # extra="forbid", frozen=True, and path-traversal protection
        now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
        header = _make_header(order_id="O-1", customer_id="C-1", created_at=now, net_revenue="100.00")
        with self.assertRaises(ValidationError):
            header.order_id = "O-2"  # type: ignore[misc]
        with self.assertRaises(ValidationError):
            SilverOrderHeader.model_validate({**header.model_dump(), "extra_col": "nope"})
        with self.assertRaises(ValidationError):
            _make_header(order_id="O-1", customer_id="C-1", created_at=now, net_revenue="10.00", tenant_id="../evil")
        with self.assertRaises(ValidationError):
            SilverOrderLine(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                order_id="O-1",
                line_id="L-1",
                sku="SKU-1",
                title="Pump",
                quantity=1,
                unit_price=Decimal("50.00"),
                line_discount=Decimal("0.00"),
                custom_attributes_json="not-json",
            )

    def test_single_order_three_lines_revenue_counted_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lake = OrderLakehouse(tmp)
            ts = datetime(2026, 12, 10, 8, 30, tzinfo=timezone.utc)
            order = _make_header(order_id="ORD-1001", customer_id="CUST-1", created_at=ts, net_revenue="150.00")
            lines = [
                _make_line(order_id="ORD-1001", line_id="L-1", sku="SKU-A", quantity=1, unit_price="50.00", custom_attributes={"channel": "bundle"}),
                _make_line(order_id="ORD-1001", line_id="L-2", sku="SKU-B", quantity=1, unit_price="50.00", custom_attributes={"channel": "bundle"}),
                _make_line(order_id="ORD-1001", line_id="L-3", sku="SKU-C", quantity=2, unit_price="25.00", custom_attributes=[{"key": "channel", "value": "gift"}]),
            ]
            res = lake.upsert_orders([order], lines)
            self.assertEqual(res["orders_upserted"], 1)
            self.assertEqual(res["lines_upserted"], 3)

            # Verify physical separation under lake/{tenant}/{store}/silver/orders/ym=YYYY-MM/
            part_dir = Path(tmp) / "lake" / "tnt_momcozy" / "str_momcozy_us" / "silver" / "orders" / f"ym={ym_partition_for(ts)}"
            ext = "parquet" if lake.lake_engine == "duckdb_parquet" else "jsonl"
            self.assertTrue((part_dir / f"silver_orders.{ext}").is_file())
            self.assertTrue((part_dir / f"silver_order_lines.{ext}").is_file())

            # Re-upsert same order & line to verify idempotent deduplication
            lake.upsert_orders([order], [lines[0]])

            rev = lake.aggregate_net_revenue(tenant_id="tnt_momcozy", store_id="str_momcozy_us")
            self.assertEqual(rev["source_table"], "silver_orders")
            self.assertEqual(rev["order_count"], 1)
            self.assertEqual(rev["net_revenue"], Decimal("150.00"))
            self.assertEqual(rev["net_revenue_str"], "150.00")

            breakdown = lake.query_line_attribute_breakdown(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                attribute_key="channel",
            )
            self.assertEqual(breakdown["source_table"], "silver_order_lines")
            self.assertEqual(breakdown["line_count"], 3)
            by_val = {b["attribute_value"]: b for b in breakdown["buckets"]}
            self.assertEqual(by_val["bundle"]["line_count"], 2)
            self.assertEqual(by_val["bundle"]["total_quantity"], 2)
            self.assertEqual(by_val["bundle"]["distinct_orders"], 1)
            self.assertEqual(by_val["gift"]["line_count"], 1)
            self.assertEqual(by_val["gift"]["total_quantity"], 2)

            # Store isolation
            other_rev = lake.aggregate_net_revenue(tenant_id="tnt_momcozy", store_id="str_momcozy_eu")
            self.assertEqual(other_rev["order_count"], 0)
            self.assertEqual(other_rev["net_revenue"], Decimal("0.00"))

            # Orphan line rejected
            with self.assertRaises(ValueError):
                lake.upsert_orders(
                    [],
                    [_make_line(order_id="MISSING-ORDER", line_id="L-X", sku="SKU-X", quantity=1, unit_price="10.00", custom_attributes={})],
                )

    def test_concurrent_writes_under_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lake = OrderLakehouse(tmp)
            base_ts = datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc)

            def _writer(worker_id: int) -> None:
                for idx in range(10):
                    oid = f"W{worker_id}-O{idx}"
                    hdr = _make_header(
                        order_id=oid,
                        customer_id=f"C-{worker_id}",
                        created_at=base_ts + timedelta(minutes=worker_id * 10 + idx),
                        net_revenue="25.00",
                    )
                    ln = _make_line(
                        order_id=oid,
                        line_id="L1",
                        sku="SKU-M10",
                        quantity=1,
                        unit_price="25.00",
                        custom_attributes={"worker": str(worker_id)},
                    )
                    lake.upsert_orders([hdr], [ln])

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(_writer, range(8)))

            rev = lake.aggregate_net_revenue(tenant_id="tnt_momcozy", store_id="str_momcozy_us")
            self.assertEqual(rev["order_count"], 80)
            self.assertEqual(rev["net_revenue"], Decimal("2000.00"))
            part_dir = lake.partition_dir("tnt_momcozy", "str_momcozy_us", "2026-11")
            tmp_leftovers = list(part_dir.glob("*.tmp"))
            self.assertEqual(tmp_leftovers, [])

    def test_180d_window_six_plus_partitions_and_repeat_cohorts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lake = OrderLakehouse(tmp)
            as_of = datetime(2026, 12, 30, 0, 0, tzinfo=timezone.utc)
            orders = [
                # Out-of-window (2026-05, > 180 days ago)
                _make_header(order_id="O-OLD", customer_id="C-OLD", created_at=datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc), net_revenue="999.00"),
                # 6 monthly partitions: 2026-07 .. 2026-12 (plus 2026-07-10 is 173d before 2026-12-30)
                _make_header(order_id="O-JUL-1", customer_id="C-A", created_at=datetime(2026, 7, 10, 0, 0, tzinfo=timezone.utc), net_revenue="100.00"),
                _make_header(order_id="O-AUG-1", customer_id="C-A", created_at=datetime(2026, 8, 12, 0, 0, tzinfo=timezone.utc), net_revenue="80.00"),
                _make_header(order_id="O-SEP-1", customer_id="C-B", created_at=datetime(2026, 9, 15, 0, 0, tzinfo=timezone.utc), net_revenue="120.00"),
                _make_header(order_id="O-OCT-1", customer_id="C-C", created_at=datetime(2026, 10, 18, 0, 0, tzinfo=timezone.utc), net_revenue="60.00"),
                _make_header(order_id="O-NOV-1", customer_id="C-A", created_at=datetime(2026, 11, 20, 0, 0, tzinfo=timezone.utc), net_revenue="90.00"),
                _make_header(order_id="O-DEC-1", customer_id="C-C", created_at=datetime(2026, 12, 22, 0, 0, tzinfo=timezone.utc), net_revenue="70.00"),
            ]
            # Add multiple lines to verify cohort revenue also counts headers 1x
            lines = [
                _make_line(order_id="O-JUL-1", line_id="L1", sku="S1", quantity=1, unit_price="50.00", custom_attributes={}),
                _make_line(order_id="O-JUL-1", line_id="L2", sku="S2", quantity=1, unit_price="50.00", custom_attributes={}),
            ]
            lake.upsert_orders(orders, lines)

            win = lake.query_orders_window(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                window_days=180,
                as_of=as_of,
            )
            self.assertTrue(win["exceeds_shopify_60d_api_cap"])
            self.assertEqual(win["partition_count"], 6)
            self.assertEqual(win["order_count"], 6)
            self.assertEqual(win["net_revenue"], Decimal("520.00"))
            self.assertNotIn("O-OLD", {o["order_id"] for o in win["orders"]})

            cohorts = lake.analyze_180d_repeat_cohorts(
                tenant_id="tnt_momcozy",
                store_id="str_momcozy_us",
                window_days=180,
                as_of=as_of,
            )
            self.assertTrue(cohorts["exceeds_shopify_60d_api_cap"])
            self.assertEqual(cohorts["partition_count"], 6)
            self.assertEqual(cohorts["total_customers"], 3)
            self.assertEqual(cohorts["repeat_customers"], 2)  # C-A and C-C
            self.assertEqual(cohorts["total_net_revenue"], Decimal("520.00"))
            by_ym = {c["cohort_ym"]: c for c in cohorts["cohorts"]}
            self.assertEqual(by_ym["2026-07"]["repeat_customers"], 1)
            self.assertEqual(by_ym["2026-07"]["retention_by_month_offset"], {"M0": 1, "M1": 1, "M4": 1})
            self.assertEqual(by_ym["2026-10"]["retention_by_month_offset"], {"M0": 1, "M2": 1})


class TestShopifyAdminConnector(unittest.TestCase):
    def test_wave1_exports_preserved(self) -> None:
        self.assertEqual(MAX_GRAPHQL_PAGE_SIZE, 250)
        for sym in (
            CredentialEnvelope,
            EnvelopeDecryptor,
            FailClosedEnvelopeDecryptor,
            CursorPageInfo,
            CursorPage,
            ShopifyAdminGraphQLTransport,
            iterate_cursor_pages,
            ShopifyAdminClient,
        ):
            self.assertTrue(hasattr(connectors, sym.__name__))

    def test_envelope_cipher_roundtrip_tamper_and_repr_safety(self) -> None:
        key_v1 = b"k" * 32
        key_v2 = b"z" * 32
        cipher = EnvelopeCipher({"dek-v1": key_v1, "dek-v2": key_v2})
        secret_tok = "tok_test_" + "dummy_secret_value_001"

        env1 = cipher.encrypt(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            dek_key_id="dek-v1",
            plaintext_token=secret_tok,
        )
        env2 = cipher.encrypt(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            dek_key_id="dek-v1",
            plaintext_token=secret_tok,
        )
        self.assertNotEqual(env1.encrypted_credentials_blob, env2.encrypted_credentials_blob)
        self.assertEqual(cipher.decrypt(env1), secret_tok)

        # __repr__ never leaks token or key bytes
        self.assertNotIn(secret_tok, repr(cipher))
        self.assertNotIn(secret_tok, repr(env1))
        self.assertNotIn("kkkk", repr(cipher))

        # Tampered ciphertext fails closed
        tampered = bytearray(env1.encrypted_credentials_blob)
        tampered[22] ^= 0xFF
        with self.assertRaises(EnvelopeCipherError):
            cipher.decrypt(
                CredentialEnvelope(
                    tenant_id=env1.tenant_id,
                    store_id=env1.store_id,
                    dek_key_id=env1.dek_key_id,
                    encrypted_credentials_blob=bytes(tampered),
                )
            )

        # Wrong store_id / tenant_id / dek_key_id swap fails closed
        with self.assertRaises(EnvelopeCipherError):
            cipher.decrypt(
                CredentialEnvelope(
                    tenant_id="tnt_momcozy",
                    store_id="str_momcozy_eu",
                    dek_key_id="dek-v1",
                    encrypted_credentials_blob=env1.encrypted_credentials_blob,
                )
            )
        with self.assertRaises(EnvelopeCipherError):
            cipher.decrypt(
                CredentialEnvelope(
                    tenant_id="tnt_other",
                    store_id="str_momcozy_us",
                    dek_key_id="dek-v1",
                    encrypted_credentials_blob=env1.encrypted_credentials_blob,
                )
            )
        with self.assertRaises(EnvelopeCipherError):
            cipher.decrypt(
                CredentialEnvelope(
                    tenant_id="tnt_momcozy",
                    store_id="str_momcozy_us",
                    dek_key_id="dek-v2",
                    encrypted_credentials_blob=env1.encrypted_credentials_blob,
                )
            )
        with self.assertRaises(EnvelopeCipherError):
            cipher.decrypt(
                CredentialEnvelope(
                    tenant_id="tnt_momcozy",
                    store_id="str_momcozy_us",
                    dek_key_id="dek-unknown",
                    encrypted_credentials_blob=env1.encrypted_credentials_blob,
                )
            )

    def test_dual_lock_domain_guard_blocks_with_zero_transport_calls(self) -> None:
        cipher = EnvelopeCipher({"dek-v1": b"a" * 32})
        env = cipher.encrypt(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            dek_key_id="dek-v1",
            plaintext_token="tok_dummy_1",
        )
        transport = _RecordingTransport()
        client = ShopifyAdminClient(
            envelope=env,
            decryptor=cipher,
            transport=transport,
            store_domain_bindings={"str_momcozy_us": "momcozy-us.myshopify.com"},
            actual_myshopify_domain="momcozy-us.myshopify.com",
        )

        # Mismatched domain blocked with 0 outbound calls
        with self.assertRaises(DomainLockError):
            client.execute_graphql(query="query { shop { name } }", myshopify_domain="attacker.myshopify.com")
        self.assertEqual(len(transport.calls), 0)

        # Blank tenant/store envelope blocked with 0 outbound calls
        blank_env = CredentialEnvelope(
            tenant_id=" ",
            store_id="str_momcozy_us",
            dek_key_id="dek-v1",
            encrypted_credentials_blob=env.encrypted_credentials_blob,
        )
        blank_client = ShopifyAdminClient(envelope=blank_env, decryptor=cipher, transport=transport)
        with self.assertRaises(DomainLockError):
            blank_client.execute_graphql(query="query { shop { name } }")
        self.assertEqual(len(transport.calls), 0)

        # Matching domain passes
        res = client.execute_graphql(query="query { shop { name } }")
        self.assertEqual(res["data"]["shop"]["name"], "Momcozy US")
        self.assertEqual(len(transport.calls), 1)

    def test_all_ten_forbidden_mutations_blocked_with_zero_transport_calls(self) -> None:
        self.assertEqual(FORBIDDEN_MUTATIONS, frozenset(FORBIDDEN_MUTATION_SAMPLES.keys()))
        env = CredentialEnvelope("tnt_momcozy", "str_momcozy_us", "dek-v1", b"opaque")
        transport = _RecordingTransport()
        client = ShopifyAdminClient(
            envelope=env,
            decryptor=FailClosedEnvelopeDecryptor(),
            transport=transport,
            expected_myshopify_domain="momcozy-us.myshopify.com",
            actual_myshopify_domain="momcozy-us.myshopify.com",
        )

        for name, doc in FORBIDDEN_MUTATION_SAMPLES.items():
            with self.subTest(mutation=name):
                with self.assertRaises(GraphQLGateRejectedError):
                    client.execute_graphql(query=doc)
                with self.assertRaises(GraphQLGateRejectedError):
                    client.iter_products(query_document=doc)
                with self.assertRaises(GraphQLGateRejectedError):
                    client.submit_bulk_query(query_document=doc)
        self.assertEqual(len(transport.calls), 0)

        # Valid bulk query passes inner validation and calls transport once
        client.submit_bulk_query(query_document="query { products(first: 10) { nodes { id } } }")
        self.assertEqual(len(transport.calls), 1)

        # Safe mutation is still rejected in query-only submit_bulk_query
        with self.assertRaises(GraphQLGateRejectedError):
            client.submit_bulk_query(
                query_document='mutation { productUpdate(product: { id: "gid://shopify/Product/1" }) { product { id } userErrors { message } } }'
            )
        self.assertEqual(len(transport.calls), 1)

    def test_throttle_status_backoff_math_and_cursor_pagination(self) -> None:
        sleeps: list[float] = []
        bucket = QueryCostTokenBucket(
            maximum_available=1000.0,
            currently_available=1000.0,
            restore_rate=50.0,
            low_watermark_ratio=0.20,
            sleep_fn=sleeps.append,
        )
        # Exactly at 20% watermark -> 0.0 backoff
        self.assertEqual(
            bucket.update_from_throttle_status(
                {"maximumAvailable": 1000, "currentlyAvailable": 200, "restoreRate": 50}
            ),
            0.0,
        )
        self.assertEqual(sleeps, [])

        # Below 20% (10% = 100/1000, deficit = 100, restoreRate = 50 -> exact 2.0s)
        env = CredentialEnvelope("tnt_momcozy", "str_momcozy_us", "dek-v1", b"opaque")
        transport = _RecordingTransport(
            responses=[
                {
                    "data": {
                        "products": {
                            "pageInfo": {"hasNextPage": True, "endCursor": "c1"},
                            "nodes": [{"id": "gid://shopify/Product/1"}],
                        }
                    },
                    "extensions": {
                        "cost": {
                            "throttleStatus": {
                                "maximumAvailable": 1000,
                                "currentlyAvailable": 100,
                                "restoreRate": 50,
                            }
                        }
                    },
                },
                {
                    "data": {
                        "products": {
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [{"id": "gid://shopify/Product/2"}],
                        }
                    },
                    "extensions": {
                        "cost": {
                            "throttleStatus": {
                                "maximumAvailable": 1000,
                                "currentlyAvailable": 800,
                                "restoreRate": 50,
                            }
                        }
                    },
                },
            ]
        )
        client = ShopifyAdminClient(
            envelope=env,
            decryptor=FailClosedEnvelopeDecryptor(),
            transport=transport,
            token_bucket=bucket,
        )
        nodes = list(client.iter_products(query_document=PRODUCTS_QUERY, page_size=1))
        self.assertEqual([n["id"] for n in nodes], ["gid://shopify/Product/1", "gid://shopify/Product/2"])
        self.assertEqual(sleeps, [2.0])
        self.assertEqual(bucket.total_backoff_seconds, 2.0)

    def test_bulk_operations_jsonl_reassembly_and_orphan_detection(self) -> None:
        jsonl = "\n".join(
            [
                # Child appearing before parent to test two-pass assembly
                json.dumps({"id": "gid://shopify/LineItem/10", "title": "Pump", "__parentId": "gid://shopify/Order/1"}),
                json.dumps({"id": "gid://shopify/Order/1", "name": "#MC-1001"}),
                json.dumps({"id": "gid://shopify/Metafield/99", "key": "gift", "__parentId": "gid://shopify/LineItem/10"}),
                json.dumps({"id": "gid://shopify/LineItem/404", "title": "Orphan", "__parentId": "gid://shopify/Order/MISSING"}),
            ]
        )
        parsed = parse_bulk_operations_jsonl(jsonl)
        self.assertEqual(parsed.total_lines, 4)
        self.assertEqual(len(parsed.roots), 1)
        self.assertEqual(len(parsed.orphans), 1)
        self.assertEqual(parsed.orphans[0]["id"], "gid://shopify/LineItem/404")
        order = parsed.roots[0]
        self.assertEqual(order["id"], "gid://shopify/Order/1")
        self.assertEqual(len(order["children"]), 1)
        self.assertEqual(order["children"][0]["children"][0]["id"], "gid://shopify/Metafield/99")


class TestWebMcpProbe(unittest.TestCase):
    def test_full_readiness_scores_100(self) -> None:
        html = """<!doctype html>
<html><head>
<script type="application/webmcp+json">{"tools":["search_products"]}</script>
<script>navigator.modelContext = { registerTool() {} };</script>
<script type="application/ld+json">
{"@context":"https://schema.org","@graph":[
  {"@type":"Product","name":"Momcozy M10","sku":"SKU-MC-M10","description":"Quiet pump","offers":{"@type":"Offer","price":"139.99"}},
  {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":"Is it quiet?"}]},
  {"@type":"Organization","name":"Momcozy","url":"https://momcozy.example"}
]}
</script>
</head><body>
<button data-webmcp-tool="check_stock">Check Stock</button>
</body></html>"""
        robots = "\n".join(
            f"User-agent: {bot}\nAllow: /"
            for bot in ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended")
        )
        llms = "# Momcozy\n\n## Products\n- [M10 Pump](https://momcozy.example/products/m10)\n"
        report = probe_storefront_webmcp(
            {"html": html, "robots_txt": robots, "llms_txt": llms, "store_domain": "momcozy.example"}
        )
        self.assertEqual(report.model_context_score, 100)
        self.assertEqual(report.jsonld_score, 100)
        self.assertEqual(report.robots_policy_score, 100)
        self.assertEqual(report.llms_txt_score, 100)
        self.assertEqual(report.total_score, 100)
        self.assertTrue(report.llms_zero_secret_leak)
        self.assertFalse(report.secret_leak_detected)
        self.assertEqual(report.recommendations, [])

    def test_missing_items_and_secret_leak_deductions(self) -> None:
        html = """<html><head>
<script type="application/ld+json">{"@type":"Product","name":"Incomplete Pump"}</script>
</head><body></body></html>"""
        robots = "User-agent: GPTBot\nDisallow: /\nUser-agent: ClaudeBot\nDisallow: /\nUser-agent: OAI-SearchBot\nAllow: /\n"
        fake_leak = "shp" + "at_" + "dummy_leak_1234567890"
        llms = f"# Momcozy\nToken: {fake_leak}\n"

        report = probe_storefront_webmcp({"html": html, "robots_txt": robots, "llms_txt": llms})
        self.assertEqual(report.model_context_score, 0)
        self.assertEqual(report.jsonld_score, 25)
        self.assertEqual(report.robots_policy_score, 20)
        self.assertEqual(report.robots_crawler_status["GPTBot"], "DISALLOW")
        self.assertEqual(report.robots_crawler_status["ClaudeBot"], "DISALLOW")
        self.assertEqual(report.robots_crawler_status["PerplexityBot"], "MISSING")
        self.assertEqual(report.llms_txt_score, 0)
        self.assertTrue(report.secret_leak_detected)
        self.assertFalse(report.llms_zero_secret_leak)
        self.assertTrue(any("高危" in rec for rec in report.recommendations))
        self.assertTrue(len(report.recommendations) >= 6)

        with self.assertRaises(ValidationError):
            probe_storefront_webmcp({"html": "", "robots_txt": "", "llms_txt": "", "unexpected": True})


class TestNarrowMcpGateway(unittest.TestCase):
    def test_exact_six_tools_valid_calls_and_fastmcp_server(self) -> None:
        expected_allowed = frozenset(
            {
                "get_cockpit_overview",
                "list_pending_proposals",
                "search_sop_and_compliance",
                "propose_draft_product",
                "propose_ad_action",
                "propose_voc_rewrite",
            }
        )
        expected_forbidden = frozenset(
            {
                "delete_product",
                "publish_product",
                "create_refund",
                "modify_payment_gateway",
                "publish_theme",
                "update_ledger",
            }
        )
        self.assertEqual(LEGACY_WAVE5_MCP_TOOLS, expected_allowed)
        self.assertTrue(expected_allowed.issubset(ALLOWED_MCP_TOOLS))
        self.assertTrue(expected_forbidden.issubset(FORBIDDEN_MCP_TOOLS))
        self.assertTrue(ALLOWED_MCP_TOOLS.isdisjoint(FORBIDDEN_MCP_TOOLS))

        repo = InMemoryControlPlaneRepository()
        gw = NarrowMcpGateway(
            repo=repo,
            catalog_growth=CatalogGrowthService(),
            lifecycle=LifecycleService(),
        )
        self.assertTrue(expected_allowed.issubset(set(gw.list_tools())))
        self.assertGreaterEqual(len(gw.list_tools()), 28)

        base = {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us"}
        cockpit = gw.call_tool("get_cockpit_overview", base)
        self.assertIn("context", cockpit)

        pending = gw.call_tool("list_pending_proposals", base)
        self.assertIn("proposals", pending)

        sop = gw.call_tool("search_sop_and_compliance", {**base, "q": "CE"})
        self.assertIn("items", sop)

        draft = gw.call_tool("propose_draft_product", {**base, "sku": "SKU-MC-S12P"})
        self.assertIn("proposal_id", draft)

        ad = gw.call_tool("propose_ad_action", {**base, "campaign_id": "CMP-META-089", "reason": "test"})
        self.assertIn("proposal_id", ad)

        voc = gw.call_tool("propose_voc_rewrite", {**base, "cluster_id": "VOC-S12P-SUCTION"})
        self.assertIn("proposal_id", voc)

        # FastMCP server exposes all mounted tools (including all 6 legacy tools)
        server = build_fastmcp_server(gw)
        tools = asyncio.run(server.list_tools())
        self.assertTrue(expected_allowed.issubset({t.name for t in tools}))

    def test_isolation_and_forbidden_or_unknown_tools_blocked_with_audit(self) -> None:
        gw = NarrowMcpGateway()

        # Missing or blank tenant_id/store_id rejected for every allowed tool
        for tool in sorted(ALLOWED_MCP_TOOLS):
            with self.subTest(isolation_tool=tool):
                with self.assertRaises(McpIsolationError):
                    gw.call_tool(tool, {"tenant_id": "", "store_id": "str_momcozy_us"})
                with self.assertRaises(McpIsolationError):
                    gw.call_tool(tool, {"tenant_id": "tnt_momcozy"})

        # All 6 forbidden tools blocked on both call and register
        for bad in sorted(FORBIDDEN_MCP_TOOLS):
            with self.subTest(forbidden_tool=bad):
                with self.assertRaises(McpForbiddenToolError):
                    gw.call_tool(bad, {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us"})
                with self.assertRaises(McpForbiddenToolError):
                    gw.register_tool(bad)

        # Unknown tool blocked on both call and register
        with self.assertRaises(McpForbiddenToolError):
            gw.call_tool("drop_database", {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us"})
        with self.assertRaises(McpForbiddenToolError):
            gw.register_tool("arbitrary_shell_exec")
        with self.assertRaises(McpForbiddenToolError):
            NarrowMcpGateway(extra_tool_names=["delete_product"])

        outcomes = [e.outcome for e in gw.audit_events]
        self.assertIn("BLOCKED_ISOLATION", outcomes)
        self.assertIn("BLOCKED_FORBIDDEN", outcomes)
        self.assertIn("BLOCKED_UNKNOWN", outcomes)

    def test_control_plane_has_zero_mcp_imports(self) -> None:
        cp_root = REPO_ROOT / "packages" / "control-plane"
        offenders: list[str] = []
        for py_file in sorted(cp_root.rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        if top in ("mcp", "mcp_gateway"):
                            offenders.append(f"{py_file}:import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    if top in ("mcp", "mcp_gateway"):
                        offenders.append(f"{py_file}:from {node.module} import ...")
        self.assertEqual(offenders, [], f"Forbidden MCP imports in control-plane: {offenders}")


if __name__ == "__main__":
    unittest.main()
