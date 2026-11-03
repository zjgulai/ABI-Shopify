#!/usr/bin/env python3
"""一次性修正 6 个商品的合规宣称。默认 dry-run，不写库。

规则：
- 每条替换都是原始 HTML 上的逐字字面量，且必须恰好命中 1 次。
  0 次或 >1 次都中止整个运行（文案已被改过，不能盲替）。
- 同一商品的多条替换在同一个字符串上链式累加，不重新从原文计算。
- 写入前跑全部商品的改后 precheck，任一仍被阻断就整体拒绝写入。

用法：
  python3 drafts/scripts/claim-rewrite-20261031.py            # dry-run
  python3 drafts/scripts/claim-rewrite-20261031.py --apply    # 真写
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mas.core import config, shopify  # noqa: E402
from mas.review import precheck  # noqa: E402

SOCK_MED = "aibobo-momcozy-womens-medical-compression-socks-20-30mmhg-knee-high-support"
KIT = "aibobo-breastfeeding-essentials-postpartum-kit-73pieces"
MASSAGER = "aibobo-momcozy-3-in-1-kneading-lactation-massager"
CHAIR = "aibobo-momcozy-dinerpal-high-chair"
CHAIR_CUSHION = "aibobo-momcozy-dinerpal-high-chair-and-soft-cushion"
V3 = "aibobo-v3-double-electric-breast-pump"

# (handle, 旧字面量, 新字面量)
REWRITES: list[tuple[str, str, str]] = [
    (V3,
     '<span class="text-only">HOSPITAL-STRENGTH DUAL-MOTOR POWER</span>',
     '<span class="text-only">DUAL-MOTOR POWER</span>'),

    # 血循环 / 缓解腿部疲劳是生理结果宣称，非器械定位下不能提。300 mmHg 物理参数保留。
    (SOCK_MED,
     "Effective 20–30 mmHg Graduated Compression: Graduated compression from ankle to calf helps improve blood circulation, reduce leg fatigue, and keep our legs feeling energized during long hours of standing, sitting, travel, or work.",
     "20–30 mmHg Graduated Compression: Graduated compression from ankle to calf, designed for long hours of standing, sitting, travel, or work."),

    # 症状名 + 缓解动词落在非器械配件上 → 按 drug 处理。
    (KIT,
     "<strong>Comfort Relief for Breast &amp; Nipple: </strong>Ultra-thin Nursing Pads help lactation overflowing; Hot &amp; Cold Breast Pads help relieve engorgement and clogged ducts; Cooling nipple cream provides soothing relief for sore, cracked nipples.",
     "<strong>Everyday Breast &amp; Nipple Care: </strong>Ultra-thin Nursing Pads for everyday leak protection; Hot &amp; Cold Breast Pads switch between warm and cool therapy between feedings; Cooling nipple cream for daily nipple care."),

    # dislodge / relieve 都是治疗意图动词。
    (MASSAGER,
     "<strong>Deeply Relieve Blockage</strong>: Referring to the international professional massage method, the Momcozy lactation massager uses 3 powerful rolling massage balls that mimic real hands with circular motions to effectively relieve clogged ducts during pumping or breastfeeding—a true game changer for nursing moms",
     "<strong>Deep Kneading Massage</strong>: Referring to the international professional massage method, the Momcozy lactation massager uses 3 powerful rolling massage balls that mimic real hands with circular motions during pumping or breastfeeding"),
    (MASSAGER,
     "from which you can always find the gentlest and most effective mode to dislodge the clogged ducts, help with the engorgement and speed up the letdown process.",
     "from which you can always find the gentlest and most effective mode for your comfort."),
    (MASSAGER,
     "which also helps loosen stubborn ducts and relieve engorgement.",
     "for a more comfortable massage."),

    # 不存在 FDA-approved plastic。食品接触材料是 21 CFR 174-178 的法规符合性，不是"批准"。
    (CHAIR,
     "and FDA-approved plastic to protect baby's health and for your peace of mind.",
     "and food-grade plastic."),
    (CHAIR_CUSHION,
     "and FDA-approved plastic to protect baby's health and for your peace of mind.",
     "and food-grade plastic."),
]

# 2026-10-31 决定：袜子三处（FDA-Registered 首句 / medical 尾句 / 标题）先不动。
# 血循环那句属于同一商品，一并跳过，避免"删了生理结果仍自称注册器械"的半改状态。
SKIP_HANDLES = {SOCK_MED}

# 只提示，不自动改。每一条都需要你带事实依据决定。
MANUAL_DECISIONS = [
    (SOCK_MED,
     "\u4e09\u5904\u5f52\u4e3a\u540c\u4e00\u4e2a\u51b3\u7b56\uff1a\u63cf\u8ff0\u9996\u53e5 `FDA-Registered Class I Medical Device`\u3001"
     "\u63cf\u8ff0\u5c3e\u53e5 `medical compression socks`\u3001\u6807\u9898 `Momcozy Medical Socks`\u3002",
     "\u89c4\u5219\u5907\u6ce8\u660e\u5199\u300c\u82e5\u5546\u54c1\u672c\u8eab\u662f\u5408\u6cd5 Class I \u8c41\u514d\u5668\u68b0\uff08\u5982\u533b\u7528\u5f39\u529b\u889c\uff09\uff0c\u8be5\u8868\u8ff0\u53ef\u6210\u7acb\u300d\uff0c"
     "\u6240\u4ee5\u53ea\u80fd\u7531\u4f60\u5e26\u4e8b\u5b9e\u51b3\u5b9a\uff1a\u662f\u5426\u6709 FDA \u4f01\u4e1a\u6ce8\u518c + \u5668\u68b0\u5217\u540d\uff1b"
     "\u662f\u5426\u786e\u5c5e 21 CFR 890.5360 Class I \u8c41\u514d\uff0820-30mmHg \u8d85\u8fc7\u8c41\u514d\u4e0a\u9650\uff0c\u5927\u6982\u7387\u4e0d\u662f\uff09\u3002"
     "\u4e09\u5904\u5fc5\u987b\u4e00\u8d77\u6539\u6216\u4e00\u8d77\u4e0d\u6539\uff0c\u5426\u5219\u6587\u6848\u81ea\u76f8\u77db\u76fe\u3002"),
]

Q_FETCH = """
query($q: String!) {
  products(first: 20, query: $q) {
    nodes {
      id title handle status descriptionHtml productType vendor tags
      seo { title description }
      options { name values }
      variants(first: 250) { nodes { title price compareAtPrice inventoryItem { sku }
                                    selectedOptions { name value } } }
      media(first: 250) { nodes { id mediaContentType } }
    }
  }
}
"""

Q_READBACK = """
query($id: ID!) {
  product(id: $id) {
    id handle status descriptionHtml
  }
}
"""

M_UPDATE = """
mutation($product: ProductUpdateInput!) {
  productUpdate(product: $product) {
    product { id handle status descriptionHtml }
    userErrors { field message }
  }
}
"""


def plain(h: str) -> str:
    t = re.sub(r"<[^>]+>", " ", h or "")
    for a, b in (("&amp;", "&"), ("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def blocks(product: dict) -> list[dict]:
    return [f for f in precheck.run(product)["findings"] if f["level"] == "block"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()

    config.load_env()
    handles = sorted({r[0] for r in REWRITES if args.only in r[0] and r[0] not in SKIP_HANDLES})
    q = " OR ".join(f"handle:{h}" for h in handles)
    found = {p["handle"]: p for p in shopify.graphql(Q_FETCH, {"q": q})["products"]["nodes"]}
    missing = [h for h in handles if h not in found]
    if missing:
        print(f"❌ 取不到商品：{missing}")
        return 2

    # 阶段 1：链式累加，算出每个商品的最终 HTML。任一命中次数不对就整体中止。
    final: dict[str, dict] = {}
    for handle in handles:
        p = found[handle]
        html = p["descriptionHtml"] or ""
        for h, old, new in REWRITES:
            if h != handle:
                continue
            n = html.count(old)
            if n == 0 and new in html:
                continue  # 上一轮已写入
            if n != 1:
                print(f"❌ 中止：{handle}\n   期望命中 1 次，实际 {n} 次\n   片段：{old[:100]}…")
                return 2
            html = html.replace(old, new)
        final[handle] = {"product": p, "html": html}

    # 阶段 2：改前 / 改后 precheck 对比
    print("=" * 78)
    print("APPLY 模式（会写库）" if args.apply else "DRY-RUN（不写库）")
    print("=" * 78)

    survivors: list[str] = []
    bad = False
    for handle, item in final.items():
        p, new = item["product"], item["html"]
        before = len(blocks(p))
        after_f = blocks({**p, "descriptionHtml": new})
        if after_f:
            bad = True
            survivors.append(handle)

        print(f"\n### {p['title']}")
        print(f"    {handle}")
        print(f"    阻断：{before} → {len(after_f)}")
        for f in after_f:
            print(f"      ⚠️ [{f.get('field')}] {f.get('why')}")

        for line in difflib.unified_diff(
            [s.strip() for s in plain(p["descriptionHtml"]).split(". ")],
            [s.strip() for s in plain(new).split(". ")],
            lineterm="", n=0,
        ):
            if line.startswith(("---", "+++", "@@")):
                continue
            print(f"    {line[:160]}")

    print("\n" + "=" * 78)
    print(f"{len(REWRITES)} 处改写 / {len(final)} 个商品")

    if SKIP_HANDLES:
        print(f"\n跳过（未改动）：{sorted(SKIP_HANDLES)}")

    if not args.apply:
        if survivors:
            print(f"\n⚠️ 改后仍有阻断：{survivors}")
        print("\n未写库。加 --apply 执行。")
        return 0

    if bad:
        print(f"\n❌ 改后仍有阻断，拒绝写入：{survivors}")
        return 2

    print("\n写入…")
    for handle, item in final.items():
        p = item["product"]
        data = shopify.graphql(M_UPDATE, {"product": {"id": p["id"], "descriptionHtml": item["html"]}})
        shopify.raise_user_errors(data["productUpdate"], "productUpdate")
        # 不信任 productUpdate 的响应，另起一次查询
        back = shopify.graphql(Q_READBACK, {"id": p["id"]})["product"]
        left = blocks({**p, "descriptionHtml": back["descriptionHtml"]})
        print(f"  {'✅' if not left else '⚠️'} {handle} status={back['status']} 残留阻断={len(left)}")
        bad = bad or bool(left)

    print("\n完成。" if not bad else "\n存在残留阻断。")
    return 0 if not bad else 2


if __name__ == "__main__":
    raise SystemExit(main())
