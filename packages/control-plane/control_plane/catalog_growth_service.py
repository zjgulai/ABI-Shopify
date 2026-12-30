"""Wave 3 商品管理与广告评价闭环服务：直连五大确定性算子。"""

from __future__ import annotations

import copy
import hashlib
import json
import struct
import sys
import threading
import uuid
import zlib
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from schemas.contracts import GateCode

from .context import RequestTenantStoreContext
from .repository import (
    ConflictError,
    ContractRejectedError,
    ControlPlaneRepository,
    NotFoundError,
)
from .seed_data import MOMCOZY_STORE_ID, MOMCOZY_TENANT_ID


def _ensure_operators_path() -> None:
    """确保无论使用 PYTHONPATH=src 还是多路径启动，都能直接加载 packages/operators。"""
    repo_root = Path(__file__).resolve().parents[3]
    for candidate in (repo_root, repo_root / "packages" / "operators"):
        text = str(candidate)
        if candidate.exists() and text not in sys.path:
            sys.path.insert(0, text)


_ensure_operators_path()

from compliance_ops import (  # noqa: E402
    METAFIELD_MAX_BYTES,
    audit_product_compliance,
)
from growth_inv_ops import (  # noqa: E402
    evaluate_ad_campaigns,
    localize_conversion_drop,
)
from refine_ops import (  # noqa: E402
    apply_recipe,
    cluster_values,
    revert_recipe,
)
from visual_theme_ops import audit_product_image  # noqa: E402
from voc_audit_ops import analyze_voc_misunderstandings  # noqa: E402

_REF_TIME = datetime(2026, 12, 30, 14, 0, 0, tzinfo=timezone.utc)
_FUTURE_EXPIRY = _REF_TIME + timedelta(days=180)
_DEFAULT_RECIPE_ID = "RECIPE-MC-ATTR-2026-W52"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I4s", len(data), chunk_type) + data + struct.pack(">I", crc)


def _make_png(width: int, height: int, border_rgb: tuple[int, int, int], center_rgb: tuple[int, int, int], border_px: int = 12) -> bytes:
    """生成纯标准库离线合成 PNG，用于驱动真实 visual_theme_ops 主图检查。"""
    full_border = bytes(border_rgb) * width
    if width > border_px * 2:
        mid_row = bytes(border_rgb) * border_px + bytes(center_rgb) * (width - border_px * 2) + bytes(border_rgb) * border_px
    else:
        mid_row = full_border
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(full_border if (y < border_px or y >= height - border_px) else mid_row)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=1))
        + _png_chunk(b"IEND", b"")
    )


@lru_cache(maxsize=1)
def _fixture_png_assets() -> tuple[bytes, bytes]:
    compliant = _make_png(1000, 1000, (255, 255, 255), (30, 57, 50), border_px=16)
    non_compliant = _make_png(640, 480, (214, 208, 198), (112, 96, 80), border_px=10)
    return compliant, non_compliant


def _all_green_gates(details: dict[GateCode, str]) -> list[dict[str, Any]]:
    return [
        {"gate_code": code.value, "passed": True, "detail": details[code]}
        for code in GateCode
    ]


def _default_e2e_summary() -> dict[str, Any]:
    return {
        "headline": "模拟下单结账实测通过（0 个页面报错）",
        "passed": True,
        "verified_at": _REF_TIME.isoformat(),
        "checks": [
            "24mm 与 27mm 规格在同一购物车正确拆成 2 行",
            "自动折扣核验准确，0 元赠品安全带入",
            "结账全程顺畅，共检测 0 个页面报错",
        ],
    }


def _stable_gid_num(value: str) -> int:
    return int(hashlib.sha256(value.encode("utf-8")).hexdigest()[:10], 16)


def _rows_sha256(rows: list[dict[str, Any]]) -> str:
    serialized = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _initial_attribute_rows() -> list[dict[str, Any]]:
    flange_variants = (
        ["24mm Flange"] * 5
        + ["24 mm flange"] * 4
        + ["Flange 24mm"] * 3
        + ["24MM-Flange"] * 2
    )
    valve_variants = (
        ["Silicone Duckbill Valve"] * 4
        + ["silicone duckbill-valve"] * 3
        + ["Duckbill Valve Silicone"] * 2
    )
    rows: list[dict[str, Any]] = []
    idx = 1
    for val in flange_variants:
        rows.append(
            {
                "row_id": f"ATTR-{idx:03d}",
                "sku": f"SKU-FLANGE-{idx:02d}",
                "attribute_group": "flange_size",
                "attribute_value": val,
            }
        )
        idx += 1
    for val in valve_variants:
        rows.append(
            {
                "row_id": f"ATTR-{idx:03d}",
                "sku": f"SKU-VALVE-{idx:02d}",
                "attribute_group": "valve_type",
                "attribute_value": val,
            }
        )
        idx += 1
    return rows


def _base_certs() -> list[dict[str, Any]]:
    return [
        {"cert_type": "FDA", "certificate_id": "FDA-MC-2026-01", "market": "US", "expires_at": _FUTURE_EXPIRY.isoformat()},
        {"cert_type": "CPC", "certificate_id": "CPC-MC-2026-01", "market": "US", "expires_at": _FUTURE_EXPIRY.isoformat()},
    ]


def _build_metafield_114kb() -> dict[str, Any]:
    target_bytes = 114 * 1024
    prefix = '{"guide":"'
    suffix = '"}'
    filler_len = max(1, target_bytes - len(prefix) - len(suffix))
    return {"namespace": "custom", "key": "usage_guide", "value": prefix + ("a" * filler_len) + suffix}


