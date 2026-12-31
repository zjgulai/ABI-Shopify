"""m00 三问智能画像启用器：按店铺阶段、经营模式与自动化偏好编排 24 项常驻巡检与 L3 护栏。"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _ensure_v2_import_paths() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    for candidate in (
        repo_root,
        repo_root / "packages" / "operators",
        repo_root / "packages" / "orchestrator",
    ):
        text = str(candidate)
        if candidate.exists() and text not in sys.path:
            sys.path.insert(0, text)


_ensure_v2_import_paths()

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry

from orchestrator.registry import ROUTINE_DEFINITIONS  # noqa: E402
from schemas.contracts.packs import BrandPack  # noqa: E402

StoreStage = Literal[
    "LAUNCHING_0_TO_1",
    "GROWING_SINGLE_STORE",
    "MULTI_MARKET_SCALE",
]
BusinessModel = Literal[
    "CONSUMABLE_REPEAT",
    "SEASONAL_CATALOG",
    "HIGH_TICKET_DURABLE",
]
AutonomyPreference = Literal[
    "OBSERVE_ONLY",
    "HUMAN_APPROVAL_FIRST",
    "GUARDRAILED_L3",
]

DEFAULT_FALLBACK_CM3_FLOOR = 0.28
DEFAULT_FALLBACK_CM3_FLOOR_PCT = Decimal("28.0")
GUARDRAILED_L3_ALLOWLIST: tuple[str, ...] = ("ORDER_RISK_TAG", "LINK_HYGIENE")

_ALL_ROUTINE_IDS: tuple[str, ...] = tuple(item.routine_id for item in ROUTINE_DEFINITIONS)
_EXPECTED_ROUTINE_COUNT = 24

# 0 -> 1 新店冷启动：8 项底座 + 按经营模式加开 1 项 = 9 开 15 停（明确暂停 MQ-01/02/03）
_LAUNCHING_BASE_IDS: frozenset[str] = frozenset(
    {
        "RT-01",
        "RT-02",
        "RT-04",
        "DL-05",
        "DL-07",
        "DL-08",
        "WK-03",
        "MQ-04",
    }
)
_LAUNCHING_MODEL_EXTRAS: dict[BusinessModel, frozenset[str]] = {
    "CONSUMABLE_REPEAT": frozenset({"WK-07"}),
    "SEASONAL_CATALOG": frozenset({"WK-02"}),
    "HIGH_TICKET_DURABLE": frozenset({"DL-01"}),
}

# 单站成长期：16 项底座 + 按经营模式加开 2~3 项 = 18–19 开
_GROWING_BASE_IDS: frozenset[str] = frozenset(
    {
        "RT-01",
        "RT-02",
        "RT-03",
        "RT-04",
        "DL-01",
        "DL-02",
        "DL-03",
        "DL-04",
        "DL-05",
        "DL-06",
        "DL-07",
        "DL-08",
        "DL-09",
        "WK-01",
        "WK-03",
        "WK-04",
    }
)
_GROWING_MODEL_EXTRAS: dict[BusinessModel, frozenset[str]] = {
    "CONSUMABLE_REPEAT": frozenset({"WK-05", "WK-07"}),
    "SEASONAL_CATALOG": frozenset({"WK-02", "WK-07", "MQ-01"}),
    "HIGH_TICKET_DURABLE": frozenset({"WK-06", "MQ-02"}),
}

_STAGE_LABELS: dict[StoreStage, str] = {
    "LAUNCHING_0_TO_1": "0→1 新店冷启动",
    "GROWING_SINGLE_STORE": "单站成长期",
    "MULTI_MARKET_SCALE": "多站点规模化运营",
}

_MODEL_LABELS: dict[BusinessModel, str] = {
    "CONSUMABLE_REPEAT": "主品+耗材周期复购",
    "SEASONAL_CATALOG": "高频上新/尺码服饰",
    "HIGH_TICKET_DURABLE": "高客单耐用品",
}

_AUTONOMY_LABELS: dict[AutonomyPreference, str] = {
    "OBSERVE_ONLY": "仅巡检观察（不自动改动）",
    "HUMAN_APPROVAL_FIRST": "人工审批优先（高敏改动先确认）",
    "GUARDRAILED_L3": "护栏内轻度自动执行（仅低风险标记与断链清理）",
}


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class OnboardingProfileInput(_StrictModel):
    """三问画像必填输入契约（缺项一律由 validate_operator_input 抛 ContractViolationError）。"""

    store_stage: StoreStage
    business_model: BusinessModel
    autonomy_preference: AutonomyPreference
    tenant_id: str | None = None
    store_id: str | None = None
    brand_id: str | None = None

    @field_validator("tenant_id", "store_id", "brand_id")
    @classmethod
    def _reject_blank_optional(cls, value: str | None, info: Any) -> str | None:
        if value is not None and not value:
            raise ValueError(f"{info.field_name} must not be blank when provided")
        return value


class OnboardingModuleRecommendation(_StrictModel):
    """优先启用模块建议（纯大白话，零工程黑话）。"""

    route: str = Field(min_length=1)
    title: str = Field(min_length=1)
    priority_rank: int = Field(ge=1)
    reason_plain: str = Field(min_length=1)


class RoutineActivationDecision(_StrictModel):
    """单条常驻巡检的启停决策与大白话说明。"""

    routine_id: str = Field(min_length=1)
    tier: str = Field(min_length=1)
    plain_title: str = Field(min_length=1)
    enabled: bool
    reason_plain: str = Field(min_length=1)


class OnboardingActivationPlan(_StrictModel):
    """m00 三问智能画像启用方案（覆盖全部 24 项常驻巡检、CM3 红线与 L3 护栏）。"""

    store_stage: StoreStage
    business_model: BusinessModel
    autonomy_preference: AutonomyPreference
    stage_label: str = Field(min_length=1)
    business_model_label: str = Field(min_length=1)
    autonomy_label: str = Field(min_length=1)
    brand_id: str | None = None
    vertical_id: str | None = None
    cm3_floor: float = Field(gt=0.0, lt=1.0)
    cm3_floor_pct: Decimal
    total_routine_count: int = Field(default=_EXPECTED_ROUTINE_COUNT)
    enabled_routine_count: int = Field(ge=0, le=_EXPECTED_ROUTINE_COUNT)
    paused_routine_count: int = Field(ge=0, le=_EXPECTED_ROUTINE_COUNT)
    enabled_routine_ids: tuple[str, ...]
    paused_routine_ids: tuple[str, ...]
    allowed_l3_actions: tuple[str, ...]
    recommended_autonomy_ceiling: Literal["L1", "L2", "L3"]
    priority_modules: tuple[OnboardingModuleRecommendation, ...] = Field(min_length=1)
    routine_decisions: tuple[RoutineActivationDecision, ...] = Field(
        min_length=_EXPECTED_ROUTINE_COUNT,
        max_length=_EXPECTED_ROUTINE_COUNT,
    )
    headline_plain: str = Field(min_length=1)
    summary_plain: str = Field(min_length=1)

    @model_validator(mode="after")
    def _verify_partition_and_guardrails(self) -> OnboardingActivationPlan:
        enabled_set = set(self.enabled_routine_ids)
        paused_set = set(self.paused_routine_ids)
        expected_set = set(_ALL_ROUTINE_IDS)

        if len(enabled_set) != len(self.enabled_routine_ids):
            raise ValueError("enabled_routine_ids contains duplicates")
        if len(paused_set) != len(self.paused_routine_ids):
            raise ValueError("paused_routine_ids contains duplicates")
        if enabled_set & paused_set:
            raise ValueError("enabled_routine_ids and paused_routine_ids must be disjoint")
        if (enabled_set | paused_set) != expected_set:
            raise ValueError("enabled_routine_ids + paused_routine_ids must cover all 24 routines")
        if self.enabled_routine_count != len(self.enabled_routine_ids):
            raise ValueError("enabled_routine_count mismatch")
        if self.paused_routine_count != len(self.paused_routine_ids):
            raise ValueError("paused_routine_count mismatch")
        if self.total_routine_count != _EXPECTED_ROUTINE_COUNT:
            raise ValueError(f"total_routine_count must equal {_EXPECTED_ROUTINE_COUNT}")

        if self.autonomy_preference in ("OBSERVE_ONLY", "HUMAN_APPROVAL_FIRST"):
            if self.allowed_l3_actions != ():
                raise ValueError(
                    f"allowed_l3_actions must be empty for {self.autonomy_preference}"
                )
        elif self.allowed_l3_actions != GUARDRAILED_L3_ALLOWLIST:
            raise ValueError(
                f"GUARDRAILED_L3 must allow exactly {GUARDRAILED_L3_ALLOWLIST}"
            )
        return self


def _resolve_brand_pack(
    profile: OnboardingProfileInput,
    brand_pack: BrandPack | None,
) -> BrandPack | None:
    if brand_pack is not None:
        return brand_pack
    registry = get_default_pack_registry()
    if profile.brand_id:
        found = registry.find_brand_pack(profile.brand_id)
        if found is None:
            raise ContractViolationError(f"Unknown brand_id for onboarding: {profile.brand_id!r}")
        return found
    if profile.tenant_id and profile.store_id:
        resolved = registry.resolve_by_tenant_store(profile.tenant_id, profile.store_id)
        if resolved is not None:
            return resolved[0]
    if profile.tenant_id:
        return registry.get_brand_by_tenant(profile.tenant_id)
    return None


def _select_enabled_ids(
    store_stage: StoreStage,
    business_model: BusinessModel,
) -> frozenset[str]:
    if store_stage == "LAUNCHING_0_TO_1":
        return _LAUNCHING_BASE_IDS | _LAUNCHING_MODEL_EXTRAS[business_model]
    if store_stage == "GROWING_SINGLE_STORE":
        return _GROWING_BASE_IDS | _GROWING_MODEL_EXTRAS[business_model]
    return frozenset(_ALL_ROUTINE_IDS)


def _reason_for_routine(
    routine_id: str,
    enabled: bool,
    store_stage: StoreStage,
    business_model: BusinessModel,
    cm3_floor_pct: Decimal,
) -> str:
    if enabled:
        if routine_id in ("RT-01", "DL-08"):
            return f"守住 {cm3_floor_pct:.1f}% 广告后真实净利底线，防止改价或叠券亏损"
        if routine_id in ("DL-05", "DL-07", "WK-03"):
            return "保障在售与待审商品的合规词、资质证明、字段完整与主图达标"
        if routine_id == "MQ-04":
            return "开站与大促前自动验证结账路径、赠品规则与跳转链，避免故障上线"
        if routine_id == "WK-05":
            return f"匹配「{_MODEL_LABELS[business_model]}」模式，按耗材周期自动圈选复购与防流失人群"
        if routine_id == "WK-02":
            return f"匹配「{_MODEL_LABELS[business_model]}」模式，持续归一化多尺码/多色号与类目映射"
        if routine_id == "WK-06":
            return f"匹配「{_MODEL_LABELS[business_model]}」模式，持续跟踪 10 大竞品定价带与搜索曝光"
        if routine_id == "WK-07":
            return f"匹配「{_MODEL_LABELS[business_model]}」模式，提升弃购挽回与配件加购连带率"
        if routine_id == "DL-01":
            return f"匹配「{_MODEL_LABELS[business_model]}」模式，重点核对高客单双通道回款与退款差额"
        if routine_id == "MQ-01":
            return "高频上新与尺码 SKU 较多，定期对超 90 天滞销库存做保本清仓核算，释放现金流"
        if routine_id == "MQ-02":
            return "高客单耐用品注重利润与指标校准，定期核验 30 项核心指标与毛利红线"
        if store_stage == "MULTI_MARKET_SCALE":
            return "多站点规模化阶段全量开启，统一守护多币种利润、多国合规与跨店零串店"
        return f"「{_STAGE_LABELS[store_stage]}」核心必开巡检，及时发现经营波动并推送处理建议"

    if routine_id == "MQ-01":
        return "当前阶段暂无超 90 天季节滞销积压库存，暂不开启滞销清仓核算"
    if routine_id == "MQ-02":
        return "处于冷启动或非耐用品单站成长期，优先稳住转化与合规，暂缓全站月度指标校准"
    if routine_id == "MQ-03":
        return "当前尚未进入多站点并行运营，暂停跨站点白名单与多国权限复核"
    if routine_id == "WK-05":
        return "当前模式非周期耗材复购或老客基数尚在积累期，暂不开启周期换新分群"
    if routine_id == "DL-04":
        return "新店冷启动单量尚在爬坡期，暂缓 48 小时海外仓未揽收自动催办"
    return f"「{_STAGE_LABELS[store_stage]}」阶段保持聚焦，暂缓低频分析类巡检以减少告警干扰"


def _build_priority_modules(
    store_stage: StoreStage,
    business_model: BusinessModel,
    cm3_floor_pct: Decimal,
) -> tuple[OnboardingModuleRecommendation, ...]:
    if store_stage == "LAUNCHING_0_TO_1":
        return (
            OnboardingModuleRecommendation(
                route="/launchpad",
                title="开站准备",
                priority_rank=1,
                reason_plain=f"先完成 6 步开站验收与模拟下单压测，锁定 {cm3_floor_pct:.1f}% 净利红线",
            ),
            OnboardingModuleRecommendation(
                route="/catalog",
                title="商品管理",
                priority_rank=2,
                reason_plain="首发商品逐条过资质、参数溯源与主图体检，仅生成安全草稿",
            ),
            OnboardingModuleRecommendation(
                route="/approvals",
                title="待我确认",
                priority_rank=3,
                reason_plain="所有改价、合规改稿与上线前变更统一在此人工把关并留痕",
            ),
        )
    if store_stage == "GROWING_SINGLE_STORE":
        if business_model == "CONSUMABLE_REPEAT":
            third_route, third_title = "/growth", "广告与评价"
            third_reason = "开启耗材换新与配件加购复购，把首单流量沉淀为高毛利留存"
        elif business_model == "SEASONAL_CATALOG":
            third_route, third_title = "/catalog", "商品管理"
            third_reason = "持续统一尺码色号命名并做好超 90 天季末保本清仓"
        else:
            third_route, third_title = "/growth", "广告与评价"
            third_reason = "跟踪竞品价格带与搜索曝光，把广告预算聚焦在高净利耐用品上"
        return (
            OnboardingModuleRecommendation(
                route="/cockpit",
                title="经营概览",
                priority_rank=1,
                reason_plain=f"每日盯盘净销售额与 {cm3_floor_pct:.1f}% 真实净利底线，第一时间拦截异常",
            ),
            OnboardingModuleRecommendation(
                route="/approvals",
                title="待我确认",
                priority_rank=2,
                reason_plain="集中审批叠券止损、详情页改稿与属性合并方案，支持一键撤回",
            ),
            OnboardingModuleRecommendation(
                route=third_route,
                title=third_title,
                priority_rank=3,
                reason_plain=third_reason,
            ),
        )
    return (
        OnboardingModuleRecommendation(
            route="/cockpit",
            title="经营概览",
            priority_rank=1,
            reason_plain=f"统筹多站点币种营收与 {cm3_floor_pct:.1f}% 利润红线，跨站数据物理隔离",
        ),
        OnboardingModuleRecommendation(
            route="/routines",
            title="自动巡检",
            priority_rank=2,
            reason_plain="24 项实时/每日/每周/月度巡检全量运转，叠加 48h/7d 上线后效果复查",
        ),
        OnboardingModuleRecommendation(
            route="/governance",
            title="安全与规则",
            priority_rank=3,
            reason_plain="统一管理多国合规依据、限期白名单与防误改护栏",
        ),
    )


def compute_onboarding_activation_plan(
    raw_input: OnboardingProfileInput | dict[str, Any],
    *,
    brand_pack: BrandPack | None = None,
) -> OnboardingActivationPlan:
    """根据三问画像与活跃 BrandPack，确定性输出 24 项巡检启停编排与 L3 护栏方案。"""
    profile = validate_operator_input(OnboardingProfileInput, raw_input)
    resolved_brand = _resolve_brand_pack(profile, brand_pack)

    cm3_floor = resolved_brand.cm3_floor if resolved_brand is not None else DEFAULT_FALLBACK_CM3_FLOOR
    cm3_floor_pct = (
        resolved_brand.cm3_floor_pct
        if resolved_brand is not None
        else DEFAULT_FALLBACK_CM3_FLOOR_PCT
    )

    enabled_set = _select_enabled_ids(profile.store_stage, profile.business_model)
    enabled_ids: list[str] = []
    paused_ids: list[str] = []
    decisions: list[RoutineActivationDecision] = []

    for definition in ROUTINE_DEFINITIONS:
        is_enabled = definition.routine_id in enabled_set
        if is_enabled:
            enabled_ids.append(definition.routine_id)
        else:
            paused_ids.append(definition.routine_id)
        decisions.append(
            RoutineActivationDecision(
                routine_id=definition.routine_id,
                tier=definition.tier.value,
                plain_title=definition.plain_title,
                enabled=is_enabled,
                reason_plain=_reason_for_routine(
                    definition.routine_id,
                    is_enabled,
                    profile.store_stage,
                    profile.business_model,
                    cm3_floor_pct,
                ),
            )
        )

    if profile.autonomy_preference == "OBSERVE_ONLY":
        allowed_l3: tuple[str, ...] = ()
        autonomy_ceiling: Literal["L1", "L2", "L3"] = "L1"
    elif profile.autonomy_preference == "HUMAN_APPROVAL_FIRST":
        allowed_l3 = ()
        autonomy_ceiling = "L2"
    else:
        allowed_l3 = GUARDRAILED_L3_ALLOWLIST
        autonomy_ceiling = "L3"

    stage_label = _STAGE_LABELS[profile.store_stage]
    model_label = _MODEL_LABELS[profile.business_model]
    autonomy_label = _AUTONOMY_LABELS[profile.autonomy_preference]

    l3_plain = (
        "仅放行高危订单打标与失效链接清理两项低风险自动动作，其余修改必须人工确认"
        if allowed_l3
        else "已关闭所有自动执行动作，所有改动均先巡检或进入待我确认"
    )
    headline_plain = (
        f"已为「{stage_label} · {model_label}」推荐开启 {len(enabled_ids)} / {_EXPECTED_ROUTINE_COUNT} 项自动巡检"
    )
    summary_plain = (
        f"当前净利红线锁定 {cm3_floor_pct:.1f}%，暂停 {len(paused_ids)} 项非当前阶段例程；"
        f"{l3_plain}。"
    )

    return OnboardingActivationPlan(
        store_stage=profile.store_stage,
        business_model=profile.business_model,
        autonomy_preference=profile.autonomy_preference,
        stage_label=stage_label,
        business_model_label=model_label,
        autonomy_label=autonomy_label,
        brand_id=resolved_brand.brand_id if resolved_brand is not None else profile.brand_id,
        vertical_id=resolved_brand.vertical_id if resolved_brand is not None else None,
        cm3_floor=cm3_floor,
        cm3_floor_pct=cm3_floor_pct,
        total_routine_count=_EXPECTED_ROUTINE_COUNT,
        enabled_routine_count=len(enabled_ids),
        paused_routine_count=len(paused_ids),
        enabled_routine_ids=tuple(enabled_ids),
        paused_routine_ids=tuple(paused_ids),
        allowed_l3_actions=allowed_l3,
        recommended_autonomy_ceiling=autonomy_ceiling,
        priority_modules=_build_priority_modules(
            profile.store_stage,
            profile.business_model,
            cm3_floor_pct,
        ),
        routine_decisions=tuple(decisions),
        headline_plain=headline_plain,
        summary_plain=summary_plain,
    )


__all__ = [
    "AutonomyPreference",
    "BusinessModel",
    "DEFAULT_FALLBACK_CM3_FLOOR",
    "DEFAULT_FALLBACK_CM3_FLOOR_PCT",
    "GUARDRAILED_L3_ALLOWLIST",
    "OnboardingActivationPlan",
    "OnboardingModuleRecommendation",
    "OnboardingProfileInput",
    "RoutineActivationDecision",
    "StoreStage",
    "compute_onboarding_activation_plan",
]
