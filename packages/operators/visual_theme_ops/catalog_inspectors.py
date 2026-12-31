"""只读商品质量、SEO 元数据与建站就绪度审计规则（从 v1 inspector/seo/site 无损吸收）。

分工边界：
- 商品质量审计（14 条分支）：结构、变体、SKU、价格、图片与描述匹配度，品牌中立默认 channel_prefix=None
- SEO 元数据审计（9 条确定性规则）：title/meta/handle/alt/关键词布局，不做无数据源的假关键词推荐
- 建站就绪度审计（17 项检查 × 5 种状态）：查不到 ≠ 通过，unknown_* 与 manual_required 永不从分母剔除
"""

from __future__ import annotations

import re
from typing import Any

# 严重度：high 会导致买家看到错信息；medium 影响转化；low 是整洁度
Severity = str  # "high" | "medium" | "low"

# Google SERP 呈现约束（非排名因素）
TITLE_SOFT_MAX = 60
META_MIN = 70
META_MAX = 160
HANDLE_SOFT_MAX = 75

# Shopify 自动生成 handle 里常见虚词，对搜索无贡献
HANDLE_NOISE: set[str] = {"the", "and", "for", "with", "of", "a", "an", "to", "in", "on"}

# 建站就绪度三级权重：上线阻塞 > 影响转化 > 后续优化
WEIGHT: dict[str, int] = {"blocker": 5, "conversion": 2, "polish": 1}


