import type {
  AutonomyPreference,
  BusinessModel,
  OnboardingActivationPlan,
  OnboardingModuleRecommendation,
  OnboardingProfileInput,
  RoutineActivationDecision,
  StoreIsolationContext,
  StoreStage,
} from "@/lib/types";
import { ControlPlaneHttpError } from "./httpError";
import { resolvePackForContext } from "./packLoader";

interface RoutineMeta {
  routine_id: string;
  tier: "REALTIME" | "DAILY" | "WEEKLY" | "MONTHLY_QUARTERLY";
  plain_title: string;
}

const ROUTINE_CATALOG: RoutineMeta[] = [
  { routine_id: "RT-01", tier: "REALTIME", plain_title: "毛利跌破底线预警" },
  { routine_id: "RT-02", tier: "REALTIME", plain_title: "异常大单与欺诈订单识别" },
  { routine_id: "RT-03", tier: "REALTIME", plain_title: "爆款断货广告止损" },
  { routine_id: "RT-04", tier: "REALTIME", plain_title: "线上店铺主题异常变动" },
  { routine_id: "DL-01", tier: "DAILY", plain_title: "双支付通道回款与差额对账" },
  { routine_id: "DL-02", tier: "DAILY", plain_title: "广告真实净利与预算分级巡检" },
  { routine_id: "DL-03", tier: "DAILY", plain_title: "5 步转化漏斗异常下滑定位" },
  { routine_id: "DL-04", tier: "DAILY", plain_title: "海外仓 48 小时未揽收催办" },
  { routine_id: "DL-05", tier: "DAILY", plain_title: "在售商品合规词与资质体检" },
  { routine_id: "DL-06", tier: "DAILY", plain_title: "核心爆款可售天数补货预警" },
  { routine_id: "DL-07", tier: "DAILY", plain_title: "昨日新建商品草稿与字段校验" },
  { routine_id: "DL-08", tier: "DAILY", plain_title: "促销叠券零元穿透防亏损巡检" },
  { routine_id: "DL-09", tier: "DAILY", plain_title: "上线后到期效果复查提醒" },
  { routine_id: "WK-01", tier: "WEEKLY", plain_title: "近 14 日差评归因与详情页改稿" },
  { routine_id: "WK-02", tier: "WEEKLY", plain_title: "商品属性写法重复与类目归一化" },
  { routine_id: "WK-03", tier: "WEEKLY", plain_title: "主图清晰度与边缘白底视觉巡检" },
  { routine_id: "WK-04", tier: "WEEKLY", plain_title: "退货原因三分闭环周度派单" },
  { routine_id: "WK-05", tier: "WEEKLY", plain_title: "周期耗材复购与订阅流失挽留分群" },
  { routine_id: "WK-06", tier: "WEEKLY", plain_title: "10 竞品定价与搜索曝光周报" },
  { routine_id: "WK-07", tier: "WEEKLY", plain_title: "弃购挽回与加购配件增销健康度" },
  { routine_id: "MQ-01", tier: "MONTHLY_QUARTERLY", plain_title: "滞销库龄超 90 天保本清仓核算" },
  { routine_id: "MQ-02", tier: "MONTHLY_QUARTERLY", plain_title: "全站 30 项经营指标与红线校准" },
  { routine_id: "MQ-03", tier: "MONTHLY_QUARTERLY", plain_title: "多站点白名单到期与权限复核" },
  { routine_id: "MQ-04", tier: "MONTHLY_QUARTERLY", plain_title: "季度大促前模拟下单与 301 审计" },
];

const VALID_STAGES = new Set<StoreStage>([
  "LAUNCHING_0_TO_1",
  "GROWING_SINGLE_STORE",
  "MULTI_MARKET_SCALE",
]);

const VALID_MODELS = new Set<BusinessModel>([
  "CONSUMABLE_REPEAT",
  "SEASONAL_CATALOG",
  "HIGH_TICKET_DURABLE",
]);

