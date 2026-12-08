"""建站就绪度 Agent 运行时。只读，不改任何东西。"""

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
os.environ["MAS_AGENT_ID"] = "site_ready"

from mas.core import config as cfg  # noqa: E402
from mas.core import shopify  # noqa: E402
from mas.core.ledger import log, log_failure  # noqa: E402
from mas.site.checks import build_checks, score  # noqa: E402

Q_SHOP = """
{ shop { name contactEmail currencyCode ianaTimezone
    primaryDomain { host url sslEnabled } } }
"""
Q_COUNTS = """
{ draft: productsCount(query:"status:draft"){count}
  active: productsCount(query:"status:active"){count} }
"""
Q_COLLECTIONS = "{ collections(first:20){ nodes { id title handle } } }"

# 每个可选查询单独走，缺 scope 不能拖垮整体
Q_PAGES = "{ pages(first:20){ nodes { id title handle isPublished } } }"
Q_MENUS = "{ menus(first:20){ nodes { id handle title } } }"
Q_THEMES = "{ themes(first:20){ nodes { id name role } } }"
Q_POLICIES = "{ shop { shopPolicies { type title } } }"
Q_BLOGS = "{ blogs(first:10){ nodes { id title } } }"
Q_SHIPPING = "{ deliveryProfiles(first:10){ nodes { id name } } }"
Q_MARKETS = "{ markets(first:10){ nodes { id name enabled } } }"

OPTIONAL = {
    "pages": (Q_PAGES, "read_content"),
    "menus": (Q_MENUS, "read_online_store_navigation"),
    "themes": (Q_THEMES, "read_themes"),
    "policies": (Q_POLICIES, "read_legal_policies"),
    "blogs": (Q_BLOGS, "read_content"),
    "shipping": (Q_SHIPPING, "read_shipping"),
    "markets": (Q_MARKETS, "read_markets"),
}


def settings_path() -> Path:
    return Path(os.environ.get("MAS_SITE_SETTINGS", "/data/site_settings.json")).expanduser()


def load_settings() -> dict:
    p = settings_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def probe_optional() -> dict[str, dict[str, Any]]:
    """逐个探测可选查询。缺 scope 是正常状态，不是错误。"""
    out: dict[str, dict[str, Any]] = {}
    for key, (query, scope) in OPTIONAL.items():
        try:
            d = shopify.graphql(query, {})
            out[key] = {"available": True, "data": d, "scope": scope}
        except Exception as exc:
            msg = str(exc)
            missing = "Access denied" in msg or "ACCESS_DENIED" in msg
            out[key] = {"available": False, "missing_scope": scope if missing else None,
                        "error": msg[:200]}
    return out


def run() -> dict[str, Any]:
    started = time.time()

    shop = shopify.graphql(Q_SHOP, {})["shop"]
    counts_raw = shopify.graphql(Q_COUNTS, {})
    counts = {k: (v or {}).get("count", 0) for k, v in counts_raw.items()}
    collections = (shopify.graphql(Q_COLLECTIONS, {}).get("collections") or {}).get("nodes") or []

    probes = probe_optional()
    settings = load_settings()

    checks = build_checks(shop, counts, collections, settings)
    sc = score(checks)

    # 缺哪些 scope：从探测结果汇总，给用户一张能直接照做的清单
    need_scopes = sorted({
        p["missing_scope"] for p in probes.values()
        if not p["available"] and p.get("missing_scope")
    })

    result = {
        "shop": shop,
        "counts": counts,
        "collections_count": len(collections),
        "checks": checks,
        "score": sc,
        "missing_scopes": need_scopes,
        "probes": {k: {"available": v["available"], "error": v.get("error")}
                   for k, v in probes.items()},
        "duration_ms": int((time.time() - started) * 1000),
    }

    log({"tool": "site_readiness", "ok": True,
         "readiness_pct": sc["readiness_pct"],
         "blockers_pass": f"{sc['blockers_pass']}/{sc['blockers_total']}",
         "duration_ms": result["duration_ms"]})
    return result


def main() -> None:
    cfg.load_env()
    try:
        out = run()
    except Exception as exc:
        # 只读 Agent 也一样：失败不落账，控制台就会显示"从没失败过"
        log_failure('site_readiness', exc)
        raise
    brief = {k: v for k, v in out.items() if k != "checks"}
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    dest = shopify.report_path("MAS_SITE_OUT", "mas_site.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n完整报告: {dest}")


if __name__ == "__main__":
    main()
