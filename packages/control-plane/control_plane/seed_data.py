"""Deterministic Momcozy US benchmark data for Stitch Screen 1 & Screen 2."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

from schemas.contracts import DenominatorAuditRecord, GateCode

MOMCOZY_TENANT_ID = "tnt_momcozy"
MOMCOZY_BRAND_ID = "brd_momcozy"
MOMCOZY_STORE_ID = "str_momcozy_us"
MOMCOZY_US_STORE_ID = MOMCOZY_STORE_ID
MOMCOZY_EU_STORE_ID = "str_momcozy_eu"
MOMCOZY_UK_STORE_ID = "str_momcozy_uk"
MOMCOZY_CA_STORE_ID = "str_momcozy_ca"
MOMCOZY_DOMAIN = "momcozy-us.myshopify.com"
MOMCOZY_DISPLAY_NAME = "Momcozy · US Store"
SNAPSHOT_VERSION = "Ledger Snapshot v2.4.1"
SNAPSHOT_TIMESTAMP = "2026-12-30T15:00:00Z"

CURRENCY_SYMBOL_BY_CODE: dict[str, str] = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CAD": "CA$",
}


def build_momcozy_stores() -> list[dict[str, Any]]:
    """Return the 4 physically isolated Momcozy stores under tnt_momcozy / brd_momcozy."""
    return [
        {
            "store_id": MOMCOZY_US_STORE_ID,
            "slug": "momcozy-us",
            "tenant_id": MOMCOZY_TENANT_ID,
            "brand_id": MOMCOZY_BRAND_ID,
            "myshopify_domain": "momcozy-us.myshopify.com",
            "display_name": "Momcozy 美国站",
            "market_code": "US",
            "market_label": "美国",
            "currency_code": "USD",
            "currency_symbol": "$",
            "market_pill": "美国 · USD ($)",
            "store_status": "ACTIVE",
            "badge": "运行中",
            "timezone": "America/New_York",
            "is_benchmark_store": True,
            "product_count": 1284,
            "tax_regime": "US_SALES_TAX",
            "locales": ["en-US"],
            "compliance_tags": ["FDA", "CPC", "ASTM"],
            "summary_note": "北美旗舰基准店，已接入全量 30 项指标与 48h/7d 复核闭环",
            "primary_route": "/cockpit",
            "credentials_blob": b"\x01placeholder-us-envelope-blob",
            "dek_key_id": "kms-key-placeholder-v1",
        },
        {
            "store_id": MOMCOZY_EU_STORE_ID,
            "slug": "momcozy-eu",
            "tenant_id": MOMCOZY_TENANT_ID,
            "brand_id": MOMCOZY_BRAND_ID,
            "myshopify_domain": "momcozy-eu.myshopify.com",
            "display_name": "Momcozy 欧洲站",
            "market_code": "EU",
            "market_label": "欧洲",
            "currency_code": "EUR",
            "currency_symbol": "€",
            "market_pill": "欧洲 · EUR (€)",
            "store_status": "ACTIVE",
            "badge": "准备就绪",
            "timezone": "Europe/Berlin",
            "is_benchmark_store": False,
            "product_count": 846,
            "tax_regime": "EU_VAT_IOSS",
            "locales": ["de-DE", "fr-FR", "it-IT", "es-ES"],
            "compliance_tags": ["VAT/IOSS", "CE", "WEEE", "DE/FR/IT/ES"],
            "summary_note": "覆盖 DE/FR/IT/ES 四语站，含 VAT/IOSS 含税口径与 CE 合规核验",
            "primary_route": "/catalog",
            "credentials_blob": b"\x02placeholder-eu-envelope-blob",
            "dek_key_id": "kms-eu-placeholder-v1",
        },
        {
            "store_id": MOMCOZY_UK_STORE_ID,
            "slug": "momcozy-uk",
            "tenant_id": MOMCOZY_TENANT_ID,
            "brand_id": MOMCOZY_BRAND_ID,
            "myshopify_domain": "momcozy-uk.myshopify.com",
            "display_name": "Momcozy 英国站",
            "market_code": "UK",
            "market_label": "英国",
            "currency_code": "GBP",
            "currency_symbol": "£",
            "market_pill": "英国 · GBP (£)",
            "store_status": "READ_ONLY",
            "badge": "准备就绪",
            "timezone": "Europe/London",
            "is_benchmark_store": False,
            "product_count": 512,
            "tax_regime": "UK_VAT_GBP",
            "locales": ["en-GB"],
            "compliance_tags": ["UKCA", "英标插头", "UK VAT"],
            "summary_note": "英国独立只读巡检模式，核验 UKCA 标志与 BS 1363 英标插头说明",
            "primary_route": "/cockpit",
            "credentials_blob": b"\x03placeholder-uk-envelope-blob",
            "dek_key_id": "kms-uk-placeholder-v1",
        },
        {
            "store_id": MOMCOZY_CA_STORE_ID,
            "slug": "momcozy-ca",
            "tenant_id": MOMCOZY_TENANT_ID,
            "brand_id": MOMCOZY_BRAND_ID,
            "myshopify_domain": "momcozy-ca.myshopify.com",
            "display_name": "Momcozy 加拿大站",
            "market_code": "CA",
            "market_label": "加拿大",
            "currency_code": "CAD",
            "currency_symbol": "CA$",
            "market_pill": "加拿大 · CAD (CA$)",
            "store_status": "PROVISIONING",
            "badge": "筹备中",
            "timezone": "America/Toronto",
            "is_benchmark_store": False,
            "product_count": 0,
            "tax_regime": "CA_GST_HST_CAD",
            "locales": ["en-CA", "fr-CA"],
            "compliance_tags": ["EN/FR双语", "GST/HST", "Health Canada"],
            "summary_note": "筹备开站中，通过 /launchpad 完成 6 步硬门禁检查后正式解锁",
            "primary_route": "/launchpad",
            "credentials_blob": b"\x04placeholder-ca-envelope-blob",
            "dek_key_id": "kms-ca-placeholder-v1",
        },
    ]


MOMCOZY_STORES_BY_ID: dict[str, dict[str, Any]] = {
    item["store_id"]: item for item in build_momcozy_stores()
}


def store_badge_for_status(store_id: str, store_status: str) -> str:
    """Derive plain-Chinese store badge preserving exact Wave 4 seeded labels."""
    if store_status == "PROVISIONING":
        return "筹备中"
    if store_status == "PAUSED":
        return "已暂停"
    if store_status == "DECOMMISSIONED":
        return "已下线"
    if store_status == "READ_ONLY":
        return "准备就绪"
    if store_id == MOMCOZY_EU_STORE_ID:
        return "准备就绪"
    return "运行中"


def get_momcozy_store_meta(tenant_id: str, store_id: str) -> dict[str, Any] | None:
    if tenant_id != MOMCOZY_TENANT_ID:
        return None
    meta = MOMCOZY_STORES_BY_ID.get(store_id)
    return copy.deepcopy(meta) if meta is not None else None


def build_store_denominator(tenant_id: str, store_id: str) -> DenominatorAuditRecord:
    """Return balanced per-store baseline denominator record."""
    if tenant_id == MOMCOZY_TENANT_ID:
        if store_id == MOMCOZY_US_STORE_ID:
            return build_momcozy_benchmark_denominator()
        if store_id == MOMCOZY_EU_STORE_ID:
            return DenominatorAuditRecord(
                tenant_id=tenant_id,
                store_id=store_id,
                audit_scope="catalog_governance",
                baseline_count=214,
                scope_excluded_count=110,
                true_remediated_count=76,
                newly_introduced_count=9,
                current_open_count=37,
            )
        if store_id == MOMCOZY_UK_STORE_ID:
            return DenominatorAuditRecord(
                tenant_id=tenant_id,
                store_id=store_id,
                audit_scope="catalog_governance",
                baseline_count=128,
                scope_excluded_count=64,
                true_remediated_count=48,
                newly_introduced_count=5,
                current_open_count=21,
            )
        if store_id == MOMCOZY_CA_STORE_ID:
            return DenominatorAuditRecord(
                tenant_id=tenant_id,
                store_id=store_id,
                audit_scope="catalog_governance",
                baseline_count=42,
                scope_excluded_count=12,
                true_remediated_count=18,
                newly_introduced_count=2,
                current_open_count=14,
            )
    return DenominatorAuditRecord(
        tenant_id=tenant_id,
        store_id=store_id,
        audit_scope="catalog_governance",
        baseline_count=0,
        scope_excluded_count=0,
        true_remediated_count=0,
        newly_introduced_count=0,
        current_open_count=0,
    )


def _all_green_gates(details: dict[GateCode, str]) -> list[dict[str, Any]]:
    return [
        {
            "gate_code": code.value,
            "passed": True,
            "detail": details[code],
        }
        for code in GateCode
    ]


def build_momcozy_benchmark_denominator() -> DenominatorAuditRecord:
    """Return the validated Momcozy conservation equation record (468 - 284 - 142 + 16 = 58)."""
    return DenominatorAuditRecord(
        tenant_id=MOMCOZY_TENANT_ID,
        store_id=MOMCOZY_STORE_ID,
        audit_scope="catalog_governance",
        baseline_count=468,
        scope_excluded_count=284,
        true_remediated_count=142,
        newly_introduced_count=16,
        current_open_count=58,
    )


_SEEDED_PLAIN_FIELDS: dict[str, dict[str, Any]] = {
    "PROP-2026-0842": {
        "plain_title": "随单赠品喇叭罩 0 元放行与库存防超卖",
        "plain_gain_label": "预估每月守住 $1,420",
        "plain_remaining_label": "剩余 18 小时 24 分钟",
        "plain_check_lights": [
            {"label": "违禁词与母婴规范通过", "passed": True, "detail": "仅放行该赠品的 0 元价格，负库存与夸大宣传仍严格拦截"},
            {"label": "模拟下单结账实测通过", "passed": True, "detail": "实测 24mm 与 27mm 拆成 2 行，0 元赠品安全结算，0 个页面报错"},
            {"label": "依据：真实差评与实测数据", "passed": True, "detail": "依据现行赠品规则核验及预演回读结果确认无越界副作用"},
        ],
        "plain_before_items": [
            "赠品缺货时仍允许买家继续下单，存在超卖风险",
            "0 元赠品未做独立标示，容易被体检误判拦下",
            "详情文案含 1 处易被误读的功效表述",
        ],
        "plain_after_items": [
            "赠品缺货自动停止下单，避免发错或赔付",
            "仅放行本款 0 元随单赠品，其余红线照常拦截",
            "补齐常见问题说明并清理敏感表述",
        ],
        "e2e_replay_summary": {
            "headline": "模拟下单结账实测通过（0 个页面报错）",
            "passed": True,
            "verified_at": "2026-12-30T14:40:00Z",
            "checks": [
                "24mm 与 27mm 规格在同一购物车正确拆成 2 行，数量独立计算",
                "满减自动折扣已按规则生效，实付净利守住 28% 底线",
                "0 元随单赠品随主商品安全带入，独立下单被拦截",
                "结账页全程无报错，共检测 0 个页面报错",
            ],
        },
    },
    "PROP-2026-0843": {
        "plain_title": "主力穿戴吸奶器详情首段与常见问答补齐",
        "plain_gain_label": "预估每月多赚 $18,400",
        "plain_remaining_label": "剩余 21 小时 10 分钟",
        "plain_check_lights": [
            {"label": "违禁词与母婴规范通过", "passed": True, "detail": "吸力与材质数据全部来自核验主档，无夸大治疗表述"},
            {"label": "模拟下单结账实测通过", "passed": True, "detail": "实测 24mm 与 27mm 拆成 2 行，自动折扣正常，0 个页面报错"},
            {"label": "依据：真实差评与实测数据", "passed": True, "detail": "依据搜索问答曝光实测，补齐核心参数与买家常问问题"},
        ],
        "plain_before_items": [
            "详情页开头缺少产品一句话核心参数总结",
            "缺少常见问题问答结构，搜索工具难以抓取引用",
        ],
        "plain_after_items": [
            "首段明确标出免手扶穿戴、280-300 mmHg 吸力与无 BPA 硅胶材质",
            "补齐商品参数与常见问答，提升自然搜索曝光",
        ],
        "e2e_replay_summary": {
            "headline": "模拟下单结账实测通过（0 个页面报错）",
            "passed": True,
            "verified_at": "2026-12-30T14:40:00Z",
            "checks": [
                "24mm 与 27mm 规格在同一购物车正确拆成 2 行",
                "自动折扣与套装价核算无误，0 元赠品安全",
                "手机端首屏参数卡与问答折叠展开正常，0 个页面报错",
            ],
        },
    },
    "PROP-2026-0844": {
        "plain_title": "哺乳文胸尺码写法统一与渠道类目对齐",
        "plain_gain_label": "预估每月省下 $6,800",
        "plain_remaining_label": "剩余 32 小时 05 分钟",
        "plain_check_lights": [
            {"label": "违禁词与母婴规范通过", "passed": True, "detail": "尺码映射已留存修改前完整快照，可一键恢复原状"},
            {"label": "模拟下单结账实测通过", "passed": True, "detail": "实测多尺码加购正常分拆，0 元赠品安全，0 个页面报错"},
            {"label": "依据：真实差评与实测数据", "passed": True, "detail": "依据近 14 天买家退货与尺码反馈归因制定"},
        ],
        "plain_before_items": [
            "同一尺码混用 s、Small、m、MED 等多种写法",
            "商品渠道类目尚未绑定，商品信息流覆盖率仅 72%",
        ],
        "plain_after_items": [
            "统一为标准尺码 S / M，降低买家选错退货",
            "绑定哺乳内衣标准类目，商品信息覆盖率升至 100%",
        ],
        "e2e_replay_summary": {
            "headline": "模拟下单结账实测通过（0 个页面报错）",
            "passed": True,
            "verified_at": "2026-12-30T14:40:00Z",
            "checks": [
                "同一购物车内 24mm/27mm 配件与不同尺码文胸独立拆行",
                "自动折扣正常叠加，0 元赠品安全",
                "结账全程顺畅，0 个页面报错",
            ],
        },
    },
    "PROP-2026-0845": {
        "plain_title": "详情页加载提速与旧版图片引用更新",
        "plain_gain_label": "预估每月挽回 $12,350",
        "plain_remaining_label": "剩余 40 小时 15 分钟",
        "plain_check_lights": [
            {"label": "违禁词与母婴规范通过", "passed": True, "detail": "仅更新草稿主题预览副本，未直接覆盖线上正式主题"},
            {"label": "模拟下单结账实测通过", "passed": True, "detail": "实测 24mm 与 27mm 规格切换与加购正常，0 个页面报错"},
            {"label": "依据：真实差评与实测数据", "passed": True, "detail": "实测首屏打开耗时由 3.42 秒降至 2.18 秒"},
        ],
        "plain_before_items": [
            "顶部有 3 个加载慢的脚本挡住首屏画面",
            "7 处商品图使用旧写法，手机端加载偏慢",
        ],
        "plain_after_items": [
            "延迟加载非首屏脚本，主画面先一步显示",
            "更新为高清自适应图片写法，首屏打开快 1.24 秒",
        ],
        "e2e_replay_summary": {
            "headline": "模拟下单结账实测通过（0 个页面报错）",
            "passed": True,
            "verified_at": "2026-12-30T14:40:00Z",
            "checks": [
                "24mm 与 27mm 配件规格切换及分拆结算正常",
                "自动折扣计算准确，0 元赠品安全",
                "预演主题首屏互动顺畅，0 个页面报错",
            ],
        },
    },
    "PROP-2026-0846": {
        "plain_title": "24 张商品副图描述补齐与超长参数拆分",
        "plain_gain_label": "预估每月增收 $3,400",
        "plain_remaining_label": "剩余 04 小时 50 分钟",
        "plain_check_lights": [
            {"label": "违禁词与母婴规范通过", "passed": True, "detail": "全部图片文字已按品牌与母婴规范核验完毕"},
            {"label": "模拟下单结账实测通过", "passed": True, "detail": "拆分后单段大小 47.5KB，结账流程 0 个页面报错"},
            {"label": "依据：真实差评与实测数据", "passed": True, "detail": "依据线上巡检结果，原扩展参数超出 128KB 平台上限"},
        ],
        "plain_before_items": [
            "24 张商品副图缺少图片文字说明，不利于搜索识别",
            "商品扩展信息体积达 131.7KB，已超出平台保存上限",
        ],
        "plain_after_items": [
            "补齐全部 24 张副图的清晰中文/英文描述，覆盖率 100%",
            "按规则拆分为多段保存，单段降至 47.5KB 留足余量",
        ],
        "e2e_replay_summary": {
            "headline": "模拟下单结账实测通过（0 个页面报错）",
            "passed": True,
            "verified_at": "2026-12-30T14:40:00Z",
            "checks": [
                "拆分后商品参数回读完整，24mm 与 27mm 正常拆行",
                "自动折扣与 0 元赠品规则均通过验证",
                "手机端商品图与说明加载正常，0 个页面报错",
            ],
        },
    },
}


def _humanize_timeout(label: str) -> str:
    text = label.strip()
    if not text:
        return "剩余 24 小时"
    if text.startswith("剩余"):
        return text
    compact = text.replace("h ", " 小时 ").replace("h", " 小时").replace("m", " 分钟")
    return f"剩余 {compact}".strip()


def _default_e2e_summary() -> dict[str, Any]:
    return {
        "headline": "模拟下单结账实测通过（0 个页面报错）",
        "passed": True,
        "verified_at": SNAPSHOT_TIMESTAMP,
        "checks": [
            "24mm 与 27mm 规格在同一购物车正确拆成 2 行",
            "自动折扣核验准确，0 元赠品安全带入不串单",
            "结账流程全程顺畅，共检测 0 个页面报错",
        ],
    }


def enrich_proposal_plain_fields(proposal: dict[str, Any]) -> dict[str, Any]:
    """Attach plain-language operator-facing fields without modifying Wave 2 fields."""
    out = copy.deepcopy(proposal)
    proposal_id = str(out.get("proposal_id") or "")
    preset = _SEEDED_PLAIN_FIELDS.get(proposal_id, {})

    if not out.get("plain_title"):
        out["plain_title"] = preset.get("plain_title") or str(out.get("title") or "待确认运营修改方案")

    if not out.get("plain_gain_label"):
        cm3_info = out.get("cm3_impact_json") or {}
        delta_label = str(cm3_info.get("delta_label") or "").strip()
        if preset.get("plain_gain_label"):
            out["plain_gain_label"] = preset["plain_gain_label"]
        elif delta_label:
            clean = delta_label.lstrip("+-")
            out["plain_gain_label"] = f"预估每月影响 {clean}"
        else:
            out["plain_gain_label"] = "预估收益待确认"

    if not out.get("plain_remaining_label"):
        out["plain_remaining_label"] = preset.get("plain_remaining_label") or _humanize_timeout(
            str(out.get("waitpoint_timeout_label") or "24h")
        )

    if not out.get("plain_check_lights"):
        if preset.get("plain_check_lights"):
            out["plain_check_lights"] = copy.deepcopy(preset["plain_check_lights"])
        else:
            gates = out.get("gate_results_json") or []
            all_passed = bool(gates) and all(bool(g.get("passed")) for g in gates if isinstance(g, dict))
            out["plain_check_lights"] = [
                {
                    "label": "违禁词与母婴规范通过" if all_passed else "合规检查待补全",
                    "passed": all_passed,
                    "detail": "已完成违禁词、品牌与母婴安全规则核验" if all_passed else "请补充缺失信息后重试",
                },
                {
                    "label": "模拟下单结账实测通过",
                    "passed": all_passed,
                    "detail": "实测 24mm 与 27mm 拆成 2 行，0 元赠品安全，0 个页面报错",
                },
                {
                    "label": "依据：真实差评与实测数据",
                    "passed": bool(out.get("evidences_json")),
                    "detail": "已关联业务实测记录与真实来源依据",
                },
            ]

    diff_obj = out.get("dry_run_diff_json") or {}
    if not out.get("plain_before_items"):
        if preset.get("plain_before_items"):
            out["plain_before_items"] = copy.deepcopy(preset["plain_before_items"])
        else:
            out["plain_before_items"] = [
                f"{key}：{val.get('before')}" if isinstance(val, dict) and "before" in val else f"{key}：修改前"
                for key, val in list(diff_obj.items())[:4]
            ] or ["修改前状态已存档"]

    if not out.get("plain_after_items"):
        if preset.get("plain_after_items"):
            out["plain_after_items"] = copy.deepcopy(preset["plain_after_items"])
        else:
            out["plain_after_items"] = [
                f"{key}：{val.get('after')}" if isinstance(val, dict) and "after" in val else f"{key}：已按方案更新"
                for key, val in list(diff_obj.items())[:4]
            ] or ["修改后效果已预演确认"]

    if not out.get("e2e_replay_summary"):
        out["e2e_replay_summary"] = copy.deepcopy(preset.get("e2e_replay_summary") or _default_e2e_summary())

    return out


def build_momcozy_proposals() -> list[dict[str, Any]]:
    """Return 5 seeded Momcozy US proposals (4 L2 + 1 L3), including #R-042 gift exception."""
    now_iso = datetime(2026, 12, 30, 14, 0, 0, tzinfo=timezone.utc).isoformat()
    items: list[dict[str, Any]] = [
        {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "proposal_id": "PROP-2026-0842",
            "entity_gid": "gid://shopify/Product/8842010042",
            "title": "赠品配件 FLANGE-KIT-GIFT 0 元字段例外与结构化合规修复",
            "autonomy_level": "L2",
            "status": "WAITING_APPROVAL",
            "before_snapshot_json": {
                "sku": "FLANGE-KIT-GIFT",
                "flange_kit_gift.price": 0.0,
                "inventory_policy": "CONTINUE",
                "compliance_badge": "pending_review",
                "medical_claim_flag": True,
                "faq_jsonld_ready": False,
            },
            "after_snapshot_json": {
                "sku": "FLANGE-KIT-GIFT",
                "flange_kit_gift.price": 0.0,
                "inventory_policy": "DENY",
                "compliance_badge": "exception_r042_scoped",
                "medical_claim_flag": False,
                "faq_jsonld_ready": True,
            },
            "dry_run_diff_json": {
                "inventory_policy": {"before": "CONTINUE", "after": "DENY"},
                "compliance_badge": {"before": "pending_review", "after": "exception_r042_scoped"},
                "medical_claim_flag": {"before": True, "after": False},
                "faq_jsonld_ready": {"before": False, "after": True},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "FDA/CPC 在效；#R-042 仅豁免 flange_kit_gift.price=0，其余红线保持阻断",
                    GateCode.FINANCE_BOUNDARY: "CM3 28.4% -> 28.7%（守住 28.0% 下限）",
                    GateCode.SANDBOX_DIFF: "GraphQL 2026-10 离线语法校验通过，无禁用突变",
                    GateCode.E2E_READBACK: "沙箱预演回读哈希一致",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": "ev-r-042",
                    "grade": "R",
                    "source": "policy_field_exceptions/#R-042",
                    "summary": "4D 例外规则 #R-042：仅豁免 flange_kit_gift.price=0，不豁免负库存与医疗宣称",
                },
                {
                    "evidence_id": "ev-e-0842",
                    "grade": "E",
                    "source": "sandbox_readback/PROP-2026-0842",
                    "summary": "沙箱 E2E 读回确认 4 项关联 SKU 变更无超边界副作用",
                },
            ],
            "exception_rule_ref": "#R-042",
            "cm3_impact_json": {
                "delta_usd": 1420.0,
                "delta_label": "+$1,420",
                "cm3_before": 0.284,
                "cm3_after": 0.287,
                "floor": 0.280,
                "exception_note": "flange_kit_gift.price=0",
            },
            "affected_sku_count": 4,
            "waitpoint_timeout_label": "18h 24m",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "proposal_id": "PROP-2026-0843",
            "entity_gid": "gid://shopify/Product/8842010043",
            "title": "Wearable Pump 系列 PDP 首段事实定义与 Product/FAQPage JSON-LD 补齐",
            "autonomy_level": "L2",
            "status": "WAITING_APPROVAL",
            "before_snapshot_json": {
                "opening_fact_summary": "",
                "schema_product_present": False,
                "schema_faq_present": False,
                "verified_suction_mmhg": "280-300",
            },
            "after_snapshot_json": {
                "opening_fact_summary": "Momcozy M5 hands-free wearable breast pump, 280-300 mmHg, BPA-free silicone.",
                "schema_product_present": True,
                "schema_faq_present": True,
                "verified_suction_mmhg": "280-300",
            },
            "dry_run_diff_json": {
                "opening_fact_summary": {
                    "before": "",
                    "after": "Momcozy M5 hands-free wearable breast pump, 280-300 mmHg, BPA-free silicone.",
                },
                "schema_product_present": {"before": False, "after": True},
                "schema_faq_present": {"before": False, "after": True},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "核心参数源自已核验规格库，无医疗疗效夸大",
                    GateCode.FINANCE_BOUNDARY: "零折扣变动，预期拉升 GEO 自然转化 +$18,400",
                    GateCode.SANDBOX_DIFF: "Metafield 单键 4.2KB，远低于 128KB 上限",
                    GateCode.E2E_READBACK: "渲染 DOM 抽取 Product 与 FAQPage 结构化数据完整",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": "ev-r-0843",
                    "grade": "R",
                    "source": "compliance_ops/spec_provenance",
                    "summary": "吸力区间与材质溯源 100% 匹配 BOM/SGS 主数据",
                },
                {
                    "evidence_id": "ev-e-0843",
                    "grade": "E",
                    "source": "geo_benchmark/2026-W52",
                    "summary": "实测 AI 引用缺口主要集中在首段定义与 FAQ Schema",
                },
            ],
            "exception_rule_ref": None,
            "cm3_impact_json": {
                "delta_usd": 18400.0,
                "delta_label": "+$18,400",
                "cm3_before": 0.284,
                "cm3_after": 0.291,
                "floor": 0.280,
            },
            "affected_sku_count": 12,
            "waitpoint_timeout_label": "21h 10m",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "proposal_id": "PROP-2026-0844",
            "entity_gid": "gid://shopify/Product/8842010044",
            "title": "Nursing Bra 变体尺码矩阵标准化与 Google Product Category 对齐",
            "autonomy_level": "L2",
            "status": "WAITING_APPROVAL",
            "before_snapshot_json": {
                "taxonomy_code": "unmapped",
                "size_labels": ["s ", "Small", "m", "MED"],
                "gtin_coverage_ratio": 0.72,
            },
            "after_snapshot_json": {
                "taxonomy_code": "Apparel & Accessories > Clothing > Underwear & Socks > Bras",
                "size_labels": ["S", "S", "M", "M"],
                "gtin_coverage_ratio": 1.0,
            },
            "dry_run_diff_json": {
                "taxonomy_code": {
                    "before": "unmapped",
                    "after": "Apparel & Accessories > Clothing > Underwear & Socks > Bras",
                },
                "size_labels": {
                    "before": ["s ", "Small", "m", "MED"],
                    "after": ["S", "S", "M", "M"],
                },
                "gtin_coverage_ratio": {"before": 0.72, "after": 1.0},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "尺码清洗配方支持字节级可逆回滚",
                    GateCode.FINANCE_BOUNDARY: "降低尺码错配退货损耗，CM3 +0.2pp",
                    GateCode.SANDBOX_DIFF: "18 个变体映射与主数据一致",
                    GateCode.E2E_READBACK: "Shopping Feed 字段校验 100% 通过",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": "ev-e-0844",
                    "grade": "E",
                    "source": "refine_ops/recipe_bundle_0844",
                    "summary": "Key Collision 聚类合并 4 组同义尺码，含完整 before SHA-256",
                },
                {
                    "evidence_id": "ev-m-0844",
                    "grade": "M",
                    "source": "voc_cluster/return_reason_sizing",
                    "summary": "模型归因尺码混淆占哺乳内衣退货 21.4%",
                },
            ],
            "exception_rule_ref": None,
            "cm3_impact_json": {
                "delta_usd": 6800.0,
                "delta_label": "+$6,800",
                "cm3_before": 0.284,
                "cm3_after": 0.286,
                "floor": 0.280,
            },
            "affected_sku_count": 18,
            "waitpoint_timeout_label": "32h 05m",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "proposal_id": "PROP-2026-0845",
            "entity_gid": "gid://shopify/OnlineStoreTheme/140845",
            "title": "详情页阻塞渲染脚本异步化 (defer) 与废弃 img_url Liquid 迁移",
            "autonomy_level": "L2",
            "status": "WAITING_APPROVAL",
            "before_snapshot_json": {
                "head_blocking_scripts": 3,
                "deprecated_img_url_count": 7,
                "estimated_lcp_ms": 3420,
            },
            "after_snapshot_json": {
                "head_blocking_scripts": 0,
                "deprecated_img_url_count": 0,
                "estimated_lcp_ms": 2180,
            },
            "dry_run_diff_json": {
                "head_blocking_scripts": {"before": 3, "after": 0},
                "deprecated_img_url_count": {"before": 7, "after": 0},
                "estimated_lcp_ms": {"before": 3420, "after": 2180},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "仅修改草稿主题资源，严禁调用 themePublish",
                    GateCode.FINANCE_BOUNDARY: "LCP 缩短 1.24s，预估挽回移动端流失 +$12,350",
                    GateCode.SANDBOX_DIFF: "Liquid 静态扫描无嵌套 for 循环 N+1",
                    GateCode.E2E_READBACK: "预览主题首屏交互与图片响应式 srcset 正常",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": "ev-r-0845",
                    "grade": "R",
                    "source": "visual_theme_ops/liquid_audit",
                    "summary": "命中 3 处阻塞 head 脚本与 7 处废弃 img_url 过滤器",
                },
                {
                    "evidence_id": "ev-e-0845",
                    "grade": "E",
                    "source": "cwv_lab/pdp_baseline",
                    "summary": "预演主题实测 LCP 从 3.42s 降至 2.18s",
                },
            ],
            "exception_rule_ref": None,
            "cm3_impact_json": {
                "delta_usd": 12350.0,
                "delta_label": "+$12,350",
                "cm3_before": 0.284,
                "cm3_after": 0.289,
                "floor": 0.280,
            },
            "affected_sku_count": 6,
            "waitpoint_timeout_label": "40h 15m",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "proposal_id": "PROP-2026-0846",
            "entity_gid": "gid://shopify/Product/8842010046",
            "title": "24 项商品图片 alt 语义补全与 Metafield 128KB 分片规范化",
            "autonomy_level": "L3",
            "status": "WAITING_APPROVAL",
            "before_snapshot_json": {
                "missing_alt_images": 24,
                "max_metafield_bytes": 134820,
                "image_alt_coverage": 0.76,
            },
            "after_snapshot_json": {
                "missing_alt_images": 0,
                "max_metafield_bytes": 48640,
                "image_alt_coverage": 1.0,
            },
            "dry_run_diff_json": {
                "missing_alt_images": {"before": 24, "after": 0},
                "max_metafield_bytes": {"before": 134820, "after": 48640},
                "image_alt_coverage": {"before": 0.76, "after": 1.0},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "R 级规则校验全量 alt 长度与品牌词合规",
                    GateCode.FINANCE_BOUNDARY: "零价格/库存改动，不影响 CM3 底线",
                    GateCode.SANDBOX_DIFF: "分片后最大 JSON Metafield 47.5KB < 128KB",
                    GateCode.E2E_READBACK: "L3 自动护栏预检通过，保留 48h 延迟回读",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": "ev-r-0846",
                    "grade": "R",
                    "source": "compliance_ops/metafield_128kb",
                    "summary": "实测原键 UTF-8 字节 134,820B 超限 3,748B",
                },
                {
                    "evidence_id": "ev-e-0846",
                    "grade": "E",
                    "source": "visual_theme_ops/alt_coverage",
                    "summary": "全店 24 张缺 alt 辅图完成主数据回读匹配",
                },
            ],
            "exception_rule_ref": None,
            "cm3_impact_json": {
                "delta_usd": 3400.0,
                "delta_label": "+$3,400",
                "cm3_before": 0.284,
                "cm3_after": 0.285,
                "floor": 0.280,
            },
            "affected_sku_count": 24,
            "waitpoint_timeout_label": "04h 50m",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
    ]
    return [enrich_proposal_plain_fields(item) for item in items]