const VALID_AUTONOMY = new Set<AutonomyPreference>([
  "OBSERVE_ONLY",
  "HUMAN_APPROVAL_FIRST",
  "GUARDRAILED_L3",
]);

const STAGE_LABELS: Record<StoreStage, string> = {
  LAUNCHING_0_TO_1: "0→1 新店冷启动",
  GROWING_SINGLE_STORE: "单站成长期",
  MULTI_MARKET_SCALE: "多站点规模化运营",
};

const MODEL_LABELS: Record<BusinessModel, string> = {
  CONSUMABLE_REPEAT: "主品+耗材周期复购",
  SEASONAL_CATALOG: "高频上新/尺码服饰",
  HIGH_TICKET_DURABLE: "高客单耐用品",
};

const AUTONOMY_LABELS: Record<AutonomyPreference, string> = {
  OBSERVE_ONLY: "仅巡检观察（不自动改动）",
  HUMAN_APPROVAL_FIRST: "人工审批优先（高敏改动先确认）",
  GUARDRAILED_L3: "护栏内轻度自动执行（仅低风险标记与断链清理）",
};

const LAUNCHING_BASE = [
  "RT-01",
  "RT-02",
  "RT-04",
  "DL-05",
  "DL-07",
  "DL-08",
  "WK-03",
  "MQ-04",
];

const GROWING_BASE = [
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
];

export function parseOnboardingProfileInput(
  raw: Record<string, unknown>,
): OnboardingProfileInput {
  const stage = typeof raw.store_stage === "string" ? raw.store_stage.trim() : "";
  const model = typeof raw.business_model === "string" ? raw.business_model.trim() : "";
  const autonomy =
    typeof raw.autonomy_preference === "string" ? raw.autonomy_preference.trim() : "";

  if (!stage || !VALID_STAGES.has(stage as StoreStage)) {
    throw new ControlPlaneHttpError(
      400,
      "缺少有效的 store_stage（支持 LAUNCHING_0_TO_1 / GROWING_SINGLE_STORE / MULTI_MARKET_SCALE）",
    );
  }
  if (!model || !VALID_MODELS.has(model as BusinessModel)) {
    throw new ControlPlaneHttpError(
      400,
      "缺少有效的 business_model（支持 CONSUMABLE_REPEAT / SEASONAL_CATALOG / HIGH_TICKET_DURABLE）",
    );
  }
  if (!autonomy || !VALID_AUTONOMY.has(autonomy as AutonomyPreference)) {
    throw new ControlPlaneHttpError(
      400,
      "缺少有效的 autonomy_preference（支持 OBSERVE_ONLY / HUMAN_APPROVAL_FIRST / GUARDRAILED_L3）",
    );
  }

  return {
    store_stage: stage as StoreStage,
    business_model: model as BusinessModel,
    autonomy_preference: autonomy as AutonomyPreference,
    tenant_id: typeof raw.tenant_id === "string" && raw.tenant_id.trim() ? raw.tenant_id.trim() : undefined,
    store_id: typeof raw.store_id === "string" && raw.store_id.trim() ? raw.store_id.trim() : undefined,
    brand_id: typeof raw.brand_id === "string" && raw.brand_id.trim() ? raw.brand_id.trim() : undefined,
  };
}

function selectEnabledRoutineSet(stage: StoreStage, model: BusinessModel): Set<string> {
  if (stage === "MULTI_MARKET_SCALE") {
    return new Set(ROUTINE_CATALOG.map((r) => r.routine_id));
  }
  if (stage === "LAUNCHING_0_TO_1") {
    const out = new Set(LAUNCHING_BASE);
    if (model === "CONSUMABLE_REPEAT") out.add("WK-07");
    else if (model === "SEASONAL_CATALOG") out.add("WK-02");
    else out.add("DL-01");
    return out;
  }
  const out = new Set(GROWING_BASE);
  if (model === "CONSUMABLE_REPEAT") {
    out.add("WK-05");
    out.add("WK-07");
  } else if (model === "SEASONAL_CATALOG") {
    out.add("WK-02");
    out.add("WK-07");
    out.add("MQ-01");
  } else {
    out.add("WK-06");
    out.add("MQ-02");
  }
  return out;
}

