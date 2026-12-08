"""商品与 SKU 入库预览；只有 --apply 才写飞书，重跑须先对账。"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

SNAP = Path(__file__).resolve().parents[1] / "archive/snapshots/momcozy-catalog-20261105"
BATCH = 200


def call(args: list[str]) -> dict:
    proc = subprocess.run(["lark-cli", *args], capture_output=True, text=True)
    payload = json.loads(proc.stdout or "{}")
    if proc.returncode != 0 or not payload.get("ok"):
        raise SystemExit("飞书批次写入失败；请先对账，不要直接重试。")
    return payload


def push(base_token: str, table_id: str, rows: list[dict], label: str) -> None:
    for start in range(0, len(rows), BATCH):
        chunk = rows[start : start + BATCH]
        call([
            "base", "+record-batch-create",
            "--base-token", base_token, "--table-id", table_id, "--as", "user",
            "--json", json.dumps({"create_records": chunk}, ensure_ascii=False),
        ])
        print(f"{label}: {start + len(chunk)}/{len(rows)}", flush=True)


def load_products(snapshot_dir: Path) -> list[dict]:
    rows = json.loads((snapshot_dir / "products-stable.json").read_text())
    for r in rows:
        r["商品ID"] = str(r["商品ID"])
        r["标签"] = "、".join(r["标签"])
        r["描述正文"] = r["描述正文"] or ""
        for key in ("发布时间", "记录更新时间"):
            r[key] = datetime.fromisoformat(r[key]).strftime("%Y-%m-%d %H:%M")
    return rows


def load_variants(snapshot_dir: Path) -> list[dict]:
    rows = json.loads((snapshot_dir / "variants-stable.json").read_text())
    for r in rows:
        r["商品ID"] = str(r["商品ID"])
        r["变体ID"] = str(r["变体ID"])
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshot-dir", type=Path, default=SNAP)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--base-token")
    ap.add_argument("--product-table")
    ap.add_argument("--variant-table")
    ap.add_argument("--skip-products", type=int, default=0)
    ap.add_argument("--skip-variants", type=int, default=0)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--products-only", action="store_true")
    group.add_argument("--variants-only", action="store_true")
    a = ap.parse_args(argv)
    if a.skip_products < 0 or a.skip_variants < 0:
        ap.error("跳过条数不得为负数")
    if a.apply and (not a.base_token or (not a.variants_only and not a.product_table)
                    or (not a.products_only and not a.variant_table)):
        ap.error("--apply 必须显式指定 --base-token 和所选数据的目标表")

    batches = []
    try:
        if not a.variants_only:
            batches.append((a.product_table, load_products(a.snapshot_dir)[a.skip_products:], "商品"))
        if not a.products_only:
            batches.append((a.variant_table, load_variants(a.snapshot_dir)[a.skip_variants:], "SKU"))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit("快照缺失或字段无效；请用 --snapshot-dir 指定经核验的数据。") from exc
    for table, rows, label in batches:
        print(f"{'APPLY' if a.apply else 'DRY-RUN'} {label}: {len(rows)} 条")
    if not a.apply:
        print("未连接飞书；授权并对账后才可加 --apply。")
        return 0
    for table, rows, label in batches:
        push(a.base_token, table, rows, label)
    print("完成；本工具不去重，不可盲目重复执行。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