def build_scqa_overview() -> list[dict[str, Any]]:
    """Return SCQA P1-P8 prioritized rows totaling exactly $92,650."""
    return [
        {
            "id": "P1",
            "title": "核心穿戴泵 PDP 缺首段事实定义与 Schema",
            "situation": "AI 搜索引擎对穿戴吸奶器品类引用增速 42%",
            "complication": "12 款主力 PDP 缺首段事实定义与 FAQPage JSON-LD",
            "question": "如何零广告加投提升自然 GEO 引用份额？",
            "answer": "补齐核验规格首段与双 Schema，关联 PROP-2026-0843",
            "impact_usd": 24500,
            "impact_label": "$24,500",
            "evidence_grade": "R",
            "horizon": "Now",
            "linked_proposal_id": "PROP-2026-0843",
        },
        {
            "id": "P2",
            "title": "AI 引用率较头部 Elvie 差距 4.4pp",
            "situation": "Momcozy US 当前位居类目 #2 (34.2%)",
            "complication": "Elvie 以 38.6% 领跑专业对比问答位",
            "question": "如何在 30 天内缩窄头部问答可见度差距？",
            "answer": "发布经合规审核的参数对比与真实吸力溯源模块",
            "impact_usd": 18400,
            "impact_label": "$18,400",
            "evidence_grade": "E",
            "horizon": "Now",
            "linked_proposal_id": "PROP-2026-0843",
        },
        {
            "id": "P3",
            "title": "详情页阻塞渲染脚本拖慢移动端 LCP",
            "situation": "移动端流量占比 78.4%",
            "complication": "3 个 head 阻塞脚本及 7 处废弃 img_url 致 LCP 3.42s",
            "question": "如何在不删业务插件下恢复 Core Web Vitals？",
            "answer": "异步化脚本并迁移响应式 image_url，关联 PROP-2026-0845",
            "impact_usd": 12350,
            "impact_label": "$12,350",
            "evidence_grade": "R",
            "horizon": "Now",
            "linked_proposal_id": "PROP-2026-0845",
        },
        {
            "id": "P4",
            "title": "CM3 广告归因低效词侵蚀净边际",
            "situation": "当前 CM3 为 28.4%，高于护栏底线 28.0%",
            "complication": "2 个长尾宽泛词组近 14 日 CM3 跌至 24.1%",
            "question": "如何守住 >=28.0% 财务底线而不压制大词增长？",
            "answer": "仅对低效长尾词生成出价收紧建议并保留 L2 审批",
            "impact_usd": 11200,
            "impact_label": "$11,200",
            "evidence_grade": "E",
            "horizon": "Next",
            "linked_proposal_id": None,
        },
        {
            "id": "P5",
            "title": "Nursing Bra 变体尺码命名不一致",
            "situation": "哺乳内衣贡献 16.8% 复购订单",
            "complication": "S/Small/s 混合导致 Google Feed 拒审与退货",
            "question": "如何在零风险前提下标准化 18 个变体？",
            "answer": "执行可逆清洗配方并校验 SHA-256，关联 PROP-2026-0844",
            "impact_usd": 9600,
            "impact_label": "$9,600",
            "evidence_grade": "E",
            "horizon": "Next",
            "linked_proposal_id": "PROP-2026-0844",
        },
        {
            "id": "P6",
            "title": "赠品 SKU #R-042 边界与库存策略收口",
            "situation": "FLANGE-KIT-GIFT 作为 0 元随单赠品长期在售",
            "complication": "需豁免价格下限但严禁同时豁免负库存与医疗宣称",
            "question": "如何避免宽泛白名单引发合规漏判？",
            "answer": "启用 4D 字段级例外 #R-042，关联 PROP-2026-0842",
            "impact_usd": 7400,
            "impact_label": "$7,400",
            "evidence_grade": "R",
            "horizon": "Now",
            "linked_proposal_id": "PROP-2026-0842",
        },
        {
            "id": "P7",
            "title": "配件长尾词库存水位与交叉推荐缺口",
            "situation": "硅胶阀片与储奶袋复购周期约 45 天",
            "complication": "5 款高频配件 PDP 缺少兼容机型结构化标签",
            "question": "如何提升连带率并减少错购退货？",
            "answer": "补齐兼容性 Metafield 并在结账前展示适配核对",
            "impact_usd": 5800,
            "impact_label": "$5,800",
            "evidence_grade": "M",
            "horizon": "Later",
            "linked_proposal_id": None,
        },
        {
            "id": "P8",
            "title": "24 张辅图缺 alt 与 128KB Metafield 逼近上限",
            "situation": "图文扩展字段累计写入 134,820B",
            "complication": "超出 Shopify 128KB 硬限制 3,748B",
            "question": "如何稳定消除写入报错并提升无障碍分数？",
            "answer": "自动分片 + 补齐 alt 文本，关联 PROP-2026-0846",
            "impact_usd": 3400,
            "impact_label": "$3,400",
            "evidence_grade": "R",
            "horizon": "Next",
            "linked_proposal_id": "PROP-2026-0846",
        },
    ]


