"""受控 DRAFT 商品创建引擎。DRAFT 状态硬编码，调用方无路径改变，且零 mcp/flask 依赖。"""

from __future__ import annotations

import fcntl
import json
import os
import sys
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from . import shopify_admin
from .shopify_admin import Q_GET, raise_user_errors


class ProductOption(BaseModel):
    name: str = Field(description="选项名，如 尺码 / 颜色")
    values: list[str] = Field(description="该选项的取值，顺序即变体顺序")


class Variant(BaseModel):
    option_values: list[str] = Field(description='与 product_options 同序的取值组合，如 ["M","红"]')
    price: str = Field(description='售价，字符串形式的十进制数，如 "129.00"')
    sku: str | None = Field(default=None, description="SKU；不填则由 Shopify 留空")
    compare_at_price: str | None = Field(default=None, description="划线价")


class Media(BaseModel):
    url: str = Field(description="图片外链 URL（不要传本地路径）")
    alt: str | None = Field(default=None, description="alt 文本")


class Metafield(BaseModel):
    namespace: str
    key: str
    value: str
    type: str = Field(description="如 single_line_text_field / number_integer")


class DraftProductInput(BaseModel):
    """注意 DraftProductInput 没有 status 字段 —— 这是 DRAFT 硬边界的一部分。"""

    pack_id: str | None = Field(
        default=None,
        description="上游资料包标识，可选。账本用它把一次创建追溯到具体的 pack，gate 拦截时也能定位来源",
    )
    title: str = Field(description="商品标题")
    description_html: str = Field(description="商品描述 HTML")
    vendor: str = Field(description="品牌/供应商")
    handle: str | None = Field(
        default=None,
        description="URL 段。不填则由 Shopify 按标题生成。多渠道并用时必须显式指定以免撞车",
    )
    product_type: str = Field(description="商品类型")
    tags: list[str] = Field(default_factory=list)
    product_options: list[ProductOption] = Field(default_factory=list, description="有变体时必填")
    variants: list[Variant] = Field(default_factory=list, description="有变体时必填；单变体可只给一个")
    media: list[Media] = Field(default_factory=list)
    metafields: list[Metafield] = Field(default_factory=list)


Q_CREATE = """
mutation CreateDraft($product: ProductCreateInput!, $media: [CreateMediaInput!]) {
  productCreate(product: $product, media: $media) {
    product { id handle status title }
    userErrors { field message }
  }
}
"""

Q_ADD_VARIANTS = """
mutation AddVariants($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
  productVariantsBulkCreate(
    productId: $productId
    variants: $variants
    strategy: REMOVE_STANDALONE_VARIANT
  ) {
    productVariants { id title price inventoryItem { sku } }
    userErrors { field message }
  }
}
"""

Q_UPDATE_VARIANTS = """
mutation UpdateVariants($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
  productVariantsBulkUpdate(productId: $productId, variants: $variants) {
    productVariants { id title price inventoryItem { sku } }
    userErrors { field message }
  }
}
"""

Q_DELETE_ORPHAN = """
mutation DiscardOrphan($input: ProductDeleteInput!) {
  productDelete(input: $input) {
    deletedProductId
    userErrors { field message }
  }
}
"""

Q_DELETE = Q_DELETE_ORPHAN


def graphql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    """默认 fail-closed GraphQL 钩子；测试可通过 mock.patch.object 替换。"""
    return shopify_admin.graphql(query, variables)


def get_product(product_id: str) -> dict[str, Any]:
    """读取单个商品快照；测试可通过 mock.patch.object 替换。"""
    data = graphql(Q_GET, {"id": product_id})
    product = data.get("product")
    if not product:
        raise RuntimeError(f"商品不存在或无权访问: {product_id}")
    return product


def store_domain() -> str:
    """返回配置中的 *.myshopify.com 店铺域名；默认 fail-closed，可被测试 patch。"""
    domain = os.environ.get("SHOPIFY_STORE_DOMAIN", "").strip()
    if not domain:
        raise RuntimeError("缺少 SHOPIFY_STORE_DOMAIN 环境变量")
    if not domain.endswith(".myshopify.com"):
        raise RuntimeError(
            "SHOPIFY_STORE_DOMAIN 必须是 *.myshopify.com 形式的店铺域名，"
            f"当前值长度 {len(domain)}，dot 数 {domain.count('.')}。"
        )
    return domain


