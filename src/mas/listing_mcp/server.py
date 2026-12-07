"""Shopify Listing Agent 的窄 MCP server —— 仅包装 mas.core，不含业务逻辑。

设计约束（不可放松）：
- 只有 3 个工具：create_draft_product / get_product / list_products。
- create_draft_product 的输入 schema 里不存在 status 字段，DRAFT 在 core/draft.py 硬编码。
  模型无法表达"发布"，因此发布不是被禁止，而是不可表达。
- 没有 update / delete / graphql 透传。动作空间由这里固定。

本层不含 Shopify 凭据读写逻辑：那部分在 mas.core，review 进程也复用同一份实现。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

# 允许 `python src/mas/listing_mcp/server.py` 直接运行（MCP 宿主按文件路径启动）
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from mas.core import config, draft, shopify  # noqa: E402
from mas.core.models import DraftProductInput  # noqa: E402

mcp = FastMCP("shopify-listing")


@mcp.tool()
def create_draft_product(payload: DraftProductInput) -> dict[str, Any]:
    """创建 Shopify 商品，状态强制为 DRAFT。本工具无法发布商品。

    返回 product_id、handle、读回状态、变体数量。若读回状态不是 DRAFT，
    会抛错并记录违规，不再继续。
    """
    return draft.create_draft(payload)


@mcp.tool()
def get_product(product_id: str) -> dict[str, Any]:
    """按 GID 读取商品当前状态、变体与媒体数量。用于写后校验与审批卡渲染。"""
    return shopify.get_product(product_id)


@mcp.tool()
def list_products(query: str = "", first: int = 20) -> dict[str, Any]:
    """按 Shopify 搜索语法列出商品，用于建前查重。只返回 id/标题/handle/状态。"""
    return shopify.list_products(query, first)


def main() -> None:
    config.load_env()
    try:
        config.config()
    except RuntimeError as exc:
        print(f"[shopify-listing] 启动失败: {exc}", file=sys.stderr)
        raise SystemExit(2)
    mcp.run()


if __name__ == "__main__":
    main()
