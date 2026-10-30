"""Shopify Admin GraphQL 传输层。只做请求与错误归一，不含业务逻辑。"""

from __future__ import annotations

import json
from typing import Any

import requests

from .config import API_VERSION, config

Q_GET = """
query GetProduct($id: ID!) {
  product(id: $id) {
    id title handle status
    variantsCount { count }
    mediaCount { count }
    variants(first: 250) { nodes { id title price inventoryItem { sku } } }
    media(first: 250) { nodes { id mediaContentType } }
  }
}
"""

Q_LIST = """
query ListProducts($first: Int!, $query: String) {
  products(first: $first, query: $query) {
    nodes { id title handle status updatedAt }
  }
}
"""


def graphql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    domain, token = config()
    url = f"https://{domain}/admin/api/{API_VERSION}/graphql.json"
    resp = requests.post(
        url,
        json={"query": query, "variables": variables},
        headers={"X-Shopify-Access-Token": token, "Content-Type": "application/json"},
        timeout=30,
    )
    if resp.status_code != 200:
        # 只回状态码与截断正文；不回显 header，避免 token 出现在错误信息里
        raise RuntimeError(f"Shopify HTTP {resp.status_code}: {resp.text[:400]}")
    body = resp.json()
    if body.get("errors"):
        raise RuntimeError(
            f"Shopify GraphQL errors: {json.dumps(body['errors'], ensure_ascii=False)[:800]}"
        )
    return body["data"]


def raise_user_errors(payload: dict[str, Any], where: str) -> None:
    errs = payload.get("userErrors") or []
    if errs:
        raise RuntimeError(f"{where} userErrors: {json.dumps(errs, ensure_ascii=False)}")


def get_product(product_id: str) -> dict[str, Any]:
    data = graphql(Q_GET, {"id": product_id})
    product = data.get("product")
    if not product:
        raise RuntimeError(f"商品不存在或无权访问: {product_id}")
    return product


def list_products(query: str = "", first: int = 20) -> dict[str, Any]:
    first = max(1, min(first, 50))
    return graphql(Q_LIST, {"first": first, "query": query or None})["products"]
