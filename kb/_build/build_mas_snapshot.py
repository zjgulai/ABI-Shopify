#!/usr/bin/env python3
"""把 MAS 运行数据抽成站点可读的静态快照。

为什么是快照而不是实时：
站点是 nginx 静态站，MAS 审批台只绑 127.0.0.1:8099。把 8099 暴露到公网
等于把没有应用层鉴权的审批台公开。快照让数据可见，同时不扩大攻击面。

运行位置：服务器（要能访问 127.0.0.1:8099）
  python3 build_mas_snapshot.py --out /opt/shopify-kb/current/data/mas_snapshot.json
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "http://127.0.0.1:8099"


def get(path: str) -> dict | None:
    try:
        with urllib.request.urlopen(f"{BASE}{path}", timeout=30) as r:
            return json.loads(r.read())
    except Exception as exc:  # 接口不存在或容器重启中，不编数据
        print(f"  ! {path}: {exc}", file=sys.stderr)
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    print("抓取 MAS 接口…")
    queue = get("/api/queue")
    agents = get("/api/agents")
    history = get("/api/history")
    audit = get("/api/audit")

    items = (queue or {}).get("items") or []

    # 商品卡只保留展示需要的字段，避免把 190KB 全量塞进页面
    products = []
    for it in items:
        pre = it.get("precheck") or {}
        blocks = [f for f in (pre.get("findings") or []) if f.get("level") == "block"]
        products.append({
            "id": it.get("id"),
            "title": it.get("title"),
            "handle": it.get("handle"),
            "vendor": it.get("vendor"),
            "type": it.get("product_type"),
            "tags": it.get("tags") or [],
            "variant_count": it.get("variant_count"),
            "price_min": it.get("price_min"),
            "price_max": it.get("price_max"),
            "image_count": it.get("image_count"),
            "thumb": ((it.get("images") or [{}])[0] or {}).get("url"),
            "decision": it.get("decision"),
            "decided_at": it.get("decided_at"),
            "note": it.get("note"),
            "precheck_ok": pre.get("ok"),
            "block_count": len(blocks),
            "block_matches": [f.get("match") for f in blocks if f.get("match")],
        })

    snap = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": f"{BASE} (只读快照，非实时)",
        "counts": {
            "products": len(products),
            "agents": len((agents or {}).get("agents") or []),
            "decisions": sum(1 for p in products if p.get("decision")),
            "blocked": sum(1 for p in products if p.get("block_count")),
        },
        "agents": (agents or {}).get("agents") or [],
        "products": products,
        "audit": None if not audit or not audit.get("ok") else {
            "audited": audit.get("audited"),
            "avg_score": audit.get("avg_score"),
            "by_severity": audit.get("by_severity"),
            "duration_ms": audit.get("duration_ms"),
        },
        "history": (history or {}).get("items") or [],
        "unavailable": [
            name for name, got in
            (("queue", queue), ("agents", agents), ("history", history), ("audit", audit))
            if got is None
        ],
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"写出 {out}  ({out.stat().st_size} 字节)")
    print(f"  商品 {snap['counts']['products']} | Agent {snap['counts']['agents']} "
          f"| 已决定 {snap['counts']['decisions']} | 被阻断 {snap['counts']['blocked']}")
    if snap["unavailable"]:
        print(f"  不可用接口: {snap['unavailable']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