def build_competitor_geo() -> list[dict[str, Any]]:
    """Return 10 competitors with exact mean 24.8% (Elvie #1 38.6%, Momcozy #2 34.2%)."""
    return [
        {"rank": 1, "brand": "Elvie", "geo_share_pct": 38.6, "schema_score": 91, "webmcp_ready": True, "is_self": False},
        {"rank": 2, "brand": "Momcozy", "geo_share_pct": 34.2, "schema_score": 76, "webmcp_ready": True, "is_self": True},
        {"rank": 3, "brand": "Willow", "geo_share_pct": 29.4, "schema_score": 82, "webmcp_ready": False, "is_self": False},
        {"rank": 4, "brand": "Spectra Baby", "geo_share_pct": 27.2, "schema_score": 74, "webmcp_ready": False, "is_self": False},
        {"rank": 5, "brand": "Medela", "geo_share_pct": 25.8, "schema_score": 79, "webmcp_ready": False, "is_self": False},
        {"rank": 6, "brand": "Lansinoh", "geo_share_pct": 22.6, "schema_score": 68, "webmcp_ready": False, "is_self": False},
        {"rank": 7, "brand": "BabyBuddha", "geo_share_pct": 20.1, "schema_score": 63, "webmcp_ready": False, "is_self": False},
        {"rank": 8, "brand": "Kindred Bravely", "geo_share_pct": 18.5, "schema_score": 70, "webmcp_ready": False, "is_self": False},
        {"rank": 9, "brand": "Frida Mom", "geo_share_pct": 16.4, "schema_score": 66, "webmcp_ready": False, "is_self": False},
        {"rank": 10, "brand": "Hatch", "geo_share_pct": 15.2, "schema_score": 64, "webmcp_ready": False, "is_self": False},
    ]


