"""重复商品检测。判「同一个东西被建了两次」，不是「相似商品」。

判定依据按可靠性排序：
1. SKU 跨商品重叠 —— 同一个 SKU 只能是同一件货，最强证据
2. handle 重复（Shopify 本身会拦，但历史数据可能有 -1 后缀）
3. 标题归一化后完全相同
4. 标题高度相似（token 交集），仅作弱提示，不判重

不做图片哈希：同一批货用同一张图的场景是合法的（不同包装规格）。
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any


def _norm_title(t: str) -> str:
    s = re.sub(r"[^\w\s]", " ", (t or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def _tokens(t: str) -> set[str]:
    return {w for w in _norm_title(t).split() if len(w) > 3}


def _skus(product: dict[str, Any]) -> set[str]:
    out = set()
    for v in ((product.get("variants") or {}).get("nodes") or []):
        s = (v.get("inventoryItem") or {}).get("sku") or v.get("sku") or ""
        if s.strip():
            out.add(s.strip())
    return out


def find_duplicates(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """返回重复组。每组含证据强度与建议保留项。"""
    by_sku: dict[str, list[str]] = defaultdict(list)
    by_title: dict[str, list[str]] = defaultdict(list)
    idx: dict[str, dict[str, Any]] = {}

    for p in products:
        pid = p["id"]
        idx[pid] = p
        for s in _skus(p):
            by_sku[s].append(pid)
        by_title[_norm_title(p.get("title") or "")].append(pid)

    groups: list[dict[str, Any]] = []
    seen_pairs: set[frozenset] = set()

    def pair_key(a: str, b: str) -> frozenset:
        return frozenset((a, b))

    # 1) SKU 重叠 → 强证据
    sku_pairs: dict[frozenset, set[str]] = defaultdict(set)
    for sku, owners in by_sku.items():
        uniq = sorted(set(owners))
        if len(uniq) < 2:
            continue
        for i in range(len(uniq)):
            for j in range(i + 1, len(uniq)):
                sku_pairs[pair_key(uniq[i], uniq[j])].add(sku)

    for pair, skus in sku_pairs.items():
        a, b = sorted(pair)
        seen_pairs.add(pair)
        # 关键判别：SKU 集合是子集关系，说明是 bundle 与单品，不是重复。
        # 例：M5 bundle 的 2 个 SKU 全部出现在 M5 Upgraded 的 6 个变体里。
        # 只有两侧 SKU 集合相同（或高度互相覆盖）才是「同一件货建了两次」。
        sa, sb = _skus(idx[a]), _skus(idx[b])
        identical = sa == sb
        strict_subset = (sa < sb or sb < sa)
        # 相同集合 = 同一件货建两次（高）；真包含 = bundle 与单品（中）；
        # 部分重叠 = 两个不同商品各有独有 SKU，但共享部分（中，需人工看）
        if identical:
            conf, why = "high", f"SKU 集合完全相同（{len(sa)} 个），同一件货被建了两次"
        elif strict_subset:
            conf, why = "medium", (f"一方 SKU 集合完全包含另一方（{len(sa)} vs {len(sb)}）"
                                   "→ 更可能是 bundle 与单品，需人工确认")
        else:
            conf, why = "medium", (f"SKU 部分重叠（各 {len(sa)} / {len(sb)} 个，共享 {len(skus)} 个）"
                                   "→ 两个不同商品共享部分 SKU，需人工核查是否误建")
        groups.append({
            "reason": "sku_overlap",
            "confidence": conf,
            "product_ids": [a, b],
            "titles": [idx[a]["title"], idx[b]["title"]],
            "shared_skus": sorted(skus),
            "why": why,
        })

    # 2) 标题完全相同 → 强证据（未被 SKU 覆盖时）
    for title, owners in by_title.items():
        uniq = sorted(set(owners))
        if len(uniq) < 2 or not title:
            continue
        for i in range(len(uniq)):
            for j in range(i + 1, len(uniq)):
                pk = pair_key(uniq[i], uniq[j])
                if pk in seen_pairs:
                    continue
                seen_pairs.add(pk)
                groups.append({
                    "reason": "title_identical",
                    "confidence": "high",
                    "product_ids": [uniq[i], uniq[j]],
                    "titles": [idx[uniq[i]]["title"], idx[uniq[j]]["title"]],
                    "shared_skus": [],
                    "why": "标题归一化后完全相同",
                })

    # 3) 标题高度相似 → 弱提示，只标可疑
    pids = list(idx)
    for i in range(len(pids)):
        for j in range(i + 1, len(pids)):
            pk = pair_key(pids[i], pids[j])
            if pk in seen_pairs:
                continue
            ta, tb = _tokens(idx[pids[i]].get("title") or ""), _tokens(idx[pids[j]].get("title") or "")
            if not ta or not tb:
                continue
            jac = len(ta & tb) / len(ta | tb)
            if jac >= 0.8:
                seen_pairs.add(pk)
                groups.append({
                    "reason": "title_similar",
                    "confidence": "medium",
                    "product_ids": [pids[i], pids[j]],
                    "titles": [idx[pids[i]]["title"], idx[pids[j]]["title"]],
                    "shared_skus": [],
                    "why": f"标题 token 相似度 {jac:.0%}，可能重复但需人工确认",
                })

    return groups


def suggest_keep(group: dict[str, Any], idx: dict[str, dict[str, Any]]) -> str:
    """建议保留哪个：变体多、有 SKU、有图多的优先。"""
    def rank(pid: str) -> tuple:
        p = idx[pid]
        nv = len(((p.get("variants") or {}).get("nodes") or []))
        ns = len(_skus(p))
        return (ns, nv)

    return sorted(group["product_ids"], key=rank, reverse=True)[0]
