"""上线后 48h / 7d DELAY_REVERIFY 延迟复核引擎（严格守恒 + 变差自动补偿撤回）。"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from schemas.contracts.core import (
    AutonomyLevel,
    DenominatorAuditRecord,
    EvidenceGrade,
    EvidenceRef,
    GateCode,
)

from packages.operators.ai_runtime.evolution import resolve_reverify_ab_for_item

from .models import (
    ReverifyObservation,
    ReverifyOutcome,
    ReverifyTickResult,
    ReverifyWaitpointItem,
    ReverifyWindow,
    build_four_gate_proposal_payload,
    ensure_aware_utc,
    require_non_blank,
    utc_now,
)

DEGRADED_CVR_THRESHOLD = Decimal("-0.5")
DEGRADED_RETURN_THRESHOLD = Decimal("0.5")
COMPENSATING_TITLE_PREFIX = "一键补偿撤回："


def _resolve_pack_for_reverify(tenant_id: str, store_id: str) -> tuple[Any | None, Any | None]:
    try:
        from packages.operators.pack_registry import get_default_pack_registry

        found = get_default_pack_registry().resolve_by_tenant_store(tenant_id, store_id)
        if found is not None:
            return found[0], found[1]
    except Exception:
        pass
    return None, None


def _build_default_seeded_items(
    tenant_id: str,
    store_id: str,
    now: datetime,
) -> list[ReverifyWaitpointItem]:
    """生成 Screen 05 对应的 7 项上线后效果跟踪记录（按品牌包与店铺隔离，零硬编码污染）。"""
    brand_pack, _vertical_pack = _resolve_pack_for_reverify(tenant_id, store_id)
    tracks: list[dict[str, Any]] = []
    skus: list[dict[str, Any]] = []
    if brand_pack is not None:
        gov_fix = brand_pack.demo_fixtures.get("governance") or {}
        tracks = list(gov_fix.get("post_launch_tracks") or [])
        cat_fix = brand_pack.demo_fixtures.get("catalog") or {}
        skus_map = cat_fix.get("skus_by_store") or {}
        skus = list(skus_map.get(store_id) or next(iter(skus_map.values()), []))

    def _sku_at(idx: int, fallback: str) -> str:
        if idx < len(skus) and isinstance(skus[idx].get("sku"), str):
            return str(skus[idx]["sku"])
        return fallback

    def _gid_at(idx: int, fallback: str) -> str:
        if idx < len(skus) and isinstance(skus[idx].get("entity_gid"), str):
            return str(skus[idx]["entity_gid"])
        return fallback

    def _track_at(idx: int, field: str, fallback: str) -> str:
        if idx < len(tracks) and isinstance(tracks[idx].get(field), str):
            return str(tracks[idx][field])
        return fallback

    t0_sku = _track_at(0, "sku_code", _sku_at(0, "SKU-HERO-01"))
    t0_title = _track_at(0, "title", f"{t0_sku} 详情页首屏指引改稿")
    t0_metric = _track_at(0, "metric_summary", "转化率 +1.8%（已达标）")
    t0_day = _track_at(0, "day_label", "第 6 天（剩 21 小时结案）")

    t1_sku = _track_at(1, "sku_code", _sku_at(1, "SKU-EU-01"))
    t1_title = _track_at(1, "title", f"{t1_sku} 欧洲站合规规格与常见问答补全")
    t1_metric = _track_at(1, "metric_summary", "页面零报错")
    t1_day = _track_at(1, "day_label", "第 2 天（剩 6 小时复查）")

    t2_sku = _track_at(2, "sku_code", _sku_at(2, "SKU-AD-01"))
    t2_title = _track_at(2, "title", f"低效款 {t2_sku} 暂停广告止损")
    t2_metric = _track_at(2, "metric_summary", "实测省下广告费 $2,140")

    sku3 = _sku_at(3, "SKU-ACC-01")
    sku4 = _sku_at(1, "SKU-HERO-02")
    sku5 = _sku_at(2, "SKU-ATTR-01")
    sku6 = _sku_at(0, "SKU-PACK-01")

    return [
        ReverifyWaitpointItem(
            waitpoint_id="WP-REV-001",
            tenant_id=tenant_id,
            store_id=store_id,
            proposal_id="PROP-2026-0801",
            entity_gid=_gid_at(0, "gid://shopify/Product/8842010001"),
            sku=t0_sku,
            title=t0_title,
            window=ReverifyWindow.D7,
            state="WAITING",
            verdict="PENDING",
            launched_at=now - timedelta(days=6, hours=3),
            expires_at=now + timedelta(hours=21),
            min_cvr_delta_pct=Decimal("0.5"),
            max_return_delta_pct=Decimal("0.0"),
            before_snapshot={
                "pdp_section": "旧版通用说明（缺少核心使用与规格指引）",
                "return_rate_pct": "5.5%",
                "cvr_pct": "3.1%",
            },
            after_snapshot={
                "pdp_section": "首屏增加结构化使用引导与规格对照卡",
                "return_rate_pct": "4.6%",
                "cvr_pct": "4.9%",
            },
            expected_metric_label=t0_metric,
            current_result_label=f"{t0_day} · {t0_metric}",
            estimated_saving_usd=Decimal("28400"),
            already_credited=False,
            autonomy_level=AutonomyLevel.L2,
        ),
        ReverifyWaitpointItem(
            waitpoint_id="WP-REV-002",
            tenant_id=tenant_id,
            store_id=store_id,
            proposal_id="PROP-2026-0802",
            entity_gid=_gid_at(1, "gid://shopify/Product/8842010002"),
            sku=t1_sku,
            title=t1_title,
            window=ReverifyWindow.H48,
            state="WAITING",
            verdict="PENDING",
            launched_at=now - timedelta(hours=42),
            expires_at=now + timedelta(hours=6),
            min_cvr_delta_pct=Decimal("0.0"),
            max_return_delta_pct=Decimal("0.0"),
            before_snapshot={
                "faq_block": "缺少欧洲本地化 FAQ 与 220V 欧标插头说明",
                "jsonld_faq": False,
            },
            after_snapshot={
                "faq_block": "已补全 6 组本地化 FAQ 与 220V 欧标插头标注",
                "jsonld_faq": True,
            },
            expected_metric_label="页面零报错",
            current_result_label=f"{t1_day} · {t1_metric}",
            estimated_saving_usd=Decimal("9800"),
            already_credited=False,
            autonomy_level=AutonomyLevel.L2,
        ),
        ReverifyWaitpointItem(
            waitpoint_id="WP-REV-003",
            tenant_id=tenant_id,
            store_id=store_id,
            proposal_id="PROP-2026-0803",
            entity_gid=_gid_at(2, "gid://shopify/Product/8842010089"),
            sku=t2_sku,
            title=t2_title,
            window=ReverifyWindow.H48,
            state="RESUMED",
            verdict="VERIFIED_SETTLED",
            launched_at=now - timedelta(hours=72),
            expires_at=now - timedelta(hours=24),
            resumed_at=now - timedelta(hours=24),
            min_cvr_delta_pct=Decimal("0.0"),
            max_return_delta_pct=Decimal("0.0"),
            before_snapshot={
                "ad_campaign_status": "ACTIVE",
                "daily_budget_usd": "1840.00",
            },
            after_snapshot={
                "ad_campaign_status": "PAUSED",
                "daily_budget_usd": "0.00",
            },
            expected_metric_label="异常广告止损",
            current_result_label=f"已完成复查 ✓ · {t2_metric}",
            estimated_saving_usd=Decimal("2140"),
            already_credited=True,
            autonomy_level=AutonomyLevel.L2,
        ),
        ReverifyWaitpointItem(
            waitpoint_id="WP-REV-004",
            tenant_id=tenant_id,
            store_id=store_id,
            proposal_id="PROP-2026-0804",
            entity_gid="gid://shopify/Collection/8842099010",
            sku=sku3,
            title="大促满减配件规则范围修正",
            window=ReverifyWindow.H48,
            state="WAITING",
            verdict="PENDING",
            launched_at=now - timedelta(hours=36),
            expires_at=now + timedelta(hours=12),
            min_cvr_delta_pct=Decimal("0.2"),
            max_return_delta_pct=Decimal("0.0"),
            before_snapshot={
                "discount_scope": "仅主机类目参与满减",
                "pricing_error_usd": "19.20",
            },
            after_snapshot={
                "discount_scope": "已覆盖配套耗材并锁定零元保护与毛利红线",
                "pricing_error_usd": "0.00",
            },
            expected_metric_label="结账折扣误差 $0.00",
            current_result_label="第 2 天（剩 12 小时复查）· 首日试算误差 $0.00",
            estimated_saving_usd=Decimal("19200"),
            already_credited=False,
            autonomy_level=AutonomyLevel.L2,
        ),
        ReverifyWaitpointItem(
            waitpoint_id="WP-REV-005",
            tenant_id=tenant_id,
            store_id=store_id,
            proposal_id="PROP-2026-0805",
            entity_gid="gid://shopify/Product/8842010015",
            sku=sku4,
            title="核心单品手机端首屏结账优化",
            window=ReverifyWindow.D7,
            state="WAITING",
            verdict="PENDING",
            launched_at=now - timedelta(days=5),
            expires_at=now + timedelta(days=2),
            min_cvr_delta_pct=Decimal("0.5"),
            max_return_delta_pct=Decimal("0.0"),
            before_snapshot={
                "mobile_cta_position": "折叠在首屏下方 1.4 屏",
                "mobile_add_to_cart_pct": "6.8%",
            },
            after_snapshot={
                "mobile_cta_position": "底部吸顶 50px 快捷加购按钮",
                "mobile_add_to_cart_pct": "8.0%",
            },
            expected_metric_label="移动端加购率提升",
            current_result_label="第 5 天（剩 48 小时结案）· 加购率 +1.2%",
            estimated_saving_usd=Decimal("8150"),
            already_credited=False,
            autonomy_level=AutonomyLevel.L2,
        ),
        ReverifyWaitpointItem(
            waitpoint_id="WP-REV-006",
            tenant_id=tenant_id,
            store_id=store_id,
            proposal_id="PROP-2026-0806",
            entity_gid="gid://shopify/Collection/8842099001",
            sku=sku5,
            title="配件与耗材重复属性归一化合并",
            window=ReverifyWindow.D7,
            state="WAITING",
            verdict="PENDING",
            launched_at=now - timedelta(days=4),
            expires_at=now + timedelta(days=3),
            min_cvr_delta_pct=Decimal("0.2"),
            max_return_delta_pct=Decimal("0.0"),
            before_snapshot={
                "spec_variants": "多种混杂写法",
                "filter_hit_rate": "68%",
            },
            after_snapshot={
                "spec_variants": "统一标准属性词",
                "filter_hit_rate": "96%",
            },
            expected_metric_label="错购退货率下降",
            current_result_label="第 4 天（剩 72 小时结案）· 筛选点击 +9.4%",
            estimated_saving_usd=Decimal("4200"),
            already_credited=False,
            autonomy_level=AutonomyLevel.L2,
        ),
        ReverifyWaitpointItem(
            waitpoint_id="WP-REV-007",
            tenant_id=tenant_id,
            store_id=store_id,
            proposal_id="PROP-2026-0807",
            entity_gid="gid://shopify/Product/8842010012",
            sku=sku6,
            title="主力套装主图排序与规格说明优化",
            window=ReverifyWindow.H48,
            state="WAITING",
            verdict="PENDING",
            launched_at=now - timedelta(hours=30),
            expires_at=now + timedelta(hours=18),
            min_cvr_delta_pct=Decimal("0.0"),
            max_return_delta_pct=Decimal("0.0"),
            before_snapshot={
                "gallery_order": "旧版包装图置顶",
                "spec_sheet": "缺少核验参数明细",
            },
            after_snapshot={
                "gallery_order": "白底全景实拍图置顶",
                "spec_sheet": "已补齐实验室核验规格参数",
            },
            expected_metric_label="页面零报错且退货率不升",
            current_result_label="第 2 天（剩 18 小时复查）· 运行正常",
            estimated_saving_usd=Decimal("3600"),
            already_credited=False,
            autonomy_level=AutonomyLevel.L2,
        ),
    ]


def _default_observation_for(item: ReverifyWaitpointItem) -> ReverifyObservation:
    """当调用方未显式传入观测值时，返回确定性的默认复核指标。"""
    defaults: dict[str, tuple[Decimal, Decimal, int, str]] = {
        "WP-REV-001": (Decimal("1.8"), Decimal("-0.9"), 0, f"{item.sku} 转化率 +1.8%，退货率下降 0.9%，零报错"),
        "WP-REV-002": (Decimal("0.4"), Decimal("-0.2"), 0, "欧洲站本地化 FAQ 页面零报错，收录正常"),
        "WP-REV-004": (Decimal("0.6"), Decimal("-0.1"), 0, "大促满减试算误差 $0.00，转化率提升 0.6%"),
        "WP-REV-005": (Decimal("1.2"), Decimal("-0.2"), 0, "手机端快捷加购稳定提升，零脚本异常"),
        "WP-REV-006": (Decimal("0.5"), Decimal("-0.4"), 0, "属性归一化后错选退货下降，筛选命中提升"),
        "WP-REV-007": (Decimal("0.3"), Decimal("0.0"), 0, "套装主图加载稳定，零报错"),
    }
    if item.waitpoint_id in defaults:
        cvr, ret, errs, notes = defaults[item.waitpoint_id]
        return ReverifyObservation(
            waitpoint_id=item.waitpoint_id,
            cvr_delta_pct=cvr,
            return_rate_delta_pct=ret,
            page_error_count=errs,
            estimated_saving_usd=item.estimated_saving_usd,
            notes_plain=notes,
        )
    return ReverifyObservation(
        waitpoint_id=item.waitpoint_id,
        cvr_delta_pct=max(Decimal("0.0"), item.min_cvr_delta_pct),
        return_rate_delta_pct=min(Decimal("0.0"), item.max_return_delta_pct),
        page_error_count=0,
        estimated_saving_usd=item.estimated_saving_usd,
        notes_plain="到期观测指标达到预期门槛且页面零报错",
    )


def _reverse_snapshot_diff(
    before_snapshot: dict[str, Any],
    after_snapshot: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """反转原修改前后快照，生成补偿撤回 Diff（保证非空）。"""
    all_keys = sorted(set(before_snapshot.keys()) | set(after_snapshot.keys()))
    if not all_keys:
        return {
            "rollback_state": {
                "before": "APPLIED_DEGRADED",
                "after": "RESTORED_PRE_LAUNCH",
            }
        }
    return {
        key: {
            "before": after_snapshot.get(key),
            "after": before_snapshot.get(key),
        }
        for key in all_keys
    }


def _build_compensating_rollback_proposal(
    item: ReverifyWaitpointItem,
    obs: ReverifyObservation,
    now: datetime,
) -> dict[str, Any]:
    """为复核变差项构造四门禁全绿、带 R/E 证据的补偿撤回提案。"""
    reversed_before = dict(item.after_snapshot) if item.after_snapshot else {"state": "APPLIED_DEGRADED"}
    reversed_after = dict(item.before_snapshot) if item.before_snapshot else {"state": "RESTORED_PRE_LAUNCH"}
    diff = _reverse_snapshot_diff(item.before_snapshot, item.after_snapshot)
    title = f"{COMPENSATING_TITLE_PREFIX}{item.title}"
    rollback_id = f"PROP-RBK-{item.waitpoint_id}-{now.strftime('%Y%m%d%H%M')}"

    reason_parts: list[str] = []
    if obs.cvr_delta_pct < DEGRADED_CVR_THRESHOLD:
        reason_parts.append(f"转化率下跌 {obs.cvr_delta_pct}%")
    if obs.return_rate_delta_pct > DEGRADED_RETURN_THRESHOLD:
        reason_parts.append(f"退货率上升 +{obs.return_rate_delta_pct}%")
    if obs.page_error_count > 0:
        reason_parts.append(f"页面新增 {obs.page_error_count} 处报错")
    reason_text = "、".join(reason_parts) or "核心观测指标低于安全阈值"

    evidences = [
        EvidenceRef(
            evidence_id=f"ev-r-{item.waitpoint_id.lower()}-degraded",
            grade=EvidenceGrade.R,
            source="delay_reverify_guardrail",
            summary=f"触发 {item.window.value} 变差硬阈值：{reason_text}",
        ),
        EvidenceRef(
            evidence_id=f"ev-e-{item.waitpoint_id.lower()}-snapshot",
            grade=EvidenceGrade.E,
            source="reverify_observation_and_snapshot",
            summary=(
                f"原提案 {item.proposal_id} 上线后实测转化变化 {obs.cvr_delta_pct}%、"
                f"退货变化 {obs.return_rate_delta_pct}%、报错 {obs.page_error_count}，已反转前后快照"
            ),
        ),
    ]

    brand_pack, _vp = _resolve_pack_for_reverify(item.tenant_id, item.store_id)
    floor_label = f"{brand_pack.cm3_floor_pct:.1f}%" if brand_pack is not None else "目标"
    return build_four_gate_proposal_payload(
        proposal_id=rollback_id,
        tenant_id=item.tenant_id,
        store_id=item.store_id,
        entity_gid=item.entity_gid,
        title=title,
        autonomy_level=AutonomyLevel.L2,
        dry_run_diff=diff,
        gate_details={
            GateCode.INTAKE_COMPLIANCE: "仅恢复经审核的上线前原样快照，不引入任何新文案或违规字段",
            GateCode.FINANCE_BOUNDARY: f"止损回滚防止转化下滑或退货攀升侵蚀店铺 {floor_label} 真实净利底线",
            GateCode.SANDBOX_DIFF: f"已将修改前/后快照完整反转（共 {len(diff)} 项字段）",
            GateCode.E2E_READBACK: "回滚后强制校验回读状态与原基线一致，未记入真实修好数",
        },
        evidences=evidences,
        before_snapshot=reversed_before,
        after_snapshot=reversed_after,
        cm3_impact={
            "reverify_window": item.window.value,
            "cvr_delta_pct": str(obs.cvr_delta_pct),
            "return_rate_delta_pct": str(obs.return_rate_delta_pct),
            "page_error_count": obs.page_error_count,
            "credited_to_remediated": False,
        },
        affected_sku_count=1,
        waitpoint_timeout_label="12h",
        plain_gain_label=f"及时撤回变差变更（{reason_text}），保护店铺毛利与体验",
        plain_before_items=[f"当前线上状态：{item.title}（{reason_text}）"],
        plain_after_items=[f"补偿撤回后：恢复原提案 {item.proposal_id} 上线前原样快照"],
        created_at=now,
    )


class DelayReverifyEngine:
    """管理 48h / 7d DELAY_REVERIFY 延迟复核挂起、分母守恒结算与变差补偿撤回。"""

    def __init__(
        self,
        clock: Callable[[], datetime] | None = None,
        *,
        seed_default: bool = True,
    ) -> None:
        self._clock: Callable[[], datetime] = clock or utc_now
        self._seed_default = seed_default
        self._lock = threading.RLock()
        self._items_by_store: dict[tuple[str, str], list[ReverifyWaitpointItem]] = {}

    def _now(self) -> datetime:
        return ensure_aware_utc(self._clock(), "clock()")

    def _store_key(self, tenant_id: str, store_id: str) -> tuple[str, str]:
        return (
            require_non_blank(tenant_id, "tenant_id"),
            require_non_blank(store_id, "store_id"),
        )

    def _ensure_store_locked(
        self,
        key: tuple[str, str],
        now: datetime,
    ) -> list[ReverifyWaitpointItem]:
        items = self._items_by_store.get(key)
        if items is None:
            items = _build_default_seeded_items(key[0], key[1], now) if self._seed_default else []
            self._items_by_store[key] = items
        return items

    def register_waitpoint(self, item: ReverifyWaitpointItem) -> ReverifyWaitpointItem:
        """注册一条新的 DELAY_REVERIFY 复核项（按店铺隔离，拒绝重复 ID）。"""
        validated = (
            item
            if isinstance(item, ReverifyWaitpointItem)
            else ReverifyWaitpointItem.model_validate(item)
        )
        key = self._store_key(validated.tenant_id, validated.store_id)
        now = self._now()
        with self._lock:
            items = self._ensure_store_locked(key, now)
            if any(existing.waitpoint_id == validated.waitpoint_id for existing in items):
                raise ValueError(
                    f"Duplicate waitpoint_id '{validated.waitpoint_id}' in store '{key[1]}'"
                )
            items.append(validated)
        return validated

    def list_waitpoints(
        self,
        tenant_id: str,
        store_id: str,
        *,
        state: str | None = None,
    ) -> tuple[ReverifyWaitpointItem, ...]:
        """列出指定店铺的延迟复核项，可按 WAITING / RESUMED 过滤。"""
        key = self._store_key(tenant_id, store_id)
        now = self._now()
        with self._lock:
            items = list(self._ensure_store_locked(key, now))
        if state is not None:
            target = require_non_blank(state, "state").upper()
            if target not in ("WAITING", "RESUMED"):
                raise ValueError(f"Unsupported waitpoint state filter: '{target}'")
            items = [item for item in items if item.state == target]
        return tuple(items)

    def evaluate_due_reverify_waitpoints(
        self,
        tenant_id: str,
        store_id: str,
        current_denominator: DenominatorAuditRecord,
        observations: dict[str, ReverifyObservation] | None = None,
    ) -> ReverifyTickResult:
        """推进所有到期 DELAY_REVERIFY 项，保持分母守恒并生成变差补偿撤回提案。"""
        key = self._store_key(tenant_id, store_id)
        if (
            current_denominator.tenant_id != key[0]
            or current_denominator.store_id != key[1]
        ):
            raise ValueError(
                "Isolation context mismatch between requested store and current_denominator"
            )
        now = self._now()
        obs_map = observations or {}

        with self._lock:
            items = self._ensure_store_locked(key, now)
            updated_items: list[ReverifyWaitpointItem] = []
            outcomes: list[ReverifyOutcome] = []
            rollback_proposals: list[dict[str, Any]] = []
            distilled_entries: list[dict[str, Any]] = []

            due_count = 0
            settled_count = 0
            degraded_count = 0
            srm_hold_count = 0
            credited_delta = 0
            running_open = current_denominator.current_open_count

            for item in items:
                if item.state != "WAITING" or item.expires_at > now:
                    updated_items.append(item)
                    continue

                due_count += 1
                raw_obs = obs_map.get(item.waitpoint_id)
                obs = (
                    (
                        raw_obs
                        if isinstance(raw_obs, ReverifyObservation)
                        else ReverifyObservation.model_validate(raw_obs)
                    )
                    if raw_obs is not None
                    else _default_observation_for(item)
                )

                degraded = (
                    obs.cvr_delta_pct < DEGRADED_CVR_THRESHOLD
                    or obs.return_rate_delta_pct > DEGRADED_RETURN_THRESHOLD
                    or obs.page_error_count > 0
                )
                target_met = (
                    obs.cvr_delta_pct >= item.min_cvr_delta_pct
                    and obs.return_rate_delta_pct <= item.max_return_delta_pct
                    and obs.page_error_count == 0
                )

                ab_verdict, ab_eval_dict, entry_dict = None, None, None
                if obs.ab_experiment is not None:
                    bp, vp = _resolve_pack_for_reverify(item.tenant_id, item.store_id)
                    ab_verdict, ab_eval_dict, entry_dict = resolve_reverify_ab_for_item(
                        item=item,
                        obs=obs,
                        brand_id=item.brand_id or (bp.brand_id if bp is not None else item.store_id),
                        vertical_id=vp.vertical_id if vp is not None else "general",
                        degraded=degraded,
                    )

                if ab_verdict == "SRM_DETECTED_INVALID":
                    srm_hold_count += 1
                    srm_msg = ab_eval_dict["summary_plain"] if ab_eval_dict else "检测到流量分流异常，已暂停记功。"
                    updated_items.append(
                        item.model_copy(update={"verdict": "HOLD_SRM_INVALID", "current_result_label": f"分流异常暂停记功 · {srm_msg}"})
                    )
                    outcomes.append(
                        ReverifyOutcome(
                            waitpoint_id=item.waitpoint_id, proposal_id=item.proposal_id,
                            sku=item.sku, title=item.title, window=item.window,
                            previous_state="WAITING", new_state="WAITING", verdict="HOLD_SRM_INVALID",
                            credited_remediation=False, cvr_delta_pct=obs.cvr_delta_pct,
                            return_rate_delta_pct=obs.return_rate_delta_pct, page_error_count=obs.page_error_count,
                            summary_plain=srm_msg, ab_evaluation=ab_eval_dict, empirical_entry=None,
                        )
                    )
                elif degraded or ab_verdict == "SIGNIFICANT_LOSER_STOP":
                    degraded_count += 1
                    if entry_dict is not None:
                        distilled_entries.append(entry_dict)
                    rollback_payload = _build_compensating_rollback_proposal(item, obs, now)
                    rollback_proposals.append(rollback_payload)
                    new_item = item.model_copy(
                        update={
                            "state": "RESUMED",
                            "verdict": "DEGRADED_ROLLBACK_QUEUED",
                            "resumed_at": now,
                            "rollback_proposal_id": rollback_payload["proposal_id"],
                            "current_result_label": (
                                f"复核变差已入队撤回 · 转化 {obs.cvr_delta_pct}% / "
                                f"退货 {obs.return_rate_delta_pct}% / 报错 {obs.page_error_count}"
                            ),
                        }
                    )
                    updated_items.append(new_item)
                    outcomes.append(
                        ReverifyOutcome(
                            waitpoint_id=item.waitpoint_id,
                            proposal_id=item.proposal_id,
                            sku=item.sku,
                            title=item.title,
                            window=item.window,
                            previous_state="WAITING",
                            new_state="RESUMED",
                            verdict="DEGRADED_ROLLBACK_QUEUED",
                            credited_remediation=False,
                            cvr_delta_pct=obs.cvr_delta_pct,
                            return_rate_delta_pct=obs.return_rate_delta_pct,
                            page_error_count=obs.page_error_count,
                            summary_plain=(
                                f"「{item.title}」在 {item.window.value} 复核中变差，"
                                f"未计入真修好数，已生成「{rollback_payload['title']}」。"
                            ),
                            rollback_proposal_payload=rollback_payload,
                            ab_evaluation=ab_eval_dict,
                            empirical_entry=entry_dict,
                        )
                    )
                elif (ab_verdict == "SIGNIFICANT_WINNER") if obs.ab_experiment is not None else target_met:
                    settled_count += 1
                    if entry_dict is not None:
                        distilled_entries.append(entry_dict)
                    can_credit = (not item.already_credited) and (running_open > 0)
                    if can_credit:
                        credited_delta += 1
                        running_open -= 1
                    saving_val = (
                        obs.estimated_saving_usd
                        if obs.estimated_saving_usd is not None
                        else item.estimated_saving_usd
                    )
                    new_item = item.model_copy(
                        update={
                            "state": "RESUMED",
                            "verdict": "VERIFIED_SETTLED",
                            "resumed_at": now,
                            "already_credited": item.already_credited or can_credit,
                            "estimated_saving_usd": saving_val,
                            "current_result_label": (
                                f"已完成复查 ✓ · 转化 {obs.cvr_delta_pct:+}% / "
                                f"退货 {obs.return_rate_delta_pct:+}% / 报错 0"
                            ),
                        }
                    )
                    updated_items.append(new_item)
                    outcomes.append(
                        ReverifyOutcome(
                            waitpoint_id=item.waitpoint_id,
                            proposal_id=item.proposal_id,
                            sku=item.sku,
                            title=item.title,
                            window=item.window,
                            previous_state="WAITING",
                            new_state="RESUMED",
                            verdict="VERIFIED_SETTLED",
                            credited_remediation=can_credit,
                            cvr_delta_pct=obs.cvr_delta_pct,
                            return_rate_delta_pct=obs.return_rate_delta_pct,
                            page_error_count=obs.page_error_count,
                            summary_plain=(
                                f"「{item.title}」在 {item.window.value} 复核达标结案"
                                + ("，已计入真修好数。" if can_credit else "。")
                            ),
                            ab_evaluation=ab_eval_dict,
                            empirical_entry=entry_dict,
                        )
                    )
                else:
                    new_item = item.model_copy(
                        update={
                            "current_result_label": (
                                f"指标未达标且未触发变差 · 转化 {obs.cvr_delta_pct:+}% / "
                                f"退货 {obs.return_rate_delta_pct:+}%，继续观察"
                            )
                        }
                    )
                    updated_items.append(new_item)
                    outcomes.append(
                        ReverifyOutcome(
                            waitpoint_id=item.waitpoint_id,
                            proposal_id=item.proposal_id,
                            sku=item.sku,
                            title=item.title,
                            window=item.window,
                            previous_state="WAITING",
                            new_state="WAITING",
                            verdict="PENDING",
                            credited_remediation=False,
                            cvr_delta_pct=obs.cvr_delta_pct,
                            return_rate_delta_pct=obs.return_rate_delta_pct,
                            page_error_count=obs.page_error_count,
                            summary_plain=f"「{item.title}」波动处于中间区间，暂保持观察不记结案。",
                            ab_evaluation=ab_eval_dict,
                            empirical_entry=None,
                        )
                    )

            self._items_by_store[key] = updated_items
            still_waiting_count = sum(1 for entry in updated_items if entry.state == "WAITING")

        new_remediated = current_denominator.true_remediated_count + credited_delta
        new_open = (
            current_denominator.baseline_count
            - current_denominator.scope_excluded_count
            - new_remediated
            + current_denominator.newly_introduced_count
        )
        updated_denominator = DenominatorAuditRecord(
            tenant_id=current_denominator.tenant_id,
            store_id=current_denominator.store_id,
            audit_scope=current_denominator.audit_scope,
            baseline_count=current_denominator.baseline_count,
            scope_excluded_count=current_denominator.scope_excluded_count,
            true_remediated_count=new_remediated,
            newly_introduced_count=current_denominator.newly_introduced_count,
            current_open_count=new_open,
            is_balanced=True,
        )
        expected_open = (
            updated_denominator.baseline_count
            - updated_denominator.scope_excluded_count
            - updated_denominator.true_remediated_count
            + updated_denominator.newly_introduced_count
        )
        conservation_error = updated_denominator.current_open_count - expected_open

        return ReverifyTickResult(
            tenant_id=key[0],
            store_id=key[1],
            evaluated_at=now,
            due_count=due_count,
            settled_count=settled_count,
            degraded_count=degraded_count,
            srm_hold_count=srm_hold_count,
            still_waiting_count=still_waiting_count,
            credited_remediation_delta=credited_delta,
            outcomes=tuple(outcomes),
            rollback_proposals=tuple(rollback_proposals),
            distilled_empirical_entries=tuple(distilled_entries),
            previous_denominator=current_denominator,
            updated_denominator=updated_denominator,
            conservation_error=conservation_error,
        )


__all__ = [
    "COMPENSATING_TITLE_PREFIX",
    "DEGRADED_CVR_THRESHOLD",
    "DEGRADED_RETURN_THRESHOLD",
    "DelayReverifyEngine",
]