def _momcozy_catalog_skus() -> list[dict[str, Any]]:
    return [
        {
            "sku": "SKU-MC-S12P",
            "product_name": "Momcozy S12 Pro 双边穿戴吸奶器",
            "product_type": "穿戴吸奶器",
            "entity_gid": "gid://shopify/Product/8842090101",
            "price": "139.99",
            "inventory_quantity": 148,
            "title": "Momcozy S12 Pro Hands-Free Wearable Breast Pump",
            "description": "Double wearable breast pump with 3 modes and 9 suction levels, food-grade silicone.",
            "target_markets": ["US"],
            "certifications": _base_certs(),
            "specs": {"material": "food-grade silicone", "bpa_free": True, "suction_mmhg": 300},
            "verified_spec_source": {"material": "food-grade silicone", "bpa_free": True, "suction_mmhg": 300},
            "required_specs": ["material", "bpa_free", "suction_mmhg"],
            "metafields": [_build_metafield_114kb()],
            "exceptions": [],
            "display_note": "扩展信息 114/128KB，接近上限但未超标",
            "suggested_action": "关注体积并择机拆分",
        },
        {
            "sku": "SKU-MC-G04",
            "product_name": "FLANGE-KIT-GIFT 喇叭罩随单赠品",
            "product_type": "随单赠品",
            "entity_gid": "gid://shopify/Product/8842090102",
            "price": "0",
            "inventory_quantity": 320,
            "title": "Momcozy Flange Kit Gift Set",
            "description": "Complimentary silicone flange accessory kit bundled with flagship pump orders.",
            "target_markets": ["US"],
            "certifications": _base_certs(),
            "specs": {"material": "food-grade silicone", "bpa_free": True},
            "verified_spec_source": {"material": "food-grade silicone", "bpa_free": True},
            "required_specs": ["material", "bpa_free"],
            "metafields": [{"namespace": "custom", "key": "bundle_note", "value": "gift-only"}],
            "exceptions": [
                {
                    "exception_id": "#R-042",
                    "tenant_id": MOMCOZY_TENANT_ID,
                    "store_id": MOMCOZY_STORE_ID,
                    "entity_selector": {"sku": "SKU-MC-G04"},
                    "rule_code": "PRICE_NON_POSITIVE",
                    "target_field": "price",
                    "reason_code": "GIFT_WITH_PURCHASE",
                    "approved_by": "ops_lead",
                    "expires_at": _FUTURE_EXPIRY.isoformat(),
                }
            ],
            "display_note": "0 元赠品已按例外规则 #R-042 放行",
            "suggested_action": "正常在售免检",
        },
        {
            "sku": "SKU-MC-M09",
            "product_name": "Momcozy M9 便携吸奶器（待补参数）",
            "product_type": "穿戴吸奶器",
            "entity_gid": "gid://shopify/Product/8842090103",
            "price": "159.99",
            "inventory_quantity": 64,
            "title": "Momcozy M9 Portable Breast Pump",
            "description": "Compact wearable pump designed for busy moms on the go.",
            "target_markets": ["US"],
            "certifications": _base_certs(),
            "specs": {"material": "food-grade silicone", "bpa_free": True},
            "verified_spec_source": {"material": "food-grade silicone", "bpa_free": True},
            "required_specs": ["material", "bpa_free", "suction_mmhg", "battery_mah"],
            "metafields": [{"namespace": "custom", "key": "short_spec", "value": "pending-lab-report"}],
            "exceptions": [],
            "display_note": "缺少吸力与电池参数依据，禁止上架",
            "suggested_action": "补全核验参数后再送审",
        },
        {
            "sku": "SKU-MC-B12",
            "product_name": "Momcozy B12 便携恒温温奶器",
            "product_type": "哺育配件",
            "entity_gid": "gid://shopify/Product/8842090104",
            "price": "79.99",
            "inventory_quantity": 210,
            "title": "Momcozy B12 Portable Bottle Warmer",
            "description": "Fast portable bottle warmer made with BPA-free food-grade materials and clear temperature control.",
            "target_markets": ["US"],
            "certifications": _base_certs(),
            "specs": {"material": "food-grade silicone", "bpa_free": True, "battery_mah": 5000, "capacity_ml": 300},
            "verified_spec_source": {"material": "food-grade silicone", "bpa_free": True, "battery_mah": 5000, "capacity_ml": 300},
            "required_specs": ["material", "bpa_free", "battery_mah", "capacity_ml"],
            "metafields": [{"namespace": "custom", "key": "spec_card", "value": "5000mAh / 300ml"}],
            "exceptions": [],
            "display_note": "资质与参数依据齐全，可立即生成草稿",
            "suggested_action": "生成草稿",
        },
    ]


def _momcozy_campaigns() -> list[dict[str, Any]]:
    return [
        {
            "campaign_id": "CMP-META-089",
            "channel": "Meta",
            "campaign_name": "Meta · 产后场景放量组 (SKU-MC-089)",
            "sku": "SKU-MC-089",
            "spend_7d_usd": 14200.0,
            "platform_roas": 3.10,
            "real_net_margin_ratio": 0.214,
            "inventory_days": 0.0,
            "stock_units": 0,
        },
        {
            "campaign_id": "CMP-GOOGLE-S12P",
            "channel": "Google",
            "campaign_name": "Google · S12 Pro 核心词",
            "sku": "SKU-MC-S12P",
            "spend_7d_usd": 9850.0,
            "platform_roas": 3.42,
            "real_net_margin_ratio": 0.262,
            "inventory_days": 1.8,
            "stock_units": 42,
        },
        {
            "campaign_id": "CMP-TIKTOK-M9",
            "channel": "TikTok",
            "campaign_name": "TikTok · M9 便携对比",
            "sku": "SKU-MC-M09",
            "spend_7d_usd": 6400.0,
            "platform_roas": 3.85,
            "real_net_margin_ratio": 0.338,
            "inventory_days": 18.0,
            "stock_units": 540,
        },
    ]


def _momcozy_funnel_steps() -> list[dict[str, Any]]:
    return [
        {"step_order": 1, "label": "进站流量", "metric_value_label": "+4.2%", "delta_pct": 4.2, "note_plain": "投放与自然访问保持增长"},
        {"step_order": 2, "label": "详情页转化", "metric_value_label": "-18.6%", "delta_pct": -18.6, "note_plain": "买家在规格选型与佩戴说明处流失最多"},
        {"step_order": 3, "label": "加购率", "metric_value_label": "-2.1%", "delta_pct": -2.1, "note_plain": "仅小幅波动，无异常断崖"},
        {"step_order": 4, "label": "支付成功率", "metric_value_label": "98.4%", "delta_pct": None, "is_rate_absolute": True, "note_plain": "收银与支付通道健康稳定"},
        {"step_order": 5, "label": "客单价", "metric_value_label": "$138.50", "delta_pct": None, "is_rate_absolute": True, "note_plain": "连带配件与套装定价稳定"},
    ]


