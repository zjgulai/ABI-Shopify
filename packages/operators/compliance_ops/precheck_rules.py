"""上架前机器预检与准入闸门（从 v1 mas.review.precheck + mas.core.draft 无损吸收）。

判形式与硬/软合规宣称，不判实质（功效合理性、价格毛利、图片与实物一致性留给人审）。
每条 finding 带 level：block 阻断（不进审批队列）| warn 警告（进队列但标红）| info 提示。

安全边界：
- 规则单一源：`<repo_root>/kb/rules/rules.json` 与 `rules.id.lock.json`
- fail-closed：规则文件缺失、JSON 损坏或任一条正则编译失败时立即抛出 RuleLoadError
- 零外部依赖：不导入 flask / mcp，不发起任何外部网络或 Shopify 写请求
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Literal

Level = Literal["block", "warn", "info"]
RuleTuple = tuple[re.Pattern[str], str, str]  # (pattern, why, rule_id)

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RULES_PATH = _REPO_ROOT / "kb" / "rules" / "rules.json"
DEFAULT_RULES_LOCK_PATH = _REPO_ROOT / "kb" / "rules" / "rules.id.lock.json"

TITLE_MAX = 70
IMAGE_MIN = 3

# 避免误报：免责声明、显式否定、建议就医与工序/时间语境属于合规表述本身，不应判成违规。
ALLOWLIST_CONTEXT: list[str] = [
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

# 仅按 (resolved_path, full_sha256) 缓存编译结果，文件字节一变立即重新编译，绝不吃陈旧缓存。
_COMPILED_CACHE: dict[tuple[str, str], tuple[list[RuleTuple], list[RuleTuple]]] = {}


class RuleLoadError(RuntimeError):
    """规则文件读取、解析或正则编译失败时抛出（fail-closed）。"""


def _resolve_rules_path(rules_path: Path | str | None = None) -> Path:
    return Path(rules_path) if rules_path is not None else DEFAULT_RULES_PATH


def _resolve_lock_path(lock_path: Path | str | None = None) -> Path:
    return Path(lock_path) if lock_path is not None else DEFAULT_RULES_LOCK_PATH


def _read_rules_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise RuleLoadError(f"规则文件不可读: {path}: {exc}") from exc


def rules_sha256(rules_path: Path | str | None = None) -> str:
    """规则文件指纹（前 16 位 hex）。账本记录它，才能回答「这条判定用的是哪版规则」。"""
    path = _resolve_rules_path(rules_path)
    return hashlib.sha256(_read_rules_bytes(path)).hexdigest()[:16]


def load_rules(
    rules_path: Path | str | None = None,
) -> tuple[list[RuleTuple], list[RuleTuple]]:
    """加载并编译全部 hard/soft 规则。任何一条编译失败都必须抛 RuleLoadError。"""
    path = _resolve_rules_path(rules_path)
    raw = _read_rules_bytes(path)
    digest = hashlib.sha256(raw).hexdigest()
    cache_key = (str(path.resolve()), digest)
    cached = _COMPILED_CACHE.get(cache_key)
    if cached is not None:
        return list(cached[0]), list(cached[1])

    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuleLoadError(f"规则文件 JSON 解析失败: {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise RuleLoadError(f"规则文件顶层必须是 JSON 对象: {path}")

    hard: list[RuleTuple] = []
    soft: list[RuleTuple] = []
    broken: list[str] = []
    for bucket, target in (("hard", hard), ("soft", soft)):
        entries = data.get(bucket, [])
        if not isinstance(entries, list):
            broken.append(f"{bucket}: 期望数组，实为 {type(entries).__name__}")
            continue
        for i, r in enumerate(entries):
            if not isinstance(r, dict) or not isinstance(r.get("regex"), str) or "why" not in r:
                broken.append(f"{bucket}[{i}]: 缺少合法的 regex/why 字段")
                continue
            try:
                target.append((re.compile(r["regex"], re.I), str(r["why"]), str(r.get("id", ""))))
            except re.error as exc:
                broken.append(f"{bucket}[{i}]: {exc} | {r['regex'][:80]}")
    if broken:
        raise RuleLoadError(
            f"{len(broken)} 条规则编译失败，预检不可用（不能只跑剩下的子集）：\n"
            + "\n".join(broken)
        )

    _COMPILED_CACHE[cache_key] = (hard, soft)
    return list(hard), list(soft)


def verify_rules_lock(
    rules_path: Path | str | None = None,
    lock_path: Path | str | None = None,
) -> dict[str, Any]:
    """校验 rules.json 与 rules.id.lock.json 的 ID 顺序与正则指纹一致性。"""
    rpath = _resolve_rules_path(rules_path)
    lpath = _resolve_lock_path(lock_path)

    raw_rules = _read_rules_bytes(rpath)
    try:
        data = json.loads(raw_rules.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuleLoadError(f"规则文件 JSON 解析失败: {rpath}: {exc}") from exc

    try:
        lock_doc = json.loads(lpath.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuleLoadError(f"规则锁文件不可读或损坏: {lpath}: {exc}") from exc

    lock_ids = lock_doc.get("ids") if isinstance(lock_doc, dict) else None
    if not isinstance(lock_ids, dict):
        raise RuleLoadError(f"规则锁文件缺少 ids 对象: {lpath}")

    fp: dict[str, str] = {}
    missing_id_count = 0
    hard_entries = data.get("hard", []) if isinstance(data, dict) else []
    soft_entries = data.get("soft", []) if isinstance(data, dict) else []
    for bucket_entries in (hard_entries, soft_entries):
        for r in bucket_entries:
            rid = r.get("id") if isinstance(r, dict) else None
            if not rid:
                missing_id_count += 1
                continue
            fp[str(rid)] = json.dumps(r.get("regex", ""), ensure_ascii=False)[:80]

    drift = [k for k in lock_ids if k in fp and lock_ids[k] != fp[k]]
    missing = [k for k in lock_ids if k not in fp]
    extra = [k for k in fp if k not in lock_ids]
    total_rules = len(hard_entries) + len(soft_entries)
    ok = (
        missing_id_count == 0
        and not drift
        and not missing
        and not extra
        and len(fp) == total_rules
    )
    return {
        "ok": ok,
        "hard_count": len(hard_entries),
        "soft_count": len(soft_entries),
        "total_rules": total_rules,
        "lock_count": len(lock_ids),
        "missing_id_count": missing_id_count,
        "drift": drift,
        "missing": missing,
        "extra": extra,
        "rules_sha256": hashlib.sha256(raw_rules).hexdigest()[:16],
    }


def _strip_html(html: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&[a-z]+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _scan(
    text: str,
    rules: list[RuleTuple],
    level: Level,
    field: str = "",
) -> list[dict[str, Any]]:
    if not text:
        return []
    # 先剔除免责/建议就医/工序语境，避免把合规声明判成违规
    for ctx in ALLOWLIST_CONTEXT:
        text = re.sub(ctx, " __OK__ ", text, flags=re.I)
    out: list[dict[str, Any]] = []
    for rx, why, rid in rules:
        for m in rx.finditer(text):
            out.append(
                {
                    "level": level,
                    "rule": "claim",
                    "rule_id": rid,
                    "field": field,
                    "match": m.group(0)[:80],
                    "why": why,
                }
            )
    return out


def run_listing_precheck(
    product: dict[str, Any],
    expected: dict[str, Any] | None = None,
    *,
    rules_path: Path | str | None = None,
) -> dict[str, Any]:
    """对单个商品跑全部 8 类上架前机器预检。

    product: Shopify 商品对象（含 title/descriptionHtml/variants/media/tags/options/seo/handle）
    expected: 原始资料包（可选，保留兼容签名）
    """
    _ = expected
    hard_rules, soft_rules = load_rules(rules_path)
    findings: list[dict[str, Any]] = []

    title = product.get("title") or ""
    desc = product.get("descriptionHtml") or ""
    text = _strip_html(desc)
    opts = product.get("options") or []
    variants = ((product.get("variants") or {}).get("nodes")) or []
    media = ((product.get("media") or {}).get("nodes")) or []
    tags = product.get("tags") or []

    # 1 必填字段
    for key, val in [
        ("title", title),
        ("vendor", product.get("vendor")),
        ("productType", product.get("productType")),
        ("descriptionHtml", desc),
        ("tags", tags),
    ]:
        if not val:
            findings.append(
                {"level": "block", "rule": "required", "field": key, "why": f"{key} 为空"}
            )

    # 2 变体矩阵
    if not variants:
        findings.append({"level": "block", "rule": "variants", "why": "没有变体"})
    else:
        skus = [(v.get("inventoryItem") or {}).get("sku") or "" for v in variants]
        if any(not s for s in skus):
            findings.append(
                {
                    "level": "warn",
                    "rule": "variants",
                    "why": f"{sum(1 for s in skus if not s)}/{len(skus)} 个变体缺 SKU",
                }
            )
        dup = {s for s in skus if s and skus.count(s) > 1}
        if dup:
            findings.append(
                {"level": "warn", "rule": "variants", "why": f"SKU 重复: {sorted(dup)[:5]}"}
            )
        prices = [v.get("price") for v in variants if v.get("price")]
        bad = [p for p in prices if not re.fullmatch(r"\d+\.\d{2}", p or "")]
        if bad:
            findings.append(
                {"level": "block", "rule": "variants", "why": f"价格格式异常: {bad[:3]}"}
            )
        # 选项层数与变体值个数对齐
        n_opt = len(opts)
        for v in variants[:50]:
            so = v.get("selectedOptions") or []
            if so and len(so) != n_opt:
                findings.append(
                    {
                        "level": "block",
                        "rule": "variants",
                        "why": f"变体 {v.get('title')} 选项数 {len(so)} != 选项层数 {n_opt}",
                    }
                )
                break

    # 3 标题
    if title:
        if len(title) > TITLE_MAX:
            findings.append(
                {
                    "level": "warn",
                    "rule": "title",
                    "why": f"标题 {len(title)} 字符，超过 {TITLE_MAX}",
                }
            )
        if re.search(r"[\u4e00-\u9fff]", title):
            findings.append({"level": "warn", "rule": "title", "why": "标题含中文"})
        if re.search(r"[\U0001F300-\U0001FAFF]", title):
            findings.append({"level": "warn", "rule": "title", "why": "标题含 emoji"})

    # 4 关键词覆盖（标题+描述前 300 字含产品类型词）
    ptype = (product.get("productType") or "").lower()
    if ptype and ptype != "uncategorized":
        head = (title + " " + text[:300]).lower()
        words = [w for w in re.split(r"\W+", ptype) if len(w) > 3]
        if words and not any(w in head for w in words):
            findings.append(
                {
                    "level": "warn",
                    "rule": "keywords",
                    "why": f"标题与描述前段未出现产品类型词 {words}",
                }
            )

    # 5 宣称扫描（8 字段：title / description / tags / product_type / options / variants / seo / handle）
    scan_fields = {
        "title": title,
        "description": text,
        "tags": " ".join(tags),
        "product_type": product.get("productType") or "",
        "options": " ".join(
            f"{o.get('name', '')} {' '.join(o.get('values') or [])}" for o in opts
        ),
        "variants": " ".join(v.get("title") or "" for v in variants),
        "seo": " ".join(
            str(x)
            for x in (
                (product.get("seo") or {}).get("title"),
                (product.get("seo") or {}).get("description"),
            )
            if x
        ),
        "handle": product.get("handle") or "",
    }
    for fld, val in scan_fields.items():
        findings += _scan(val, hard_rules, "block", field=fld)
        findings += _scan(val, soft_rules, "warn", field=fld)

    # 6 图片
    if len(media) < IMAGE_MIN:
        findings.append(
            {
                "level": "block",
                "rule": "media",
                "why": f"图片 {len(media)} 张，少于 {IMAGE_MIN}",
            }
        )
    for m in media:
        if m.get("mediaContentType") != "IMAGE":
            findings.append(
                {
                    "level": "info",
                    "rule": "media",
                    "why": f"含非图片媒体 {m.get('mediaContentType')}",
                }
            )

    # 7 价格与划线价倒挂（只判倒挂，不判合理性）
    for v in variants[:50]:
        p, c = v.get("price"), v.get("compareAtPrice")
        if p and c:
            try:
                if float(c) < float(p):
                    findings.append(
                        {
                            "level": "warn",
                            "rule": "price",
                            "why": f"划线价 {c} 低于售价 {p}",
                        }
                    )
            except ValueError:
                pass

    # 8 metafields（当前为空，仅提示）
    if not product.get("metafields"):
        findings.append({"level": "info", "rule": "metafields", "why": "无 metafields"})

    # 同一短语在多字段命中会重复报，按 (match, why) 去重并保留首个来源字段
    seen: set[tuple[Any, Any]] = set()
    deduped: list[dict[str, Any]] = []
    for item in findings:
        key = (item.get("match"), item.get("why"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)

    blocks = [x for x in deduped if x["level"] == "block"]
    warns = [x for x in deduped if x["level"] == "warn"]
    return {
        "ok": not blocks,
        "findings": deduped,
        "block_count": len(blocks),
        "warn_count": len(warns),
        "summary": f"{len(blocks)} 阻断 / {len(warns)} 警告",
        "rules_sha256": rules_sha256(rules_path),
    }


def _get_field(obj: Any, *names: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        for name in names:
            if name in obj:
                return obj[name]
        return default
    for name in names:
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _opt_name(opt: Any) -> str:
    return str(_get_field(opt, "name", default="") or "")


def _opt_values(opt: Any) -> list[str]:
    vals = _get_field(opt, "values", default=[]) or []
    return list(vals)


def _variant_option_values(variant: Any) -> list[str]:
    vals = _get_field(variant, "option_values", "optionValues", default=[]) or []
    return list(vals)


def build_precheck_view(payload: Any) -> dict[str, Any]:
    """把资料包（DraftProductInput 对象或等价 dict）转成预检期望的 Shopify 商品形状。

    变体按 product_options 与 option_values 的索引构造，不截断 —— 短 zip 会让
    变体矩阵比对静默通过，等于悄悄关掉一项检查。
    """
    product_options = _get_field(payload, "product_options", "productOptions", default=[]) or []
    options = [{"name": _opt_name(o), "values": _opt_values(o)} for o in product_options]

    raw_variants = _get_field(payload, "variants", default=[]) or []
    nodes: list[dict[str, Any]] = []
    for v in raw_variants:
        ov = _variant_option_values(v)
        selected: list[dict[str, Any]] = []
        if ov:
            for idx, val in enumerate(ov):
                opt_name = (
                    options[idx]["name"]
                    if idx < len(options)
                    else f"__extra_option_{idx}__"
                )
                selected.append({"name": opt_name, "value": val})
        sku = _get_field(v, "sku", default=None)
        if sku is None and isinstance(v, Mapping):
            sku = (v.get("inventoryItem") or {}).get("sku")
        nodes.append(
            {
                "id": "",
                "title": " / ".join(ov) if ov else "Default Title",
                "price": _get_field(v, "price", default=None),
                "compareAtPrice": _get_field(v, "compare_at_price", "compareAtPrice", default=None),
                "inventoryItem": {"sku": sku or ""},
                "selectedOptions": selected,
            }
        )

    raw_media = _get_field(payload, "media", default=[]) or []
    media_nodes = [
        {"mediaContentType": _get_field(m, "mediaContentType", "media_content_type", default="IMAGE") or "IMAGE"}
        for m in raw_media
    ]

    view: dict[str, Any] = {
        "title": _get_field(payload, "title", default=""),
        "descriptionHtml": _get_field(payload, "description_html", "descriptionHtml", default=""),
        "vendor": _get_field(payload, "vendor", default=""),
        "handle": _get_field(payload, "handle", default="") or "",
        "productType": _get_field(payload, "product_type", "productType", default=""),
        "tags": list(_get_field(payload, "tags", default=[]) or []),
        "options": options,
        "variants": {"nodes": nodes},
        "media": {"nodes": media_nodes},
        "metafields": _get_field(payload, "metafields", default=[]) or [],
    }
    seo = _get_field(payload, "seo", default=None)
    if seo is not None:
        view["seo"] = seo
    return view


def evaluate_intake_gate(
    payload: Any,
    *,
    rules_path: Path | str | None = None,
    precheck_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """准入闸门纯评估器：返回全部 block 级 findings；空列表代表放行。

    fail-closed：规则加载/编译失败直接抛出 RuleLoadError，不降级放行。
    同时校验变体选项数量与声明集合一致性（INTAKE_OPT_ARITY / INTAKE_OPT_VALUE / INTAKE_OPT_MISSING），
    防止首次创建成功后再写变体失败产生孤儿商品。
    """
    view = build_precheck_view(payload)
    chk = precheck_fn(view) if precheck_fn is not None else run_listing_precheck(view, rules_path=rules_path)
    blocks = [f for f in chk["findings"] if f.get("level") == "block"]

    product_options = _get_field(payload, "product_options", "productOptions", default=[]) or []
    variants = _get_field(payload, "variants", default=[]) or []

    if product_options:
        allowed_sets = [set(_opt_values(o)) for o in product_options]
        for vi, v in enumerate(variants):
            ov = _variant_option_values(v)
            if len(ov) != len(product_options):
                blocks.append(
                    {
                        "level": "block",
                        "rule": "variants",
                        "rule_id": "INTAKE_OPT_ARITY",
                        "field": f"variants[{vi}].option_values",
                        "why": f"变体选项数 {len(ov)} 与选项层数 {len(product_options)} 不一致",
                    }
                )
                continue
            for oi, val in enumerate(ov):
                if val not in allowed_sets[oi]:
                    blocks.append(
                        {
                            "level": "block",
                            "rule": "variants",
                            "rule_id": "INTAKE_OPT_VALUE",
                            "field": f"variants[{vi}].option_values[{oi}]",
                            "why": f"变体取值 {val!r} 未在选项 {_opt_name(product_options[oi])!r} 中声明",
                        }
                    )
    elif any(_variant_option_values(v) for v in variants):
        blocks.append(
            {
                "level": "block",
                "rule": "variants",
                "rule_id": "INTAKE_OPT_MISSING",
                "field": "product_options",
                "why": "变体含 option_values 但未声明 product_options",
            }
        )

    return blocks


__all__ = [
    "ALLOWLIST_CONTEXT",
    "DEFAULT_RULES_LOCK_PATH",
    "DEFAULT_RULES_PATH",
    "IMAGE_MIN",
    "Level",
    "RuleLoadError",
    "RuleTuple",
    "TITLE_MAX",
    "build_precheck_view",
    "evaluate_intake_gate",
    "load_rules",
    "rules_sha256",
    "run_listing_precheck",
    "verify_rules_lock",
]
