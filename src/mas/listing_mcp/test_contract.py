"""契约测试：证明这个 MCP 在结构上无法发布商品。

不需要 token、不联网。任何一条断言失败，说明边界被改坏了。
运行：python3 src/mas/listing_mcp/test_contract.py
"""

import ast
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent  # src/
sys.path.insert(0, str(ROOT))

from mas.core.models import DraftProductInput  # noqa: E402
from mas.listing_mcp import server  # noqa: E402

ALLOWED_TOOLS = {"create_draft_product", "get_product", "list_products"}
FORBIDDEN_SUBSTRINGS = (
    "update", "delete", "publish", "activate", "archive",
    "graphql", "discount", "order", "customer", "inventory", "refund", "fulfillment",
)
CORE_DIR = ROOT / "mas" / "core"


def _tool_names() -> set[str]:
    tools = asyncio.run(server.mcp.list_tools())
    return {t.name for t in tools}


def test_tool_surface_is_exactly_three() -> None:
    names = _tool_names()
    assert names == ALLOWED_TOOLS, f"工具集被改动: {sorted(names)}"


def test_no_dangerous_tool_names() -> None:
    for name in _tool_names():
        for bad in FORBIDDEN_SUBSTRINGS:
            assert bad not in name.lower(), f"出现越界工具: {name}"


def test_input_model_has_no_status_field() -> None:
    fields = set(DraftProductInput.model_fields)
    assert "status" not in fields, "DraftProductInput 出现 status 字段：DRAFT 边界已被打破"
    assert not any("status" in f.lower() for f in fields), f"疑似状态字段: {fields}"


def test_create_schema_exposes_no_status_property() -> None:
    tools = asyncio.run(server.mcp.list_tools())
    create = next(t for t in tools if t.name == "create_draft_product")
    blob = str(create.inputSchema).lower()
    assert "status" not in blob, "create_draft_product 的 JSON schema 里出现了 status"


def test_status_is_hardcoded_draft() -> None:
    src = (CORE_DIR / "draft.py").read_text(encoding="utf-8")
    assert '"status": "DRAFT"' in src, "core/draft.py 找不到 DRAFT 硬编码，边界可能已被改成参数"
    assert 'status": payload' not in src, "status 似乎来自调用方输入"


def test_no_raw_graphql_tool() -> None:
    src = (ROOT / "mas" / "listing_mcp" / "server.py").read_text(encoding="utf-8")
    for bad in ("graphql_mutation", "raw_graphql", "execute_query"):
        assert bad not in src, f"MCP 层出现通用透传入口: {bad}"


def test_core_does_not_import_mcp() -> None:
    """core 必须可被 review 进程单独导入 —— 它不能依赖 mcp。

    review 只需读商品，不该为了读而安装 mcp，更不该在进程里带上 create/delete 代码。
    """
    for path in sorted(CORE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            for m in mods:
                assert not m.startswith("mcp"), f"{path.name} 导入了 mcp（{m}），review 无法独立于 MCP 运行"


def test_core_does_not_import_listing_mcp() -> None:
    """反方向也不行：core 不能反向依赖 MCP 层，否则分层是假的。"""
    for path in sorted(CORE_DIR.glob("*.py")):
        src = path.read_text(encoding="utf-8")
        assert "listing_mcp" not in src, f"{path.name} 反向依赖 listing_mcp"


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"PASS  {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL  {name}: {exc}")
    print(f"\n{'OK' if failed == 0 else f'{failed} FAILED'}")
    raise SystemExit(1 if failed else 0)