def _strip_html(html: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&[a-z]+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _is_placeholder(name: str) -> bool:
    return name.strip().lower() in {"default title", "title", "default"}


def _tokens(text: str) -> set[str]:
    return {w for w in re.split(r"\W+", (text or "").lower()) if len(w) > 2}


def audit_product_quality(
    product: dict[str, Any],
    channel_prefix: str | None = None,
) -> list[dict[str, Any]]:
    """对单个商品做结构质量审计（全部 14 条检查分支），返回问题清单。

    channel_prefix 默认 None（品牌中立，关闭渠道前缀与中文标签误报）；
    仅多站并用渠道站显式传入前缀（如 "channel-"）时启用对应检查。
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

    # 1. 变体命名：Default Title 说明商品未建立真正规格结构
    if any(_is_placeholder(o.get("name", "")) for o in opts):
        add(
            "medium",
            "variant_placeholder",
            "选项名是占位符 Default Title，商品只有单一变体，没建立真正的规格结构",
            "若商品有多规格（尺码/颜色/容量），补 productOptions 与对应变体；"
            "若确实单规格，可保留但建议改名为实际属性（如 Style）",
        )

    # 2. 多变体价格全部相同：可能漏设规格差价
    prices = {v.get("price") for v in vnodes if v.get("price")}
    if len(vnodes) > 1 and len(prices) == 1:
        price = next(iter(prices))
        add(
            "low",
            "flat_price",
            f"{len(vnodes)} 个变体价格完全相同（{price}），若规格间应有差价则漏设",
            "确认各规格是否同价；纸尿裤尺码、吸奶器配件数量通常不同价",
        )

    # 3 & 4. SKU 缺失或重复
    skus = [(v.get("inventoryItem") or {}).get("sku") or "" for v in vnodes]
    missing = sum(1 for s in skus if not s)
    if missing:
        add(
            "medium",
            "sku_missing",
            f"{missing}/{len(skus)} 个变体没有 SKU，影响库存对账与订单追踪",
            "补 SKU；建议沿用品牌编码规则（当前源数据多为 SO/BP/AS 前缀）",
        )
    dup = {s for s in skus if s and skus.count(s) > 1}
    if dup:
        add(
            "high",
            "sku_duplicate",
            f"SKU 重复：{sorted(dup)[:5]}，同一 SKU 会被库存系统视为一件货",
            "为每个变体分配唯一 SKU",
        )

    # 5. 所有变体划线价等于售价
    same_compare = 0
    for v in vnodes:
        p, c = v.get("price"), v.get("compareAtPrice")
        if p and c and p == c:
            same_compare += 1
    if same_compare == len(vnodes) and vnodes:
        add(
            "low",
            "compare_at_equals_price",
            "所有变体的划线价等于售价，页面上会显示「无折扣」或干脆不显示",
            "要么设真实划线价，要么清空 compareAtPrice",
        )

    # 6 & 7. 图片数量 vs 变体数 / 最低图片数
    n_img = sum(1 for m in media if m.get("mediaContentType") == "IMAGE")
    if len(vnodes) >= 4 and n_img < 4:
        add(
            "medium",
            "images_vs_variants",
            f"{len(vnodes)} 个变体只有 {n_img} 张图，买家无法看到各规格差异",
            "为每个颜色/款式至少配一张主图",
        )
    if n_img < 3:
        add(
            "medium",
            "images_few",
            f"只有 {n_img} 张图，低于常见母婴品类最低要求",
            "补到 3 张以上，含主图、细节图、场景图",
        )

    # 8. 高价商品描述过短
    try:
        top_price = max(float(v.get("price") or 0) for v in vnodes) if vnodes else 0.0
    except (TypeError, ValueError):
        top_price = 0.0
    if top_price >= 100 and len(desc) < 400:
        add(
            "high",
            "desc_thin_for_price",
            f"售价 ${top_price:.2f} 但描述仅 {len(desc)} 字符，高价商品缺支撑信息",
            "补规格、材质、适用场景、清洁保养、安全认证",
        )

    # 9. 标题与产品类型关键词不一致
    ptype = (product.get("productType") or "").strip()
    if ptype and ptype.lower() != "uncategorized":
        words = [w for w in re.split(r"\W+", ptype.lower()) if len(w) > 3]
        head = (title + " " + desc[:300]).lower()
        if words and not any(w in head for w in words):
            add(
                "low",
                "type_title_mismatch",
                f"产品类型「{ptype}」的关键词未出现在标题或描述前段",
                "统一品类命名，便于站内筛选与集合规则",
            )

    # 10. 分类缺失
    if not ptype or ptype.lower() == "uncategorized":
        add(
            "medium",
            "type_missing",
            "没有产品类型，商品无法进入自动集合与筛选",
            "按品类补 productType",
        )

    # 11 & 12. 标签空或渠道站中文标签
    if not tags:
        add(
            "medium",
            "tags_empty",
            "没有任何标签，站内筛选与集合规则失效",
            "补 3-5 个业务标签" if not channel_prefix else "补 3-5 个英文业务标签",
        )
    elif channel_prefix:
        cn = [t for t in tags if re.search(r"[\u4e00-\u9fff]", t)]
        if cn:
            add(
                "medium",
                "tags_chinese",
                f"{len(cn)} 个中文标签在英文站不可读：{cn[:3]}",
                "翻译为英文业务标签",
            )

    # 13. handle 缺渠道前缀
    if channel_prefix and handle and not handle.startswith(channel_prefix):
        add(
            "high",
            "handle_no_channel_prefix",
            f"handle「{handle[:40]}」没有渠道前缀，与主站同款商品 URL 冲突",
            f"加渠道前缀（{channel_prefix}）",
        )

    # 14. 描述配件数 vs 变体数
    if vnodes and len(vnodes) > 1:
        m = re.search(r"(\d+)\s*(?:pieces?|pcs?|pack|count|ct)\b", desc, re.I)
        if m:
            stated = int(m.group(1))
            if stated != len(vnodes) and abs(stated - len(vnodes)) > 1:
                add(
                    "low",
                    "count_vs_variants",
                    f"描述写「{stated} 件/包」但实际有 {len(vnodes)} 个变体，买家会困惑",
                    "确认描述中的数量指的是变体数还是内容物件数，必要时澄清",
                )

    return out


def score_quality_issues(issues: list[dict[str, Any]]) -> int:
    """0-100，越高越干净。high 扣 25，medium 扣 10，low 扣 3。"""
    penalty = {"high": 25, "medium": 10, "low": 3}
    return max(0, 100 - sum(penalty.get(i["severity"], 5) for i in issues))


def audit_product_seo(product: dict[str, Any]) -> list[dict[str, Any]]:
    """对单个商品做 9 条确定性 SEO 元数据审计。"""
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

    # 1. seo.title 缺失
    if not seo_title:
        if len(title) > TITLE_SOFT_MAX:
            add(
                "medium",
                "seo_title_missing_long_title",
                f"seo.title 为空且商品标题 {len(title)} 字符，SERP 会截断显示",
                f"填 seo.title（{TITLE_SOFT_MAX} 字符内），把核心词放前 40 字符",
            )
        else:
            add(
                "low",
                "seo_title_missing",
                "seo.title 为空，SERP 退回商品标题（本次长度可接受，但失去定制空间）",
                "可选：填 seo.title 强化主关键词",
            )

    # 2. seo.title 自身过长
    if seo_title and len(seo_title) > TITLE_SOFT_MAX:
        add(
            "medium",
            "seo_title_too_long",
            f"seo.title {len(seo_title)} 字符，超出 SERP 常见截断长度 {TITLE_SOFT_MAX}",
            "精简到 60 字符内，核心词前置",
        )

    # 3. seo.description 缺失
    if not seo_desc:
        fallback = desc_text[:META_MAX]
        if len(fallback) < META_MIN:
            add(
                "high",
                "seo_desc_missing_short_body",
                f"seo.description 为空，且正文只有 {len(desc_text)} 字符，"
                "无法自动生成有意义的 meta description",
                "填 seo.description（70–160 字符），含核心卖点与使用场景",
            )
        else:
            add(
                "medium",
                "seo_desc_missing",
                "seo.description 为空，搜索引擎会截取正文首段（内容不受控）",
                "填 seo.description（70–160 字符）",
            )

    # 4. seo.description 长度异常
    if seo_desc:
        if len(seo_desc) > META_MAX:
            add(
                "low",
                "seo_desc_too_long",
                f"seo.description {len(seo_desc)} 字符，超出 {META_MAX} 会被截断",
                "精简到 160 字符内，把行动引导放前面",
            )
        elif len(seo_desc) < META_MIN:
            add(
                "low",
                "seo_desc_too_short",
                f"seo.description 仅 {len(seo_desc)} 字符，未充分利用 SERP 展示空间",
                f"扩写到 {META_MIN}–{META_MAX} 字符",
            )

    # 5. handle 过长或含大量冗余词
    if handle:
        words = [w for w in handle.split("-") if w]
        noise = [w for w in words if w in HANDLE_NOISE]
        if len(handle) > HANDLE_SOFT_MAX:
            add(
                "medium",
                "handle_too_long",
                f"handle {len(handle)} 字符（{len(words)} 段），过长且难分享",
                "精简到 75 字符内，保留品类词与核心规格词",
            )
        if len(noise) >= 3:
            add(
                "low",
                "handle_noise_words",
                f"handle 含 {len(noise)} 个虚词（{noise[:4]}），对搜索无贡献",
                "去掉虚词，只留名词与规格",
            )

    # 6. 标题与 handle 不一致
    if title and handle:
        t_tok, h_tok = _tokens(title), _tokens(handle.replace("-", " "))
        if t_tok and h_tok:
            overlap = len(t_tok & h_tok) / max(1, min(len(t_tok), len(h_tok)))
            if overlap < 0.3:
                add(
                    "medium",
                    "title_handle_mismatch",
                    f"标题与 handle 关键词重叠仅 {overlap:.0%}，URL 与页面主题脱节",
                    "重设 handle 使其包含标题主词；改 handle 会产生 301，"
                    "上线后修改需评估外链影响",
                )

    # 7. 图片 alt 未校验提醒
    images = [m for m in media if m.get("mediaContentType") == "IMAGE"]
    if images:
        add(
            "low",
            "alt_unverified",
            f"{len(images)} 张图片的 alt 文本未在本次审计中获取",
            "确认每张图有描述性 alt（含品类词），图片搜索流量入口",
        )

    # 8. 标题关键词堆砌
    if title:
        words = [w for w in re.split(r"\W+", title.lower()) if len(w) > 3]
        dup = {w for w in words if words.count(w) > 1}
        if dup:
            add(
                "medium",
                "title_keyword_stuffing",
                f"标题重复词：{sorted(dup)}，可能被判过度优化且降低可读性",
                "每个关键词在标题只出现一次",
            )

    # 9. 标签与标题关键词完全无交集
    if tags and title:
        tag_tok: set[str] = set()
        for t in tags:
            tag_tok |= _tokens(t)
        if tag_tok and not (tag_tok & _tokens(title)):
            add(
                "low",
                "tags_title_disjoint",
                "标签与标题没有任何共同关键词，站内筛选与搜索意图不一致",
                "标签应覆盖标题未包含的长尾词，形成互补而非无关",
            )

    return out


def score_seo_issues(issues: list[dict[str, Any]]) -> int:
    """0-100，越高越干净。high 扣 25，medium 扣 10，low 扣 3。"""
    penalty = {"high": 25, "medium": 10, "low": 3}
    return max(0, 100 - sum(penalty.get(i["severity"], 5) for i in issues))


def build_site_readiness_checks(
    shop: dict[str, Any],
    counts: dict[str, Any],
    collections: list[dict[str, Any]],
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    """生成 17 项建站就绪度检查（5 实测 + 7 unknown_scope + 5 manual_required/pass）。

    状态枚举：pass | fail | unknown_scope | unknown_config | manual_required。
    """
    out: list[dict[str, Any]] = []

    def add(name: str, blocking: str, status: str, detail: str, next_step: str = "") -> None:
        out.append(
            {
                "name": name,
                "blocking": blocking,
                "status": status,
                "detail": detail,
                "next_step": next_step,
            }
        )

    # --- 5 项可实测 ---
    add(
        "店铺基础信息",
        "conversion",
        "pass" if shop.get("name") and shop.get("contactEmail") else "fail",
        f"店名={shop.get('name')!r} 邮箱={shop.get('contactEmail')!r}",
        "后台 Settings → General 填店名与客服邮箱" if not shop.get("contactEmail") else "",
    )

    active = counts.get("active", 0)
    add(
        "至少 1 个 ACTIVE 商品",
        "blocker",
        "pass" if active > 0 else "fail",
        f"当前 ACTIVE={active}，DRAFT={counts.get('draft', 0)}",
        "在审批台批准后去 Shopify 后台把 DRAFT 改为 Active" if active == 0 else "",
    )

    has_collection = len(collections) > 0
    add(
        "集合结构",
        "conversion",
        "pass" if has_collection else "fail",
        f"已有 {len(collections)} 个集合：{[c['title'] for c in collections[:3]]}",
        "建至少一个商品集合，用于导航与筛选" if not has_collection else "",
    )

    domain = (shop.get("primaryDomain") or {}).get("host", "")
    is_custom = bool(domain) and not domain.endswith(".myshopify.com")
    add(
        "自定义主域名",
        "conversion",
        "pass" if is_custom else "fail",
        f"当前主域名={domain}",
        "后台 Settings → Domains 连接自定义域名并设为主域名" if not is_custom else "",
    )

    ssl = (shop.get("primaryDomain") or {}).get("sslEnabled")
    add(
        "SSL 已启用",
        "blocker",
        "pass" if ssl else "fail",
        f"sslEnabled={ssl}",
        "域名连接后 Shopify 自动签发证书；未连接域名则先连接",
    )

    # --- 7 项缺 scope ---
    scope_items = [
        ("静态页（About/Contact/FAQ）", "conversion", "read_content", "后台 Online Store → Pages 创建"),
        ("导航菜单", "blocker", "read_online_store_navigation", "后台 Online Store → Navigation 配置主菜单与页脚菜单"),
        ("主题", "blocker", "read_themes", "后台 Online Store → Themes 选择并配置主题"),
        ("法定政策页", "blocker", "read_legal_policies", "后台 Settings → Policies 填退款/隐私/服务条款/配送政策"),
        ("博客", "polish", "read_content", "后台 Online Store → Blog posts（可选）"),
        ("配送区域与运费", "blocker", "read_shipping", "后台 Settings → Shipping and delivery 配配送区域与费率"),
        ("销售市场", "conversion", "read_markets", "后台 Settings → Markets 配置目标市场"),
    ]
    for name, blocking, scope, _step in scope_items:
        add(
            name,
            blocking,
            "unknown_scope",
            f"缺 scope: {scope}",
            f"1) 后台 Settings → Apps → 你的 app → 加 {scope} 2) 重新安装 app 3) 重跑本检查",
        )

    # --- 5 项无 API，需人工回执 ---
    manual_items = [
        ("支付网关已激活", "blocker", "Settings → Payments 激活 Shopify Payments 或其他网关", "无 Admin API"),
        ("税务登记与税率", "blocker", "Settings → Taxes and duties 配置", "无 Admin API"),
        ("品牌资产（logo/favicon/色）", "conversion", "Settings → General → Brand assets", "无跨主题的品牌资产写 API"),
        ("通知邮件模板", "polish", "Settings → Notifications", "无 Admin API"),
        ("真实测试订单", "blocker", "用 Shopify Bogus Gateway 或真实小额下单走一遍结账", "需人实际执行"),
    ]
    for name, blocking, step, why in manual_items:
        raw_receipt = settings.get(f"receipt_{name}")
        receipt = raw_receipt.get("value") if isinstance(raw_receipt, dict) else raw_receipt
        if receipt:
            add(name, blocking, "pass", f"人工回执: {receipt}", "")
        else:
            add(name, blocking, "manual_required", why, step)

    return out


def score_site_readiness(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """建站就绪度加权打分。unknown_* 与 manual_required 始终计入分母（不放宽）。"""
    total = sum(WEIGHT[c["blocking"]] for c in checks)
    earned = sum(WEIGHT[c["blocking"]] for c in checks if c["status"] == "pass")
    blockers = [c for c in checks if c["blocking"] == "blocker"]
    blocker_pass = sum(1 for c in blockers if c["status"] == "pass")

    by_status: dict[str, int] = {}
    for c in checks:
        by_status[c["status"]] = by_status.get(c["status"], 0) + 1

    return {
        "readiness_pct": round(earned / total * 100, 1) if total else 0.0,
        "earned": earned,
        "total": total,
        "blockers_pass": blocker_pass,
        "blockers_total": len(blockers),
        "by_status": by_status,
        "ready_for_launch_review": blocker_pass == len(blockers),
    }


__all__ = [
    "HANDLE_NOISE",
    "HANDLE_SOFT_MAX",
    "META_MAX",
    "META_MIN",
    "Severity",
    "TITLE_SOFT_MAX",
    "WEIGHT",
    "audit_product_quality",
    "audit_product_seo",
    "build_site_readiness_checks",
    "score_quality_issues",
    "score_seo_issues",
    "score_site_readiness",
]
