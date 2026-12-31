"""Wave 2 offline Shopify Admin GraphQL (2026-10) validator unit tests."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SANDBOX_DIR = REPO_ROOT / "packages" / "sandbox"
CONNECTORS_DIR = REPO_ROOT / "packages" / "connectors"

for _entry in (str(REPO_ROOT), str(SANDBOX_DIR), str(CONNECTORS_DIR)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

from connectors.shopify_admin import Q_GET, Q_LIST
from connectors.shopify_draft import (
    Q_ADD_VARIANTS,
    Q_CREATE,
    Q_DELETE_ORPHAN,
    Q_UPDATE_VARIANTS,
)
import graphql_validator as top_level_validator
import sandbox
import sandbox.graphql_validator as pkg_validator
from graphql_validator import (
    DEFAULT_SCHEMA_PATH,
    FORBIDDEN_MUTATIONS,
    GraphQLValidationIssue,
    GraphQLValidationResult,
    validate_graphql_operation,
)

PRODUCTS_CURSOR_PAGE = (
    REPO_ROOT / "schemas" / "shopify-graphql" / "products_cursor_page.graphql"
)

EXPECTED_FORBIDDEN_SAMPLES: dict[str, str] = {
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


def _issue_codes(result: GraphQLValidationResult) -> list[str]:
    return [issue.code for issue in result.issues]


class TestGraphQLValidatorImportsAndSchema(unittest.TestCase):
    def test_imports_and_identity(self) -> None:
        self.assertIs(top_level_validator.validate_graphql_operation, pkg_validator.validate_graphql_operation)
        self.assertIs(sandbox.validate_graphql_operation, pkg_validator.validate_graphql_operation)
        self.assertIs(top_level_validator.FORBIDDEN_MUTATIONS, pkg_validator.FORBIDDEN_MUTATIONS)
        self.assertIs(sandbox.FORBIDDEN_MUTATIONS, pkg_validator.FORBIDDEN_MUTATIONS)
        self.assertIs(top_level_validator.GraphQLValidationIssue, GraphQLValidationIssue)
        self.assertIs(pkg_validator.GraphQLValidationResult, GraphQLValidationResult)

    def test_default_schema_exists_and_versioned(self) -> None:
        self.assertTrue(DEFAULT_SCHEMA_PATH.is_file())
        sdl = DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8")
        self.assertIn("Shopify Admin GraphQL API Version: 2026-10 (Offline Slim Schema)", sdl)
        self.assertEqual(FORBIDDEN_MUTATIONS, frozenset(EXPECTED_FORBIDDEN_SAMPLES.keys()))

    def test_supports_query_root_alias_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            custom_schema = Path(tmp) / "custom.graphql"
            custom_schema.write_text(
                "# Shopify Admin GraphQL API Version: 2026-10\n"
                "type Query { ping: String! }\n",
                encoding="utf-8",
            )
            res = validate_graphql_operation("query { ping __typename }", schema_path=custom_schema)
            self.assertTrue(res.valid, res.issues)
            self.assertEqual(res.api_version, "2026-10")
            self.assertEqual(res.operation_type, "query")
            self.assertEqual(res.root_fields, ["ping", "__typename"])


class TestGraphQLQueriesAndVariables(unittest.TestCase):
    def test_products_cursor_page_valid(self) -> None:
        query = PRODUCTS_CURSOR_PAGE.read_text(encoding="utf-8")
        res = validate_graphql_operation(
            query,
            variables={"first": 50, "after": None, "query": "status:active"},
        )
        self.assertTrue(res.valid, res.issues)
        self.assertEqual(res.api_version, "2026-10")
        self.assertEqual(res.operation_type, "query")
        self.assertEqual(res.root_fields, ["products"])
        self.assertEqual(res.issues, [])

    def test_products_cursor_page_missing_first_variable(self) -> None:
        query = PRODUCTS_CURSOR_PAGE.read_text(encoding="utf-8")
        res_missing = validate_graphql_operation(query, variables={})
        self.assertFalse(res_missing.valid)
        self.assertIn("MISSING_VARIABLE", _issue_codes(res_missing))

        res_null = validate_graphql_operation(query, variables={"first": None})
        self.assertFalse(res_null.valid)
        self.assertIn("MISSING_VARIABLE", _issue_codes(res_null))

    def test_undefined_variable_reference_detected(self) -> None:
        query = """
        query BadVars($first: Int!) {
          products(first: $first, after: $undeclaredAfter) {
            pageInfo { hasNextPage endCursor }
            nodes { id }
          }
        }
        """
        res = validate_graphql_operation(query, variables={"first": 10})
        self.assertFalse(res.valid)
        self.assertIn("UNDEFINED_VARIABLE", _issue_codes(res))

    def test_undefined_variable_inside_nested_input_detected(self) -> None:
        mutation = """
        mutation BadNested {
          productUpdate(product: { id: $missingId, title: "Demo" }) {
            product { id }
            userErrors { field message }
          }
        }
        """
        res = validate_graphql_operation(mutation)
        self.assertFalse(res.valid)
        self.assertIn("UNDEFINED_VARIABLE", _issue_codes(res))

    def test_product_full_fields_and_fragments_and_typename(self) -> None:
        query = """
        fragment ProductCore on Product {
          __typename
          id
          title
          handle
          status
          vendor
          productType
          updatedAt
          descriptionHtml
          tags
          variantsCount { count precision }
          mediaCount { count precision }
          seo { title description }
          variants(first: 10) {
            nodes { id sku price inventoryItem { id sku tracked } }
          }
          metafields(first: 5, namespace: "custom") {
            nodes { id namespace key value type }
          }
        }

        query FullProduct($id: ID!) {
          product(id: $id) {
            ...ProductCore
            ... on Product {
              media(first: 5) { nodes { id mediaContentType } }
            }
          }
        }
        """
        res = validate_graphql_operation(query, variables={"id": "gid://shopify/Product/1"})
        self.assertTrue(res.valid, res.issues)

    def test_repo_core_draft_mutations_valid(self) -> None:
        res_create = validate_graphql_operation(
            Q_CREATE,
            variables={"product": {"title": "Bottle"}, "media": None},
        )
        self.assertTrue(res_create.valid, res_create.issues)
        self.assertEqual(res_create.operation_type, "mutation")
        self.assertEqual(res_create.root_fields, ["productCreate"])

        res_add = validate_graphql_operation(
            Q_ADD_VARIANTS,
            variables={"productId": "gid://shopify/Product/1", "variants": []},
        )
        self.assertTrue(res_add.valid, res_add.issues)
        self.assertEqual(res_add.operation_type, "mutation")
        self.assertEqual(res_add.root_fields, ["productVariantsBulkCreate"])

        res_update = validate_graphql_operation(
            Q_UPDATE_VARIANTS,
            variables={"productId": "gid://shopify/Product/1", "variants": []},
        )
        self.assertTrue(res_update.valid, res_update.issues)
        self.assertEqual(res_update.operation_type, "mutation")
        self.assertEqual(res_update.root_fields, ["productVariantsBulkUpdate"])

    def test_connectors_graphql_queries_and_orphan_delete_gate(self) -> None:
        res_get = validate_graphql_operation(
            Q_GET,
            variables={"id": "gid://shopify/Product/1"},
        )
        self.assertTrue(res_get.valid, res_get.issues)
        self.assertEqual(res_get.operation_type, "query")
        self.assertEqual(res_get.root_fields, ["product"])

        res_list = validate_graphql_operation(
            Q_LIST,
            variables={"first": 20, "query": "status:active"},
        )
        self.assertTrue(res_list.valid, res_list.issues)
        self.assertEqual(res_list.operation_type, "query")
        self.assertEqual(res_list.root_fields, ["products"])

        cursor_query = PRODUCTS_CURSOR_PAGE.read_text(encoding="utf-8")
        res_cursor = validate_graphql_operation(
            cursor_query,
            variables={"first": 50, "after": None, "query": "status:active"},
        )
        self.assertTrue(res_cursor.valid, res_cursor.issues)
        self.assertEqual(res_cursor.operation_type, "query")
        self.assertEqual(res_cursor.root_fields, ["products"])

        res_delete = validate_graphql_operation(
            Q_DELETE_ORPHAN,
            variables={"input": {"id": "gid://shopify/Product/1"}},
        )
        self.assertFalse(res_delete.valid)
        self.assertEqual(res_delete.operation_type, "mutation")
        self.assertEqual(res_delete.root_fields, ["productDelete"])
        self.assertIn("FORBIDDEN_MUTATION", _issue_codes(res_delete))
        self.assertNotIn("UNKNOWN_FIELD", _issue_codes(res_delete))


class TestControlledMutations(unittest.TestCase):
    def test_product_update_valid(self) -> None:
        mutation = """
        mutation UpdateTitle($product: ProductUpdateInput!) {
          productUpdate(product: $product) {
            product { id title status updatedAt }
            userErrors { code field message }
          }
        }
        """
        res = validate_graphql_operation(
            mutation,
            variables={"product": {"id": "gid://shopify/Product/1", "title": "Updated"}},
        )
        self.assertTrue(res.valid, res.issues)
        self.assertEqual(res.operation_type, "mutation")
        self.assertEqual(res.root_fields, ["productUpdate"])

    def test_metafields_set_valid(self) -> None:
        mutation = """
        mutation SetMeta($metafields: [MetafieldsSetInput!]!) {
          metafieldsSet(metafields: $metafields) {
            metafields { id namespace key value type }
            userErrors { code elementIndex field message }
          }
        }
        """
        res = validate_graphql_operation(
            mutation,
            variables={
                "metafields": [
                    {
                        "ownerId": "gid://shopify/Product/1",
                        "namespace": "seo",
                        "key": "faq",
                        "value": "[]",
                        "type": "json",
                    }
                ]
            },
        )
        self.assertTrue(res.valid, res.issues)
        self.assertEqual(res.root_fields, ["metafieldsSet"])

    def test_inventory_set_quantities_valid(self) -> None:
        mutation = """
        mutation AdjustStock($input: InventorySetQuantitiesInput!) {
          inventorySetQuantities(input: $input) {
            inventoryAdjustmentGroup {
              id
              reason
              changes { name delta quantityAfterChange }
            }
            userErrors { code field message }
          }
        }
        """
        res = validate_graphql_operation(
            mutation,
            variables={
                "input": {
                    "name": "available",
                    "reason": "CORRECTION",
                    "quantities": [
                        {
                            "inventoryItemId": "gid://shopify/InventoryItem/1",
                            "locationId": "gid://shopify/Location/1",
                            "quantity": 42,
                        }
                    ],
                }
            },
        )
        self.assertTrue(res.valid, res.issues)
        self.assertEqual(res.root_fields, ["inventorySetQuantities"])

    def test_discount_automatic_basic_update_valid(self) -> None:
        mutation = """
        mutation UpdateDiscount($id: ID!, $discount: DiscountAutomaticBasicInput!) {
          discountAutomaticBasicUpdate(id: $id, automaticBasicDiscount: $discount) {
            automaticDiscountNode {
              id
              automaticDiscount { title status summary startsAt }
            }
            userErrors { code field message }
          }
        }
        """
        res = validate_graphql_operation(
            mutation,
            variables={"id": "gid://shopify/DiscountAutomaticNode/1", "discount": {"title": "BFCM"}},
        )
        self.assertTrue(res.valid, res.issues)
        self.assertEqual(res.root_fields, ["discountAutomaticBasicUpdate"])


class TestValidationErrorsAndBlacklist(unittest.TestCase):
    def test_hallucinated_field_rejected(self) -> None:
        query = """
        query {
          products(first: 5) {
            nodes {
              id
              magicAiScore
            }
          }
        }
        """
        res = validate_graphql_operation(query)
        self.assertFalse(res.valid)
        self.assertIn("UNKNOWN_FIELD", _issue_codes(res))
        self.assertTrue(any("magicAiScore" in i.message for i in res.issues))

    def test_hallucinated_field_inside_fragment_rejected(self) -> None:
        query = """
        fragment BadFrag on Product {
          id
          magicAiScore
        }
        query {
          products(first: 5) {
            nodes { ...BadFrag }
          }
        }
        """
        res = validate_graphql_operation(query)
        self.assertFalse(res.valid)
        self.assertIn("UNKNOWN_FIELD", _issue_codes(res))

    def test_hallucinated_argument_rejected(self) -> None:
        query = """
        query {
          products(first: 5, turboMode: true) {
            nodes { id }
          }
        }
        """
        res = validate_graphql_operation(query)
        self.assertFalse(res.valid)
        self.assertIn("UNKNOWN_ARGUMENT", _issue_codes(res))
        self.assertTrue(any("turboMode" in i.message for i in res.issues))

    def test_missing_required_argument_rejected(self) -> None:
        res = validate_graphql_operation("query { product { id } }")
        self.assertFalse(res.valid)
        self.assertIn("MISSING_REQUIRED_ARGUMENT", _issue_codes(res))

    def test_malformed_syntax_cases_rejected(self) -> None:
        bad_queries = [
            "",
            "query { products(first: 5) { nodes { id }",
            "query { product(id: \"unterminated) { id } }",
            "query { products(first: 5) { nodes { id } } } trailingGarbage",
            "query { products(first: 5) }",
            "query { shop { name { nested } } }",
            "query { shop { } }",
            "query { shop { name } } @bad",
        ]
        for bad in bad_queries:
            with self.subTest(query=bad):
                res = validate_graphql_operation(bad)
                self.assertFalse(res.valid)
                self.assertIn("SYNTAX_ERROR", _issue_codes(res))

    def test_fragment_cycle_rejected_without_recursion_error(self) -> None:
        query = """
        fragment A on Product { ...B }
        fragment B on Product { ...A }
        query { product(id: "gid://shopify/Product/1") { ...A } }
        """
        res = validate_graphql_operation(query)
        self.assertFalse(res.valid)
        self.assertIn("SYNTAX_ERROR", _issue_codes(res))

    def test_subscription_rejected(self) -> None:
        res = validate_graphql_operation("subscription OnProduct { product { id } }")
        self.assertFalse(res.valid)
        self.assertEqual(res.operation_type, "subscription")
        self.assertIn("UNSUPPORTED_OPERATION", _issue_codes(res))

    def test_every_blacklisted_mutation_blocked(self) -> None:
        for mutation_name, doc in EXPECTED_FORBIDDEN_SAMPLES.items():
            with self.subTest(mutation=mutation_name):
                res = validate_graphql_operation(doc)
                self.assertFalse(res.valid)
                self.assertEqual(res.operation_type, "mutation")
                self.assertIn(mutation_name, res.root_fields)
                self.assertIn("FORBIDDEN_MUTATION", _issue_codes(res))
                self.assertNotIn("UNKNOWN_FIELD", _issue_codes(res))

    def test_aliased_forbidden_mutation_blocked(self) -> None:
        aliased = """
        mutation Sneaky {
          harmlessLookingUpdate: productDelete(input: { id: "gid://shopify/Product/1" }) {
            deletedProductId
            userErrors { field message }
          }
        }
        """
        res = validate_graphql_operation(aliased)
        self.assertFalse(res.valid)
        self.assertEqual(res.root_fields, ["productDelete"])
        self.assertEqual(_issue_codes(res), ["FORBIDDEN_MUTATION"])
        self.assertIn("harmlessLookingUpdate", res.issues[0].message)

    def test_forbidden_mutation_inside_root_inline_and_named_fragments_blocked(self) -> None:
        inline_frag = """
        mutation {
          ... on Mutation {
            sneaky: themeDelete(id: "gid://shopify/OnlineStoreTheme/1") {
              deletedThemeId
            }
          }
        }
        """
        named_frag = """
        fragment HiddenDelete on Mutation {
          aliasCancel: orderCancel(
            orderId: "gid://shopify/Order/1"
            reason: "OTHER"
            refund: false
            restock: false
          ) { job { id } }
        }
        mutation {
          ...HiddenDelete
        }
        """
        res_inline = validate_graphql_operation(inline_frag)
        self.assertFalse(res_inline.valid)
        self.assertEqual(_issue_codes(res_inline), ["FORBIDDEN_MUTATION"])
        self.assertEqual(res_inline.root_fields, ["themeDelete"])

        res_named = validate_graphql_operation(named_frag)
        self.assertFalse(res_named.valid)
        self.assertEqual(_issue_codes(res_named), ["FORBIDDEN_MUTATION"])
        self.assertEqual(res_named.root_fields, ["orderCancel"])


if __name__ == "__main__":
    unittest.main()
