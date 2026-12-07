"""商品质量审计规则。判语义与结构，不判合规（合规在 review/precheck.py）。

与 precheck 的分工：
- precheck：84 条正则，判「这个商品能不能进审批队列」（阻断/警告）
- inspector：结构审计，判「已建商品有没有质量问题」（多严重、怎么改）

不重叠：precheck 看是不是违规宣称，inspector 看变体命名、SKU 规律、
描述与变体数是否自相矛盾、图片够不够撑起这个价位的商品。
"""

from __future__ import annotations

import re
from typing import Any

# 严重度：high 会导致买家看到错信息；medium 影响转化；low 是整洁度
Severity = str  # "high" | "medium" | "low"


def _strip_html(h: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", h or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&[a-z]+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _is_placeholder(name: str) -> bool:
    return name.strip().lower() in {"default title", "title", "default"}


def audit(product: dict[str, Any], channel_prefix: str | None = "aibobo-") -> list[dict[str, Any]]:
    """对单个商品做结构审计，返回问题清单。

    channel_prefix: 渠道站 handle 前缀。主站传 None 关闭前缀检查与中文标签检查
    —— 这两条只对多站并用的渠道站成立，套在主站上是 100% 误报。
    """
    out: list[dict[str, Any]] = []
    title = (product.get("title") or "").strip()
    desc_raw = product.get("descriptionHtml") or ""
    desc = _strip_html(desc_raw)
    opts = product.get("options") or []
    vnodes = ((product.get("variants") or {}).get("nodes")) or []
    media = ((product.get("media") or {}).get("nodes")) or []
    tags = product.get("tags") or []
    handle = product.get("handle") or ""

    def add(sev: Severity, code: str, why: str, fix: str) -> None:
        out.append({"severity": sev, "code": code, "why": why, "fix": fix})

    # --- 变体命名：Default Title 说明这个商品根本没建变体结构 ---
    if any(_is_placeholder(o.get("name", "")) for o in opts):
        add("medium", "variant_placeholder",
            "选项名是占位符 Default Title，商品只有单一变体，没建立真正的规格结构",
            "若商品有多规格（尺码/颜色/容量），补 productOptions 与对应变体；"
            "若确实单规格，可保留但建议改名为实际属性（如 Style）")

    # --- 变体价格全部相同且商品有多变体：可能漏设规格差价 ---
    prices = {v.get("price") for v in vnodes if v.get("price")}
    if len(vnodes) > 1 and len(prices) == 1:
        price = next(iter(prices))
        add("low", "flat_price",
            f"{len(vnodes)} 个变体价格完全相同（{price}），若规格间应有差价则漏设",
            "确认各规格是否同价；纸尿裤尺码、吸奶器配件数量通常不同价")

    # --- SKU 缺失或重复 ---
    skus = [(v.get("inventoryItem") or {}).get("sku") or "" for v in vnodes]
    missing = sum(1 for s in skus if not s)
    if missing:
        add("medium", "sku_missing",
            f"{missing}/{len(skus)} 个变体没有 SKU，影响库存对账与订单追踪",
            "补 SKU；建议沿用品牌编码规则（当前源数据多为 SO/BP/AS 前缀）")
    dup = {s for s in skus if s and skus.count(s) > 1}
    if dup:
        add("high", "sku_duplicate",
            f"SKU 重复：{sorted(dup)[:5]}，同一 SKU 会被库存系统视为一件货",
            "为每个变体分配唯一 SKU")

    # --- 划线价等于售价：不是错，但会误导买家 ---
    same_compare = 0
    for v in vnodes:
        p, c = v.get("price"), v.get("compareAtPrice")
        if p and c and p == c:
            same_compare += 1
    if same_compare == len(vnodes) and vnodes:
        add("low", "compare_at_equals_price",
            "所有变体的划线价等于售价，页面上会显示「无折扣」或干脆不显示",
            "要么设真实划线价，要么清空 compareAtPrice")

    # --- 图片数量 vs 变体数：多变体却只有极少图，买家选不了 ---
    n_img = sum(1 for m in media if m.get("mediaContentType") == "IMAGE")
    if len(vnodes) >= 4 and n_img < 4:
        add("medium", "images_vs_variants",
            f"{len(vnodes)} 个变体只有 {n_img} 张图，买家无法看到各规格差异",
            "为每个颜色/款式至少配一张主图")
    if n_img < 3:
        add("medium", "images_few",
            f"只有 {n_img} 张图，低于常见母婴品类最低要求",
            "补到 3 张以上，含主图、细节图、场景图")

    # --- 描述长度 vs 价位：高价商品描述过短 ---
    try:
        top_price = max(float(v.get("price") or 0) for v in vnodes) if vnodes else 0.0
    except (TypeError, ValueError):
        top_price = 0.0
    if top_price >= 100 and len(desc) < 400:
        add("high", "desc_thin_for_price",
            f"售价 ${top_price:.2f} 但描述仅 {len(desc)} 字符，高价商品缺支撑信息",
            "补规格、材质、适用场景、清洁保养、安全认证")

    # --- 标题与产品类型不一致 ---
    ptype = (product.get("productType") or "").strip()
    if ptype and ptype.lower() != "uncategorized":
        words = [w for w in re.split(r"\W+", ptype.lower()) if len(w) > 3]
        head = (title + " " + desc[:300]).lower()
        if words and not any(w in head for w in words):
            add("low", "type_title_mismatch",
                f"产品类型「{ptype}」的关键词未出现在标题或描述前段",
                "统一品类命名，便于站内筛选与集合规则")

    # --- 分类缺失 ---
    if not ptype or ptype.lower() == "uncategorized":
        add("medium", "type_missing",
            "没有产品类型，商品无法进入自动集合与筛选",
            "按品类补 productType")

    # --- 标签空或含非英文（英文站的筛选入口） ---
    # 中文标签只在英文渠道站算问题；主站后台标签本来就是中文运营口径。
    if not tags:
        add("medium", "tags_empty", "没有任何标签，站内筛选与集合规则失效",
            "补 3-5 个业务标签" if not channel_prefix else "补 3-5 个英文业务标签")
    elif channel_prefix:
        cn = [t for t in tags if re.search(r"[一-鿿]", t)]
        if cn:
            add("medium", "tags_chinese",
                f"{len(cn)} 个中文标签在英文站不可读：{cn[:3]}",
                "翻译为英文业务标签")

    # --- handle 缺渠道前缀：多站并用时会与主站撞 URL ---
    if channel_prefix and handle and not handle.startswith(channel_prefix):
        add("high", "handle_no_channel_prefix",
            f"handle「{handle[:40]}」没有渠道前缀，与主站同款商品 URL 冲突",
            f"加渠道前缀（{channel_prefix}）")

    # --- 描述里提到的配件数 vs 变体数（粗略：找 "N Pieces"/"N Pack"） ---
    if vnodes and len(vnodes) > 1:
        m = re.search(r"(\d+)\s*(?:pieces?|pcs?|pack|count|ct)\b", desc, re.I)
        if m:
            stated = int(m.group(1))
            if stated != len(vnodes) and abs(stated - len(vnodes)) > 1:
                add("low", "count_vs_variants",
                    f"描述写「{stated} 件/包」但实际有 {len(vnodes)} 个变体，买家会困惑",
                    "确认描述中的数量指的是变体数还是内容物件数，必要时澄清")

    return out


def score(issues: list[dict[str, Any]]) -> int:
    """0-100，越高越干净。high 扣 25，medium 扣 10，low 扣 3。"""
    penalty = {"high": 25, "medium": 10, "low": 3}
    return max(0, 100 - sum(penalty.get(i["severity"], 5) for i in issues))
