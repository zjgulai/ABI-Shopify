"""Shopify Admin GraphQL 传输层。只做请求与错误归一，不含业务逻辑。"""

from __future__ import annotations

import json
import os
from pathlib import Path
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


def paginate_products(
    node_fields: str,
    *,
    query: str = "",
    limit: int | None = None,
    page_size: int = 250,
    max_pages: int = 40,
) -> list[dict[str, Any]]:
    """游标分页拉取全量（或指定上限）商品，避免单页 first:250 在 400+ 商品店铺静默漏检。"""
    step = max(1, min(page_size, 250))
    gql = f"""
    query PaginateProducts($first: Int!, $after: String, $query: String) {{
      products(first: $first, after: $after, query: $query) {{
        pageInfo {{ hasNextPage endCursor }}
        nodes {{
          {node_fields}
        }}
      }}
    }}
    """
    out: list[dict[str, Any]] = []
    cursor: str | None = None
    seen_cursors: set[str] = set()
    for _ in range(max_pages):
        batch_size = step if limit is None else max(1, min(step, limit - len(out)))
        data = graphql(gql, {"first": batch_size, "after": cursor, "query": query or None})
        conn = data.get("products") or {}
        nodes = conn.get("nodes") or []
        out.extend(nodes)
        if limit is not None and len(out) >= limit:
            return out[:limit]
        page_info = conn.get("pageInfo") or {}
        if page_info.get("hasNextPage") is False:
            return out
        if page_info.get("hasNextPage") is not True:
            raise RuntimeError("Shopify product pagination incomplete: missing or invalid hasNextPage")
        if not nodes:
            raise RuntimeError("Shopify product pagination incomplete: empty page with hasNextPage")
        if not page_info.get("endCursor"):
            raise RuntimeError("Shopify product pagination incomplete: missing endCursor with hasNextPage")
        cursor = page_info["endCursor"]
        if cursor in seen_cursors:
            raise RuntimeError("Shopify product pagination incomplete: repeated endCursor (no progress)")
        seen_cursors.add(cursor)
    raise RuntimeError(f"Shopify product pagination incomplete: max_pages={max_pages} exhausted")


def report_path(env_key: str, filename: str) -> Path:
    """统一巡检报告路径解析：显式环境变量优先，其次 MAS_DATA_DIR，回退 /tmp。"""
    explicit = os.environ.get(env_key, "").strip()
    if explicit:
        return Path(explicit).expanduser()
    base = os.environ.get("MAS_DATA_DIR", "/tmp").strip() or "/tmp"
    return Path(base).expanduser() / filename
