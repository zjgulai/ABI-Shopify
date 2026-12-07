"""SEO 元数据审计。只判可确定性验证的项，不做关键词推荐。

与另两个 Agent 的分工：
- Listing：商品能不能被正确创建（DRAFT 契约、变体写入）
- Inspector：商品结构有没有问题（变体命名、SKU、图数、类型）
- seo：商品能不能被找到（title/meta/handle/alt/关键词布局）

刻意不做的事：不生成关键词建议、不评判文案好坏。那需要 LLM 与搜索量数据，
当前既没有数据源也无法验证对错，做了就是假建议。
"""

from __future__ import annotations

import re
from typing import Any

# 实践阈值，来源：Google SERP 标题截断约 580px（≈60 字符）、
# meta description 截断约 920px（≈155–160 字符）。这些是呈现约束，不是排名因素。
TITLE_SOFT_MAX = 60
META_MIN = 70
META_MAX = 160
HANDLE_SOFT_MAX = 75

# 冗余词：Shopify 汽车生成的 handle 里常见，对搜索无贡献
HANDLE_NOISE = {"the", "and", "for", "with", "of", "a", "an", "to", "in", "on"}


def _strip_html(h: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", h or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&[a-z]+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _tokens(s: str) -> set[str]:
    return {w for w in re.split(r"\W+", (s or "").lower()) if len(w) > 2}


def audit(product: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(sev: str, code: str, why: str, fix: str) -> None:
        out.append({"severity": sev, "code": code, "why": why, "fix": fix})

    title = (product.get("title") or "").strip()
    handle = (product.get("handle") or "").strip()
    seo = product.get("seo") or {}
    seo_title = (seo.get("title") or "").strip()
    seo_desc = (seo.get("description") or "").strip()
    desc_text = _strip_html(product.get("descriptionHtml") or "")
    tags = product.get("tags") or []
    media = ((product.get("media") or {}).get("nodes")) or []

    # --- 1. seo.title 缺失：SERP 会退回用商品标题，可能被截断 ---
    if not seo_title:
        if len(title) > TITLE_SOFT_MAX:
            add("medium", "seo_title_missing_long_title",
                f"seo.title 为空且商品标题 {len(title)} 字符，SERP 会截断显示",
                f"填 seo.title（{TITLE_SOFT_MAX} 字符内），把核心词放前 40 字符")
        else:
            add("low", "seo_title_missing",
                "seo.title 为空，SERP 退回商品标题（本次长度可接受，但失去定制空间）",
                "可选：填 seo.title 强化主关键词")

    # --- 2. seo.title 自身过长 ---
    if seo_title and len(seo_title) > TITLE_SOFT_MAX:
        add("medium", "seo_title_too_long",
            f"seo.title {len(seo_title)} 字符，超出 SERP 常见截断长度 {TITLE_SOFT_MAX}",
            "精简到 60 字符内，核心词前置")

    # --- 3. seo.description 缺失 ---
    if not seo_desc:
        # 描述首段能否顶替
        fallback = desc_text[:META_MAX]
        if len(fallback) < META_MIN:
            add("high", "seo_desc_missing_short_body",
                f"seo.description 为空，且正文只有 {len(desc_text)} 字符，"
                "无法自动生成有意义的 meta description",
                "填 seo.description（70–160 字符），含核心卖点与使用场景")
        else:
            add("medium", "seo_desc_missing",
                "seo.description 为空，搜索引擎会截取正文首段（内容不受控）",
                "填 seo.description（70–160 字符）")

    # --- 4. seo.description 长度异常 ---
    if seo_desc:
        if len(seo_desc) > META_MAX:
            add("low", "seo_desc_too_long",
                f"seo.description {len(seo_desc)} 字符，超出 {META_MAX} 会被截断",
                "精简到 160 字符内，把行动引导放前面")
        elif len(seo_desc) < META_MIN:
            add("low", "seo_desc_too_short",
                f"seo.description 仅 {len(seo_desc)} 字符，未充分利用 SERP 展示空间",
                f"扩写到 {META_MIN}–{META_MAX} 字符")

    # --- 5. handle 过长或含大量冗余词 ---
    if handle:
        words = [w for w in handle.split("-") if w]
        noise = [w for w in words if w in HANDLE_NOISE]
        if len(handle) > HANDLE_SOFT_MAX:
            add("medium", "handle_too_long",
                f"handle {len(handle)} 字符（{len(words)} 段），过长且难分享",
                "精简到 75 字符内，保留品类词与核心规格词")
        if len(noise) >= 3:
            add("low", "handle_noise_words",
                f"handle 含 {len(noise)} 个虚词（{noise[:4]}），对搜索无贡献",
                "去掉虚词，只留名词与规格")

    # --- 6. 标题与 handle 不一致：说明改过标题没改 URL ---
    if title and handle:
        t_tok, h_tok = _tokens(title), _tokens(handle.replace("-", " "))
        if t_tok and h_tok:
            overlap = len(t_tok & h_tok) / max(1, min(len(t_tok), len(h_tok)))
            if overlap < 0.3:
                add("medium", "title_handle_mismatch",
                    f"标题与 handle 关键词重叠仅 {overlap:.0%}，URL 与页面主题脱节",
                    "重设 handle 使其包含标题主词；改 handle 会产生 301，"
                    "上线后修改需评估外链影响")

    # --- 7. 图片 alt 缺失 ---
    images = [m for m in media if m.get("mediaContentType") == "IMAGE"]
    if images:
        # 当前查询没取 alt，只能提示检查
        add("low", "alt_unverified",
            f"{len(images)} 张图片的 alt 文本未在本次审计中获取",
            "确认每张图有描述性 alt（含品类词），图片搜索流量入口")

    # --- 8. 关键词堆砌：某个词在标题出现 2 次以上 ---
    if title:
        words = [w for w in re.split(r"\W+", title.lower()) if len(w) > 3]
        dup = {w for w in words if words.count(w) > 1}
        if dup:
            add("medium", "title_keyword_stuffing",
                f"标题重复词：{sorted(dup)}，可能被判过度优化且降低可读性",
                "每个关键词在标题只出现一次")

    # --- 9. 标签与标题关键词完全无交集 ---
    if tags and title:
        tag_tok = set()
        for t in tags:
            tag_tok |= _tokens(t)
        if tag_tok and not (tag_tok & _tokens(title)):
            add("low", "tags_title_disjoint",
                "标签与标题没有任何共同关键词，站内筛选与搜索意图不一致",
                "标签应覆盖标题未包含的长尾词，形成互补而非无关")

    return out


def score(issues: list[dict[str, Any]]) -> int:
    penalty = {"high": 25, "medium": 10, "low": 3}
    return max(0, 100 - sum(penalty.get(i["severity"], 5) for i in issues))