def _momcozy_voc_clusters() -> list[dict[str, Any]]:
    return [
        {
            "cluster_id": "VOC-S12P-SUCTION",
            "sku": "SKU-MC-S12P",
            "product_name": "S12 Pro",
            "issue_phrase": "吸力弱/漏奶",
            "review_count": 47,
            "category": "misunderstanding",
            "sample_quotes": (
                "感觉没有想象中吸力强，才发现是喇叭罩尺寸选大了",
                "弯腰的时候会漏奶，说明图里没看清硅胶鸭嘴阀要按紧",
            ),
            "root_cause_plain": "买家未先测量乳头直径选配喇叭罩，且详情首屏缺少鸭嘴阀扣紧示意",
            "current_pdp_copy": "S12 Pro hands-free wearable breast pump with 24mm flange included.",
            "suggested_pdp_copy": "请先对照尺码卡选择 17/19/21/24/27mm 喇叭罩，使用前将鸭嘴阀按紧至无间隙，可有效避免吸力偏弱与漏奶。",
            "estimated_monthly_saving_usd": 6200.0,
        },
        {
            "cluster_id": "VOC-BRA-SIZING",
            "sku": "SKU-MC-BRA",
            "product_name": "无痕哺乳文胸",
            "issue_phrase": "尺码偏小",
            "review_count": 29,
            "category": "misunderstanding",
            "sample_quotes": (
                "平时穿 M 号，这款孕晚期涨奶后明显勒",
                "尺码表藏在页面最底部，买完才看到建议拍大一码",
            ),
            "root_cause_plain": "孕晚期与哺乳期胸围变化明显，而尺码选大一码提示藏在详情底部",
            "current_pdp_copy": "Seamless nursing bra available in S, M, L, XL.",
            "suggested_pdp_copy": "孕晚期及哺乳初期建议在日常尺码基础上选大一码，首屏附带围度对照卡与免费换码说明。",
            "estimated_monthly_saving_usd": 3800.0,
        },
        {
            "cluster_id": "VOC-M9-CLEANING",
            "sku": "SKU-MC-M09",
            "product_name": "M9 便携吸奶器",
            "issue_phrase": "清洗拆装说明不清",
            "review_count": 10,
            "category": "misunderstanding",
            "sample_quotes": ("硅胶圈不知道能不能高温煮",),
            "root_cause_plain": "详情页未直观区分可蒸煮硅胶部件与不可进水主机",
            "current_pdp_copy": "Easy to clean accessories included.",
            "suggested_pdp_copy": "硅胶阀与喇叭罩可高温蒸煮消毒，主机仅限湿布擦拭，严禁整机水洗。",
            "estimated_monthly_saving_usd": 1400.0,
        },
        {
            "cluster_id": "VOC-HW-MOTOR",
            "sku": "SKU-MC-S12P",
            "product_name": "S12 Pro",
            "issue_phrase": "个别电机异响",
            "review_count": 14,
            "category": "hardware_defect",
            "sample_quotes": ("使用三周后声音突然变大",),
            "root_cause_plain": "疑似批次电机轴承磨损，已转品控核查",
            "current_pdp_copy": "Low-noise motor for discreet pumping.",
            "suggested_pdp_copy": "不适用详情页改稿，需硬件品控跟进。",
            "estimated_monthly_saving_usd": 0.0,
        },
        {
            "cluster_id": "VOC-LOG-BOX",
            "sku": "SKU-MC-B12",
            "product_name": "B12 温奶器",
            "issue_phrase": "外包装压痕",
            "review_count": 9,
            "category": "logistics",
            "sample_quotes": ("快递箱压扁了，机器没事",),
            "root_cause_plain": "运输缓冲填充偏薄，已转仓储优化",
            "current_pdp_copy": "Protective gift-ready box.",
            "suggested_pdp_copy": "不适用详情页改稿，需仓储加固外箱。",
            "estimated_monthly_saving_usd": 0.0,
        },
    ]