function buildPriorityModules(
  stage: StoreStage,
  model: BusinessModel,
  floorText: string,
): OnboardingModuleRecommendation[] {
  if (stage === "LAUNCHING_0_TO_1") {
    return [
      {
        route: "/launchpad",
        title: "开站准备",
        priority_rank: 1,
        reason_plain: `先完成 6 步开站验收与模拟下单压测，锁定 ${floorText}% 净利红线`,
      },
      {
        route: "/catalog",
        title: "商品管理",
        priority_rank: 2,
        reason_plain: "首发商品逐条过资质、参数溯源与主图体检，仅生成安全草稿",
      },
      {
        route: "/approvals",
        title: "待我确认",
        priority_rank: 3,
        reason_plain: "所有改价、合规改稿与上线前变更统一在此人工把关并留痕",
      },
    ];
  }
  if (stage === "GROWING_SINGLE_STORE") {
    const thirdReason =
      model === "CONSUMABLE_REPEAT"
        ? "开启耗材换新与订阅流失挽留，把首单流量沉淀为高毛利复购"
        : model === "SEASONAL_CATALOG"
          ? "加速高频上新尺码归并与滞销清仓核算，减少库存沉淀"
          : "持续追踪高客单竞品价格带与差评归因，稳步放大高净利投放";
    return [
      {
        route: "/cockpit",
        title: "经营概览",
        priority_rank: 1,
        reason_plain: `每日盯盘净销售额与 ${floorText}% 真实净利底线，第一时间拦截异常`,
      },
      {
        route: "/approvals",
        title: "待我确认",
        priority_rank: 2,
        reason_plain: "集中审批叠券止损、详情页改稿与属性合并方案，支持一键撤回",
      },
      {
        route: "/growth",
        title: "广告与评价",
        priority_rank: 3,
        reason_plain: thirdReason,
      },
    ];
  }
  return [
    {
      route: "/cockpit",
      title: "经营概览",
      priority_rank: 1,
      reason_plain: `统筹多站点币种营收与 ${floorText}% 利润红线，跨站数据物理隔离`,
    },
    {
      route: "/routines",
      title: "自动巡检",
      priority_rank: 2,
      reason_plain: "24 项实时/每日/每周/月度巡检全量运转，叠加 48h/7d 上线后效果复查",
    },
    {
      route: "/governance",
      title: "安全与规则",
      priority_rank: 3,
      reason_plain: "统一管理多国合规依据、限期白名单与防误改护栏",
    },
  ];
}

function reasonForRoutine(
  routineId: string,
  enabled: boolean,
  stage: StoreStage,
  model: BusinessModel,
  floorText: string,
): string {
  if (enabled) {
    if (routineId === "RT-01" || routineId === "DL-08") {
      return `守住 ${floorText}% 广告后真实净利底线，防止改价或叠券亏损`;
    }
    if (routineId === "DL-05" || routineId === "DL-07" || routineId === "WK-03") {
      return "保障在售与待审商品的合规词、资质证明、字段完整与主图达标";
    }
    if (routineId === "MQ-04") {
      return "开站与大促前自动验证结账路径、赠品规则与跳转链，避免故障上线";
    }
    if (routineId === "WK-05") {
      return `匹配「${MODEL_LABELS[model]}」模式，按耗材周期自动圈选复购与防流失人群`;
    }
    if (stage === "MULTI_MARKET_SCALE") {
      return "多站点规模化阶段全量开启，统一守护多币种利润、多国合规与跨店零串店";
    }
    return `「${STAGE_LABELS[stage]}」核心必开巡检，及时发现经营波动并推送处理建议`;
  }
  if (routineId === "MQ-01") return "当前阶段暂无超 90 天滞销积压库存，暂不开启滞销清仓核算";
  if (routineId === "MQ-02") return "当前阶段优先稳住转化与合规，待规模扩大后再启月度校准";
  if (routineId === "MQ-03") return "尚未进入多站点并行运营，暂停跨站点白名单与多国权限复核";
  return `「${STAGE_LABELS[stage]}」阶段保持聚焦，暂缓非核心例程以减少告警干扰`;
}

