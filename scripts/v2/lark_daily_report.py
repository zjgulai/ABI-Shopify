#!/usr/bin/env python3
"""ABI-Shopify OS v2 飞书日报写入 CLI（委托至 connectors.lark_ops，零 PYTHONPATH 亦可运行）。"""

from __future__ import annotations

import sys
import urllib.error
import urllib.request
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _extra_path in (
    _REPO_ROOT / "packages" / "operators",
    _REPO_ROOT / "packages" / "connectors",
    _REPO_ROOT,
):
    if str(_extra_path) not in sys.path:
        sys.path.insert(0, str(_extra_path))

from connectors import lark_ops as _lark_ops  # noqa: E402
from connectors.lark_ops import (  # noqa: E402
    API,
    CHUNK,
    CRED_PATH,
    DOC_ID,
    DOC_NAME,
    FIELDS,
    SECTIONS,
    TYPE_KEY,
    WEEKDAY,
    UserError,
    api,
    block_text,
    build_section,
    check_secrets,
    fetch_blocks,
    get_token,
    load_cred,
    parse_days,
    parse_report,
    plan_ops,
    selftest,
    split_page,
    text_blocks,
)


def delete_range(token: str, page_id: str, start: int, end: int) -> None:
    _lark_ops.delete_range(token, page_id, start, end, doc_id=DOC_ID, api_fn=api)


def insert_blocks(token: str, page_id: str, blocks: list[dict], index: int) -> None:
    _lark_ops.insert_blocks(token, page_id, blocks, index, doc_id=DOC_ID, api_fn=api)


def verify_day(token: str, date_h2: str, fields: dict[str, str]) -> list[str]:
    return _lark_ops.verify_day(
        token,
        date_h2,
        fields,
        doc_id=DOC_ID,
        fetch_blocks_fn=fetch_blocks,
    )


def main(argv: list[str] | None = None) -> int:
    return _lark_ops.daily_report_main(
        argv,
        load_cred_fn=load_cred,
        api_fn=api,
        fetch_blocks_fn=fetch_blocks,
        doc_id=DOC_ID,
        doc_name=DOC_NAME,
    )


if __name__ == "__main__":
    sys.exit(main())
