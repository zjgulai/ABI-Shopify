"""24 项常驻巡检任务静态注册表（4 实时 + 9 每日 + 7 每周 + 4 月度/季度）。"""

from __future__ import annotations

from schemas.contracts.core import AutonomyLevel

from .freshness import EXTERNAL_SOURCE_SLA_MINUTES
from .models import RoutineDefinition, RoutineTier, require_non_blank

ROUTINE_DEFINITIONS: tuple[RoutineDefinition, ...] = (
    # --- REALTIME (4): RT-01..RT-04 ---
    RoutineDefinition(
        routine_id="RT-01",
        tier=RoutineTier.REALTIME,
        plain_title="毛利跌破底线预警",
        trigger_plain_desc="商品改价时实时检查",
        action_plain_desc="低于 28% 自动拦截并起草修正申请",
        operator_id="op.finance_ops.guardrail",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products", "ads_meta_google"),
    ),
    RoutineDefinition(
        routine_id="RT-02",
        tier=RoutineTier.REALTIME,
        plain_title="异常大单与欺诈订单识别",
        trigger_plain_desc="新订单生成时实时扫描",
        action_plain_desc="高风险单自动打标挂起人工核实",
        operator_id="op.fulfillment_returns_ops.center",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="RT-03",
        tier=RoutineTier.REALTIME,
        plain_title="爆款断货广告止损",
        trigger_plain_desc="库存低于 3 天销量时",
        action_plain_desc="自动起草暂停广告申请",
        operator_id="op.growth_inv_ops.health",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products", "ads_meta_google", "warehouse_3pl"),
    ),
    RoutineDefinition(
        routine_id="RT-04",
        tier=RoutineTier.REALTIME,
        plain_title="线上店铺主题异常变动",
        trigger_plain_desc="主题代码被修改时实时比对",
        action_plain_desc="立即发飞书告警并冻结变更",
        operator_id="op.visual_theme_ops.audit",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("shopify_orders_products",),
    ),
    # --- DAILY (9): DL-01..DL-09 ---
    RoutineDefinition(
        routine_id="DL-01",
        tier=RoutineTier.DAILY,
        plain_title="双支付通道回款与差额对账",
        trigger_plain_desc="每天 09:30 自动核对订单实收与银行入账",
        action_plain_desc="标记在途退款并定位异常差额订单",
        operator_id="op.finance_ops.guardrail",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="DL-02",
        tier=RoutineTier.DAILY,
        plain_title="广告真实净利与预算分级巡检",
        trigger_plain_desc="每天 09:00 汇总 Meta 与 Google 7 日实耗",
        action_plain_desc="低毛利组起草止损、高毛利组提示放量",
        operator_id="op.growth_inv_ops.health",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products", "ads_meta_google"),
    ),
    RoutineDefinition(
        routine_id="DL-03",
        tier=RoutineTier.DAILY,
        plain_title="5 步转化漏斗异常下滑定位",
        trigger_plain_desc="每天 09:15 对比 GA4 漏斗环比波动",
        action_plain_desc="锁定唯一主因环节并推送排查建议",
        operator_id="op.growth_inv_ops.health",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("ga4_funnel", "shopify_orders_products"),
    ),
    RoutineDefinition(
        routine_id="DL-04",
        tier=RoutineTier.DAILY,
        plain_title="海外仓 48 小时未揽收催办",
        trigger_plain_desc="每天 10:00 扫描已打单未揽收包裹",
        action_plain_desc="按海外仓汇总生成催办工单",
        operator_id="op.fulfillment_returns_ops.center",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products", "warehouse_3pl"),
    ),
    RoutineDefinition(
        routine_id="DL-05",
        tier=RoutineTier.DAILY,
        plain_title="在售商品合规词与资质体检",
        trigger_plain_desc="每天 08:30 核查标题、详情与禁用宣称",
        action_plain_desc="拦截违规词与过期豁免并送待确认",
        operator_id="op.compliance_ops.rule_gate",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="DL-06",
        tier=RoutineTier.DAILY,
        plain_title="核心爆款可售天数补货预警",
        trigger_plain_desc="每天 10:30 核对 3PL 在库与日均销量",
        action_plain_desc="低于安全线提前预警补货并保护广告",
        operator_id="op.growth_inv_ops.health",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("shopify_orders_products", "warehouse_3pl"),
    ),
    RoutineDefinition(
        routine_id="DL-07",
        tier=RoutineTier.DAILY,
        plain_title="昨日新建商品草稿与字段校验",
        trigger_plain_desc="每天 11:00 扫描新建与待审商品草稿",
        action_plain_desc="校验缺失材质、尺寸与 128KB 扩展上限",
        operator_id="op.compliance_ops.rule_gate",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="DL-08",
        tier=RoutineTier.DAILY,
        plain_title="促销叠券零元穿透防亏损巡检",
        trigger_plain_desc="每天 14:00 模拟当日生效满减与赠品叠加",
        action_plain_desc="阻断实付跌破零元或击穿 28% 毛利红线",
        operator_id="op.finance_ops.guardrail",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="DL-09",
        tier=RoutineTier.DAILY,
        plain_title="上线后到期效果复查提醒",
        trigger_plain_desc="每天 16:00 汇总 48h 与 7d 到期复查项",
        action_plain_desc="推进达标结案或生成变差补偿撤回",
        operator_id="op.diagnostics_distill.bundle_and_metrics",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products", "ga4_funnel"),
    ),
    # --- WEEKLY (7): WK-01..WK-07 ---
    RoutineDefinition(
        routine_id="WK-01",
        tier=RoutineTier.WEEKLY,
        plain_title="近 14 日差评归因与详情页改稿",
        trigger_plain_desc="每周一 09:00 聚合差评并隔离硬件缺陷",
        action_plain_desc="为买家误解聚类生成详情页防漏奶改稿草案",
        operator_id="op.voc_audit_ops.evidence",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="WK-02",
        tier=RoutineTier.WEEKLY,
        plain_title="商品属性写法重复与类目归一化",
        trigger_plain_desc="每周二 10:00 扫描配件规格与标签变体",
        action_plain_desc="生成可撤销的属性合并方案",
        operator_id="op.refine_ops.catalog_draft",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="WK-03",
        tier=RoutineTier.WEEKLY,
        plain_title="主图清晰度与边缘白底视觉巡检",
        trigger_plain_desc="每周二 14:00 抽检在售主图比例与留白",
        action_plain_desc="标记低质主图并输出替换清单",
        operator_id="op.visual_theme_ops.audit",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="WK-04",
        tier=RoutineTier.WEEKLY,
        plain_title="退货原因三分闭环周度派单",
        trigger_plain_desc="每周三 09:30 按误解、缺陷、恶意拆分退货",
        action_plain_desc="分别派发改稿、供应链与风控名单",
        operator_id="op.fulfillment_returns_ops.center",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products", "warehouse_3pl"),
    ),
    RoutineDefinition(
        routine_id="WK-05",
        tier=RoutineTier.WEEKLY,
        plain_title="母婴耗材 30-60 天复购与挽留分群",
        trigger_plain_desc="每周三 15:00 识别换阀期与连跳 2 期会员",
        action_plain_desc="过滤已断奶用户并起草召回或挽留方案",
        operator_id="op.retention_sub_ops.lifecycle",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="WK-06",
        tier=RoutineTier.WEEKLY,
        plain_title="10 竞品定价与搜索曝光周报",
        trigger_plain_desc="每周四 09:00 汇总 10 大竞品公开采集数据",
        action_plain_desc="输出价格带差距与结构化问答补全机会",
        operator_id="op.diagnostics_distill.bundle_and_metrics",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("competitor_360_crawler", "shopify_orders_products"),
    ),
    RoutineDefinition(
        routine_id="WK-07",
        tier=RoutineTier.WEEKLY,
        plain_title="弃购挽回与加购配件增销健康度",
        trigger_plain_desc="每周五 10:00 复盘邮件短信流与加购率",
        action_plain_desc="提示高潜力配件组合推荐优化",
        operator_id="op.retention_sub_ops.lifecycle",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("ga4_funnel", "shopify_orders_products"),
    ),
    # --- MONTHLY_QUARTERLY (4): MQ-01..MQ-04 ---
    RoutineDefinition(
        routine_id="MQ-01",
        tier=RoutineTier.MONTHLY_QUARTERLY,
        plain_title="滞销库龄超 90 天保本清仓核算",
        trigger_plain_desc="每月 1 日 09:00 扫描超 90 天积压库存",
        action_plain_desc="按保本底价测算清仓折扣并起草送审",
        operator_id="op.fulfillment_returns_ops.center",
        default_autonomy_level=AutonomyLevel.L2,
        required_fresh_sources=("shopify_orders_products", "warehouse_3pl"),
    ),
    RoutineDefinition(
        routine_id="MQ-02",
        tier=RoutineTier.MONTHLY_QUARTERLY,
        plain_title="全站 30 项经营指标与红线校准",
        trigger_plain_desc="每月 3 日 10:00 对账 CM1/CM2/CM3 与分母守恒",
        action_plain_desc="核验真实修好数与新发现偏差",
        operator_id="op.diagnostics_distill.bundle_and_metrics",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("shopify_orders_products", "ads_meta_google", "ga4_funnel"),
    ),
    RoutineDefinition(
        routine_id="MQ-03",
        tier=RoutineTier.MONTHLY_QUARTERLY,
        plain_title="多站点白名单到期与权限复核",
        trigger_plain_desc="每月 5 日 10:00 审计各站点临期豁免规则",
        action_plain_desc="清理过期白名单并验证跨店零串店",
        operator_id="op.compliance_ops.rule_gate",
        default_autonomy_level=AutonomyLevel.L1,
        required_fresh_sources=("shopify_orders_products",),
    ),
    RoutineDefinition(
        routine_id="MQ-04",
        tier=RoutineTier.MONTHLY_QUARTERLY,
        plain_title="季度大促前模拟下单与 301 审计",
        trigger_plain_desc="每季度首周复查主题性能与迁移跳转链",
        action_plain_desc="验证结账折扣、赠品与结构化数据全绿",
        operator_id="op.launchpad_ops.wizard",
        default_autonomy_level=AutonomyLevel.L3,
        required_fresh_sources=(
            "shopify_orders_products",
            "ga4_funnel",
            "competitor_360_crawler",
        ),
    ),
)