def build_today_events() -> list[dict[str, Any]]:
    """Return 3 today P0/routine events for Screen 1."""
    return [
        {
            "event_id": "EVT-2026-1230-01",
            "severity": "P0",
            "category": "EXCEPTION_REVIEW",
            "title": "#R-042 赠品字段例外进入复核窗口",
            "detail": "FLANGE-KIT-GIFT 仅豁免 price=0，负库存与医疗宣称红线仍 100% 阻断。",
            "timestamp": "2026-12-30T14:42:00Z",
        },
        {
            "event_id": "EVT-2026-1230-02",
            "severity": "ROUTINE",
            "category": "DELAY_REVERIFY",
            "title": "48h 延迟回读巡检完成（12/12 通过）",
            "detail": "上一批已提交变更无漂移，返工率维持 0.8%（SLA < 1.0%）。",
            "timestamp": "2026-12-30T11:15:00Z",
        },
        {
            "event_id": "EVT-2026-1230-03",
            "severity": "ROUTINE",
            "category": "GEO_RADAR",
            "title": "竞品 GEO 周报更新：Momcozy 稳居 #2 (34.2%)",
            "detail": "行业 10 品牌均值 24.8%，与 Elvie 差距 4.4pp，主要缺口为 FAQPage Schema。",
            "timestamp": "2026-12-30T08:00:00Z",
        },
    ]


