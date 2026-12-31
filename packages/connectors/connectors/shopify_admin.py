"""Shopify Admin GraphQL 游标分页、信封加解密、双锁域名防护、限流与 Bulk JSONL 重组。"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

MAX_GRAPHQL_PAGE_SIZE = 250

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

_ENVELOPE_MAGIC = b"ENV1"
_NONCE_LEN = 16
_TAG_LEN = 32
_MYSHOPIFY_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]*\.myshopify\.com$")


class EnvelopeCipherError(ValueError):
    """信封加解密或完整性校验失败（Fail-Closed，绝不泄露明文或密钥）。"""


class DomainLockError(PermissionError):
    """租户/店铺身份或 myshopify 域名双锁校验失败，阻断外发请求。"""


class GraphQLGateRejectedError(ValueError):
    """离线 GraphQL SDL / 黑名单门禁拒绝本次操作（0 次传输调用）。"""

    def __init__(self, message: str, *, validation_result: Any | None = None) -> None:
        super().__init__(message)
        self.validation_result = validation_result


@dataclass(frozen=True)
class CredentialEnvelope:
    """与 PG16 stores 表对应的加密凭据信封。"""

    tenant_id: str
    store_id: str
    dek_key_id: str
    encrypted_credentials_blob: bytes

    def __repr__(self) -> str:
        return (
            "CredentialEnvelope("
            f"tenant_id={self.tenant_id!r}, "
            f"store_id={self.store_id!r}, "
            f"dek_key_id={self.dek_key_id!r}, "
            f"blob_len={len(self.encrypted_credentials_blob)})"
        )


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


def _hkdf_sha256(ikm: bytes, *, salt: bytes, info: bytes, length: int = 32) -> bytes:
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    okm = bytearray()
    previous = b""
    counter = 1
    while len(okm) < length:
        previous = hmac.new(prk, previous + info + bytes([counter]), hashlib.sha256).digest()
        okm.extend(previous)
        counter += 1
    return bytes(okm[:length])


def _xor_keystream(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        chunk_len = min(len(block), len(data) - offset)
        for i in range(chunk_len):
            out[offset + i] = data[offset + i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(out)


def _build_envelope_aad(tenant_id: str, store_id: str, dek_key_id: str) -> bytes:
    parts = [tenant_id.encode("utf-8"), store_id.encode("utf-8"), dek_key_id.encode("utf-8")]
    return b"ABI-ENV-V1" + b"".join(len(p).to_bytes(4, "big") + p for p in parts)


class EnvelopeCipher:
    """纯标准库 AEAD 风格信封加密器（HKDF-SHA256 派生 + 流加密 + HMAC-SHA256 标签）。

    AAD 绑定 ``(tenant_id, store_id, dek_key_id)``；任一篡改、错店铺、未知密钥均 Fail-Closed。
    """

    def __init__(self, keyring: Mapping[str, bytes]) -> None:
        if not keyring:
            raise EnvelopeCipherError("EnvelopeCipher keyring must not be empty")
        validated: dict[str, bytes] = {}
        for key_id, raw_key in keyring.items():
            if not isinstance(key_id, str) or not key_id.strip():
                raise EnvelopeCipherError("dek_key_id must be a non-blank string")
            if not isinstance(raw_key, (bytes, bytearray)) or len(raw_key) < 16:
                raise EnvelopeCipherError("Envelope key material must be bytes with length >= 16")
            validated[key_id.strip()] = bytes(raw_key)
        self._keyring = validated

    def __repr__(self) -> str:
        return f"EnvelopeCipher(key_ids={sorted(self._keyring.keys())!r})"

    def __str__(self) -> str:
        return self.__repr__()

    def encrypt(
        self,
        *,
        tenant_id: str,
        store_id: str,
        dek_key_id: str,
        plaintext_token: str,
    ) -> CredentialEnvelope:
        t_id = tenant_id.strip() if isinstance(tenant_id, str) else ""
        s_id = store_id.strip() if isinstance(store_id, str) else ""
        k_id = dek_key_id.strip() if isinstance(dek_key_id, str) else ""
        if not t_id or not s_id or not k_id:
            raise EnvelopeCipherError("tenant_id, store_id, and dek_key_id must be non-blank")
        if not isinstance(plaintext_token, str) or not plaintext_token:
            raise EnvelopeCipherError("plaintext_token must be a non-empty string")
        master_key = self._keyring.get(k_id)
        if master_key is None:
            raise EnvelopeCipherError(f"Unknown dek_key_id={k_id!r}")

        nonce = os.urandom(_NONCE_LEN)
        aad = _build_envelope_aad(t_id, s_id, k_id)
        enc_key = _hkdf_sha256(master_key, salt=nonce, info=aad + b"|enc", length=32)
        mac_key = _hkdf_sha256(master_key, salt=nonce, info=aad + b"|mac", length=32)

        ciphertext = _xor_keystream(enc_key, nonce, plaintext_token.encode("utf-8"))
        mac_input = aad + _ENVELOPE_MAGIC + nonce + ciphertext
        tag = hmac.new(mac_key, mac_input, hashlib.sha256).digest()
        blob = _ENVELOPE_MAGIC + nonce + ciphertext + tag
        return CredentialEnvelope(
            tenant_id=t_id,
            store_id=s_id,
            dek_key_id=k_id,
            encrypted_credentials_blob=blob,
        )

    def decrypt(self, envelope: CredentialEnvelope) -> str:
        t_id = envelope.tenant_id.strip() if isinstance(envelope.tenant_id, str) else ""
        s_id = envelope.store_id.strip() if isinstance(envelope.store_id, str) else ""
        k_id = envelope.dek_key_id.strip() if isinstance(envelope.dek_key_id, str) else ""
        if not t_id or not s_id or not k_id:
            raise EnvelopeCipherError("Envelope metadata tenant_id/store_id/dek_key_id must be non-blank")
        master_key = self._keyring.get(k_id)
        if master_key is None:
            raise EnvelopeCipherError(f"Unknown dek_key_id={k_id!r}")

        blob = bytes(envelope.encrypted_credentials_blob)
        min_len = len(_ENVELOPE_MAGIC) + _NONCE_LEN + _TAG_LEN
        if len(blob) < min_len or not blob.startswith(_ENVELOPE_MAGIC):
            raise EnvelopeCipherError("Malformed credential envelope payload")

        offset = len(_ENVELOPE_MAGIC)
        nonce = blob[offset : offset + _NONCE_LEN]
        ciphertext = blob[offset + _NONCE_LEN : len(blob) - _TAG_LEN]
        provided_tag = blob[len(blob) - _TAG_LEN :]

        aad = _build_envelope_aad(t_id, s_id, k_id)
        mac_key = _hkdf_sha256(master_key, salt=nonce, info=aad + b"|mac", length=32)
        expected_tag = hmac.new(mac_key, aad + _ENVELOPE_MAGIC + nonce + ciphertext, hashlib.sha256).digest()
        if not hmac.compare_digest(provided_tag, expected_tag):
            raise EnvelopeCipherError("Envelope authentication tag mismatch (tamper or scope mismatch)")

        enc_key = _hkdf_sha256(master_key, salt=nonce, info=aad + b"|enc", length=32)
        plaintext_bytes = _xor_keystream(enc_key, nonce, ciphertext)
        try:
            return plaintext_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise EnvelopeCipherError("Decrypted envelope payload is not valid UTF-8") from exc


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


class QueryCostTokenBucket:
    """基于 Shopify ``extensions.cost.throttleStatus`` 的确定性成本限流桶。"""

    def __init__(
        self,
        *,
        maximum_available: float = 2000.0,
        currently_available: float = 2000.0,
        restore_rate: float = 100.0,
        low_watermark_ratio: float = 0.20,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        if not math.isfinite(maximum_available) or maximum_available <= 0:
            raise ValueError("maximum_available must be finite and > 0")
        if not math.isfinite(currently_available) or currently_available < 0:
            raise ValueError("currently_available must be finite and >= 0")
        if not math.isfinite(restore_rate) or restore_rate <= 0:
            raise ValueError("restore_rate must be finite and > 0")
        if not math.isfinite(low_watermark_ratio) or not (0.0 < low_watermark_ratio < 1.0):
            raise ValueError("low_watermark_ratio must be strictly between 0 and 1")

        self._lock = threading.Lock()
        self._maximum_available = float(maximum_available)
        self._currently_available = float(currently_available)
        self._restore_rate = float(restore_rate)
        self._low_watermark_ratio = float(low_watermark_ratio)
        self._sleep_fn = sleep_fn
        self._last_backoff_seconds = 0.0
        self._total_backoff_seconds = 0.0

    @property
    def maximum_available(self) -> float:
        with self._lock:
            return self._maximum_available

    @property
    def currently_available(self) -> float:
        with self._lock:
            return self._currently_available

    @property
    def restore_rate(self) -> float:
        with self._lock:
            return self._restore_rate

    @property
    def low_watermark_ratio(self) -> float:
        return self._low_watermark_ratio

    @property
    def remaining_ratio(self) -> float:
        with self._lock:
            return self._currently_available / self._maximum_available

    @property
    def last_backoff_seconds(self) -> float:
        with self._lock:
            return self._last_backoff_seconds

    @property
    def total_backoff_seconds(self) -> float:
        with self._lock:
            return self._total_backoff_seconds

    def _compute_backoff_locked(self, available: float) -> float:
        ratio = available / self._maximum_available
        if ratio >= self._low_watermark_ratio:
            return 0.0
        target = self._maximum_available * self._low_watermark_ratio
        deficit = max(0.0, target - available)
        return round(deficit / self._restore_rate, 6)

    def update_from_throttle_status(
        self,
        throttle_status: Mapping[str, Any],
        *,
        apply_sleep: bool = True,
    ) -> float:
        max_avail = float(throttle_status["maximumAvailable"])
        cur_avail = float(throttle_status["currentlyAvailable"])
        restore = float(throttle_status["restoreRate"])
        if not (math.isfinite(max_avail) and max_avail > 0):
            raise ValueError("throttleStatus.maximumAvailable must be finite and > 0")
        if not (math.isfinite(cur_avail) and cur_avail >= 0):
            raise ValueError("throttleStatus.currentlyAvailable must be finite and >= 0")
        if not (math.isfinite(restore) and restore > 0):
            raise ValueError("throttleStatus.restoreRate must be finite and > 0")

        with self._lock:
            self._maximum_available = max_avail
            self._currently_available = cur_avail
            self._restore_rate = restore
            backoff = self._compute_backoff_locked(cur_avail)
            self._last_backoff_seconds = backoff
            self._total_backoff_seconds = round(self._total_backoff_seconds + backoff, 6)
            sleep_cb = self._sleep_fn

        if apply_sleep and backoff > 0.0 and sleep_cb is not None:
            sleep_cb(backoff)
        return backoff

    def update_from_response(self, response: Mapping[str, Any], *, apply_sleep: bool = True) -> float:
        extensions = response.get("extensions")
        if not isinstance(extensions, Mapping):
            return 0.0
        cost = extensions.get("cost")
        if not isinstance(cost, Mapping):
            return 0.0
        throttle_status = cost.get("throttleStatus")
        if not isinstance(throttle_status, Mapping):
            return 0.0
        return self.update_from_throttle_status(throttle_status, apply_sleep=apply_sleep)

    def acquire(self, estimated_cost: float = 0.0, *, apply_sleep: bool = True) -> float:
        if not math.isfinite(estimated_cost) or estimated_cost < 0:
            raise ValueError("estimated_cost must be finite and >= 0")
        with self._lock:
            projected = max(0.0, self._currently_available - estimated_cost)
            backoff = self._compute_backoff_locked(projected)
            self._last_backoff_seconds = backoff
            self._total_backoff_seconds = round(self._total_backoff_seconds + backoff, 6)
            sleep_cb = self._sleep_fn
        if apply_sleep and backoff > 0.0 and sleep_cb is not None:
            sleep_cb(backoff)
        return backoff


@dataclass(frozen=True)
class BulkParseResult:
    """Bulk Operations JSONL 重组结果（父子节点树 + 孤儿节点检测）。"""

    roots: list[dict[str, Any]] = field(default_factory=list)
    orphans: list[dict[str, Any]] = field(default_factory=list)
    total_lines: int = 0
    duplicate_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "roots": self.roots,
            "orphans": self.orphans,
            "total_lines": self.total_lines,
            "duplicate_ids": self.duplicate_ids,
        }


def parse_bulk_operations_jsonl(jsonl_text: str) -> BulkParseResult:
    """Parse Shopify Bulk Operations JSONL and attach child nodes via ``__parentId``."""
    if not isinstance(jsonl_text, str):
        raise TypeError("jsonl_text must be a string")

    parsed_records: list[dict[str, Any]] = []
    for line_no, raw_line in enumerate(jsonl_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        obj = json.loads(stripped)
        if not isinstance(obj, dict):
            raise ValueError(f"Bulk JSONL line {line_no} must be a JSON object")
        parsed_records.append(dict(obj))

    nodes_by_id: dict[str, dict[str, Any]] = {}
    duplicate_ids: list[str] = []
    for node in parsed_records:
        node_id = node.get("id")
        if isinstance(node_id, str) and node_id:
            if node_id in nodes_by_id:
                duplicate_ids.append(node_id)
            nodes_by_id[node_id] = node

    roots: list[dict[str, Any]] = []
    orphans: list[dict[str, Any]] = []
    for node in parsed_records:
        parent_id = node.get("__parentId")
        if parent_id is None or (isinstance(parent_id, str) and not parent_id.strip()):
            roots.append(node)
            continue
        if not isinstance(parent_id, str):
            orphans.append(node)
            continue
        parent = nodes_by_id.get(parent_id)
        if parent is None:
            orphans.append(node)
            continue
        parent.setdefault("children", []).append(node)

    return BulkParseResult(
        roots=roots,
        orphans=orphans,
        total_lines=len(parsed_records),
        duplicate_ids=duplicate_ids,
    )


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


def _load_validate_graphql_operation() -> Callable[..., Any]:
    try:
        from sandbox.graphql_validator import validate_graphql_operation
    except ModuleNotFoundError:
        sandbox_pkg = Path(__file__).resolve().parents[2] / "sandbox"
        if sandbox_pkg.is_dir() and str(sandbox_pkg) not in sys.path:
            sys.path.insert(0, str(sandbox_pkg))
        try:
            from sandbox.graphql_validator import validate_graphql_operation
        except ModuleNotFoundError as exc:
            raise GraphQLGateRejectedError(
                "Offline GraphQL validator (sandbox.graphql_validator) is unavailable"
            ) from exc
    return validate_graphql_operation


def _normalize_domain(domain: str | None) -> str | None:
    if domain is None:
        return None
    if not isinstance(domain, str):
        raise DomainLockError("myshopify domain must be a string")
    cleaned = domain.strip().lower()
    if not cleaned or not _MYSHOPIFY_DOMAIN_RE.match(cleaned):
        raise DomainLockError(f"Invalid myshopify domain format: {domain!r}")
    return cleaned


class ShopifyAdminClient:
    """受租户/店铺/域名双锁与离线 GraphQL 门禁保护的 Shopify Admin 客户端。"""

    def __init__(
        self,
        *,
        envelope: CredentialEnvelope,
        decryptor: EnvelopeDecryptor,
        transport: ShopifyAdminGraphQLTransport,
        expected_myshopify_domain: str | None = None,
        actual_myshopify_domain: str | None = None,
        store_domain_bindings: Mapping[str, str] | None = None,
        token_bucket: QueryCostTokenBucket | None = None,
        schema_path: Path | None = None,
    ) -> None:
        self._envelope = envelope
        self._decryptor = decryptor
        self._transport = transport
        self._expected_domain = _normalize_domain(expected_myshopify_domain)
        self._actual_domain = _normalize_domain(actual_myshopify_domain)
        self._store_domain_bindings: dict[str, str] | None = None
        if store_domain_bindings is not None:
            self._store_domain_bindings = {
                str(store_id).strip(): _normalize_domain(dom) or ""
                for store_id, dom in store_domain_bindings.items()
            }
        self._token_bucket = token_bucket
        self._schema_path = schema_path

    @property
    def token_bucket(self) -> QueryCostTokenBucket | None:
        return self._token_bucket

    def _assert_dual_lock(
        self,
        *,
        tenant_id: str | None = None,
        store_id: str | None = None,
        myshopify_domain: str | None = None,
    ) -> None:
        env_tenant = self._envelope.tenant_id.strip() if isinstance(self._envelope.tenant_id, str) else ""
        env_store = self._envelope.store_id.strip() if isinstance(self._envelope.store_id, str) else ""
        if not env_tenant or not env_store:
            raise DomainLockError("Envelope tenant_id and store_id must be non-blank")

        if tenant_id is not None and tenant_id.strip() != env_tenant:
            raise DomainLockError("tenant_id mismatch against credential envelope")
        if store_id is not None and store_id.strip() != env_store:
            raise DomainLockError("store_id mismatch against credential envelope")

        expected = self._expected_domain
        if self._store_domain_bindings is not None:
            bound = self._store_domain_bindings.get(env_store)
            if not bound:
                raise DomainLockError(f"store_id={env_store!r} is missing from store_domain_bindings")
            if expected is not None and expected != bound:
                raise DomainLockError("Conflicting expected_myshopify_domain and store_domain_bindings")
            expected = bound

        actual = _normalize_domain(myshopify_domain) if myshopify_domain is not None else self._actual_domain

        if expected is not None or actual is not None:
            if not expected:
                raise DomainLockError("Missing expected myshopify domain binding for domain lock")
            if not actual:
                raise DomainLockError("Missing target myshopify domain for dual-lock verification")
            if actual != expected:
                raise DomainLockError(
                    f"Domain dual-lock blocked request for store_id={env_store!r}: "
                    f"expected={expected!r}, got={actual!r}"
                )

    def _validate_graphql_or_raise(
        self,
        query: str,
        *,
        variables: dict[str, Any] | None = None,
        require_query_only: bool = False,
    ) -> Any:
        validator = _load_validate_graphql_operation()
        result = validator(query, variables=variables, schema_path=self._schema_path)
        if not result.valid:
            codes = ",".join(issue.code for issue in result.issues) or "INVALID"
            fields = ",".join(result.root_fields) or "none"
            raise GraphQLGateRejectedError(
                f"GraphQL operation rejected by offline gate (codes={codes}, root_fields={fields})",
                validation_result=result,
            )
        if require_query_only and result.operation_type != "query":
            raise GraphQLGateRejectedError(
                f"Only 'query' operations are permitted here; got {result.operation_type!r}",
                validation_result=result,
            )
        return result

    def execute_graphql(
        self,
        *,
        query: str,
        variables: dict[str, Any] | None = None,
        tenant_id: str | None = None,
        store_id: str | None = None,
        myshopify_domain: str | None = None,
        estimated_cost: float = 0.0,
    ) -> dict[str, Any]:
        """Run dual-lock + Wave 2 GraphQL validator gate, execute transport, update throttle bucket."""
        self._assert_dual_lock(tenant_id=tenant_id, store_id=store_id, myshopify_domain=myshopify_domain)
        self._validate_graphql_or_raise(query, variables=variables)
        if self._token_bucket is not None and estimated_cost > 0:
            self._token_bucket.acquire(estimated_cost=estimated_cost)

        response = self._transport.execute_query(
            tenant_id=self._envelope.tenant_id,
            store_id=self._envelope.store_id,
            query=query,
            variables=dict(variables or {}),
        )
        if self._token_bucket is not None and isinstance(response, Mapping):
            self._token_bucket.update_from_response(response)
        return response

    def iter_products(
        self,
        *,
        query_document: str,
        search_query: str | None = None,
        page_size: int = 100,
        max_pages: int = 40,
        myshopify_domain: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        """使用外部传入的参数化游标分页文档遍历店铺全量商品（调用即执行双锁与门禁）。"""
        self._assert_dual_lock(myshopify_domain=myshopify_domain)
        initial_vars: dict[str, Any] = {
            "first": page_size,
            "after": None,
            "query": search_query,
        }
        self._validate_graphql_or_raise(
            query_document,
            variables=initial_vars,
            require_query_only=True,
        )

        def _fetch(first: int, after: str | None) -> CursorPage:
            variables: dict[str, Any] = {
                "first": first,
                "after": after,
                "query": search_query,
            }
            response = self.execute_graphql(
                query=query_document,
                variables=variables,
                myshopify_domain=myshopify_domain,
            )
            payload = response.get("data") if isinstance(response.get("data"), Mapping) else response
            conn = payload.get("products") or {}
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

        return iterate_cursor_pages(_fetch, page_size=page_size, max_pages=max_pages)

    def submit_bulk_query(
        self,
        *,
        query_document: str,
        variables: dict[str, Any] | None = None,
        myshopify_domain: str | None = None,
    ) -> dict[str, Any]:
        """Validate inner Bulk query strictly against Wave 2 gate (query-only) before dispatch."""
        self._assert_dual_lock(myshopify_domain=myshopify_domain)
        self._validate_graphql_or_raise(
            query_document,
            variables=variables,
            require_query_only=True,
        )
        mutation = (
            "mutation RunBulkQuery($query: String!) { "
            "bulkOperationRunQuery(query: $query) { "
            "bulkOperation { id status } userErrors { field message } "
            "} }"
        )
        response = self._transport.execute_query(
            tenant_id=self._envelope.tenant_id,
            store_id=self._envelope.store_id,
            query=mutation,
            variables={"query": query_document},
        )
        if self._token_bucket is not None and isinstance(response, Mapping):
            self._token_bucket.update_from_response(response)
        return response

    def resolve_access_token(self) -> str:
        """委托外部 KMS 解密器解析令牌；Wave 1 默认 Fail-Closed。"""
        return self._decryptor.decrypt(self._envelope)


def raise_user_errors(payload: dict[str, Any], where: str) -> None:
    """将 Shopify GraphQL mutation 的 userErrors 归一化为显式 RuntimeError。"""
    errs = payload.get("userErrors") or []
    if errs:
        raise RuntimeError(f"{where} userErrors: {json.dumps(errs, ensure_ascii=False)}")


def graphql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    """Fail-Closed 离线默认 GraphQL 钩子；单测可 patch，生产须经 ShopifyAdminClient。"""
    raise RuntimeError(
        "Shopify Admin GraphQL transport is not configured (fail-closed offline default). "
        "Use ShopifyAdminClient or inject/patch connectors.shopify_admin.graphql."
    )


def get_product(
    product_id: str,
    *,
    graphql_fn: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """读取单个商品快照（基于 Q_GET）。"""
    caller = graphql_fn if graphql_fn is not None else graphql
    data = caller(Q_GET, {"id": product_id})
    if isinstance(data, Mapping) and "product" not in data and isinstance(data.get("data"), Mapping):
        data = data["data"]
    product = (data or {}).get("product")
    if not product:
        raise RuntimeError(f"商品不存在或无权访问: {product_id}")
    return product


def list_products(
    query: str = "",
    first: int = 20,
    *,
    graphql_fn: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """列出最近商品摘要（基于 Q_LIST，first 限制在 1..50）。"""
    caller = graphql_fn if graphql_fn is not None else graphql
    clamped = max(1, min(first, 50))
    data = caller(Q_LIST, {"first": clamped, "query": query or None})
    if isinstance(data, Mapping) and "products" not in data and isinstance(data.get("data"), Mapping):
        data = data["data"]
    return (data or {})["products"]


def paginate_products(
    node_fields: str,
    *,
    query: str = "",
    limit: int | None = None,
    page_size: int = 250,
    max_pages: int = 40,
    graphql_fn: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """游标分页拉取全量（或指定上限）商品，保留 9 项防漏检与防死循环不变量。"""
    step = max(1, min(page_size, MAX_GRAPHQL_PAGE_SIZE))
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
    caller = graphql_fn if graphql_fn is not None else graphql
    out: list[dict[str, Any]] = []
    cursor: str | None = None
    seen_cursors: set[str] = set()
    for _ in range(max_pages):
        batch_size = step if limit is None else max(1, min(step, limit - len(out)))
        data = caller(gql, {"first": batch_size, "after": cursor, "query": query or None})
        if isinstance(data, Mapping) and "products" not in data and isinstance(data.get("data"), Mapping):
            data = data["data"]
        conn = (data or {}).get("products") or {}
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


__all__ = [
    "BulkParseResult",
    "CredentialEnvelope",
    "CursorPage",
    "CursorPageInfo",
    "DomainLockError",
    "EnvelopeCipher",
    "EnvelopeCipherError",
    "EnvelopeDecryptor",
    "FailClosedEnvelopeDecryptor",
    "GraphQLGateRejectedError",
    "MAX_GRAPHQL_PAGE_SIZE",
    "Q_GET",
    "Q_LIST",
    "QueryCostTokenBucket",
    "ShopifyAdminClient",
    "ShopifyAdminGraphQLTransport",
    "get_product",
    "graphql",
    "iterate_cursor_pages",
    "list_products",
    "paginate_products",
    "parse_bulk_operations_jsonl",
    "raise_user_errors",
]
