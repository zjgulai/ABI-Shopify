"""SEO 元数据审计 Agent 运行时。只读，无写操作。"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
# 账本默认 agent 是 listing；不显式设置会让只读 Agent 的运行被误归因。
os.environ["MAS_AGENT_ID"] = "seo"

from mas.core import config as cfg  # noqa: E402
from mas.core import shopify  # noqa: E402
from mas.core.ledger import log, log_failure  # noqa: E402
from mas.seo.checks import audit, score  # noqa: E402

Q_SEO = """
query SeoAudit($first: Int!) {
  products(first: $first) {
    nodes {
      id title handle status
      seo { title description }
      descriptionHtml
      tags
      media(first: 20) { nodes { id mediaContentType
        ... on MediaImage { image { altText } } } }
    }
  }
}
"""


def fetch(first: int = 250) -> list[dict[str, Any]]:
    data = shopify.graphql(Q_SEO, {"first": min(first, 250)})
    nodes = (data.get("products") or {}).get("nodes") or []
    # 把 alt 拍平进 media.nodes[].alt，简化 checks 的读取
    for p in nodes:
        for m in ((p.get("media") or {}).get("nodes") or []):
            img = m.get("image") or {}
            m["alt"] = img.get("altText") or ""
    return nodes


def run(first: int = 250) -> dict[str, Any]:
    started = time.time()
    products = fetch(first)

    report = []
    for p in products:
        issues = audit(p)
        report.append({
            "product_id": p["id"],
            "title": p["title"],
            "handle": p.get("handle"),
            "status": p.get("status"),
            "score": score(issues),
            "issues": issues,
        })
    report.sort(key=lambda r: r["score"])

    by_sev: dict[str, int] = {}
    by_code: dict[str, int] = {}
    for r in report:
        for i in r["issues"]:
            by_sev[i["severity"]] = by_sev.get(i["severity"], 0) + 1
            by_code[i["code"]] = by_code.get(i["code"], 0) + 1

    result = {
        "audited": len(report),
        "by_severity": by_sev,
        "by_code": by_code,
        "avg_score": round(sum(r["score"] for r in report) / len(report), 1) if report else 0,
        "worst": [r for r in report if r["issues"]][:5],
        "report": report,
        "duration_ms": int((time.time() - started) * 1000),
    }

    log({
        "tool": "seo_audit",
        "ok": True,
        "audited": len(report),
        "by_severity": by_sev,
        "duration_ms": result["duration_ms"],
    })
    return result


def main() -> None:
    cfg.load_env()
    try:
        out = run()
    except Exception as exc:
        # 只读 Agent 也一样：失败不落账，控制台就会显示"从没失败过"
        log_failure('seo_audit', exc)
        raise
    print(json.dumps({k: v for k, v in out.items() if k != "report"},
                     ensure_ascii=False, indent=2))
    dest = Path(os.environ.get("MAS_SEO_OUT", "/tmp/mas_seo.json"))
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n完整报告: {dest}")


if __name__ == "__main__":
    main()