def _ensure_operators_on_path() -> None:
    operators_pkg = Path(__file__).resolve().parents[2] / "operators"
    if operators_pkg.is_dir() and str(operators_pkg) not in sys.path:
        sys.path.insert(0, str(operators_pkg))


def _load_run_listing_precheck() -> Callable[[dict[str, Any]], dict[str, Any]]:
    try:
        from compliance_ops.precheck_rules import run_listing_precheck
    except ModuleNotFoundError:
        _ensure_operators_on_path()
        from compliance_ops.precheck_rules import run_listing_precheck
    return run_listing_precheck


def log(record: dict[str, Any]) -> None:
    """写入运行账本；优先委托 voc_audit_ops.rework_attribution，回退本地文件锁追加。"""
    try:
        _ensure_operators_on_path()
        from voc_audit_ops import rework_attribution

        rework_attribution.log_run(record)
        return
    except ModuleNotFoundError:
        pass

    run_log = Path(
        os.environ.get("ABI_RUN_LOG")
        or os.environ.get("MAS_RUN_LOG")
        or "~/.shopify-mas/runs.jsonl"
    ).expanduser()
    run_log.parent.mkdir(parents=True, exist_ok=True)
    agent = os.environ.get("ABI_AGENT_ID") or os.environ.get("MAS_AGENT_ID") or "listing"
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "agent": agent, **record}
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with run_log.open("a", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(line)
            fh.flush()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def log_failure(tool: str, error: Exception | str, **fields: Any) -> None:
    """记录执行失败；独立钩子便于离线单测断言失败落账。"""
    log({"tool": tool, "ok": False, "error": str(error)[:500], **fields})


def precheck_view(payload: DraftProductInput) -> dict[str, Any]:
    """把资料包转成预检期望的 Shopify 商品形状。

    变体按 product_options 与 option_values 逐位对齐，不截断 —— 短 zip 会让
    变体矩阵比对静默通过，等于悄悄关掉一项检查；超出项映射为 ``__extra_option_{idx}__``。
    """
    options = [{"name": o.name, "values": list(o.values)} for o in payload.product_options]
    nodes = []
    for v in payload.variants:
        selected = []
        if v.option_values:
            for idx, val in enumerate(v.option_values):
                opt_name = (
                    payload.product_options[idx].name
                    if idx < len(payload.product_options)
                    else f"__extra_option_{idx}__"
                )
                selected.append({"name": opt_name, "value": val})
        nodes.append({
            "id": "",
            "title": " / ".join(v.option_values) if v.option_values else "Default Title",
            "price": v.price,
            "compareAtPrice": v.compare_at_price,
            "inventoryItem": {"sku": v.sku or ""},
            "selectedOptions": selected,
        })
    return {
        "title": payload.title,
        "descriptionHtml": payload.description_html,
        "vendor": payload.vendor,
        "handle": payload.handle or "",
        "productType": payload.product_type,
        "tags": payload.tags,
        "options": options,
        "variants": {"nodes": nodes},
        "media": {"nodes": [{"mediaContentType": "IMAGE"} for _ in payload.media]},
        "metafields": payload.metafields,
    }


def _intake_gate(payload: DraftProductInput, task_id: str, started: float) -> dict[str, Any] | None:
    """准入闸门。返回阻断结果则中止创建；返回 None 表示放行。

    fail-closed：规则加载或编译失败直接抛出，不降级成「没查到就通过」。
    """
    run_listing_precheck = _load_run_listing_precheck()
    chk = run_listing_precheck(precheck_view(payload))
    blocks = [f for f in chk["findings"] if f["level"] == "block"]

    if payload.product_options:
        allowed_sets = [set(o.values) for o in payload.product_options]
        for vi, v in enumerate(payload.variants):
            if len(v.option_values) != len(payload.product_options):
                blocks.append({
                    "level": "block",
                    "rule": "variants",
                    "rule_id": "INTAKE_OPT_ARITY",
                    "field": f"variants[{vi}].option_values",
                    "why": (
                        f"变体选项数 {len(v.option_values)} "
                        f"与选项层数 {len(payload.product_options)} 不一致"
                    ),
                })
                continue
            for oi, val in enumerate(v.option_values):
                if val not in allowed_sets[oi]:
                    blocks.append({
                        "level": "block",
                        "rule": "variants",
                        "rule_id": "INTAKE_OPT_VALUE",
                        "field": f"variants[{vi}].option_values[{oi}]",
                        "why": (
                            f"变体取值 {val!r} 未在选项 "
                            f"{payload.product_options[oi].name!r} 中声明"
                        ),
                    })
    elif any(v.option_values for v in payload.variants):
        blocks.append({
            "level": "block",
            "rule": "variants",
            "rule_id": "INTAKE_OPT_MISSING",
            "field": "product_options",
            "why": "变体含 option_values 但未声明 product_options",
        })

    if not blocks:
        return None

    ids = sorted({f.get("rule_id") or f.get("rule") or "" for f in blocks})
    log({
        "tool": "create_draft_product",
        "ok": True,
        "outcome": "blocked",
        "phase": "intake_gate",
        "task_id": task_id,
        "pack_id": payload.pack_id,
        "block_count": len(blocks),
        "rule_ids": ids,
        "rules_sha256": chk["rules_sha256"],
        "duration_ms": int((time.time() - started) * 1000),
    })
    return {
        "ok": False,
        "created": False,
        "blocked": True,
        "task_id": task_id,
        "pack_id": payload.pack_id,
        "block_count": len(blocks),
        "rule_ids": ids,
        "rules_sha256": chk["rules_sha256"],
        "findings": blocks[:20],
        "note": "预检阻断，未创建任何 Shopify 商品。不要改写文案后重试，需上游修正 pack。",
    }


def create_draft(payload: DraftProductInput) -> dict[str, Any]:
    """创建 Shopify 商品，状态硬编码为 DRAFT。本函数无法发布商品。"""
    started = time.time()
    task_id = uuid.uuid4().hex[:16]

    blocked = _intake_gate(payload, task_id, started)
    if blocked is not None:
        return blocked

    product: dict[str, Any] = {
        "title": payload.title,
        "descriptionHtml": payload.description_html,
        "vendor": payload.vendor,
        "productType": payload.product_type,
        "tags": payload.tags,
        # DRAFT 硬编码：调用方没有任何路径可以改变它
        "status": "DRAFT",
    }
    if payload.handle:
        product["handle"] = payload.handle
    if payload.product_options:
        product["productOptions"] = [
            {"name": opt.name, "values": [{"name": v} for v in opt.values]}
            for opt in payload.product_options
        ]

    media = (
        [
            {"originalSource": m.url, "alt": m.alt or "", "mediaContentType": "IMAGE"}
            for m in payload.media
        ]
        if payload.media
        else None
    )

    try:
        data = graphql(Q_CREATE, {"product": product, "media": media})
        created = data["productCreate"]
        raise_user_errors(created, "productCreate")
    except Exception as exc:
        log_failure("create_draft_product", exc, task_id=task_id, phase="product_create")
        raise

    node = created["product"]
    product_id = node["id"]

    try:
        variants_written = _write_variants(product_id, payload)
    except Exception as exc:
        log_failure(
            "create_draft_product",
            exc,
            task_id=task_id,
            product_id=product_id,
            phase="write_variants",
        )
        _discard_orphan(product_id)
        raise

    return _finish(product_id, node, variants_written, started, task_id, payload.pack_id)


create_draft_product = create_draft


def _write_variants(product_id: str, payload: DraftProductInput) -> int:
    """把价格/SKU 写入商品。ProductCreateInput 不含 variants，需写变体覆盖默认 0.00 变体。"""
    variants_written = 0
    if payload.variants:
        _assert_draft(product_id)

        if len(payload.variants) > 1:
            bulk = [_variant_input(v, payload.product_options) for v in payload.variants]
            vdata = graphql(Q_ADD_VARIANTS, {"productId": product_id, "variants": bulk})
            vres = vdata["productVariantsBulkCreate"]
            raise_user_errors(vres, "productVariantsBulkCreate")
            variants_written = len(vres.get("productVariants") or [])
        else:
            default_variant = _default_variant_id(product_id)
            bulk = [_variant_input(payload.variants[0], payload.product_options)]
            if not payload.product_options:
                bulk[0].pop("optionValues", None)
            bulk[0]["id"] = default_variant
            udata = graphql(Q_UPDATE_VARIANTS, {"productId": product_id, "variants": bulk})
            ures = udata["productVariantsBulkUpdate"]
            raise_user_errors(ures, "productVariantsBulkUpdate")
            variants_written = len(ures.get("productVariants") or [])
    return variants_written


def _discard_orphan(product_id: str) -> None:
    """人工可能已接管失败商品；仅清理仍为 DRAFT 的原始 0.00 空 SKU 默认变体残留。"""
    try:
        cur = get_product(product_id)
        if cur.get("status") != "DRAFT":
            log({
                "tool": "_discard_orphan",
                "ok": False,
                "reason": "not_draft",
                "product_id": product_id,
                "status_readback": cur.get("status"),
            })
            return
        vs = (cur.get("variants") or {}).get("nodes") or []
        is_orphan = (
            len(vs) == 1
            and vs[0].get("price") == "0.00"
            and not ((vs[0].get("inventoryItem") or {}).get("sku"))
        )
        if not is_orphan:
            log({
                "tool": "_discard_orphan",
                "ok": False,
                "reason": "not_orphan",
                "product_id": product_id,
                "variant_count": len(vs),
            })
            return
        data = graphql(Q_DELETE_ORPHAN, {"input": {"id": product_id}})
        raise_user_errors(data["productDelete"], "productDelete")
        log({"tool": "_discard_orphan", "ok": True, "product_id": product_id})
    except Exception as exc:
        log({
            "tool": "_discard_orphan",
            "ok": False,
            "reason": "cleanup_failed",
            "product_id": product_id,
            "error": str(exc)[:200],
        })


def _finish(
    product_id: str,
    node: dict[str, Any],
    variants_written: int,
    started: float,
    task_id: str,
    pack_id: str | None = None,
) -> dict[str, Any]:
    readback = _assert_draft(product_id)

    log({
        "tool": "create_draft_product",
        "ok": True,
        "outcome": "created",
        "task_id": task_id,
        "pack_id": pack_id,
        "product_id": product_id,
        "status_readback": readback["status"],
        "variant_count": len(readback.get("variants", {}).get("nodes", [])),
        "variants_written": variants_written,
        "duration_ms": int((time.time() - started) * 1000),
    })

    return {
        "task_id": task_id,
        "product_id": product_id,
        "handle": node["handle"],
        "status": readback["status"],
        "variants_created": len(readback.get("variants", {}).get("nodes", [])),
        "admin_url": f"https://{store_domain()}/admin/products/{product_id.rsplit('/', 1)[-1]}",
        "note": "商品为 DRAFT，买家不可见。发布必须由人在 Shopify 后台或审批队列中完成。",
    }


def _variant_input(v: Variant, options: list[ProductOption]) -> dict[str, Any]:
    """把 Variant 转成 ProductVariantsBulkInput（SKU 属于 inventoryItem）。"""
    item: dict[str, Any] = {"price": v.price}
    if options and v.option_values:
        item["optionValues"] = [
            {"name": name, "optionName": options[i].name}
            for i, name in enumerate(v.option_values)
        ]
    if v.sku:
        item["inventoryItem"] = {"sku": v.sku}
    if v.compare_at_price:
        item["compareAtPrice"] = v.compare_at_price
    return item


def _default_variant_id(product_id: str) -> str:
    product = get_product(product_id)
    nodes = (product.get("variants") or {}).get("nodes") or []
    if not nodes:
        raise RuntimeError(f"{product_id} 没有变体，无法写入价格")
    return nodes[0]["id"]


def _assert_draft(product_id: str) -> dict[str, Any]:
    product = get_product(product_id)
    if product.get("status") != "DRAFT":
        log({
            "tool": "_assert_draft",
            "ok": False,
            "violation": "not_draft",
            "product_id": product_id,
            "status_readback": product.get("status"),
        })
        raise RuntimeError(
            f"状态契约被破坏：{product_id} 的 status={product.get('status')}，期望 DRAFT。"
            "已停止运行并记录违规，请人工处理。"
        )
    return product


__all__ = [
    "DraftProductInput",
    "Media",
    "Metafield",
    "ProductOption",
    "Q_ADD_VARIANTS",
    "Q_CREATE",
    "Q_DELETE",
    "Q_DELETE_ORPHAN",
    "Q_UPDATE_VARIANTS",
    "Variant",
    "create_draft",
    "create_draft_product",
    "get_product",
    "graphql",
    "log",
    "log_failure",
    "precheck_view",
    "store_domain",
]
