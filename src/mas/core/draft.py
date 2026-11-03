"""创建 DRAFT 商品。DRAFT 在这里硬编码，调用方没有任何路径可以改变它。"""

from __future__ import annotations

import time
import uuid
from typing import Any

from .config import store_domain
from .ledger import log, log_failure
from .models import DraftProductInput, ProductOption, Variant
from .shopify import get_product, graphql, raise_user_errors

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

Q_DELETE = """
mutation DiscardOrphan($input: ProductDeleteInput!) {
  productDelete(input: $input) {
    deletedProductId
    userErrors { field message }
  }
}
"""


def create_draft(payload: DraftProductInput) -> dict[str, Any]:
    """创建 Shopify 商品，状态强制为 DRAFT。本函数无法发布商品。"""
    started = time.time()
    # task_id 是运行与决策之间的唯一外键；没有它，runs 与 review_decisions 只能靠
    # product_id 弱关联，无法回答「这次生成经过了什么检查」。
    task_id = uuid.uuid4().hex[:16]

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
        # productCreate 阶段没有 product_id，只能靠 task_id 关联后续排查
        log_failure("create_draft_product", exc, task_id=task_id, phase="product_create")
        raise

    node = created["product"]
    product_id = node["id"]

    # productCreate 已成功，但变体写入可能失败。此时商品会以「1 个 0.00 默认变体」
    # 的残骸留在店里，而调用方只看到抛错。必须自清理，否则批量跑会积累孤儿商品。
    try:
        variants_written = _write_variants(product_id, payload)
    except Exception as exc:
        # 失败必须落账。此前只在成功路径 log，导致 89 行账本里 0 条失败——
        # 控制台显示"没失败过"，实际跑挂过（2 条 _discard_orphan 就是证据）。
        log_failure("create_draft_product", exc, task_id=task_id,
                    product_id=product_id, phase="write_variants")
        _discard_orphan(product_id)
        raise

    return _finish(product_id, node, variants_written, started, task_id)


def _write_variants(product_id: str, payload: DraftProductInput) -> int:
    """把价格/SKU 写入商品。ProductCreateInput 没有 variants 字段，productCreate
    只会隐式创建一个价格为 0 的默认变体，所以这一步不能省。"""
    variants_written = 0
    if payload.variants:
        _assert_draft(product_id)  # 写变体前再确认一次目标仍是 DRAFT

        if len(payload.variants) > 1:
            bulk = [_variant_input(v, payload.product_options) for v in payload.variants]
            vdata = graphql(Q_ADD_VARIANTS, {"productId": product_id, "variants": bulk})
            vres = vdata["productVariantsBulkCreate"]
            raise_user_errors(vres, "productVariantsBulkCreate")
            variants_written = len(vres.get("productVariants") or [])
        else:
            # 单变体：改那一个隐式创建的默认变体，不新增
            default_variant = _default_variant_id(product_id)
            bulk = [_variant_input(payload.variants[0], payload.product_options)]
            if not payload.product_options:
                # 无选项商品只有 Default Title 变体，不能传 optionValues
                bulk[0].pop("optionValues", None)
            bulk[0]["id"] = default_variant
            udata = graphql(Q_UPDATE_VARIANTS, {"productId": product_id, "variants": bulk})
            ures = udata["productVariantsBulkUpdate"]
            raise_user_errors(ures, "productVariantsBulkUpdate")
            variants_written = len(ures.get("productVariants") or [])
    return variants_written


def _discard_orphan(product_id: str) -> None:
    """删除本次创建失败留下的孤儿商品。

    只有三种特征同时成立才删：单个变体、价格 0.00、无 SKU —— 即 productCreate
    的隐式默认变体从未被写入过。任何一项不符就保留并记录，交由人处理。
    """
    try:
        cur = get_product(product_id)
        vs = (cur.get("variants") or {}).get("nodes") or []
        is_orphan = (
            len(vs) == 1
            and vs[0].get("price") == "0.00"
            and not ((vs[0].get("inventoryItem") or {}).get("sku"))
        )
        if not is_orphan:
            log({"tool": "_discard_orphan", "ok": False, "reason": "not_orphan",
                 "product_id": product_id, "variant_count": len(vs)})
            return
        graphql(Q_DELETE, {"input": {"id": product_id}})
        log({"tool": "_discard_orphan", "ok": True, "product_id": product_id})
    except Exception as exc:  # 清理失败不能掩盖原始错误
        log({"tool": "_discard_orphan", "ok": False,
             "reason": "cleanup_failed", "product_id": product_id, "error": str(exc)[:200]})


def _finish(
    product_id: str,
    node: dict[str, Any],
    variants_written: int,
    started: float,
    task_id: str,
) -> dict[str, Any]:
    # 写后读回：把"误发布"从不可检测的越界变成可检测的违规
    readback = _assert_draft(product_id)

    log(
        {
            "tool": "create_draft_product",
            "ok": True,
            "task_id": task_id,
            "product_id": product_id,
            "status_readback": readback["status"],
            "variant_count": len(readback.get("variants", {}).get("nodes", [])),
            "variants_written": variants_written,
            "duration_ms": int((time.time() - started) * 1000),
        }
    )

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
    """把 Variant 转成 ProductVariantsBulkInput。

    注意：该 input 没有 sku 字段，SKU 属于 inventoryItem。
    """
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
        log(
            {
                "tool": "_assert_draft",
                "ok": False,
                "violation": "not_draft",
                "product_id": product_id,
                "status_readback": product.get("status"),
            }
        )
        raise RuntimeError(
            f"状态契约被破坏：{product_id} 的 status={product.get('status')}，期望 DRAFT。"
            "已停止运行并记录违规，请人工处理。"
        )
    return product
