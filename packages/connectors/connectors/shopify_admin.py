"""Shopify Admin GraphQL 游标分页契约与信封解密占位实现（无明文凭据）。"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Protocol

MAX_GRAPHQL_PAGE_SIZE = 250


@dataclass(frozen=True)
class CredentialEnvelope:
    """与 PG16 stores 表对应的加密凭据信封。"""

    tenant_id: str
    store_id: str
    dek_key_id: str
    encrypted_credentials_blob: bytes


class EnvelopeDecryptor(Protocol):
    """独立 KMS / 信封解密器契约。"""

    def decrypt(self, envelope: CredentialEnvelope) -> str:
        """返回内存态短期访问令牌，禁止日志回显或持久化。"""
        ...


class FailClosedEnvelopeDecryptor:
    """Wave 1 占位实现：未接入外部 KMS 前默认拒绝解密。"""

    def decrypt(self, envelope: CredentialEnvelope) -> str:
        raise NotImplementedError(
            f"Envelope decryption backend not configured for dek_key_id={envelope.dek_key_id}"
        )


@dataclass(frozen=True)
class CursorPageInfo:
    has_next_page: bool
    end_cursor: str | None = None


@dataclass(frozen=True)
class CursorPage:
    nodes: list[dict[str, Any]]
    page_info: CursorPageInfo


class ShopifyAdminGraphQLTransport(Protocol):
    """可替换的 GraphQL 传输契约，便于离线单测注入伪造响应。"""

    def execute_query(
        self,
        *,
        tenant_id: str,
        store_id: str,
        query: str,
        variables: dict[str, Any],
    ) -> dict[str, Any]:
        ...


def iterate_cursor_pages(
    fetch_page: Callable[[int, str | None], CursorPage],
    *,
    page_size: int = 100,
    max_pages: int = 40,
) -> Iterator[dict[str, Any]]:
    """按游标逐页迭代直到 hasNextPage=False，防止循环游标或缺失字段静默漏检。"""
    if page_size < 1 or page_size > MAX_GRAPHQL_PAGE_SIZE:
        raise ValueError(f"page_size must be between 1 and {MAX_GRAPHQL_PAGE_SIZE}")
    if max_pages < 1:
        raise ValueError("max_pages must be >= 1")

    cursor: str | None = None
    seen_cursors: set[str] = set()
    for _ in range(max_pages):
        page = fetch_page(page_size, cursor)
        yield from page.nodes
        if not page.page_info.has_next_page:
            return
        if not page.nodes:
            raise RuntimeError("Cursor pagination incomplete: empty page with hasNextPage=True")
        next_cursor = page.page_info.end_cursor
        if not next_cursor:
            raise RuntimeError("Cursor pagination incomplete: missing endCursor")
        if next_cursor in seen_cursors:
            raise RuntimeError("Cursor pagination incomplete: repeated endCursor")
        seen_cursors.add(next_cursor)
        cursor = next_cursor
    raise RuntimeError(f"Cursor pagination incomplete: max_pages={max_pages} exhausted")


class ShopifyAdminClient:
    """受租户与店铺隔离约束的 Shopify Admin 客户契约骨架。"""

    def __init__(
        self,
        *,
        envelope: CredentialEnvelope,
        decryptor: EnvelopeDecryptor,
        transport: ShopifyAdminGraphQLTransport,
    ) -> None:
        self._envelope = envelope
        self._decryptor = decryptor
        self._transport = transport

    def iter_products(
        self,
        *,
        query_document: str,
        search_query: str | None = None,
        page_size: int = 100,
        max_pages: int = 40,
    ) -> Iterator[dict[str, Any]]:
        """使用外部传入的参数化游标分页文档遍历店铺全量商品。"""

        def _fetch(first: int, after: str | None) -> CursorPage:
            variables: dict[str, Any] = {
                "first": first,
                "after": after,
                "query": search_query,
            }
            data = self._transport.execute_query(
                tenant_id=self._envelope.tenant_id,
                store_id=self._envelope.store_id,
                query=query_document,
                variables=variables,
            )
            conn = data.get("products") or {}
            page_info_raw = conn.get("pageInfo") or {}
            has_next = page_info_raw.get("hasNextPage")
            if not isinstance(has_next, bool):
                raise RuntimeError("Missing or non-boolean pageInfo.hasNextPage")
            return CursorPage(
                nodes=list(conn.get("nodes") or ()),
                page_info=CursorPageInfo(
                    has_next_page=has_next,
                    end_cursor=page_info_raw.get("endCursor"),
                ),
            )

        # 触发解密契约占位检查由调用方显式控制，避免在纯契约测试阶段读取任何密钥。
        return iterate_cursor_pages(_fetch, page_size=page_size, max_pages=max_pages)

    def resolve_access_token(self) -> str:
        """委托外部 KMS 解密器解析令牌；Wave 1 默认 Fail-Closed。"""
        return self._decryptor.decrypt(self._envelope)