export function computeOnboardingPlanLocal(
  profile: OnboardingProfileInput,
  ctx: StoreIsolationContext,
): OnboardingActivationPlan {
  const { brand, cm3FloorPct } = resolvePackForContext(ctx);
  const floorText = cm3FloorPct.toFixed(1);
  const enabledSet = selectEnabledRoutineSet(profile.store_stage, profile.business_model);
  const enabledIds: string[] = [];
  const pausedIds: string[] = [];
  const decisions: RoutineActivationDecision[] = [];

  for (const item of ROUTINE_CATALOG) {
    const enabled = enabledSet.has(item.routine_id);
    if (enabled) enabledIds.push(item.routine_id);
    else pausedIds.push(item.routine_id);
    decisions.push({
      routine_id: item.routine_id,
      tier: item.tier,
      plain_title: item.plain_title,
      enabled,
      reason_plain: reasonForRoutine(
        item.routine_id,
        enabled,
        profile.store_stage,
        profile.business_model,
        floorText,
      ),
    });
  }

  const allowedL3 =
    profile.autonomy_preference === "GUARDRAILED_L3"
      ? ["ORDER_RISK_TAG", "LINK_HYGIENE"]
      : [];
  const ceiling: "L1" | "L2" | "L3" =
    profile.autonomy_preference === "OBSERVE_ONLY"
      ? "L1"
      : profile.autonomy_preference === "HUMAN_APPROVAL_FIRST"
        ? "L2"
        : "L3";

  const stageLabel = STAGE_LABELS[profile.store_stage];
  const modelLabel = MODEL_LABELS[profile.business_model];
  const autonomyLabel = AUTONOMY_LABELS[profile.autonomy_preference];
  const l3Plain =
    allowedL3.length > 0
      ? "仅放行高危订单打标与失效链接清理两项低风险自动动作，其余修改必须人工确认"
      : "已关闭所有自动执行动作，所有改动均先巡检或进入待我确认";

  return {
    store_stage: profile.store_stage,
    business_model: profile.business_model,
    autonomy_preference: profile.autonomy_preference,
    stage_label: stageLabel,
    business_model_label: modelLabel,
    autonomy_label: autonomyLabel,
    brand_id: brand.brand_id,
    vertical_id: brand.vertical_id,
    cm3_floor: brand.cm3_floor,
    cm3_floor_pct: cm3FloorPct,
    total_routine_count: ROUTINE_CATALOG.length,
    enabled_routine_count: enabledIds.length,
    paused_routine_count: pausedIds.length,
    enabled_routine_ids: enabledIds,
    paused_routine_ids: pausedIds,
    allowed_l3_actions: allowedL3,
    recommended_autonomy_ceiling: ceiling,
    priority_modules: buildPriorityModules(
      profile.store_stage,
      profile.business_model,
      floorText,
    ),
    routine_decisions: decisions,
    headline_plain: `已为「${stageLabel} · ${modelLabel}」推荐开启 ${enabledIds.length} / ${ROUTINE_CATALOG.length} 项自动巡检`,
    summary_plain: `当前净利红线锁定 ${floorText}%，暂停 ${pausedIds.length} 项非当前阶段例程；${l3Plain}。`,
  };
}