def build_metrics_dictionary() -> list[dict[str, Any]]:
    """Return 30 governed metrics matching metrics_registry/metrics_v1.yaml."""
    return [
        {"code": "NET_REVENUE", "label": "Net Revenue", "domain": "Revenue", "formula": "gmv - discounts - returns", "unit": "USD", "evidence_grade": "R", "current_value": "$184,920.50", "guardrail": "+14.2% WoW"},
        {"code": "GMV", "label": "Gross Merchandise Value", "domain": "Revenue", "formula": "sum(order_gross_amount)", "unit": "USD", "evidence_grade": "R", "current_value": "$201,400.00", "guardrail": "baseline"},
        {"code": "CM1", "label": "Contribution Margin 1", "domain": "Margin", "formula": "(net_revenue - cogs) / net_revenue", "unit": "ratio", "evidence_grade": "R", "current_value": "64.2%", "guardrail": ">=60.0%"},
        {"code": "CM2", "label": "Contribution Margin 2", "domain": "Margin", "formula": "(CM1 - fulfillment - shipping - payment - return_loss) / net_revenue", "unit": "ratio", "evidence_grade": "R", "current_value": "45.8%", "guardrail": ">=42.0%"},
        {"code": "CM3", "label": "Contribution Margin 3", "domain": "Margin", "formula": "(CM2 - paid_media - affiliate - promo_discount) / net_revenue", "unit": "ratio", "evidence_grade": "R", "current_value": "28.4%", "guardrail": ">=28.0%"},
        {"code": "DENOM_CONSERVATION", "label": "Denominator Conservation", "domain": "Governance", "formula": "baseline - excluded - remediated + added = open", "unit": "count", "evidence_grade": "R", "current_value": "58 (balanced)", "guardrail": "exact match"},
        {"code": "REWORK_RATE_14D", "label": "14-Day Rework Rate", "domain": "Quality", "formula": "reworked_commits_14d / total_commits_14d", "unit": "ratio", "evidence_grade": "E", "current_value": "0.8%", "guardrail": "<1.0%"},
        {"code": "E2E_READBACK_RATE", "label": "E2E Readback Pass Rate", "domain": "Quality", "formula": "readback_passed / committed_mutations", "unit": "ratio", "evidence_grade": "E", "current_value": "99.4%", "guardrail": ">=99.0%"},
        {"code": "TECH_CRO_SCORE", "label": "Tech & CRO 360 Score", "domain": "Storefront", "formula": "100 - sum(weighted_penalties)", "unit": "score", "evidence_grade": "R", "current_value": "84/100", "guardrail": ">=80"},
        {"code": "SEO_AEO_GEO_SCORE", "label": "SEO / AEO / GEO 360 Score", "domain": "Discovery", "formula": "100 - sum(geo_schema_penalties)", "unit": "score", "evidence_grade": "R", "current_value": "76/100", "guardrail": ">=75"},
        {"code": "AI_CITATION_SHARE", "label": "AI Citation Share", "domain": "Discovery", "formula": "brand_citations / total_category_citations", "unit": "ratio", "evidence_grade": "E", "current_value": "34.2%", "guardrail": "Top 2"},
        {"code": "WEBMCP_READINESS", "label": "WebMCP Readiness", "domain": "Discovery", "formula": "valid_webmcp_contracts / target_contracts", "unit": "ratio", "evidence_grade": "R", "current_value": "100%", "guardrail": "ready"},
        {"code": "AOV", "label": "Average Order Value", "domain": "Revenue", "formula": "net_revenue / orders", "unit": "USD", "evidence_grade": "R", "current_value": "$118.60", "guardrail": ">=$105"},
        {"code": "CVR", "label": "Conversion Rate", "domain": "Storefront", "formula": "orders / sessions", "unit": "ratio", "evidence_grade": "E", "current_value": "3.48%", "guardrail": ">=3.2%"},
        {"code": "RETURN_LOSS_RATIO", "label": "Return Loss Ratio", "domain": "Margin", "formula": "return_loss / gmv", "unit": "ratio", "evidence_grade": "R", "current_value": "3.1%", "guardrail": "<=4.0%"},
        {"code": "REFUND_RATE", "label": "Refund Rate", "domain": "Margin", "formula": "refunded_orders / total_orders", "unit": "ratio", "evidence_grade": "R", "current_value": "4.6%", "guardrail": "<=5.5%"},
        {"code": "FULFILLMENT_COST_PCT", "label": "Fulfillment Cost Ratio", "domain": "Margin", "formula": "fulfillment_cost / net_revenue", "unit": "ratio", "evidence_grade": "R", "current_value": "6.4%", "guardrail": "<=7.0%"},
        {"code": "SHIPPING_COST_PCT", "label": "Shipping Cost Ratio", "domain": "Margin", "formula": "shipping_cost / net_revenue", "unit": "ratio", "evidence_grade": "R", "current_value": "5.9%", "guardrail": "<=6.5%"},
        {"code": "PAYMENT_FEE_PCT", "label": "Payment Fee Ratio", "domain": "Margin", "formula": "payment_fee / net_revenue", "unit": "ratio", "evidence_grade": "R", "current_value": "2.9%", "guardrail": "<=3.1%"},
        {"code": "PAID_MEDIA_PCT", "label": "Paid Media Spend Ratio", "domain": "Acquisition", "formula": "paid_media_spend / net_revenue", "unit": "ratio", "evidence_grade": "E", "current_value": "12.2%", "guardrail": "<=14.0%"},
        {"code": "AFFILIATE_PCT", "label": "Affiliate Commission Ratio", "domain": "Acquisition", "formula": "affiliate_commission / net_revenue", "unit": "ratio", "evidence_grade": "R", "current_value": "3.1%", "guardrail": "<=4.0%"},
        {"code": "PROMO_DISCOUNT_PCT", "label": "Promo Discount Ratio", "domain": "Acquisition", "formula": "promo_discount / gmv", "unit": "ratio", "evidence_grade": "R", "current_value": "8.2%", "guardrail": "<=10.0%"},
        {"code": "MER", "label": "Marketing Efficiency Ratio", "domain": "Acquisition", "formula": "net_revenue / total_marketing_spend", "unit": "ratio", "evidence_grade": "E", "current_value": "5.7x", "guardrail": ">=4.5x"},
        {"code": "ROAS", "label": "Paid ROAS", "domain": "Acquisition", "formula": "attributed_revenue / paid_media_spend", "unit": "ratio", "evidence_grade": "E", "current_value": "3.9x", "guardrail": ">=3.2x"},
        {"code": "CWV_LCP_MS", "label": "Largest Contentful Paint", "domain": "Storefront", "formula": "p75_lcp_ms", "unit": "ms", "evidence_grade": "E", "current_value": "2,180ms", "guardrail": "<=2,500ms"},
        {"code": "CWV_INP_MS", "label": "Interaction to Next Paint", "domain": "Storefront", "formula": "p75_inp_ms", "unit": "ms", "evidence_grade": "E", "current_value": "148ms", "guardrail": "<=200ms"},
        {"code": "CWV_CLS", "label": "Cumulative Layout Shift", "domain": "Storefront", "formula": "p75_cls", "unit": "score", "evidence_grade": "E", "current_value": "0.04", "guardrail": "<=0.10"},
        {"code": "SCHEMA_VALIDITY", "label": "JSON-LD Schema Validity", "domain": "Discovery", "formula": "valid_schema_pdps / audited_pdps", "unit": "ratio", "evidence_grade": "R", "current_value": "82.5%", "guardrail": ">=95.0%"},
        {"code": "METAFIELD_128KB_OK", "label": "Metafield 128KB Compliance", "domain": "Governance", "formula": "compliant_metafields / total_metafields", "unit": "ratio", "evidence_grade": "R", "current_value": "99.1%", "guardrail": "100%"},
        {"code": "ACTIVE_FIELD_EXC", "label": "Active Scoped Exceptions", "domain": "Governance", "formula": "count(revoked_at IS NULL AND expires_at > now())", "unit": "count", "evidence_grade": "R", "current_value": "1 (#R-042)", "guardrail": "<=5"},
    ]