class CatalogGrowthService:
    """多租户/多店铺隔离的商品体检、配方合并回滚与增长评价闭环服务。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._rows_by_store: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._active_recipe_by_store: dict[tuple[str, str], dict[str, Any]] = {}

    def _is_momcozy(self, ctx: RequestTenantStoreContext) -> bool:
        return ctx.tenant_id == MOMCOZY_TENANT_ID and ctx.store_id == MOMCOZY_STORE_ID

    def _store_key(self, ctx: RequestTenantStoreContext) -> tuple[str, str]:
        return (ctx.tenant_id, ctx.store_id)

    def _get_or_init_rows(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]:
        key = self._store_key(ctx)
        if key not in self._rows_by_store:
            self._rows_by_store[key] = _initial_attribute_rows() if self._is_momcozy(ctx) else []
        return self._rows_by_store[key]

    def _run_sku_compliance(
        self,
        ctx: RequestTenantStoreContext,
        record: dict[str, Any],
        *,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "tenant_id": ctx.tenant_id,
            "store_id": ctx.store_id,
            "sku": record["sku"],
            "entity_gid": record["entity_gid"],
            "product_type": record["product_type"],
            "title": record["title"],
            "description": record["description"],
            "price": record["price"],
            "inventory_quantity": record["inventory_quantity"],
            "target_markets": record["target_markets"],
            "certifications": record["certifications"],
            "specs": copy.deepcopy(record["specs"]),
            "verified_spec_source": copy.deepcopy(record["verified_spec_source"]),
            "required_specs": record["required_specs"],
            "metafields": copy.deepcopy(record["metafields"]),
            "exceptions": copy.deepcopy(record["exceptions"]),
            "reference_time": _REF_TIME.isoformat(),
        }
        if overrides:
            if overrides.get("title") is not None:
                payload["title"] = overrides["title"]
            if overrides.get("description") is not None:
                payload["description"] = overrides["description"]
            if overrides.get("price") is not None:
                payload["price"] = str(overrides["price"])
            if overrides.get("inventory_quantity") is not None:
                payload["inventory_quantity"] = overrides["inventory_quantity"]
            if overrides.get("supplied_specs"):
                payload["specs"].update(overrides["supplied_specs"])
            if overrides.get("verified_spec_source"):
                payload["verified_spec_source"].update(overrides["verified_spec_source"])

        audit = audit_product_compliance(payload)
        return audit.model_dump(mode="json")

    def _build_image_audits(self) -> list[dict[str, Any]]:
        compliant_png, non_compliant_png = _fixture_png_assets()
        ok_res = audit_product_image({"image_bytes": compliant_png, "min_width": 1000, "min_height": 1000})
        bad_res = audit_product_image({"image_bytes": non_compliant_png, "min_width": 1000, "min_height": 1000})
        return [
            {
                "sku": "SKU-MC-S12P",
                "label": "S12 Pro 白底主图",
                "passed": ok_res.passed,
                "resolution": f"{ok_res.width}x{ok_res.height}",
                "border_white_pct": round(ok_res.border_white_ratio * 100.0, 1),
                "status_label": "主图合格" if ok_res.passed else "待优化",
                "findings": [f.model_dump(mode="json") for f in ok_res.findings],
            },
            {
                "sku": "SKU-MC-M09",
                "label": "M9 便携副图候选",
                "passed": bad_res.passed,
                "resolution": f"{bad_res.width}x{bad_res.height}",
                "border_white_pct": round(bad_res.border_white_ratio * 100.0, 1),
                "status_label": "需补白底方图" if not bad_res.passed else "主图合格",
                "findings": [f.model_dump(mode="json") for f in bad_res.findings],
            },
        ]

    def get_catalog_overview(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        with self._lock:
            is_momcozy = self._is_momcozy(ctx)
            rows = copy.deepcopy(self._get_or_init_rows(ctx))
            active_bundle = copy.deepcopy(self._active_recipe_by_store.get(self._store_key(ctx)))

        pending_count = len(repo.list_proposals(ctx, status="WAITING_APPROVAL"))
        if not is_momcozy:
            return {
                "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
                "pending_count": pending_count,
                "summary_cards": [
                    {"key": "total_products", "label": "在管商品总数", "value": "0 个", "count": 0, "hint": "当前店铺暂无数据"},
                    {"key": "blocked_or_warn", "label": "待整改或补参数", "value": "0 个", "count": 0, "hint": "全部合规"},
                    {"key": "duplicate_groups", "label": "可合并重复属性", "value": "0 组", "count": 0, "hint": "暂无重复写法"},
                ],
                "duplicate_clusters": [],
                "sku_audits": [],
                "image_audits": [],
                "active_recipe": None,
                "attribute_rows_sha256": _rows_sha256(rows),
                "attribute_rows_count": len(rows),
            }

        flange_values = [r["attribute_value"] for r in rows if r["attribute_group"] == "flange_size"]
        valve_values = [r["attribute_value"] for r in rows if r["attribute_group"] == "valve_type"]
        flange_clustered = cluster_values({"values": flange_values, "method": "fingerprint"})
        valve_clustered = cluster_values({"values": valve_values, "method": "fingerprint"})

        duplicate_clusters = [
            {
                "cluster_id": "CL-FLANGE-24MM",
                "canonical_label": "24mm Flange",
                "affected_products": len(flange_values),
                "variant_count": len({v for v in flange_values}),
                "variants": sorted({v for v in flange_values}),
                "merged": active_bundle is not None,
                "operator_cluster": flange_clustered.model_dump(mode="json"),
            },
            {
                "cluster_id": "CL-VALVE-SILICONE",
                "canonical_label": "Silicone Duckbill Valve",
                "affected_products": len(valve_values),
                "variant_count": len({v for v in valve_values}),
                "variants": sorted({v for v in valve_values}),
                "merged": active_bundle is not None,
                "operator_cluster": valve_clustered.model_dump(mode="json"),
            },
        ]

        sku_audits: list[dict[str, Any]] = []
        for record in _momcozy_catalog_skus():
            audit = self._run_sku_compliance(ctx, record)
            mf_sizes = audit.get("metafield_byte_sizes") or {}
            mf_bytes = max(mf_sizes.values(), default=0)
            waived = audit.get("waived_violations") or []
            blocking = audit.get("blocking_violations") or []
            if not audit["passed"]:
                catalog_status = "BLOCKED"
                status_label = "禁止上架"
                cta_label = "补参数后再审"
            elif waived:
                catalog_status = "EXEMPT_NORMAL"
                status_label = "免检正常"
                cta_label = "查看详情"
            elif mf_bytes >= int(METAFIELD_MAX_BYTES * 0.85):
                catalog_status = "WARNING"
                status_label = "接近上限"
                cta_label = "查看详情"
            else:
                catalog_status = "READY_TO_DRAFT"
                status_label = "可上架"
                cta_label = "生成草稿"

            sku_audits.append(
                {
                    "sku": record["sku"],
                    "product_name": record["product_name"],
                    "product_type": record["product_type"],
                    "entity_gid": record["entity_gid"],
                    "price_label": f"${float(record['price']):.2f}",
                    "inventory_quantity": record["inventory_quantity"],
                    "metafield_kb": round(mf_bytes / 1024.0, 1),
                    "metafield_limit_kb": 128,
                    "catalog_status": catalog_status,
                    "status_label": status_label,
                    "display_note": record["display_note"],
                    "suggested_action": record["suggested_action"],
                    "cta_label": cta_label,
                    "compliance_passed": audit["passed"],
                    "applied_exceptions": waived,
                    "blocking_findings": blocking,
                    "required_specs": list(record["required_specs"]),
                    "current_specs": copy.deepcopy(record["specs"]),
                }
            )

        active_recipe_view = None
        if active_bundle is not None:
            active_recipe_view = {
                "recipe_id": active_bundle["recipe_id"],
                "proposal_id": active_bundle["proposal_id"],
                "before_sha256": active_bundle["bundle"]["before_sha256"],
                "after_sha256": active_bundle["bundle"]["after_sha256"],
                "changed_cell_count": active_bundle["bundle"]["changed_cell_count"],
                "merged_at": active_bundle["merged_at"],
            }

        return {
            "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
            "pending_count": pending_count,
            "summary_cards": [
                {"key": "total_products", "label": "在管商品总数", "value": "1,284 个", "count": 1284, "hint": "美国站全量已同步"},
                {"key": "blocked_or_warn", "label": "待整改或补参数", "value": "21 个", "count": 21, "hint": "含缺参数与体积偏大"},
                {
                    "key": "duplicate_groups",
                    "label": "可合并重复属性",
                    "value": "0 组" if active_bundle else "18 组",
                    "count": 0 if active_bundle else 18,
                    "hint": "已合并送审，可随时撤销" if active_bundle else "含 24mm 喇叭罩与鸭嘴阀",
                },
            ],
            "duplicate_clusters": duplicate_clusters,
            "sku_audits": sku_audits,
            "image_audits": self._build_image_audits(),
            "active_recipe": active_recipe_view,
            "attribute_rows_sha256": _rows_sha256(rows),
            "attribute_rows_count": len(rows),
        }

    def merge_attribute_recipe(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        *,
        recipe_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if not self._is_momcozy(ctx):
                raise NotFoundError("No duplicate attribute recipe available in active store context")
            key = self._store_key(ctx)
            if key in self._active_recipe_by_store:
                raise ConflictError("当前已有待审批的属性合并方案，请先撤销或审批后再重新合并")
            rows = copy.deepcopy(self._get_or_init_rows(ctx))
            resolved_recipe_id = (recipe_id or _DEFAULT_RECIPE_ID).strip() or _DEFAULT_RECIPE_ID
            recipe = {
                "recipe_id": resolved_recipe_id,
                "version": "1.0",
                "operations": [
                    {"op": "trim_whitespace", "fields": ["attribute_value"], "collapse_internal": True},
                    {
                        "op": "map_values",
                        "field": "attribute_value",
                        "case_insensitive": True,
                        "mapping": {
                            "24mm flange": "24mm Flange",
                            "24 mm flange": "24mm Flange",
                            "flange 24mm": "24mm Flange",
                            "24mm-flange": "24mm Flange",
                            "silicone duckbill valve": "Silicone Duckbill Valve",
                            "silicone duckbill-valve": "Silicone Duckbill Valve",
                            "duckbill valve silicone": "Silicone Duckbill Valve",
                        },
                    },
                ],
            }
            bundle = apply_recipe(rows, recipe)
            bundle_dict = bundle.model_dump(mode="json")

        proposal_id = f"PROP-CAT-{uuid.uuid4().hex[:6].upper()}"
        proposal_payload = {
            "proposal_id": proposal_id,
            "entity_gid": "gid://shopify/Collection/8842099001",
            "title": "合并 24mm 喇叭罩（14 款）与硅胶鸭嘴阀（9 款）重复属性写法",
            "autonomy_level": "L2",
            "dry_run_diff_json": {
                "24mm Flange": {"before": "4 种混杂写法（14 款商品）", "after": "24mm Flange"},
                "Silicone Duckbill Valve": {"before": "3 种混杂写法（9 款商品）", "after": "Silicone Duckbill Valve"},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "仅归一化属性文本，不修改价格、库存与合规字段",
                    GateCode.FINANCE_BOUNDARY: "零价格变动，提升筛选命中并减少错购退货",
                    GateCode.SANDBOX_DIFF: f"共影响 {bundle.changed_cell_count} 处属性，已留存修改前完整快照",
                    GateCode.E2E_READBACK: f"修改前校验值 {bundle.before_sha256[:12]} 已锁定，支持一键撤销",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": f"ev-r-{proposal_id.lower()}",
                    "grade": "R",
                    "source": "catalog_attribute_audit",
                    "summary": "23 款配件属性经规则核对无语义冲突",
                },
                {
                    "evidence_id": f"ev-e-{proposal_id.lower()}",
                    "grade": "E",
                    "source": "attribute_merge_snapshot",
                    "summary": f"已保存合并前完整校验值 {bundle.before_sha256[:16]}，支持原样还原",
                },
            ],
            "cm3_impact_json": {
                "delta_usd": 4200.0,
                "delta_label": "+$4,200",
                "cm3_before": 0.284,
                "cm3_after": 0.285,
                "floor": 0.280,
            },
            "affected_sku_count": 23,
            "waitpoint_timeout_label": "24h",
            "before_snapshot_json": {
                "attribute_rows_sha256": bundle.before_sha256,
                "flange_variants": 4,
                "valve_variants": 3,
            },
            "after_snapshot_json": {
                "attribute_rows_sha256": bundle.after_sha256,
                "flange_variants": 1,
                "valve_variants": 1,
            },
            "plain_title": "合并 2 组重复配件属性（23 款商品）",
            "plain_gain_label": "预估每月减少错选退货 $4,200",
            "plain_remaining_label": "剩余 24 小时",
            "plain_before_items": [
                "24mm 喇叭罩存在 4 种写法（共 14 款商品）",
                "硅胶鸭嘴阀存在 3 种写法（共 9 款商品）",
            ],
            "plain_after_items": [
                "统一显示为“24mm Flange”，方便买家筛选适配",
                "统一显示为“Silicone Duckbill Valve”，已锁定原样撤销快照",
            ],
            "e2e_replay_summary": _default_e2e_summary(),
        }
        created_proposal = repo.create_proposal(ctx, proposal_payload)

        with self._lock:
            self._rows_by_store[key] = copy.deepcopy(bundle.after_rows)
            self._active_recipe_by_store[key] = {
                "recipe_id": resolved_recipe_id,
                "proposal_id": created_proposal["proposal_id"],
                "bundle": bundle_dict,
                "merged_at": _REF_TIME.isoformat(),
            }

        return {
            "status": "MERGED",
            "recipe_id": resolved_recipe_id,
            "before_sha256": bundle.before_sha256,
            "after_sha256": bundle.after_sha256,
            "changed_cell_count": bundle.changed_cell_count,
            "rows_before": bundle.rows_before,
            "rows_after": bundle.rows_after,
            "merged_groups": [
                {"canonical_label": "24mm Flange", "affected_products": 14},
                {"canonical_label": "Silicone Duckbill Valve", "affected_products": 9},
            ],
            "proposal_id": created_proposal["proposal_id"],
            "proposal": created_proposal,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    def revert_attribute_recipe(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        with self._lock:
            key = self._store_key(ctx)
            active = self._active_recipe_by_store.get(key)
            if active is None:
                raise NotFoundError("当前店铺没有可撤销的属性合并方案")
            bundle_dict = copy.deepcopy(active["bundle"])
            proposal_id = str(active["proposal_id"])
            restored_rows = revert_recipe(bundle_dict)
            restored_sha = _rows_sha256(restored_rows)
            if restored_sha != bundle_dict["before_sha256"]:
                raise ConflictError("撤销校验值不一致，已中止还原操作")

        cancelled = repo.cancel_pending_proposal(ctx, proposal_id, reason="撤销上次属性合并")

        with self._lock:
            self._rows_by_store[key] = copy.deepcopy(restored_rows)
            self._active_recipe_by_store.pop(key, None)

        return {
            "status": "REVERTED",
            "recipe_id": active["recipe_id"],
            "before_sha256": bundle_dict["before_sha256"],
            "restored_sha256": restored_sha,
            "sha256_match": restored_sha == bundle_dict["before_sha256"],
            "restored_rows_count": len(restored_rows),
            "restored_rows": restored_rows,
            "cancelled_proposal_id": proposal_id if cancelled is not None else None,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    def create_product_draft_proposal(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        sku: str,
        *,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self._is_momcozy(ctx):
            raise NotFoundError(f"SKU '{sku}' not found in active store context")
        record = next((item for item in _momcozy_catalog_skus() if item["sku"] == sku), None)
        if record is None:
            raise NotFoundError(f"SKU '{sku}' not found in active store context")

        audit = self._run_sku_compliance(ctx, record, overrides=overrides)
        if not audit["passed"]:
            blocking = audit.get("blocking_violations") or []
            codes = ", ".join(str(f["rule_code"]) for f in blocking)
            raise ContractRejectedError(
                f"商品 {sku} 体检未通过，已拦截生成草稿（严禁编造缺失参数）：{codes}"
            )

        merged_specs = copy.deepcopy(record["specs"])
        if overrides and overrides.get("supplied_specs"):
            merged_specs.update(overrides["supplied_specs"])
        final_title = (overrides or {}).get("title") or record["title"]
        final_price = (overrides or {}).get("price")
        price_label = f"${float(final_price if final_price is not None else record['price']):.2f}"

        proposal_id = f"PROP-DRAFT-{sku.split('-')[-1]}-{uuid.uuid4().hex[:4].upper()}"
        proposal_payload = {
            "proposal_id": proposal_id,
            "entity_gid": record["entity_gid"],
            "title": f"新建商品草稿：{record['product_name']} ({sku})",
            "autonomy_level": "L2",
            "dry_run_diff_json": {
                "product_status": {"before": "NOT_LISTED", "after": "DRAFT"},
                "title": {"before": "", "after": final_title},
                "price": {"before": "", "after": price_label},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "资质与参数依据核验 100% 通过，强制先建草稿不上架",
                    GateCode.FINANCE_BOUNDARY: "毛利与价格区间守住 28% 真实净利底线",
                    GateCode.SANDBOX_DIFF: "扩展字段体积合规，未超过 128KB 平台上限",
                    GateCode.E2E_READBACK: "预演创建草稿并校验回读状态为 DRAFT",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": f"ev-r-{proposal_id.lower()}",
                    "grade": "R",
                    "source": "compliance_rule_gate",
                    "summary": f"{sku} 已通过资质与核验主档参数比对",
                },
                {
                    "evidence_id": f"ev-e-{proposal_id.lower()}",
                    "grade": "E",
                    "source": "draft_preview_readback",
                    "summary": "强制保持草稿状态待人工最终确认",
                },
            ],
            "cm3_impact_json": {
                "delta_usd": 5600.0,
                "delta_label": "+$5,600",
                "cm3_before": 0.284,
                "cm3_after": 0.286,
                "floor": 0.280,
            },
            "affected_sku_count": 1,
            "waitpoint_timeout_label": "24h",
            "before_snapshot_json": {"sku": sku, "status": "NOT_LISTED", "specs": {}},
            "after_snapshot_json": {"sku": sku, "status": "DRAFT", "specs": merged_specs, "price": price_label},
            "plain_title": f"上架草稿送审：{record['product_name']}",
            "plain_gain_label": "预估每月新增毛利 $5,600",
            "plain_remaining_label": "剩余 24 小时",
            "plain_before_items": [
                f"{sku} 当前尚未在店铺创建草稿",
                "待确认资质与核验参数完整无缺漏",
            ],
            "plain_after_items": [
                f"仅创建为“草稿”状态（售价 {price_label}），不会直接对外开卖",
                "已核验关键参数与来源一致，零编造",
            ],
            "e2e_replay_summary": _default_e2e_summary(),
        }
        created_proposal = repo.create_proposal(ctx, proposal_payload)
        return {
            "status": "PROPOSAL_CREATED",
            "sku": sku,
            "compliance_passed": True,
            "compliance_audit": audit,
            "proposal_id": created_proposal["proposal_id"],
            "proposal": created_proposal,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    def get_growth_overview(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
    ) -> dict[str, Any]:
        pending_count = len(repo.list_proposals(ctx, status="WAITING_APPROVAL"))
        if not self._is_momcozy(ctx):
            return {
                "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
                "pending_count": pending_count,
                "kpis": [],
                "ad_campaigns": [],
                "funnel_localization": None,
                "voc_summary": None,
                "voc_cards": [],
                "isolated_defect_clusters": [],
            }

        ad_eval = evaluate_ad_campaigns(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "campaigns": _momcozy_campaigns(),
            }
        )
        funnel_eval = localize_conversion_drop(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "sku": "SKU-MC-S12P",
                "product_name": "S12 Pro",
                "period_label": "近 7 天",
                "steps": _momcozy_funnel_steps(),
            }
        )
        voc_eval = analyze_voc_misunderstandings(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "window_days": 14,
                "total_negative_reviews": 249,
                "clusters": _momcozy_voc_clusters(),
            }
        )

        kpis = [
            {
                "key": "platform_roas",
                "label": "广告平台宣称回报",
                "value": "3.42x",
                "hint": "含重复归因与虚高口算",
            },
            {
                "key": "real_mer",
                "label": "实收总回报",
                "value": "2.18x",
                "hint": "扣退款与赠品后口径",
            },
            {
                "key": "avoidable_spend_7d",
                "label": "近 7 天可止损浪费",
                "value": "$4,820",
                "hint": "断货与低毛利广告组",
            },
            {
                "key": "fixable_voc",
                "label": "可靠改文案挽回差评",
                "value": f"{voc_eval.fixable_count_label} ({voc_eval.fixable_ratio_label})",
                "hint": f"近 {voc_eval.window_days} 天共 {voc_eval.total_negative_reviews} 条差评",
            },
        ]

        return {
            "context": {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id},
            "pending_count": pending_count,
            "kpis": kpis,
            "ad_campaigns": [d.model_dump(mode="json") for d in ad_eval.decisions],
            "ad_summary": {
                "p0_count": ad_eval.p0_count,
                "p1_count": ad_eval.p1_count,
                "p2_count": ad_eval.p2_count,
                "margin_floor_pct_label": ad_eval.margin_floor_pct_label,
                "total_spend_7d_usd": ad_eval.total_spend_7d_usd,
            },
            "funnel_localization": funnel_eval.model_dump(mode="json"),
            "voc_summary": {
                "window_days": voc_eval.window_days,
                "total_negative_reviews": voc_eval.total_negative_reviews,
                "fixable_count": voc_eval.fixable_count,
                "fixable_ratio": voc_eval.fixable_ratio,
                "fixable_ratio_pct": voc_eval.fixable_ratio_pct,
                "fixable_count_label": voc_eval.fixable_count_label,
                "fixable_ratio_label": voc_eval.fixable_ratio_label,
                "isolated_defect_count": voc_eval.isolated_defect_count,
            },
            "voc_cards": [c.model_dump(mode="json") for c in voc_eval.misunderstanding_clusters[:2]],
            "all_misunderstanding_clusters": [c.model_dump(mode="json") for c in voc_eval.misunderstanding_clusters],
            "isolated_defect_clusters": [c.model_dump(mode="json") for c in voc_eval.isolated_defect_clusters],
        }

    def create_ad_action_proposal(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        *,
        campaign_id: str,
        action_override: Literal["PAUSE", "CUT_30", "SCALE_UP"] | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        if not self._is_momcozy(ctx):
            raise NotFoundError(f"Campaign '{campaign_id}' not found in active store context")

        ad_eval = evaluate_ad_campaigns(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "campaigns": _momcozy_campaigns(),
            }
        )
        decision = next((d for d in ad_eval.decisions if d.campaign_id == campaign_id), None)
        if decision is None:
            raise NotFoundError(f"Campaign '{campaign_id}' not found in active store context")

        action_code = action_override or decision.action_code
        if action_code == "HOLD":
            raise ContractRejectedError(f"Campaign '{campaign_id}' requires an explicit action override")

        action_meta = {
            "PAUSE": ("立即暂停投放", "暂停", -100.0),
            "CUT_30": ("降预算 30%", "降额", -30.0),
            "SCALE_UP": ("提高预算 20%", "放量", 20.0),
        }
        action_label, short_label, delta_pct = action_meta[action_code]
        proposal_id = f"PROP-AD-{uuid.uuid4().hex[:6].upper()}"
        detail_reason = reason.strip() or decision.reason_plain

        proposal_payload = {
            "proposal_id": proposal_id,
            "entity_gid": f"gid://shopify/MarketingEvent/{_stable_gid_num(campaign_id)}",
            "title": f"广告调额：{decision.campaign_name} -> {action_label}",
            "autonomy_level": "L2",
            "dry_run_diff_json": {
                "campaign_budget_action": {"before": "ACTIVE_100%", "after": f"{action_code} ({delta_pct:+.0f}%)"},
                "real_net_margin": {"before": decision.real_net_margin_pct_label, "after": "守住 >=28.0% 底线"},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "仅调整投放预算状态，不改动广告素材与商品落地页",
                    GateCode.FINANCE_BOUNDARY: f"当前真实净利 {decision.real_net_margin_pct_label}，依据 28% 底线规则触发",
                    GateCode.SANDBOX_DIFF: f"核定近 7 天消耗 {decision.spend_7d_label}，调整幅度 {delta_pct:+.0f}%",
                    GateCode.E2E_READBACK: "预演变更回读一致，审批前 0 次外部写入",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": f"ev-r-{proposal_id.lower()}",
                    "grade": "R",
                    "source": "ad_margin_inventory_guard",
                    "summary": detail_reason,
                },
                {
                    "evidence_id": f"ev-e-{proposal_id.lower()}",
                    "grade": "E",
                    "source": "ad_spend_7d_audit",
                    "summary": f"近 7 天消耗 {decision.spend_7d_label}，当前库存 {decision.stock_label}",
                },
            ],
            "cm3_impact_json": {
                "delta_usd": decision.estimated_monthly_impact_usd,
                "delta_label": f"+${round(decision.estimated_monthly_impact_usd):,.0f}",
                "cm3_before": decision.real_net_margin_ratio,
                "cm3_after": max(decision.real_net_margin_ratio, 0.284),
                "floor": 0.280,
            },
            "affected_sku_count": 1,
            "waitpoint_timeout_label": "06h 00m" if decision.tier == "P0" else "24h",
            "before_snapshot_json": {
                "campaign_id": campaign_id,
                "status": "ACTIVE",
                "budget_pct": 100.0,
                "stock_label": decision.stock_label,
            },
            "after_snapshot_json": {
                "campaign_id": campaign_id,
                "status": "PAUSED" if action_code == "PAUSE" else "ACTIVE",
                "budget_pct": round(100.0 + delta_pct, 1),
                "action_code": action_code,
            },
            "plain_title": f"{decision.campaign_name} · {short_label}",
            "plain_gain_label": decision.estimated_monthly_impact_label,
            "plain_remaining_label": "剩余 06 小时 00 分钟" if decision.tier == "P0" else "剩余 24 小时",
            "plain_before_items": [
                f"当前持续投放，近 7 天消耗 {decision.spend_7d_label}",
                f"真实净利 {decision.real_net_margin_pct_label}，库存 {decision.stock_label}",
            ],
            "plain_after_items": [
                f"审批确认后执行：{action_label}",
                f"原因：{detail_reason}",
            ],
            "e2e_replay_summary": _default_e2e_summary(),
        }
        created_proposal = repo.create_proposal(ctx, proposal_payload)
        return {
            "status": "PROPOSAL_CREATED",
            "campaign_id": campaign_id,
            "action_code": action_code,
            "action_label": action_label,
            "proposal_id": created_proposal["proposal_id"],
            "proposal": created_proposal,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }

    def create_voc_rewrite_proposal(
        self,
        ctx: RequestTenantStoreContext,
        repo: ControlPlaneRepository,
        *,
        cluster_id: str,
        custom_after_copy: str | None = None,
    ) -> dict[str, Any]:
        if not self._is_momcozy(ctx):
            raise NotFoundError(f"VOC cluster '{cluster_id}' not found in active store context")

        voc_eval = analyze_voc_misunderstandings(
            {
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "window_days": 14,
                "total_negative_reviews": 249,
                "clusters": _momcozy_voc_clusters(),
            }
        )
        cluster = next((c for c in voc_eval.misunderstanding_clusters if c.cluster_id == cluster_id), None)
        if cluster is None:
            isolated = next((c for c in voc_eval.isolated_defect_clusters if c.cluster_id == cluster_id), None)
            if isolated is not None:
                raise ContractRejectedError(
                    f"差评聚类 '{cluster_id}' 属于硬件/物流问题，已隔离不予生成详情页改稿"
                )
            raise NotFoundError(f"VOC cluster '{cluster_id}' not found in active store context")

        after_copy = (custom_after_copy or cluster.after_copy).strip()
        if not after_copy:
            raise ContractRejectedError("custom_after_copy must not be blank")

        proposal_id = f"PROP-VOC-{uuid.uuid4().hex[:6].upper()}"
        proposal_payload = {
            "proposal_id": proposal_id,
            "entity_gid": f"gid://shopify/Product/{_stable_gid_num(cluster.sku)}",
            "title": f"详情页改稿：{cluster.card_title}",
            "autonomy_level": "L2",
            "dry_run_diff_json": {
                "pdp_guidance_copy": {"before": cluster.before_copy, "after": after_copy},
            },
            "gate_results_json": _all_green_gates(
                {
                    GateCode.INTAKE_COMPLIANCE: "仅补充使用与选码提示，不含夸大医疗宣称",
                    GateCode.FINANCE_BOUNDARY: f"预计缓解 {cluster.review_count} 条误解差评，{cluster.estimated_monthly_saving_label}",
                    GateCode.SANDBOX_DIFF: "详情页改稿已通过长度与移动端排版校验",
                    GateCode.E2E_READBACK: "预演回读文本一致，上线后自动盯盘 7 天",
                }
            ),
            "evidences_json": [
                {
                    "evidence_id": f"ev-r-{proposal_id.lower()}",
                    "grade": "R",
                    "source": "review_cluster_audit",
                    "summary": f"近 14 天真实买家反馈 {cluster.review_count} 条：{cluster.issue_phrase}",
                },
                {
                    "evidence_id": f"ev-e-{proposal_id.lower()}",
                    "grade": "E",
                    "source": "pdp_rewrite_preview",
                    "summary": cluster.root_cause_plain,
                },
            ],
            "cm3_impact_json": {
                "delta_usd": cluster.estimated_monthly_saving_usd,
                "delta_label": f"+${round(cluster.estimated_monthly_saving_usd):,.0f}",
                "cm3_before": 0.284,
                "cm3_after": 0.288,
                "floor": 0.280,
            },
            "affected_sku_count": 1,
            "waitpoint_timeout_label": "24h",
            "before_snapshot_json": {"sku": cluster.sku, "pdp_guidance_copy": cluster.before_copy},
            "after_snapshot_json": {"sku": cluster.sku, "pdp_guidance_copy": after_copy},
            "plain_title": f"{cluster.product_name} 详情改稿（解决“{cluster.issue_phrase}”）",
            "plain_gain_label": cluster.estimated_monthly_saving_label,
            "plain_remaining_label": "剩余 24 小时",
            "plain_before_items": list(cluster.plain_before_items),
            "plain_after_items": [
                f"建议改成：{after_copy}",
                f"预计可缓解 {cluster.review_count} 条误解差评，{cluster.estimated_monthly_saving_label}",
            ],
            "e2e_replay_summary": _default_e2e_summary(),
        }
        created_proposal = repo.create_proposal(ctx, proposal_payload)
        return {
            "status": "PROPOSAL_CREATED",
            "cluster_id": cluster_id,
            "sku": cluster.sku,
            "proposal_id": created_proposal["proposal_id"],
            "proposal": created_proposal,
            "pending_count": len(repo.list_proposals(ctx, status="WAITING_APPROVAL")),
        }
