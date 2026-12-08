"""上架前机器预检。判形式，不判实质。

实质判断（功效措辞、价格毛利、图片与实物）留给人审三项，不放这里。
每条 finding 带 level：block 阻断（不进审批队列）| warn 警告（进队列但标红）
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Literal

Level = Literal["block", "warn", "info"]

# 规则来自 FDA/FTC/CPSC/Amazon 政策调研，经 54 个真实商品校准。
# 校准过程：初版 95 条规则对 54 个商品命中率 90%，剔除 1 条广谱误报
# （DSHEA 结构/功能宣称，误匹 "support"/"help"），保留 83 条。
# 依据写入 rules.json 的 why 字段；改规则必须重跑 test_precheck.py。
_RULES_PATH = Path(__file__).resolve().parent / "rules.json"


class RuleLoadError(RuntimeError):
    pass


RuleTuple = tuple[re.Pattern[str], str, str]  # (pattern, why, rule_id)


def rules_sha256() -> str:
    """规则文件指纹。账本记下它，才能回答「这条判定用的是哪版规则」。"""
    return hashlib.sha256(_RULES_PATH.read_bytes()).hexdigest()[:16]


def _load_rules() -> tuple[list[RuleTuple], list[RuleTuple]]:
    """加载规则。任何一条编译失败都必须抛错。

    静默跳过坏规则等于悄悄削掉一条合规检查，而预检仍显示"通过" ——
    这种"少查了一条还不报错"的失败模式比直接崩溃危险得多。
    """
    data = json.loads(_RULES_PATH.read_text(encoding="utf-8"))
    hard, soft = [], []
    broken = []
    for bucket, target in (("hard", hard), ("soft", soft)):
        for i, r in enumerate(data.get(bucket, [])):
            try:
                target.append((re.compile(r["regex"], re.I), r["why"], r.get("id", "")))
            except re.error as exc:
                broken.append(f"{bucket}[{i}]: {exc} | {r['regex'][:80]}")
    if broken:
        raise RuleLoadError(
            f"{len(broken)} 条规则编译失败，预检不可用（不能只跑剩下的子集）：\n"
            + "\n".join(broken)
        )
    return hard, soft


HARD_RULES, SOFT_RULES = _load_rules()

# 避免误报：这些上下文出现上述词时不算。
# 免责声明与「咨询专业人士」是合规表述本身，不应被判成违规。
ALLOWLIST_CONTEXT = [
    # 标准免责声明：本身是合规表述，不能判成违规
    r"not intended to (?:diagnose|treat|cure|prevent)[^.]{0,80}",
    r"is not (?:a )?(?:medical|drug|device)\b[^.]{0,40}",
    r"does not (?:diagnose|treat|cure|prevent)[^.]{0,60}",
    # 显式否定：Not FDA approved / not clinically proven / no side effects reported
    r"\b(?:not|never|no longer)\s+(?:yet\s+)?(?:FDA[\s-]?)?(?:approved|cleared|certified|proven|registered)\b",
    r"\bnot\s+(?:been\s+)?(?:approved|cleared)\s+by\b",
    r"\bno\s+(?:known\s+)?side[\s-]?effects?\s+(?:reported|observed)\b",
    # 建议就医 / 遵循说明
    r"consult (?:your )?(?:doctor|physician|pediatrician|ob[- ]?gyn|IBCLC|lactation|healthcare)",
    r"always follow .{0,24}(?:instructions|guidance|manual)",
    r"if you (?:have|experience) .{0,40}(?:contact|see|consult|stop using)",
    # 工序/时间语境：cure time / curing temperature / treatment of surfaces
    r"\bcure\s+(?:time|temperature|cycle)\b",
    r"\bheat[-\s]?treat(?:ed|ment)?\b",
]

TITLE_MAX = 70
IMAGE_MIN = 3


def _strip_html(h: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", h or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&[a-z]+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _scan(text: str, rules: list[RuleTuple], level: Level, field: str = "") -> list[dict[str, Any]]:
    if not text:
        return []
    # 先剔除免责/建议就医的上下文，避免把合规声明判成违规
    for ctx in ALLOWLIST_CONTEXT:
        text = re.sub(ctx, " __OK__ ", text, flags=re.I)
    out = []
    for rx, why, rid in rules:
        for m in rx.finditer(text):
            out.append({"level": level, "rule": "claim", "rule_id": rid, "field": field,
                        "match": m.group(0)[:80], "why": why})
    return out


def run(product: dict[str, Any], expected: dict[str, Any] | None = None) -> dict[str, Any]:
    """对单个商品跑全部预检。

    product: Shopify 商品对象（含 title/descriptionHtml/variants/media/tags/options）
    expected: 原始资料包（可选），用于比对变体矩阵与价格
    """
    f: list[dict[str, Any]] = []
    title = product.get("title") or ""
    desc = product.get("descriptionHtml") or ""
    text = _strip_html(desc)
    opts = product.get("options") or []
    variants = ((product.get("variants") or {}).get("nodes")) or []
    media = ((product.get("media") or {}).get("nodes")) or []
    tags = product.get("tags") or []

    # 1 必填字段
    for key, val in [("title", title), ("vendor", product.get("vendor")),
                     ("productType", product.get("productType")),
                     ("descriptionHtml", desc), ("tags", tags)]:
        if not val:
            f.append({"level": "block", "rule": "required", "field": key,
                      "why": f"{key} 为空"})

    # 2 变体矩阵
    if not variants:
        f.append({"level": "block", "rule": "variants", "why": "没有变体"})
    else:
        skus = [(v.get("inventoryItem") or {}).get("sku") or "" for v in variants]
        if any(not s for s in skus):
            f.append({"level": "warn", "rule": "variants",
                      "why": f"{sum(1 for s in skus if not s)}/{len(skus)} 个变体缺 SKU"})
        dup = {s for s in skus if s and skus.count(s) > 1}
        if dup:
            f.append({"level": "warn", "rule": "variants",
                      "why": f"SKU 重复: {sorted(dup)[:5]}"})
        prices = [v.get("price") for v in variants if v.get("price")]
        bad = [p for p in prices if not re.fullmatch(r"\d+\.\d{2}", p or "")]
        if bad:
            f.append({"level": "block", "rule": "variants",
                      "why": f"价格格式异常: {bad[:3]}"})
        # 选项层数与变体值个数对齐
        n_opt = len(opts)
        for v in variants[:50]:
            so = v.get("selectedOptions") or []
            if so and len(so) != n_opt:
                f.append({"level": "block", "rule": "variants",
                          "why": f"变体 {v.get('title')} 选项数 {len(so)} != 选项层数 {n_opt}"})
                break

    # 3 标题
    if title:
        if len(title) > TITLE_MAX:
            f.append({"level": "warn", "rule": "title",
                      "why": f"标题 {len(title)} 字符，超过 {TITLE_MAX}"})
        if re.search(r"[一-鿿]", title):
            f.append({"level": "warn", "rule": "title", "why": "标题含中文"})
        if re.search(r"[\U0001F300-\U0001FAFF]", title):
            f.append({"level": "warn", "rule": "title", "why": "标题含 emoji"})

    # 4 关键词覆盖（标题+描述前 300 字含产品类型词）
    ptype = (product.get("productType") or "").lower()
    if ptype and ptype != "uncategorized":
        head = (title + " " + text[:300]).lower()
        words = [w for w in re.split(r"\W+", ptype) if len(w) > 3]
        if words and not any(w in head for w in words):
            f.append({"level": "warn", "rule": "keywords",
                      "why": f"标题与描述前段未出现产品类型词 {words}"})

    # 5 宣称扫描。只扫 title+description 会漏掉变体名/标签/SEO，
    # 而"疾病宣称可由产品名称单独构成"（21 CFR 101.93(g)(2)(i)）。
    scan_fields = {
        "title": title,
        "description": text,
        "tags": " ".join(tags),
        "product_type": product.get("productType") or "",
        "options": " ".join(
            f"{o.get('name','')} {' '.join(o.get('values') or [])}" for o in opts
        ),
        "variants": " ".join(v.get("title") or "" for v in variants),
        "seo": " ".join(
            str(x) for x in (
                (product.get("seo") or {}).get("title"),
                (product.get("seo") or {}).get("description"),
            ) if x
        ),
        "handle": product.get("handle") or "",
    }
    for fld, val in scan_fields.items():
        f += _scan(val, HARD_RULES, "block", field=fld)
        f += _scan(val, SOFT_RULES, "warn", field=fld)

    # 6 图片
    if len(media) < IMAGE_MIN:
        f.append({"level": "block", "rule": "media",
                  "why": f"图片 {len(media)} 张，少于 {IMAGE_MIN}"})
    for m in media:
        if m.get("mediaContentType") != "IMAGE":
            f.append({"level": "info", "rule": "media",
                      "why": f"含非图片媒体 {m.get('mediaContentType')}"})

    # 7 价格与成本（只判倒挂，不判合理性）
    for v in variants[:50]:
        p, c = v.get("price"), v.get("compareAtPrice")
        if p and c:
            try:
                if float(c) < float(p):
                    f.append({"level": "warn", "rule": "price",
                              "why": f"划线价 {c} 低于售价 {p}"})
            except ValueError:
                pass

    # 8 metafields（当前为空，仅提示）
    if not product.get("metafields"):
        f.append({"level": "info", "rule": "metafields", "why": "无 metafields"})

    # 同一短语在多字段命中会重复报，按 (match, why) 去重并保留首个来源字段
    seen = set()
    deduped = []
    for x in f:
        key = (x.get("match"), x.get("why"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(x)
    f = deduped

    blocks = [x for x in f if x["level"] == "block"]
    warns = [x for x in f if x["level"] == "warn"]
    return {
        "ok": not blocks,
        "findings": f,
        "block_count": len(blocks),
        "warn_count": len(warns),
        "summary": f"{len(blocks)} 阻断 / {len(warns)} 警告",
        "rules_sha256": rules_sha256(),
    }
