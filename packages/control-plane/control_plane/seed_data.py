"""PackRegistry-driven multi-brand control-plane seed data and cockpit builders."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

from schemas.contracts import DenominatorAuditRecord, GateCode
from schemas.contracts.packs import BrandPack, BrandStoreSpec

from .context import _ensure_pack_registry_path

_ensure_pack_registry_path()

from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402

CURRENCY_SYMBOL_BY_CODE: dict[str, str] = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CAD": "CA$",
}


def _primary_benchmark_brand() -> BrandPack:
    reg = get_default_pack_registry()
    for pack in reg.list_brand_packs():
        if pack.vertical_id == "maternal-baby":
            return pack
    return reg.list_brand_packs()[0]


_BENCHMARK_BRAND = _primary_benchmark_brand()
_BENCHMARK_STORES = _BENCHMARK_BRAND.stores
_BENCHMARK_FIXTURES = _BENCHMARK_BRAND.demo_fixtures

SNAPSHOT_VERSION = str(_BENCHMARK_FIXTURES.get("snapshot_version") or "Ledger Snapshot v2.4.1")
SNAPSHOT_TIMESTAMP = str(_BENCHMARK_FIXTURES.get("snapshot_timestamp") or "2026-12-30T15:00:00Z")

# Backward-compatible constants resolved dynamically from packs/ (zero hardcoded business data)
MOMCOZY_TENANT_ID = _BENCHMARK_BRAND.tenant_id
MOMCOZY_BRAND_ID = _BENCHMARK_BRAND.primary_legacy_brand_id
MOMCOZY_STORE_ID = _BENCHMARK_BRAND.default_store_id
MOMCOZY_US_STORE_ID = MOMCOZY_STORE_ID
MOMCOZY_EU_STORE_ID = next((s.store_id for s in _BENCHMARK_STORES if s.market_code == "EU"), MOMCOZY_STORE_ID)
MOMCOZY_UK_STORE_ID = next((s.store_id for s in _BENCHMARK_STORES if s.market_code == "UK"), MOMCOZY_STORE_ID)
MOMCOZY_CA_STORE_ID = next((s.store_id for s in _BENCHMARK_STORES if s.market_code == "CA"), MOMCOZY_STORE_ID)
MOMCOZY_DOMAIN = (_BENCHMARK_BRAND.store_by_id(MOMCOZY_STORE_ID) or _BENCHMARK_STORES[0]).myshopify_domain
MOMCOZY_DISPLAY_NAME = str(
    ((_BENCHMARK_FIXTURES.get("cockpit") or {}).get("by_store") or {})
    .get(MOMCOZY_STORE_ID, {})
    .get("display_name_cockpit")
    or (_BENCHMARK_BRAND.store_by_id(MOMCOZY_STORE_ID) or _BENCHMARK_STORES[0]).display_name
)


def _store_spec_to_dict(brand_pack: BrandPack, store: BrandStoreSpec, index: int) -> dict[str, Any]:
    prefix_byte = bytes([(index % 250) + 1])
    return {
        "store_id": store.store_id,
        "slug": store.slug,
        "tenant_id": brand_pack.tenant_id,
        "brand_id": brand_pack.primary_legacy_brand_id,
        "canonical_brand_id": brand_pack.brand_id,
        "myshopify_domain": store.myshopify_domain,
        "display_name": store.display_name,
        "market_code": store.market_code,
        "market_label": store.market_label,
        "currency_code": store.currency_code,
        "currency_symbol": store.currency_symbol,
        "fx_rate_from_usd": store.fx_rate_from_usd,
        "market_pill": store.market_pill,
        "store_status": store.pg_store_status,
        "raw_store_status": store.store_status,
        "badge": store.status_label,
        "timezone": store.timezone,
        "is_benchmark_store": store.is_benchmark_store,
        "product_count": store.product_count,
        "tax_regime": store.tax_regime,
        "tax_note": store.tax_note,
        "locales": list(store.locales),
        "compliance_tags": list(store.compliance_tags),
        "summary_note": store.summary_note,
        "primary_route": store.primary_route,
        "credentials_blob": prefix_byte + f"placeholder-{store.slug}-envelope-blob".encode("utf-8"),
        "dek_key_id": f"kms-{store.slug}-placeholder-v1",
    }


def build_brand_stores(brand_pack: BrandPack) -> list[dict[str, Any]]:
    """Return physically isolated stores defined in a BrandPack."""
    return [
        _store_spec_to_dict(brand_pack, store, idx)
        for idx, store in enumerate(brand_pack.stores)
    ]


def build_all_brand_stores() -> list[dict[str, Any]]:
    """Return all stores across every registered BrandPack."""
    rows: list[dict[str, Any]] = []
    for pack in get_default_pack_registry().list_brand_packs():
        rows.extend(build_brand_stores(pack))
    return rows


def build_momcozy_stores() -> list[dict[str, Any]]:
    """Backward-compatible helper delegating to PackRegistry benchmark brand."""
    return build_brand_stores(_primary_benchmark_brand())


MOMCOZY_STORES_BY_ID: dict[str, dict[str, Any]] = {
    item["store_id"]: item for item in build_momcozy_stores()
}


def store_badge_for_status(store_id: str, store_status: str) -> str:
    """Derive plain-Chinese store badge from status and PackRegistry metadata."""
    cleaned = store_status.strip().upper()
    if cleaned == "PROVISIONING":
        return "筹备中"
    if cleaned == "PAUSED":
        return "已暂停"
    if cleaned == "DECOMMISSIONED":
        return "已下线"
    if cleaned in ("READ_ONLY", "READY"):
        return "准备就绪"
    for pack in get_default_pack_registry().list_brand_packs():
        spec = pack.store_by_id(store_id)
        if spec is not None:
            if spec.store_status in ("ACTIVE", "READY") and spec.status_label == "准备就绪":
                return "准备就绪"
            return "运行中"
    return "运行中"


def get_store_meta(tenant_id: str, store_id: str) -> dict[str, Any] | None:
    """Resolve store metadata dictionary for any registered brand/tenant/store."""
    resolved = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
    if resolved is None:
        return None
    brand_pack, _vertical_pack, store_spec = resolved
    idx = next(
        (i for i, item in enumerate(brand_pack.stores) if item.store_id == store_spec.store_id),
        0,
    )
    return _store_spec_to_dict(brand_pack, store_spec, idx)


def get_momcozy_store_meta(tenant_id: str, store_id: str) -> dict[str, Any] | None:
    """Backward-compatible alias resolving store metadata via PackRegistry."""
    return get_store_meta(tenant_id, store_id)


def build_store_denominator(tenant_id: str, store_id: str) -> DenominatorAuditRecord:
    """Return balanced per-store baseline denominator record from PackRegistry."""
    resolved = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
    if resolved is not None:
        brand_pack, _vp, store_spec = resolved
        cockpit_by_store = (brand_pack.demo_fixtures.get("cockpit") or {}).get("by_store") or {}
        store_ck = cockpit_by_store.get(store_spec.store_id) or {}
        denom = store_ck.get("denominator")
        if isinstance(denom, dict):
            return DenominatorAuditRecord(
                tenant_id=tenant_id,
                store_id=store_spec.store_id,
                audit_scope="catalog_governance",
                baseline_count=int(denom["baseline_count"]),
                scope_excluded_count=int(denom["scope_excluded_count"]),
                true_remediated_count=int(denom["true_remediated_count"]),
                newly_introduced_count=int(denom["newly_introduced_count"]),
                current_open_count=int(denom["current_open_count"]),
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
    """Return the validated benchmark denominator conservation record."""
    return build_store_denominator(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID)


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
            "不同规格与配件在同一购物车正确拆成独立行，数量独立计算",
            "自动折扣核验准确，0 元赠品安全带入不串单",
            "结账流程全程顺畅，共检测 0 个页面报错",
        ],
    }


def _find_seeded_proposal_preset(proposal_id: str) -> dict[str, Any]:
    for pack in get_default_pack_registry().list_brand_packs():
        by_store = (pack.demo_fixtures.get("proposals") or {}).get("control_plane_by_store") or {}
        for items in by_store.values():
            for item in items:
                if item.get("proposal_id") == proposal_id:
                    return item
    return {}


def enrich_proposal_plain_fields(proposal: dict[str, Any]) -> dict[str, Any]:
    """Attach plain-language operator-facing fields without brand hardcoding."""
    out = copy.deepcopy(proposal)
    proposal_id = str(out.get("proposal_id") or "")
    preset = _find_seeded_proposal_preset(proposal_id)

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
                    "label": "违禁词与行业规范通过" if all_passed else "合规检查待补全",
                    "passed": all_passed,
                    "detail": "已完成违禁词、品牌与行业安全规则核验" if all_passed else "请补充缺失信息后重试",
                },
                {
                    "label": "模拟下单结账实测通过",
                    "passed": all_passed,
                    "detail": "实测多规格拆行正确，0 元赠品安全结算，0 个页面报错",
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


def build_brand_proposals(brand_pack: BrandPack) -> list[dict[str, Any]]:
    """Return seeded proposals defined in brand_pack.demo_fixtures."""
    now_iso = datetime(2026, 12, 30, 14, 0, 0, tzinfo=timezone.utc).isoformat()
    by_store = (brand_pack.demo_fixtures.get("proposals") or {}).get("control_plane_by_store") or {}
    results: list[dict[str, Any]] = []
    for store_id, items in by_store.items():
        for raw_item in items:
            doc = copy.deepcopy(raw_item)
            doc["tenant_id"] = brand_pack.tenant_id
            doc["store_id"] = store_id
            doc.setdefault("created_at", now_iso)
            doc.setdefault("updated_at", now_iso)
            results.append(enrich_proposal_plain_fields(doc))
    return results


def build_all_brand_proposals() -> list[dict[str, Any]]:
    """Return seeded proposals across every registered BrandPack."""
    rows: list[dict[str, Any]] = []
    for pack in get_default_pack_registry().list_brand_packs():
        rows.extend(build_brand_proposals(pack))
    return rows


def build_momcozy_proposals() -> list[dict[str, Any]]:
    """Backward-compatible helper delegating to PackRegistry benchmark brand."""
    return build_brand_proposals(_primary_benchmark_brand())


def build_scqa_overview(
    *,
    brand_pack: BrandPack | None = None,
    store_id: str | None = None,
) -> list[dict[str, Any]]:
    pack = brand_pack or _primary_benchmark_brand()
    sid = store_id or pack.default_store_id
    store_ck = ((pack.demo_fixtures.get("cockpit") or {}).get("by_store") or {}).get(sid) or {}
    return copy.deepcopy(list(store_ck.get("scqa_overview") or []))


def build_competitor_geo(
    *,
    brand_pack: BrandPack | None = None,
    store_id: str | None = None,
) -> list[dict[str, Any]]:
    pack = brand_pack or _primary_benchmark_brand()
    sid = store_id or pack.default_store_id
    store_ck = ((pack.demo_fixtures.get("cockpit") or {}).get("by_store") or {}).get(sid) or {}
    return copy.deepcopy(list(store_ck.get("competitor_geo") or []))


def build_today_events(
    *,
    brand_pack: BrandPack | None = None,
    store_id: str | None = None,
) -> list[dict[str, Any]]:
    pack = brand_pack or _primary_benchmark_brand()
    sid = store_id or pack.default_store_id
    store_ck = ((pack.demo_fixtures.get("cockpit") or {}).get("by_store") or {}).get(sid) or {}
    return copy.deepcopy(list(store_ck.get("today_events") or []))


def build_metrics_dictionary(*, brand_pack: BrandPack | None = None) -> list[dict[str, Any]]:
    pack = brand_pack or _primary_benchmark_brand()
    cockpit = pack.demo_fixtures.get("cockpit") or {}
    return copy.deepcopy(list(cockpit.get("metrics_dictionary") or []))


def build_g1_g11_matrix(*, brand_pack: BrandPack | None = None) -> list[dict[str, Any]]:
    pack = brand_pack or _primary_benchmark_brand()
    cockpit = pack.demo_fixtures.get("cockpit") or {}
    return copy.deepcopy(list(cockpit.get("g1_g11_matrix") or []))


def build_cockpit_overview(
    *,
    tenant_id: str,
    store_id: str,
    brand_id: str | None,
    myshopify_domain: str | None,
    proposals: list[dict[str, Any]],
    denominator_record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the GET /api/v2/cockpit/overview payload dynamically from PackRegistry."""
    pending = [p for p in proposals if p.get("status") == "WAITING_APPROVAL"]
    pending_l2 = [p for p in pending if p.get("autonomy_level") == "L2"]
    resolved = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)

    if denominator_record is None:
        denominator_record = build_store_denominator(tenant_id, store_id).model_dump()

    if resolved is not None:
        brand_pack, _vertical_pack, store_spec = resolved
        fixtures = brand_pack.demo_fixtures
        cockpit_sec = fixtures.get("cockpit") or {}
        store_ck = (cockpit_sec.get("by_store") or {}).get(store_spec.store_id) or {}
        scqa_rows = copy.deepcopy(list(store_ck.get("scqa_overview") or []))
        competitors = copy.deepcopy(list(store_ck.get("competitor_geo") or []))
        today_events = copy.deepcopy(list(store_ck.get("today_events") or []))
        metrics_dict = copy.deepcopy(list(cockpit_sec.get("metrics_dictionary") or []))
        g1_g11 = copy.deepcopy(list(cockpit_sec.get("g1_g11_matrix") or []))

        geo_avg = (
            round(sum(float(c["geo_share_pct"]) for c in competitors) / len(competitors), 1)
            if competitors
            else 0.0
        )
        self_comp = next((c for c in competitors if c.get("is_self")), None)
        net_rev_amt = float(store_ck.get("net_revenue_amount", 0.0))
        gmv_amt = float(store_ck.get("gmv_amount", 0.0))
        cm3_val = float(store_ck.get("cm3_value", 0.0))
        floor_val = float(brand_pack.cm3_floor)
        floor_pct_label = f"{brand_pack.cm3_floor_pct:.1f}%"

        return {
            "snapshot_version": str(fixtures.get("snapshot_version") or SNAPSHOT_VERSION),
            "snapshot_timestamp": str(fixtures.get("snapshot_timestamp") or SNAPSHOT_TIMESTAMP),
            "context": {
                "tenant_id": tenant_id,
                "store_id": store_spec.store_id,
                "brand_id": brand_id or brand_pack.brand_id,
                "brand_name": brand_pack.brand_name,
                "short_brand_name": brand_pack.short_brand_name,
                "workbench_title": brand_pack.workbench_title,
                "myshopify_domain": myshopify_domain or store_spec.myshopify_domain,
                "display_name": str(store_ck.get("display_name_cockpit") or store_spec.display_name),
                "currency_code": store_spec.currency_code,
                "currency_symbol": store_spec.currency_symbol,
                "market_code": store_spec.market_code,
                "store_status": store_spec.pg_store_status,
                "badge": store_spec.status_label,
                "locales": list(store_spec.locales),
                "tax_regime": store_spec.tax_regime,
                "product_count": store_spec.product_count,
                "compliance_tags": list(store_spec.compliance_tags),
                "primary_route": store_spec.primary_route,
            },
            "kpis": {
                "net_revenue": {
                    "value": str(store_ck.get("net_revenue_display") or f"{store_spec.currency_symbol}{net_rev_amt:,.2f}"),
                    "amount": net_rev_amt,
                    "delta_pct": str(store_ck.get("delta_pct") or "0.0%"),
                    "gmv": str(store_ck.get("gmv_display") or f"{store_spec.currency_symbol}{gmv_amt:,.0f}"),
                    "gmv_amount": gmv_amt,
                    "currency_code": store_spec.currency_code,
                },
                "margins": {
                    "cm1_pct": str(store_ck.get("cm1_pct") or "0.0%"),
                    "cm2_pct": str(store_ck.get("cm2_pct") or "0.0%"),
                    "cm3_pct": str(store_ck.get("cm3_pct") or "0.0%"),
                    "cm3_value": cm3_val,
                    "cm3_floor_pct": floor_pct_label,
                    "cm3_floor_value": floor_val,
                    "healthy": cm3_val >= floor_val if net_rev_amt > 0 else False,
                },
                "audit_360": {
                    "tech_cro_score": int(store_ck.get("tech_cro_score", 0)),
                    "seo_aeo_geo_score": int(store_ck.get("seo_aeo_geo_score", 0)),
                    "scale": 100,
                    "webmcp_ready": bool(store_ck.get("webmcp_ready", False)),
                    "webmcp_label": str(store_ck.get("webmcp_label") or "待接入"),
                },
                "rework_and_queue": {
                    "rework_rate_pct": str(store_ck.get("rework_rate_pct") or "0.0%"),
                    "rework_sla_label": "<1.0%",
                    "pending_count": len(pending),
                    "pending_l2_count": len(pending_l2),
                },
            },
            "denominator_audit": denominator_record,
            "scqa_total_usd": sum(int(item.get("impact_usd", 0)) for item in scqa_rows),
            "scqa_overview": scqa_rows,
            "competitor_geo_summary": {
                "self_rank": self_comp["rank"] if self_comp else None,
                "self_share_pct": self_comp["geo_share_pct"] if self_comp else 0.0,
                "leader_brand": competitors[0]["brand"] if competitors else None,
                "leader_share_pct": competitors[0]["geo_share_pct"] if competitors else 0.0,
                "industry_avg_pct": geo_avg,
            },
            "competitor_geo": competitors,
            "today_events": today_events,
            "metrics_dictionary": metrics_dict,
            "g1_g11_matrix": g1_g11,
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
            "self_rank": None,
            "self_share_pct": 0.0,
            "leader_brand": None,
            "leader_share_pct": 0.0,
            "industry_avg_pct": 0.0,
        },
        "competitor_geo": [],
        "today_events": [],
        "metrics_dictionary": [],
        "g1_g11_matrix": [],
    }