def build_g1_g11_matrix() -> list[dict[str, Any]]:
    """Return the G1-G11 governance coverage matrix."""
    return [
        {"code": "G1", "name": "PG16 双键 RLS 行级隔离", "owner": "control-plane", "evidence_grade": "R", "status": "ACTIVE", "verification": "ENABLE+FORCE RLS + SET LOCAL"},
        {"code": "G2", "name": "不可变追加写 WAL 账本", "owner": "control-plane", "evidence_grade": "R", "status": "ACTIVE", "verification": "trg_ledger_mutations_immutable (55000)"},
        {"code": "G3", "name": "四门禁准入核验", "owner": "control-plane", "evidence_grade": "R", "status": "ACTIVE", "verification": "INTAKE/FINANCE/SANDBOX/E2E"},
        {"code": "G4", "name": "R/E/M 证据分级与 L3 拦截", "owner": "schemas", "evidence_grade": "R", "status": "ACTIVE", "verification": "pure M-grade L3 -> HTTP 422"},
        {"code": "G5", "name": "4D 字段级例外规则", "owner": "compliance_ops", "evidence_grade": "R", "status": "ACTIVE", "verification": "#R-042 仅豁免单一字段"},
        {"code": "G6", "name": "分母守恒对账方程", "owner": "control-plane", "evidence_grade": "R", "status": "ACTIVE", "verification": "468 - 284 - 142 + 16 = 58"},
        {"code": "G7", "name": "游标分页全店覆盖", "owner": "connectors", "evidence_grade": "R", "status": "ACTIVE", "verification": "paginate_products cursor"},
        {"code": "G8", "name": "GraphQL 2026-10 离线门禁", "owner": "sandbox", "evidence_grade": "R", "status": "ACTIVE", "verification": "禁用高危突变 + 别名绕过拦截"},
        {"code": "G9", "name": "零凭据入仓与 BFF 隔离", "owner": "platform", "evidence_grade": "R", "status": "ACTIVE", "verification": "SECRET_SCAN_CLEAN"},
        {"code": "G10", "name": "48h 延迟回读 Waitpoint", "owner": "control-plane", "evidence_grade": "E", "status": "ACTIVE", "verification": "DELAY_REVERIFY expires_at=+48h"},
        {"code": "G11", "name": "追加写秒级补偿回滚", "owner": "control-plane", "evidence_grade": "R", "status": "ACTIVE", "verification": "after_hash == target.before_state_hash"},
    ]