def _validate_registry(definitions: tuple[RoutineDefinition, ...]) -> dict[str, RoutineDefinition]:
    by_id: dict[str, RoutineDefinition] = {}
    counts: dict[RoutineTier, int] = {tier: 0 for tier in RoutineTier}
    for item in definitions:
        if item.routine_id in by_id:
            raise ValueError(f"Duplicate routine_id in registry: {item.routine_id}")
        for source_id in item.required_fresh_sources:
            if source_id not in EXTERNAL_SOURCE_SLA_MINUTES:
                raise ValueError(
                    f"Routine '{item.routine_id}' references unknown source '{source_id}'"
                )
        by_id[item.routine_id] = item
        counts[item.tier] += 1
    expected_counts = {
        RoutineTier.REALTIME: 4,
        RoutineTier.DAILY: 9,
        RoutineTier.WEEKLY: 7,
        RoutineTier.MONTHLY_QUARTERLY: 4,
    }
    if counts != expected_counts:
        raise ValueError(f"Unexpected routine tier counts: {counts}, expected {expected_counts}")
    return by_id


ROUTINE_BY_ID: dict[str, RoutineDefinition] = _validate_registry(ROUTINE_DEFINITIONS)


def list_routine_definitions(
    tier: RoutineTier | str | None = None,
) -> tuple[RoutineDefinition, ...]:
    """按可选频率分层返回常驻巡检定义列表。"""
    if tier is None:
        return ROUTINE_DEFINITIONS
    resolved_tier = tier if isinstance(tier, RoutineTier) else RoutineTier(str(tier).strip().upper())
    return tuple(item for item in ROUTINE_DEFINITIONS if item.tier == resolved_tier)


def get_routine_definition(routine_id: str) -> RoutineDefinition:
    """按 routine_id 获取巡检定义，不存在则抛出 KeyError。"""
    cleaned = require_non_blank(routine_id, "routine_id").upper()
    if cleaned not in ROUTINE_BY_ID:
        raise KeyError(f"Unknown routine_id: '{cleaned}'")
    return ROUTINE_BY_ID[cleaned]


__all__ = [
    "ROUTINE_BY_ID",
    "ROUTINE_DEFINITIONS",
    "get_routine_definition",
    "list_routine_definitions",
]