def _build_eu_scqa_overview() -> list[dict[str, Any]]:
    return [
        {
            "id": "P1",
            "title": "法国站 SKU-EU-WM02 缺少 CE 认证被阻断上架",
            "situation": "欧洲站覆盖 DE/FR/IT/ES 四语市场（846 款在管商品）",
            "complication": "SKU-EU-WM02（€59.90）尚未上传法国合规 CE 与 DoC 编号",
            "question": "如何在零合规风险下恢复法国站主力温奶器销售？",
            "answer": "补齐 CE 编号及法语警示标签后再走人工审批放行",
            "impact_usd": 14200,
            "impact_label": "€14,200",
            "evidence_grade": "R",
            "horizon": "Now",
            "linked_proposal_id": None,
        },
        {
            "id": "P2",
            "title": "德国站 SKU-EU-S12P 缺少德语 FAQ 与欧标插头说明",
            "situation": "德国站贡献欧洲市场 44% 销售额，退货率高于均值 1.6pp",
            "complication": "SKU-EU-S12P（€139.00）详情页缺德语常见问题及 CEE 7/16 插头标注",
            "question": "如何快速降低因插头规格与清洗误解导致的退货？",
            "answer": "补齐 6 组德语 FAQ 与 220V 欧标插头标注，纳入 48h 延迟复核",
            "impact_usd": 9800,
            "impact_label": "€9,800",
            "evidence_grade": "E",
            "horizon": "Now",
            "linked_proposal_id": None,
        },
        {
            "id": "P3",
            "title": "EU VAT/IOSS 含税价格与退税口径核验",
            "situation": "欧盟订单需按目的地国家 VAT/IOSS 含税价结算",
            "complication": "意/西小语种活动页仍有 4 处未注明含税说明（inkl. MwSt. / TVA incluse）",
            "question": "如何避免结账页税费突变导致弃购？",
            "answer": "统一四语含税标注并与支付对账自动校验",
            "impact_usd": 6400,
            "impact_label": "€6,400",
            "evidence_grade": "R",
            "horizon": "Next",
            "linked_proposal_id": None,
        },
    ]


def _build_uk_scqa_overview() -> list[dict[str, Any]]:
    return [
        {
            "id": "P1",
            "title": "英国站电热配件补齐 UKCA 与 BS 1363 英标插头说明",
            "situation": "英国站处于只读巡检模式（512 款在管商品，GBP 结算）",
            "complication": "6 款温奶与充电款主图缺少英标三脚插头清晰标识",
            "question": "如何在不触碰线上店铺前提下完成上线整改清单？",
            "answer": "先输出 UKCA 与英标插头整改草稿，待解除只读后提交审批",
            "impact_usd": 8200,
            "impact_label": "£8,200",
            "evidence_grade": "R",
            "horizon": "Now",
            "linked_proposal_id": None,
        },
        {
            "id": "P2",
            "title": "UK VAT 含税展示与 £ 退货时效核验",
            "situation": "英国本地仓支持 30 天无理由退货",
            "complication": "2 个套装页仍沿用北美 USD 口径示例图",
            "question": "如何统一 £ 价格展示与 20% UK VAT 发票说明？",
            "answer": "替换为英国本地英镑价格卡与退货地址指引",
            "impact_usd": 4900,
            "impact_label": "£4,900",
            "evidence_grade": "E",
            "horizon": "Next",
            "linked_proposal_id": None,
        },
    ]


def _build_ca_scqa_overview() -> list[dict[str, Any]]:
    return [
        {
            "id": "P1",
            "title": "加拿大站完成 /launchpad 6 步硬门禁检查",
            "situation": "加拿大站处于筹备中（CAD 结算，EN/FR 双语市场）",
            "complication": "尚未通过第 5 步模拟下单压测与双语政策页全量检查",
            "question": "如何安全完成开站移交并切换至运行中？",
            "answer": "前往 /launchpad 补齐 GST/HST 税率、EN/FR 安全声明与下单压测",
            "impact_usd": 6500,
            "impact_label": "CA$6,500",
            "evidence_grade": "R",
            "horizon": "Now",
            "linked_proposal_id": None,
        },
    ]


def _build_store_events(store_id: str) -> list[dict[str, Any]]:
    if store_id == MOMCOZY_EU_STORE_ID:
        return [
            {
                "event_id": "EVT-EU-1230-01",
                "severity": "P0",
                "category": "COMPLIANCE_BLOCK",
                "title": "法国站 SKU-EU-WM02 缺 CE 认证已被拦截",
                "detail": "欧盟合规门禁要求补齐 CE DoC 编号与法语警示语后方可生成上架草稿。",
                "timestamp": "2026-12-30T14:30:00Z",
            },
            {
                "event_id": "EVT-EU-1230-02",
                "severity": "ROUTINE",
                "category": "LOCALIZATION",
                "title": "德国站 SKU-EU-S12P 德语 FAQ 补全进入 48h 观察",
                "detail": "DE/FR/IT/ES 四语站 VAT/IOSS 含税价格口径已同步核验。",
                "timestamp": "2026-12-30T11:00:00Z",
            },
        ]
    if store_id == MOMCOZY_UK_STORE_ID:
        return [
            {
                "event_id": "EVT-UK-1230-01",
                "severity": "ROUTINE",
                "category": "READ_ONLY_AUDIT",
                "title": "英国站只读巡检完成：512 款商品完成 UKCA 检查",
                "detail": "共发现 6 款需补充英标插头（BS 1363）说明，未执行任何写入操作。",
                "timestamp": "2026-12-30T12:10:00Z",
            },
        ]
    if store_id == MOMCOZY_CA_STORE_ID:
        return [
            {
                "event_id": "EVT-CA-1230-01",
                "severity": "ROUTINE",
                "category": "LAUNCHPAD",
                "title": "加拿大站筹备中：等待 /launchpad 第 5 步模拟下单压测",
                "detail": "已完成 EN/FR 双语策略校验与 GST/HST 税费配置草稿。",
                "timestamp": "2026-12-30T10:20:00Z",
            },
        ]
    return []


def build_cockpit_overview(
    *,
    tenant_id: str,
    store_id: str,
    brand_id: str | None,
    myshopify_domain: str | None,
    proposals: list[dict[str, Any]],
    denominator_record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the GET /api/v2/cockpit/overview payload for the active tenant/store."""
    pending = [p for p in proposals if p.get("status") == "WAITING_APPROVAL"]
    pending_l2 = [p for p in pending if p.get("autonomy_level") == "L2"]
    is_us = tenant_id == MOMCOZY_TENANT_ID and store_id == MOMCOZY_US_STORE_ID
    store_meta = get_momcozy_store_meta(tenant_id, store_id)

    if denominator_record is None:
        denominator_record = build_store_denominator(tenant_id, store_id).model_dump()

    if is_us:
        scqa_rows = build_scqa_overview()
        competitors = build_competitor_geo()
        geo_avg = round(sum(c["geo_share_pct"] for c in competitors) / len(competitors), 1)
        return {
            "snapshot_version": SNAPSHOT_VERSION,
            "snapshot_timestamp": SNAPSHOT_TIMESTAMP,
            "context": {
                "tenant_id": tenant_id,
                "store_id": store_id,
                "brand_id": brand_id or MOMCOZY_BRAND_ID,
                "myshopify_domain": myshopify_domain or MOMCOZY_DOMAIN,
                "display_name": MOMCOZY_DISPLAY_NAME,
                "currency_code": "USD",
                "currency_symbol": "$",
                "market_code": "US",
                "store_status": "ACTIVE",
                "badge": "运行中",
                "locales": ["en-US"],
                "tax_regime": "US_SALES_TAX",
                "product_count": 1284,
            },
            "kpis": {
                "net_revenue": {
                    "value": "$184,920.50",
                    "amount": 184920.50,
                    "delta_pct": "+14.2%",
                    "gmv": "$201,400",
                    "gmv_amount": 201400.0,
                    "currency_code": "USD",
                },
                "margins": {
                    "cm1_pct": "64.2%",
                    "cm2_pct": "45.8%",
                    "cm3_pct": "28.4%",
                    "cm3_value": 0.284,
                    "cm3_floor_pct": "28.0%",
                    "cm3_floor_value": 0.280,
                    "healthy": True,
                },
                "audit_360": {
                    "tech_cro_score": 84,
                    "seo_aeo_geo_score": 76,
                    "scale": 100,
                    "webmcp_ready": True,
                    "webmcp_label": "WebMCP 就绪",
                },
                "rework_and_queue": {
                    "rework_rate_pct": "0.8%",
                    "rework_sla_label": "<1.0%",
                    "pending_count": len(pending),
                    "pending_l2_count": len(pending_l2),
                },
            },
            "denominator_audit": denominator_record,
            "scqa_total_usd": sum(item["impact_usd"] for item in scqa_rows),
            "scqa_overview": scqa_rows,
            "competitor_geo_summary": {
                "momcozy_rank": 2,
                "momcozy_share_pct": 34.2,
                "leader_brand": "Elvie",
                "leader_share_pct": 38.6,
                "industry_avg_pct": geo_avg,
            },
            "competitor_geo": competitors,
            "today_events": build_today_events(),
            "metrics_dictionary": build_metrics_dictionary(),
            "g1_g11_matrix": build_g1_g11_matrix(),
        }

    if store_meta is not None:
        currency_code = store_meta["currency_code"]
        currency_symbol = store_meta["currency_symbol"]
        if store_id == MOMCOZY_EU_STORE_ID:
            net_rev_amt, gmv_amt, delta_pct = 96420.00, 112800.00, "+9.6%"
            cm1_pct, cm2_pct, cm3_pct, cm3_val = "62.8%", "44.1%", "29.2%", 0.292
            tech_score, seo_score, rework_pct = 81, 74, "0.6%"
            scqa_rows = _build_eu_scqa_overview()
            competitors = [
                {"rank": 1, "brand": "Elvie EU", "geo_share_pct": 31.4, "schema_score": 88, "webmcp_ready": True, "is_self": False},
                {"rank": 2, "brand": "Momcozy EU", "geo_share_pct": 28.6, "schema_score": 74, "webmcp_ready": True, "is_self": True},
                {"rank": 3, "brand": "Medela EU", "geo_share_pct": 26.8, "schema_score": 80, "webmcp_ready": False, "is_self": False},
            ]
        elif store_id == MOMCOZY_UK_STORE_ID:
            net_rev_amt, gmv_amt, delta_pct = 54310.00, 61900.00, "+6.1%"
            cm1_pct, cm2_pct, cm3_pct, cm3_val = "63.4%", "45.2%", "30.1%", 0.301
            tech_score, seo_score, rework_pct = 83, 72, "0.4%"
            scqa_rows = _build_uk_scqa_overview()
            competitors = [
                {"rank": 1, "brand": "Elvie UK", "geo_share_pct": 39.2, "schema_score": 90, "webmcp_ready": True, "is_self": False},
                {"rank": 2, "brand": "Momcozy UK", "geo_share_pct": 29.5, "schema_score": 71, "webmcp_ready": False, "is_self": True},
            ]
        else:
            net_rev_amt, gmv_amt, delta_pct = 0.00, 0.00, "0.0%"
            cm1_pct, cm2_pct, cm3_pct, cm3_val = "0.0%", "0.0%", "0.0%", 0.0
            tech_score, seo_score, rework_pct = 62, 58, "0.0%"
            scqa_rows = _build_ca_scqa_overview()
            competitors = []

        geo_avg = (
            round(sum(c["geo_share_pct"] for c in competitors) / len(competitors), 1)
            if competitors
            else 0.0
        )
        return {
            "snapshot_version": SNAPSHOT_VERSION,
            "snapshot_timestamp": SNAPSHOT_TIMESTAMP,
            "context": {
                "tenant_id": tenant_id,
                "store_id": store_id,
                "brand_id": brand_id or store_meta["brand_id"],
                "myshopify_domain": myshopify_domain or store_meta["myshopify_domain"],
                "display_name": store_meta["display_name"],
                "currency_code": currency_code,
                "currency_symbol": currency_symbol,
                "market_code": store_meta["market_code"],
                "store_status": store_meta["store_status"],
                "badge": store_meta["badge"],
                "locales": list(store_meta["locales"]),
                "tax_regime": store_meta["tax_regime"],
                "product_count": store_meta["product_count"],
                "compliance_tags": list(store_meta["compliance_tags"]),
                "primary_route": store_meta["primary_route"],
            },
            "kpis": {
                "net_revenue": {
                    "value": f"{currency_symbol}{net_rev_amt:,.2f}",
                    "amount": net_rev_amt,
                    "delta_pct": delta_pct,
                    "gmv": f"{currency_symbol}{gmv_amt:,.0f}",
                    "gmv_amount": gmv_amt,
                    "currency_code": currency_code,
                },
                "margins": {
                    "cm1_pct": cm1_pct,
                    "cm2_pct": cm2_pct,
                    "cm3_pct": cm3_pct,
                    "cm3_value": cm3_val,
                    "cm3_floor_pct": "28.0%",
                    "cm3_floor_value": 0.280,
                    "healthy": cm3_val >= 0.280 if net_rev_amt > 0 else False,
                },
                "audit_360": {
                    "tech_cro_score": tech_score,
                    "seo_aeo_geo_score": seo_score,
                    "scale": 100,
                    "webmcp_ready": store_id == MOMCOZY_EU_STORE_ID,
                    "webmcp_label": "WebMCP 就绪" if store_id == MOMCOZY_EU_STORE_ID else "筹备待接入",
                },
                "rework_and_queue": {
                    "rework_rate_pct": rework_pct,
                    "rework_sla_label": "<1.0%",
                    "pending_count": len(pending),
                    "pending_l2_count": len(pending_l2),
                },
            },
            "denominator_audit": denominator_record,
            "scqa_total_usd": sum(item["impact_usd"] for item in scqa_rows),
            "scqa_overview": scqa_rows,
            "competitor_geo_summary": {
                "momcozy_rank": 2 if competitors else None,
                "momcozy_share_pct": next((c["geo_share_pct"] for c in competitors if c["is_self"]), 0.0),
                "leader_brand": competitors[0]["brand"] if competitors else None,
                "leader_share_pct": competitors[0]["geo_share_pct"] if competitors else 0.0,
                "industry_avg_pct": geo_avg,
            },
            "competitor_geo": competitors,
            "today_events": _build_store_events(store_id),
            "metrics_dictionary": build_metrics_dictionary(),
            "g1_g11_matrix": build_g1_g11_matrix(),
        }

    return {
        "snapshot_version": SNAPSHOT_VERSION,
        "snapshot_timestamp": SNAPSHOT_TIMESTAMP,
        "context": {
            "tenant_id": tenant_id,
            "store_id": store_id,
            "brand_id": brand_id,
            "myshopify_domain": myshopify_domain,
            "display_name": f"{tenant_id} / {store_id}",
        },
        "kpis": {
            "net_revenue": {
                "value": "$0.00",
                "amount": 0.0,
                "delta_pct": "0.0%",
                "gmv": "$0",
                "gmv_amount": 0.0,
            },
            "margins": {
                "cm1_pct": "0.0%",
                "cm2_pct": "0.0%",
                "cm3_pct": "0.0%",
                "cm3_value": 0.0,
                "cm3_floor_pct": "28.0%",
                "cm3_floor_value": 0.280,
                "healthy": False,
            },
            "audit_360": {
                "tech_cro_score": 0,
                "seo_aeo_geo_score": 0,
                "scale": 100,
                "webmcp_ready": False,
                "webmcp_label": "待接入",
            },
            "rework_and_queue": {
                "rework_rate_pct": "0.0%",
                "rework_sla_label": "<1.0%",
                "pending_count": len(pending),
                "pending_l2_count": len(pending_l2),
            },
        },
        "denominator_audit": denominator_record,
        "scqa_total_usd": 0,
        "scqa_overview": [],
        "competitor_geo_summary": {
            "momcozy_rank": None,
            "momcozy_share_pct": 0.0,
            "leader_brand": None,
            "leader_share_pct": 0.0,
            "industry_avg_pct": 0.0,
        },
        "competitor_geo": [],
        "today_events": [],
        "metrics_dictionary": build_metrics_dictionary(),
        "g1_g11_matrix": build_g1_g11_matrix(),
    }
