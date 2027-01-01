import type {
  AbnormalOrderItem,
  AddExceptionRequest,
  AddExceptionResponse,
  CatalogStrategyMediaPayload,
  ClearanceProposeResponse,
  DataSourceFreshnessItem,
  FinancePeriod,
  FinanceReconciliationPayload,
  FulfillmentOverviewPayload,
  GovernanceOverviewPayload,
  LaunchpadCompleteResponse,
  LaunchpadE2EResult,
  LaunchpadMode,
  LaunchpadRunE2EResponse,
  LaunchpadStatePayload,
  MarketCode,
  OnboardingActivationPlan,
  OnboardingApplyResponse,
  OrderActionRequest,
  OrderActionResponse,
  PostLaunchTrackItem,
  ProposalRecord,
  RetentionActionRequest,
  RetentionActionResponse,
  RetentionCohortItem,
  RetentionFlowItem,
  RetentionOverviewPayload,
  ReturnLoopBucket,
  ReturnRouteResponse,
  ReverifyTickResponse,
  RoutineDryRunResponse,
  RoutineItem,
  RoutinesOverviewPayload,
  RoutineToggleResponse,
  SopSearchResponse,
  StoreIsolationContext,
  StoresListResponse,
  StoreSummary,
  StrategyMediaImageSlot,
  StrategyMediaPackageDraftRequest,
  StrategyMediaPackageDraftResponse,
  StrategyMediaShortVideo,
  SyncSourcesResponse,
  WhitelistExceptionItem,
} from "@/lib/types";
import {
  addProposalToStore,
  generateProposalId,
  getPendingCountsForStore,
} from "./controlPlaneStore";
import { ControlPlaneHttpError } from "./httpError";
import {
  findBrandByTenant,
  resolvePackForContext,
  toStoreSummary,
} from "./packLoader";
import {
  computeExactStrategyPricingMatrix,
  computeExactValleyAnalysis,
  getBrandStrategyFixture,
  resolveStrategyCurrencyForContext,
  roundHalfUpNumber,
} from "./strategyMediaCalc";
import {
  buildFinanceWaterfallForPack,
  createSeedComplianceRulesForPack,
  createSeedExceptionsForPack,
  createSeedFreshnessSources,
  createSeedFulfillmentItemsForPack,
  createSeedLaunchpadChecklistForPack,
  createSeedLaunchpadSafetyForPack,
  createSeedPostLaunchItemsForPack,
  createSeedRetentionCohortsForPack,
  createSeedRetentionFlowsForPack,
  createSeedReturnBucketsForPack,
  createSeedRoutinesForPack,
  createSeedSopLibraryForPack,
  normalizeStoreId,
  toStoreContext,
} from "./wave4SeedData";

interface LaunchpadScopeState {
  mode: LaunchpadMode;
  storeStatus: "PROVISIONING" | "ACTIVE";
  step5Result: LaunchpadE2EResult | null;
}

interface RoutinesScopeState {
  routines: RoutineItem[];
  postLaunchItems: PostLaunchTrackItem[];
  interceptedToday: number;
  allowedL3Actions: string[];
}

interface FulfillmentScopeState {
  items: AbnormalOrderItem[];
  returnBuckets: ReturnLoopBucket[];
}

interface RetentionScopeState {
  cohorts: RetentionCohortItem[];
  flows: RetentionFlowItem[];
}

interface GovernanceScopeState {
  exceptions: WhitelistExceptionItem[];
  sources: DataSourceFreshnessItem[];
  exceptionSeq: number;
}

interface Wave4StoreState {
  activatedStores: Set<string>;
  launchpadByScope: Map<string, LaunchpadScopeState>;
  routinesByScope: Map<string, RoutinesScopeState>;
  fulfillmentByScope: Map<string, FulfillmentScopeState>;
  retentionByScope: Map<string, RetentionScopeState>;
  governanceByScope: Map<string, GovernanceScopeState>;
}

const GLOBAL_WAVE4_KEY = "__abiShopifyWave4StoreV8";

type GlobalWithWave4 = typeof globalThis & {
  [GLOBAL_WAVE4_KEY]?: Wave4StoreState;
};

type Obj = Record<string, unknown>;

function asObj(v: unknown): Obj {
  return v !== null && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
}

function asStr(v: unknown, fb = ""): string {
  return typeof v === "string" ? v : fb;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function getWave4State(): Wave4StoreState {
  const g = globalThis as GlobalWithWave4;
  if (!g[GLOBAL_WAVE4_KEY]) {
    g[GLOBAL_WAVE4_KEY] = {
      activatedStores: new Set<string>(),
      launchpadByScope: new Map(),
      routinesByScope: new Map(),
      fulfillmentByScope: new Map(),
      retentionByScope: new Map(),
      governanceByScope: new Map(),
    };
  }
  return g[GLOBAL_WAVE4_KEY];
}

function scopeKey(ctx: StoreIsolationContext): string {
  return `${ctx.tenant_id}::${normalizeStoreId(ctx.store_id, ctx.tenant_id)}`;
}

function ensureCtx(ctx: StoreIsolationContext): StoreIsolationContext {
  const normalizedId = normalizeStoreId(ctx.store_id, ctx.tenant_id);
  return toStoreContext(normalizedId, {
    tenant_id: ctx.tenant_id,
    brand_id: ctx.brand_id,
  });
}

function marketOf(ctx: StoreIsolationContext): Exclude<MarketCode, "ALL"> {
  const m = resolvePackForContext(ctx).store.market_code.toUpperCase();
  if (m === "EU" || m === "UK" || m === "CA" || m === "DE" || m === "FR" || m === "IT" || m === "ES" || m === "SE") {
    return m;
  }
  return "US";
}

function brandStoresForContext(ctx: StoreIsolationContext): StoreSummary[] {
  const state = getWave4State();
  const brand = findBrandByTenant(ctx.tenant_id);
  if (!brand) {
    return [];
  }
  return brand.stores.map((st) => {
    const summary = toStoreSummary(brand, st);
    if (state.activatedStores.has(`${brand.tenant_id}::${st.store_id}`)) {
      return { ...summary, status_code: "ACTIVE", status_label: "运行中" };
    }
    return summary;
  });
}

function makeSimpleProposal(
  ctx: StoreIsolationContext,
  opts: {
    prefix: string;
    skuCode: string;
    title: string;
    summary: string;
    categoryLabel: string;
    impactLabel: string;
    impactUsd: number;
    beforeText: string;
    afterText: string;
    urgent?: boolean;
  },
): ProposalRecord {
  const { vertical, cm3FloorPct } = resolvePackForContext(ctx);
  const floorText = cm3FloorPct.toFixed(1);
  const now = new Date();
  const nowIso = now.toISOString();
  const hh = String(now.getUTCHours()).padStart(2, "0");
  const mm = String(now.getUTCMinutes()).padStart(2, "0");
  const proposalId = generateProposalId(opts.prefix);

  return {
    proposal_id: proposalId,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    entity_gid: `gid://shopify/Product/${opts.skuCode}`,
    sku_code: opts.skuCode,
    market: marketOf(ctx),
    title: opts.title,
    plain_title: opts.title,
    summary: opts.summary,
    plain_summary: opts.summary,
    plain_category_label: opts.categoryLabel,
    plain_impact_label: opts.impactLabel,
    plain_time_label: `${hh}:${mm}`,
    is_urgent_ad_stop: Boolean(opts.urgent),
    plain_exception_note: null,
    plain_comparisons: [
      {
        label: opts.categoryLabel,
        before_text: opts.beforeText,
        after_text: opts.afterText,
      },
    ],
    checkout_check_steps: [
      { title: "同款不同规格分开两行", passed: true, detail: "加购拆分规则正常。" },
      { title: "自动折扣金额核算准确", passed: true, detail: `价格与 ${floorText}% 利润底线核对一致。` },
      { title: "0 元赠品安全不倒贴", passed: true, detail: "赠品随单规则安全。" },
      { title: "详情页与购物车 0 报错", passed: true, detail: "模拟结账全程 0 报错。" },
    ],
    operator_family: "growth_inv_ops",
    autonomy_level: "L2",
    status: "WAITING_APPROVAL",
    affected_sku_count: 1,
    waitpoint_timeout_label: "06:00:00",
    waitpoint_expires_at: new Date(now.getTime() + 6 * 3600 * 1000).toISOString(),
    exception_rule_ref: null,
    exception_banner_text: null,
    dry_run_diff: {
      change: { before: opts.beforeText, after: opts.afterText },
    },
    diff_entries: [
      { field: opts.categoryLabel, label: opts.categoryLabel, before: opts.beforeText, after: opts.afterText },
    ],
    gate_results: [
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: `${vertical.short_label}规范校验通过` },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: `高于 ${floorText}% 安全底线` },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "范围可控，支持撤回" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "模拟结账零报错" },
    ],
    evidences: [
      { evidence_id: `EV-${proposalId}`, grade: "E", source: "系统巡检", summary: opts.summary },
    ],
    cm3_impact: {
      before_cm3_pct: cm3FloorPct + 0.4,
      after_cm3_pct: cm3FloorPct + 0.8,
      guardrail_floor_pct: cm3FloorPct,
      delta_pp: 0.4,
      estimated_revenue_impact_usd: opts.impactUsd,
      note: "确认上线后自动跟踪 7 天效果，支持一键撤回。",
    },
    before_snapshot: { sku: opts.skuCode, state: "before" },
    after_snapshot: { sku: opts.skuCode, state: "after" },
    committed_mutation_id: null,
    pre_commit_mutation_id: null,
    before_state_hash: null,
    after_state_hash: null,
    delay_reverify_waitpoint_id: null,
    delay_reverify_expires_at: null,
    review_notes: [],
    created_at: nowIso,
    updated_at: nowIso,
  };
}

/* ---------- Stores ---------- */

export function listStores(ctx: StoreIsolationContext): StoresListResponse {
  const normalized = ensureCtx(ctx);
  return {
    active_store_id: normalized.store_id,
    stores: clone(brandStoresForContext(normalized)),
  };
}

/* ---------- Screen 12: Finance Reconciliation ---------- */

export function getFinanceReconciliation(
  period: FinancePeriod,
  ctx: StoreIsolationContext,
): FinanceReconciliationPayload {
  const normalized = ensureCtx(ctx);
  const validPeriod: FinancePeriod = period === "7d" || period === "month" ? period : "today";
  const { store } = resolvePackForContext(normalized);
  const built = buildFinanceWaterfallForPack(validPeriod, normalized);
  return {
    context: normalized,
    period: validPeriod,
    period_label: built.periodLabel,
    synced_at_label: "09:30 自动核对",
    currency_symbol: store.currency_symbol,
    above_floor: built.aboveFloor,
    floor_badge_label: built.floorBadge,
    waterfall_rows: built.rows,
    payment_channels: built.channels,
    discrepancy_orders: built.discrepancies,
    reconcile_summary_text: built.summaryText,
    promo_checks: built.promoChecks,
  };
}

/* ---------- Screen 13: Launchpad ---------- */

function getLaunchpadScope(ctx: StoreIsolationContext): LaunchpadScopeState {
  const state = getWave4State();
  const key = scopeKey(ctx);
  let lp = state.launchpadByScope.get(key);
  if (!lp) {
    const { store } = resolvePackForContext(ctx);
    lp = {
      mode: "migration",
      storeStatus: store.store_status.toUpperCase() === "ACTIVE" ? "ACTIVE" : "PROVISIONING",
      step5Result: null,
    };
    state.launchpadByScope.set(key, lp);
  }
  return lp;
}

export function getLaunchpadState(ctx: StoreIsolationContext): LaunchpadStatePayload {
  const normalized = ensureCtx(ctx);
  const lp = getLaunchpadScope(normalized);
  const step5Done = Boolean(lp.step5Result?.passed);
  const step6Done = lp.storeStatus === "ACTIVE" && step5Done;
  const completedSteps = step6Done ? 6 : step5Done ? 5 : 3;

  return {
    context: normalized,
    mode: lp.mode,
    store_status: lp.storeStatus,
    store_status_label: lp.storeStatus === "ACTIVE" ? "正式营业" : "筹备中",
    completed_steps: completedSteps,
    total_steps: 6,
    steps: [
      { step_number: 1, title: "画像与定位", status: "DONE", status_label: "已通过" },
      { step_number: 2, title: "主题与合规页", status: "DONE", status_label: "已通过" },
      { step_number: 3, title: "支付与税费", status: "DONE", status_label: "已通过" },
      { step_number: 4, title: "首批商品上架", status: step5Done ? "DONE" : "ACTIVE", status_label: step5Done ? "已通过" : "进行中" },
      { step_number: 5, title: "模拟下单压测", status: step5Done ? "DONE" : "ACTIVE", status_label: step5Done ? "压测通过" : "待压测" },
      { step_number: 6, title: "正式开站移交", status: step6Done ? "DONE" : step5Done ? "ACTIVE" : "LOCKED", status_label: step6Done ? "已移交" : step5Done ? "可移交" : "未解锁" },
    ],
    step4_checklist: createSeedLaunchpadChecklistForPack(normalized),
    redirect_rule_count: 142,
    redirect_check_summary: "老站迁移模式校验：已导入 142 条旧链接 301 重定向规则，防止老客搜索流量流失",
    redirect_all_valid: true,
    safety_checks: createSeedLaunchpadSafetyForPack(normalized),
    step5_e2e_result: lp.step5Result ? clone(lp.step5Result) : null,
    step6_unlocked: step5Done,
  };
}

export function setLaunchpadMode(
  mode: LaunchpadMode,
  ctx: StoreIsolationContext,
): LaunchpadStatePayload {
  const normalized = ensureCtx(ctx);
  if (mode !== "new_store" && mode !== "migration") {
    throw new ControlPlaneHttpError(400, "开站模式仅支持 new_store 或 migration");
  }
  const lp = getLaunchpadScope(normalized);
  lp.mode = mode;
  return getLaunchpadState(normalized);
}

export function runLaunchpadStep5E2E(ctx: StoreIsolationContext): LaunchpadRunE2EResponse {
  const normalized = ensureCtx(ctx);
  const lp = getLaunchpadScope(normalized);
  const { brand, store, cm3FloorPct } = resolvePackForContext(normalized);
  const lpRoot = asObj(brand.demo_fixtures.launchpad);
  const byStore = asObj(lpRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.launchpad_default_store_id]);
  const lineA = asStr(asObj(sf.e2e_cart_line_a).variant_label, "规格 A");
  const lineB = asStr(asObj(sf.e2e_cart_line_b).variant_label, "规格 B");
  const giftSku = asStr(sf.e2e_gift_sku, "GIFT");
  const now = new Date();
  const timeLabel = `${String(now.getUTCHours()).padStart(2, "0")}:${String(now.getUTCMinutes()).padStart(2, "0")}`;

  const result: LaunchpadE2EResult = {
    passed: true,
    ran_at: timeLabel,
    summary: `${normalized.display_name} 模拟下单压测全部通过，已解锁第 6 步正式开站移交。`,
    steps: [
      {
        title: "同款不同规格自动分两行",
        passed: true,
        detail: `同时加购 ${lineA} 与 ${lineB}，购物车独立分两行、属性互不覆盖。`,
      },
      {
        title: "满减折扣与 0 元赠品实付准确",
        passed: true,
        detail: `实测满减后误差 0.00，赠品 ${giftSku} 未拉穿订单总价且守住 ${cm3FloorPct.toFixed(1)}% 净利底线。`,
      },
      {
        title: "桌面端与手机端结账全程零报错",
        passed: true,
        detail: "首屏加载流畅，加购与支付流程 0 报错。",
      },
      {
        title: "旧链接 301 重定向与税费核验通过",
        passed: true,
        detail:
          lp.mode === "migration"
            ? "142 条旧链接 301 规则无死链与循环。"
            : `新站链接结构与 ${store.currency_code} 税率口径匹配。`,
      },
    ],
  };
  lp.step5Result = result;
  return {
    passed: true,
    result: clone(result),
    state: getLaunchpadState(normalized),
  };
}

export function completeLaunchpad(ctx: StoreIsolationContext): LaunchpadCompleteResponse {
  const normalized = ensureCtx(ctx);
  const lp = getLaunchpadScope(normalized);
  if (!lp.step5Result?.passed) {
    throw new ControlPlaneHttpError(
      409,
      "尚未通过第 5 步模拟下单压测，第 6 步正式开站移交暂未解锁。",
    );
  }
  lp.storeStatus = "ACTIVE";
  const state = getWave4State();
  state.activatedStores.add(scopeKey(normalized));
  return {
    unlocked: true,
    store_status: "ACTIVE",
    message: `${normalized.display_name} 已正式开站移交，24 项日常巡检已自动启用。`,
    state: getLaunchpadState(normalized),
  };
}

/* ---------- Screen 05: Routines & Reverify + m00 Onboarding Apply ---------- */

function getRoutinesScope(ctx: StoreIsolationContext): RoutinesScopeState {
  const state = getWave4State();
  const key = scopeKey(ctx);
  let rs = state.routinesByScope.get(key);
  if (!rs) {
    rs = {
      routines: createSeedRoutinesForPack(ctx),
      postLaunchItems: createSeedPostLaunchItemsForPack(ctx),
      interceptedToday: 2,
      allowedL3Actions: [],
    };
    state.routinesByScope.set(key, rs);
  }
  return rs;
}

export function applyOnboardingPlanToScope(
  plan: OnboardingActivationPlan,
  ctx: StoreIsolationContext,
): OnboardingApplyResponse {
  const normalized = ensureCtx(ctx);
  const rs = getRoutinesScope(normalized);
  const enabledSet = new Set(plan.enabled_routine_ids);
  for (const item of rs.routines) {
    item.enabled = enabledSet.has(item.routine_id);
  }
  rs.allowedL3Actions = [...plan.allowed_l3_actions];
  const { brand } = resolvePackForContext(normalized);
  return {
    applied: true,
    tenant_id: normalized.tenant_id,
    store_id: normalized.store_id,
    brand_id: brand.brand_id,
    enabled_routine_count: plan.enabled_routine_count,
    paused_routine_count: plan.paused_routine_count,
    enabled_routine_ids: [...plan.enabled_routine_ids],
    paused_routine_ids: [...plan.paused_routine_ids],
    allowed_l3_actions: [...plan.allowed_l3_actions],
    plan: clone(plan),
    message: `已为 ${normalized.display_name} 应用画像方案：开启 ${plan.enabled_routine_count} 项、暂停 ${plan.paused_routine_count} 项巡检，红线锁定 ${plan.cm3_floor_pct.toFixed(1)}%。`,
  };
}

export function getRoutinesOverview(ctx: StoreIsolationContext): RoutinesOverviewPayload {
  const normalized = ensureCtx(ctx);
  const rs = getRoutinesScope(normalized);
  const counts = getPendingCountsForStore(normalized);
  return {
    context: normalized,
    total_count: rs.routines.length,
    enabled_count: rs.routines.filter((r) => r.enabled).length,
    realtime_count: rs.routines.filter((r) => r.tier === "REALTIME").length,
    daily_count: rs.routines.filter((r) => r.tier === "DAILY").length,
    weekly_count: rs.routines.filter((r) => r.tier === "WEEKLY").length,
    monthly_count: rs.routines.filter((r) => r.tier === "MONTHLY").length,
    intercepted_today_count: rs.interceptedToday,
    post_launch_count: rs.postLaunchItems.length,
    routines: clone(rs.routines),
    post_launch_items: clone(rs.postLaunchItems),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function toggleRoutineState(
  routineId: string,
  enabled: boolean | undefined,
  ctx: StoreIsolationContext,
): RoutineToggleResponse {
  const normalized = ensureCtx(ctx);
  const rs = getRoutinesScope(normalized);
  const item = rs.routines.find((r) => r.routine_id === routineId);
  if (!item) {
    throw new ControlPlaneHttpError(404, `未找到巡检项 ${routineId}`);
  }
  item.enabled = typeof enabled === "boolean" ? enabled : !item.enabled;
  return {
    routine: clone(item),
    overview: getRoutinesOverview(normalized),
  };
}

export function dryRunRoutine(
  routineId: string,
  ctx: StoreIsolationContext,
): RoutineDryRunResponse {
  const normalized = ensureCtx(ctx);
  const rs = getRoutinesScope(normalized);
  const { brand, store, cm3FloorPct } = resolvePackForContext(normalized);
  const heroSku = getBrandStrategyFixture(brand).hero_sku;
  const item = rs.routines.find((r) => r.routine_id === routineId);
  if (!item) {
    throw new ControlPlaneHttpError(404, `未找到巡检项 ${routineId}`);
  }
  item.last_run_label = "刚刚试跑";

  let proposalId: string | null = null;
  let status: RoutineDryRunResponse["status"] = "ALL_CLEAR";
  let summary = `${item.title} 试跑完成，当前未发现新的风险异常。`;
  let detail = "全部检查条件在安全阈值内，无需人工审批。";

  if (item.routine_id === "RT-01" || item.routine_id === "RT-03" || item.routine_id === "DL-03") {
    const sym = store.currency_symbol;
    const floorText = cm3FloorPct.toFixed(1);
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RTN",
      skuCode: heroSku,
      title: `巡检拦截：${item.title}`,
      summary: `${item.trigger_desc}触发阈值，已生成待确认保护方案。`,
      categoryLabel: item.routine_id === "RT-03" ? "紧急广告止损" : "自动巡检建议",
      impactLabel: `预估保护毛利 ${sym}1,840`,
      impactUsd: 1840,
      beforeText: `存在低于 ${floorText}% 毛利或断货广告浪费风险`,
      afterText: "自动暂停或拦截高风险动作，补货/调价后恢复",
      urgent: item.routine_id === "RT-03",
    });
    addProposalToStore(normalized, prop);
    proposalId = prop.proposal_id;
    rs.interceptedToday += 1;
    item.last_result_label = `已生成提案 ${proposalId}`;
    status = "PROPOSAL_READY";
    summary = `${item.title} 试跑发现 1 项风险，已推送至「待我确认」。`;
    detail = `已创建方案 ${proposalId}，确认后生效并支持 7 天内一键撤回。`;
  } else {
    item.last_result_label = "试跑通过 · 无异常";
  }

  const counts = getPendingCountsForStore(normalized);
  return {
    routine_id: item.routine_id,
    status,
    summary,
    detail,
    proposal_id: proposalId,
    pending_count: counts.total,
    pending_l2_count: counts.l2,
    overview: getRoutinesOverview(normalized),
  };
}

export function tickDueReverifyItems(ctx: StoreIsolationContext): ReverifyTickResponse {
  const normalized = ensureCtx(ctx);
  const rs = getRoutinesScope(normalized);
  let processed = 0;
  let settled = 0;

  for (const item of rs.postLaunchItems) {
    if (item.due_now && item.status !== "VERIFIED_DONE") {
      processed += 1;
      item.due_now = false;
      item.status = "VERIFIED_DONE";
      item.status_label = "已完成复查";
      item.day_label = "已完成复查（已结案）";
      settled += 1;
    }
  }

  const summary =
    processed > 0
      ? `已推进 ${processed} 项到期复查，其中 ${settled} 项达标结案并计入真实修好账本。`
      : "当前没有新的到期复查项，所有已完成复查均已核对无误。";

  return {
    processed_count: processed,
    settled_count: settled,
    summary,
    denominator_balanced: true,
    overview: getRoutinesOverview(normalized),
  };
}

/* ---------- Screen 15: Fulfillment & Returns ---------- */

function getFulfillmentScope(ctx: StoreIsolationContext): FulfillmentScopeState {
  const state = getWave4State();
  const key = scopeKey(ctx);
  let fs = state.fulfillmentByScope.get(key);
  if (!fs) {
    fs = {
      items: createSeedFulfillmentItemsForPack(ctx),
      returnBuckets: createSeedReturnBucketsForPack(ctx),
    };
    state.fulfillmentByScope.set(key, fs);
  }
  return fs;
}

export function getFulfillmentOverview(ctx: StoreIsolationContext): FulfillmentOverviewPayload {
  const normalized = ensureCtx(ctx);
  const fs = getFulfillmentScope(normalized);
  const { store } = resolvePackForContext(normalized);
  const sym = store.currency_symbol;
  const counts = getPendingCountsForStore(normalized);
  const totalReturns = fs.returnBuckets.reduce((sum, b) => sum + b.order_count, 0) + 28;
  const clearanceCount = fs.items.filter((i) => i.object_kind === "CLEARANCE_SKU").length;
  return {
    context: normalized,
    kpis: {
      high_risk_orders_count: fs.items.filter((i) => i.object_kind === "ORDER" && !i.handled_status).length,
      high_risk_savings_display: `${sym}2,640`,
      overdue_3pl_count: fs.items.filter((i) => i.object_kind === "WAREHOUSE_SLA" && !i.handled_status).length,
      aged_clearance_sku_count: Math.max(1, clearanceCount),
      aged_capital_display: `${sym}34,800`,
      return_rate_display: "3.9%",
      recoverable_share_display: fs.returnBuckets[0]?.share_label.split("·")[0]?.trim() || "39%",
    },
    items: clone(fs.items),
    return_total_count: totalReturns,
    return_buckets: clone(fs.returnBuckets),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function handleFulfillmentOrderAction(
  orderId: string,
  body: OrderActionRequest,
  ctx: StoreIsolationContext,
): OrderActionResponse {
  const normalized = ensureCtx(ctx);
  const fs = getFulfillmentScope(normalized);
  let decoded = orderId;
  try {
    decoded = decodeURIComponent(orderId);
  } catch {
    decoded = orderId;
  }
  const trimmed = decoded.trim();
  const withoutHash = trimmed.replace(/^#/, "");
  const withHash = withoutHash ? `#${withoutHash}` : "";
  const item = fs.items.find((i) => {
    const objId = i.object_id.trim();
    return (
      objId === trimmed ||
      objId === withHash ||
      objId === withoutHash ||
      objId.replace(/^#/, "") === withoutHash
    );
  });
  if (!item) {
    throw new ControlPlaneHttpError(404, `未找到订单或履约对象 ${trimmed || orderId}`);
  }

  const actionMap: Record<string, { code: string; label: string; msg: string }> = {
    verify_release: { code: "RELEASE", label: "已核验放行", msg: `已完成人工核验并放行 ${item.title}。` },
    release: { code: "RELEASE", label: "已核验放行", msg: `已完成人工核验并放行 ${item.title}。` },
    verify: { code: "VERIFY", label: "已人工复核", msg: `已完成 ${item.title} 风险核验。` },
    hold_review: { code: "HOLD", label: "已继续挂起", msg: `已继续挂起 ${item.title}，等待进一步核实。` },
    hold: { code: "HOLD", label: "已继续挂起", msg: `已继续挂起 ${item.title}，等待进一步核实。` },
    escalate_3pl: { code: "ESCALATE_3PL", label: "已催办 3PL", msg: `已向 ${item.title} 发送加急催办工单。` },
  };
  const key = typeof body.action === "string" ? body.action.trim().toLowerCase() : "";
  const resolved = actionMap[key];
  if (!resolved) {
    throw new ControlPlaneHttpError(400, "履约操作类型无效");
  }
  item.handled_status = resolved.label;

  return {
    item: clone(item),
    message: resolved.msg,
    overview: getFulfillmentOverview(normalized),
    order_id: item.object_id,
    action: resolved.code,
    note: body.note?.trim() ?? "",
    updated_at: new Date().toISOString(),
  };
}

export function proposeClearanceForSku(
  sku: string,
  ctx: StoreIsolationContext,
): ClearanceProposeResponse {
  const normalized = ensureCtx(ctx);
  const fs = getFulfillmentScope(normalized);
  const { store } = resolvePackForContext(normalized);
  const item = fs.items.find(
    (i) => i.object_kind === "CLEARANCE_SKU" && (i.sku === sku || i.object_id === sku),
  );
  if (!item) {
    throw new ControlPlaneHttpError(404, `未找到待清仓商品 ${sku}`);
  }
  const sym = store.currency_symbol;
  const prop = makeSimpleProposal(normalized, {
    prefix: "PROP-CLR",
    skuCode: sku,
    title: `滞销清仓方案：${item.title} 捆绑清仓`,
    summary: "按保本底价测算无亏损，确认后启动限时清仓。",
    categoryLabel: "滞销清仓",
    impactLabel: `预计回笼资金 ${sym}12,800`,
    impactUsd: 12800,
    beforeText: "原价在售，超 90 天库龄动销缓慢",
    afterText: "按保本底价捆绑热销配件清仓，释放现金流",
  });
  addProposalToStore(normalized, prop);
  item.handled_status = `已送审 (${prop.proposal_id})`;
  const counts = getPendingCountsForStore(normalized);
  return {
    item: clone(item),
    proposal_id: prop.proposal_id,
    message: `已为 ${item.title} 生成保本清仓申请并送入「待我确认」。`,
    overview: getFulfillmentOverview(normalized),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function routeReturnCategory(
  category: string,
  ctx: StoreIsolationContext,
): ReturnRouteResponse {
  const normalized = ensureCtx(ctx);
  const fs = getFulfillmentScope(normalized);
  const { brand, store } = resolvePackForContext(normalized);
  const heroSku = getBrandStrategyFixture(brand).hero_sku;
  const raw = category.trim();
  const aliasMap: Record<
    string,
    { bucketKey: ReturnLoopBucket["category_key"] | "NORMAL_RETURN"; canonical: string }
  > = {
    buyer_expectation: { bucketKey: "buyer_expectation", canonical: "BUYER_MISUNDERSTANDING" },
    buyer_misunderstanding: { bucketKey: "buyer_expectation", canonical: "BUYER_MISUNDERSTANDING" },
    quality_defect: { bucketKey: "quality_defect", canonical: "QUALITY_DEFECT" },
    suspected_abuse: { bucketKey: "suspected_abuse", canonical: "SUSPECTED_RETURN_ABUSE" },
    suspected_return_abuse: { bucketKey: "suspected_abuse", canonical: "SUSPECTED_RETURN_ABUSE" },
    normal_return: { bucketKey: "NORMAL_RETURN", canonical: "NORMAL_RETURN" },
  };
  const resolved = aliasMap[raw.toLowerCase()];
  if (!resolved) {
    throw new ControlPlaneHttpError(400, `未知的退货归因类别：${category}`);
  }

  if (resolved.bucketKey === "NORMAL_RETURN") {
    const counts = getPendingCountsForStore(normalized);
    return {
      bucket: {
        category_key: "buyer_expectation",
        title: "常规无理由退货",
        share_label: "28% · 28 单",
        order_count: 28,
        sample_reason: "未拆封常规退回，按标准入库复检处理",
        action_label: "已归档常规退货",
        routed_status: "已归档常规流程",
      },
      proposal_id: null,
      message: "已将常规退货归档到标准退仓复检流程。",
      overview: getFulfillmentOverview(normalized),
      pending_count: counts.total,
      pending_l2_count: counts.l2,
      category: "NORMAL_RETURN",
      action_type: "NORMAL_ARCHIVE",
    };
  }

  const bucket = fs.returnBuckets.find((b) => b.category_key === resolved.bucketKey);
  if (!bucket) {
    throw new ControlPlaneHttpError(400, `未知的退货归因类别：${category}`);
  }

  let proposalId: string | null = null;
  let message = "";
  let actionType = "RISK_WATCHLIST";

  if (bucket.category_key === "buyer_expectation") {
    actionType = "PDP_REWRITE_PROPOSAL";
    const sym = store.currency_symbol;
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RTB",
      skuCode: heroSku,
      title: `退货闭环改稿：${bucket.title}详情首屏优化`,
      summary: `基于近 14 天 ${bucket.order_count} 笔预期误解退货自动起草详情页改稿（${bucket.sample_reason}）。`,
      categoryLabel: "详情页改稿",
      impactLabel: `预估每月挽回 ${sym}4,200`,
      impactUsd: 4200,
      beforeText: "关键使用说明隐藏在说明书末页，买家易误解退货",
      afterText: `首屏补齐清晰图文操作指引：${bucket.sample_reason}`,
    });
    addProposalToStore(normalized, prop);
    proposalId = prop.proposal_id;
    bucket.routed_status = `已转改稿 (${proposalId})`;
    message = `已将 ${bucket.order_count} 单买家预期误解退货转为详情页改稿提案，请前往「待我确认」。`;
  } else if (bucket.category_key === "quality_defect") {
    actionType = "SUPPLY_CHAIN_TICKET";
    bucket.routed_status = "已推送供应链";
    message = `已将 ${bucket.order_count} 单质量缺陷反馈整理为批次核查工单并推送供应链。`;
  } else {
    actionType = "RISK_WATCHLIST";
    bucket.routed_status = "已加入风控名单";
    message = `已将 ${bucket.order_count} 单疑似恶意退货账号加入风控重点核验名单。`;
  }

  const counts = getPendingCountsForStore(normalized);
  return {
    bucket: clone(bucket),
    proposal_id: proposalId,
    message,
    overview: getFulfillmentOverview(normalized),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
    category: resolved.canonical,
    action_type: actionType,
  };
}

/* ---------- Screen 16: Retention, Subscription & Email Flows ---------- */

function getRetentionScope(ctx: StoreIsolationContext): RetentionScopeState {
  const state = getWave4State();
  const key = scopeKey(ctx);
  let rt = state.retentionByScope.get(key);
  if (!rt) {
    rt = {
      cohorts: createSeedRetentionCohortsForPack(ctx),
      flows: createSeedRetentionFlowsForPack(ctx),
    };
    state.retentionByScope.set(key, rt);
  }
  return rt;
}

function getOptOutLabel(ctx: StoreIsolationContext): string {
  const { brand, store } = resolvePackForContext(ctx);
  const rRoot = asObj(brand.demo_fixtures.retention);
  const byStore = asObj(rRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.default_store_id]);
  return asStr(sf.opt_out_label, "已退订客户");
}

export function getRetentionOverview(ctx: StoreIsolationContext): RetentionOverviewPayload {
  const normalized = ensureCtx(ctx);
  const rt = getRetentionScope(normalized);
  const { store } = resolvePackForContext(normalized);
  const sym = store.currency_symbol;
  const counts = getPendingCountsForStore(normalized);
  const totalRecall = rt.cohorts.reduce((sum, c) => sum + c.estimated_revenue_usd, 0);
  return {
    context: normalized,
    kpis: {
      repeat_share_display: "31.8%",
      repeat_delta_label: "较上月 +3.4%",
      active_subscribers_display: "4,620 户",
      subscriber_revenue_display: `预估可召回 ${sym}${totalRecall.toLocaleString("en-US")}`,
      flow_revenue_display: `${sym}41,280`,
      flow_share_label: "占近 30 天全店营收 18.2%",
      upsell_aov_display: `+${sym}16.40`,
      upsell_attach_label: "核心耗材顺手买加购率 24.5%",
    },
    cohorts: clone(rt.cohorts),
    flows: clone(rt.flows),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function triggerRetentionAction(
  body: RetentionActionRequest,
  ctx: StoreIsolationContext,
): RetentionActionResponse {
  const normalized = ensureCtx(ctx);
  const rt = getRetentionScope(normalized);
  const { store } = resolvePackForContext(normalized);
  const sym = store.currency_symbol;
  const optOut = getOptOutLabel(normalized);

  if (body.action_key?.trim() && (!body.action_type || !body.target_id)) {
    const actionKey = body.action_key.trim();
    const title = body.title?.trim() || `复购留存动作：${actionKey}（自动排除${optOut}）`;
    const note = body.note?.trim() || `已排除${optOut}，确认后按周期分群触达。`;
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RET",
      skuCode: actionKey,
      title,
      summary: note,
      categoryLabel: "复购运营",
      impactLabel: `预估增收 ${sym}18,600`,
      impactUsd: 18600,
      beforeText: `复购动作 ${actionKey} 尚未提交上线`,
      afterText: `排除${optOut}后按分群触达，上线后盯盘 7 天`,
    });
    addProposalToStore(normalized, prop);
    const counts = getPendingCountsForStore(normalized);
    return {
      status: "PROPOSAL_CREATED",
      action_key: actionKey,
      proposal_id: prop.proposal_id,
      message: `已生成复购留存方案（${prop.proposal_id}），请前往「待我确认」。`,
      overview: getRetentionOverview(normalized),
      pending_count: counts.total,
      pending_l2_count: counts.l2,
    };
  }

  if (!body.action_type || !body.target_id?.trim()) {
    throw new ControlPlaneHttpError(400, "缺少有效的 action_key 或 action_type + target_id");
  }

  if (body.action_type === "upsell_optimize") {
    const flow = rt.flows.find((f) => f.flow_id === body.target_id);
    if (!flow) {
      throw new ControlPlaneHttpError(404, `未找到自动化流 ${body.target_id}`);
    }
    const impactUsd = 8600;
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RET",
      skuCode: flow.flow_id,
      title: `优化购物车耗材增销：${flow.title}`,
      summary: flow.hint_text || "按主品型号智能匹配高毛利耗材配件推荐，提升客单价。",
      categoryLabel: "增销优化",
      impactLabel: `预估月增收 ${sym}${impactUsd.toLocaleString("en-US")}`,
      impactUsd,
      beforeText: "仅展示单一默认配件推荐",
      afterText: "按购物车主品动态匹配对应原厂替换耗材与配件组合",
    });
    addProposalToStore(normalized, prop);
    flow.pending_proposal_id = prop.proposal_id;
    const counts = getPendingCountsForStore(normalized);
    return {
      status: "PROPOSAL_CREATED",
      action_key: `${body.action_type}:${flow.flow_id}`,
      proposal_id: prop.proposal_id,
      message: `已生成增销规则优化方案（${prop.proposal_id}），请前往「待我确认」。`,
      overview: getRetentionOverview(normalized),
      pending_count: counts.total,
      pending_l2_count: counts.l2,
    };
  }

  const cohort = rt.cohorts.find((c) => c.cohort_id === body.target_id);
  if (!cohort) {
    throw new ControlPlaneHttpError(404, `未找到目标人群 ${body.target_id}`);
  }
  const impactUsd = cohort.estimated_revenue_usd;
  const prop = makeSimpleProposal(normalized, {
    prefix: "PROP-RET",
    skuCode: cohort.cohort_id,
    title: `${cohort.action_label}：${cohort.title}（${cohort.size_label}）`,
    summary: `针对「${cohort.stage_label}」人群发起精准触达，已排除${optOut}。`,
    categoryLabel: "复购运营",
    impactLabel: `预估增收 ${sym}${impactUsd.toLocaleString("en-US")}`,
    impactUsd,
    beforeText: "暂无自动化触达方案，部分老客错过耗材换新窗口",
    afterText: `确认后按购后周期精准发送「${cohort.action_label}」`,
  });
  addProposalToStore(normalized, prop);
  cohort.pending_proposal_id = prop.proposal_id;
  const counts = getPendingCountsForStore(normalized);
  return {
    status: "PROPOSAL_CREATED",
    action_key: `${body.action_type}:${cohort.cohort_id}`,
    proposal_id: prop.proposal_id,
    message: `已为「${cohort.title}」创建触达方案（${prop.proposal_id}），请前往「待我确认」。`,
    overview: getRetentionOverview(normalized),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

/* ---------- Screen 06 & 17: Governance, Exceptions & SOP ---------- */

function getGovernanceScope(ctx: StoreIsolationContext): GovernanceScopeState {
  const state = getWave4State();
  const key = scopeKey(ctx);
  let gov = state.governanceByScope.get(key);
  if (!gov) {
    const initialExceptions = createSeedExceptionsForPack(ctx);
    gov = {
      exceptions: initialExceptions,
      sources: createSeedFreshnessSources(),
      exceptionSeq: initialExceptions.length,
    };
    state.governanceByScope.set(key, gov);
  }
  return gov;
}

export function getGovernanceOverview(ctx: StoreIsolationContext): GovernanceOverviewPayload {
  const normalized = ensureCtx(ctx);
  const gov = getGovernanceScope(normalized);
  const stores = brandStoresForContext(normalized);
  const counts = getPendingCountsForStore(normalized);
  const sopItems = createSeedSopLibraryForPack(normalized);
  const complianceRules = createSeedComplianceRulesForPack(normalized);

  return {
    context: normalized,
    security_cards: [
      {
        card_id: "SEC-01",
        title: "已隔离店铺数",
        value_display: `${stores.length} 个站点`,
        detail: "数据完全独立，互不串店",
      },
      {
        card_id: "SEC-02",
        title: "高危操作保护",
        value_display: "已开启",
        detail: "禁止 AI 直接删商品、退款或改收款",
      },
      {
        card_id: "SEC-03",
        title: "特殊商品白名单",
        value_display: `${gov.exceptions.length} 条生效中`,
        detail: "全部设有限期，到期自动失效",
      },
    ],
    stores: clone(stores),
    exceptions: clone(gov.exceptions),
    sources: clone(gov.sources),
    sop_items: clone(sopItems),
    compliance_rules: clone(complianceRules),
    basis_counts: {
      platform_count: 142,
      empirical_count: 89,
      guardrail_count: 34,
      total_count: 265,
    },
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

function isWildcardScope(raw: string): boolean {
  const lower = raw.trim().toLowerCase();
  if (lower.includes("*") || lower === "all" || lower === "全部" || lower === "全部商品" || lower === "所有商品") {
    return true;
  }
  return /^all\b/.test(lower) || /\ball\s+products\b/.test(lower);
}

function parseExpiryDate(raw: string): Date | null {
  const trimmed = raw.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    const dt = new Date(`${trimmed}T23:59:59Z`);
    return Number.isNaN(dt.getTime()) ? null : dt;
  }
  const dt = new Date(trimmed);
  return Number.isNaN(dt.getTime()) ? null : dt;
}

export function addGovernanceException(
  body: AddExceptionRequest,
  ctx: StoreIsolationContext,
): AddExceptionResponse {
  const normalized = ensureCtx(ctx);
  const { brand } = resolvePackForContext(normalized);
  const selectorText =
    body.entity_selector && typeof body.entity_selector === "object"
      ? Object.entries(body.entity_selector)
          .map(([k, v]) => `${k}=${String(v)}`)
          .join(", ")
      : "";
  const scopeLabel = (body.scope_label ?? selectorText).trim();
  const fieldRule = (body.field_rule ?? body.target_field ?? "").trim();
  const expiresRaw = (body.expires_at ?? "").trim();

  if (!scopeLabel || !fieldRule) {
    throw new ControlPlaneHttpError(400, "缺少有效的适用范围或放行字段");
  }
  if (
    isWildcardScope(scopeLabel) ||
    isWildcardScope(fieldRule) ||
    (body.target_field ? isWildcardScope(body.target_field) : false)
  ) {
    throw new ControlPlaneHttpError(
      422,
      "禁止使用通配符（如 * 或全部商品）创建无限范围白名单，请填写具体商品或明确站点范围。",
    );
  }
  const lowerExpiry = expiresRaw.toLowerCase();
  if (
    !expiresRaw ||
    lowerExpiry === "never" ||
    lowerExpiry === "infinite" ||
    lowerExpiry === "永久" ||
    lowerExpiry === "无期限"
  ) {
    throw new ControlPlaneHttpError(422, "白名单必须设置明确的有限到期日期，禁止永久放行。");
  }
  const parsedDate = parseExpiryDate(expiresRaw);
  if (!parsedDate) {
    throw new ControlPlaneHttpError(400, "到期日期格式无效，请使用 YYYY-MM-DD 或 ISO 时间格式。");
  }
  const now = new Date();
  if (parsedDate.getTime() <= now.getTime()) {
    throw new ControlPlaneHttpError(422, "到期日期必须晚于当前日期，禁止添加已过期白名单。");
  }

  const dateOnly = parsedDate.toISOString().slice(0, 10);
  const daysLeft = Math.max(1, Math.ceil((parsedDate.getTime() - now.getTime()) / (24 * 3600 * 1000)));
  const gov = getGovernanceScope(normalized);
  gov.exceptionSeq += 1;
  const entry: WhitelistExceptionItem = {
    exception_id: `EXC-${String(gov.exceptionSeq).padStart(3, "0")}`,
    scope_label: scopeLabel,
    field_rule: fieldRule,
    expires_at: dateOnly,
    expires_display: `${dateOnly}（剩 ${daysLeft} 天${daysLeft <= 15 ? " · 临期" : ""}）`,
    is_expiring_soon: daysLeft <= 15,
    note: body.note?.trim() || body.reason_code?.trim() || "仅放行指定字段，到期自动恢复严格检查",
  };
  gov.exceptions.unshift(entry);

  return {
    exception: clone(entry),
    overview: getGovernanceOverview(normalized),
    entity_selector: body.entity_selector ?? { scope: scopeLabel },
    rule_code: body.rule_code?.trim() || "UI_SCOPED_EXCEPTION",
    target_field: body.target_field?.trim() || fieldRule,
    reason_code: body.reason_code?.trim() || entry.note,
    approved_by: body.approved_by?.trim() || brand.operator_handle,
    expires_at: parsedDate.toISOString(),
  };
}

export function syncGovernanceSources(ctx: StoreIsolationContext): SyncSourcesResponse {
  const normalized = ensureCtx(ctx);
  const gov = getGovernanceScope(normalized);
  const now = new Date();
  const timeText = `${String(now.getUTCHours()).padStart(2, "0")}:${String(now.getUTCMinutes()).padStart(2, "0")}`;
  gov.sources = gov.sources.map((src) => ({
    ...src,
    synced_label: `刚刚同步（${timeText}） · 正常`,
    status_label: "正常",
    is_stale: false,
  }));
  return {
    synced_at: now.toISOString(),
    summary: "已全量刷新 5 类外部数据源，全部状态正常。",
    sources: clone(gov.sources),
  };
}

export function searchGovernanceSop(
  query: string,
  group: string,
  ctx?: StoreIsolationContext,
): SopSearchResponse {
  const resolvedCtx = ctx ? ensureCtx(ctx) : toStoreContext();
  const sopLib = createSeedSopLibraryForPack(resolvedCtx);
  const rulesLib = createSeedComplianceRulesForPack(resolvedCtx);
  const q = query.trim().toLowerCase();
  const rawGroup = group.trim();
  const groupAliasMap: Record<string, "setup" | "growth" | "review" | "emergency"> = {
    setup: "setup",
    建站与上架: "setup",
    growth: "growth",
    转化与广告: "growth",
    review: "review",
    复盘与闭环: "review",
    emergency: "emergency",
    应急与安全: "emergency",
  };
  const validGroup =
    rawGroup && rawGroup.toLowerCase() !== "all" && rawGroup !== "全部"
      ? (groupAliasMap[rawGroup] ?? groupAliasMap[rawGroup.toLowerCase()] ?? "")
      : "";

  const shortAsciiRegex =
    q.length > 0 && q.length <= 3 && /^[a-z]+$/i.test(q)
      ? new RegExp(`(?<![a-z0-9])${q}(?![a-z0-9])`, "i")
      : null;

  const matchesQuery = (text: string): boolean => {
    if (!q) return true;
    if (shortAsciiRegex) return shortAsciiRegex.test(text);
    return text.toLowerCase().includes(q);
  };

  const sopItems = sopLib.filter((item) => {
    if (validGroup && item.group_key !== validGroup) return false;
    if (!q) return true;
    return (
      matchesQuery(item.title) ||
      matchesQuery(item.code) ||
      matchesQuery(item.bound_summary) ||
      matchesQuery(item.group_label)
    );
  });

  const complianceRules = rulesLib.filter((rule) => {
    if (validGroup && rule.group_key !== validGroup) return false;
    if (!q) return true;
    return (
      matchesQuery(rule.title) ||
      matchesQuery(rule.summary) ||
      matchesQuery(rule.source_label)
    );
  });

  return {
    query: query.trim(),
    group: validGroup || "all",
    sop_items: clone(sopItems),
    compliance_rules: clone(complianceRules),
    total_matches: sopItems.length + complianceRules.length,
    items: clone(sopItems) as unknown as Array<Record<string, unknown>>,
    featured_basis_cards: clone(complianceRules) as unknown as Array<Record<string, unknown>>,
    basis_summary: {
      platform_regulation_count: 142,
      store_empirical_count: 89,
      operational_guardrail_count: 34,
      total_basis_count: 265,
    },
  };
}

/* ---------- Screen 14: Strategy, Pricing & Media Factory ---------- */

const MAX_SHORT_VIDEO_DURATION_SEC = 15.0;

const GENERIC_FORBIDDEN_PATTERNS: Array<{ label: string; regex: RegExp }> = [
  { label: "治疗/治愈", regex: /治疗|治愈|治病|根治|药效|医疗级|保证治愈/ },
  { label: "第一品牌", regex: /第一品牌/ },
  { label: "medical claim", regex: /\b(?:cure|diagnos|medical\s+grade|fda\s+approved|guaranteed)\b/i },
];

function formatMoney2(value: number, symbol: string): string {
  return `${symbol}${roundHalfUpNumber(value, 2).toFixed(2)}`;
}

function containsForbiddenClaim(text: string, forbiddenTerms: string[]): string | null {
  const lower = text.toLowerCase();
  for (const term of forbiddenTerms) {
    const cleaned = term.trim();
    if (cleaned && lower.includes(cleaned.toLowerCase())) {
      return cleaned;
    }
  }
  for (const item of GENERIC_FORBIDDEN_PATTERNS) {
    if (item.regex.test(text)) {
      return item.label;
    }
  }
  return null;
}

function isMultiClaimSellingPoint(text: string): boolean {
  if (/[;；|]/.test(text)) return true;
  if (/\s\+\s|\s\/\s|\s&\s/.test(text)) return true;
  const enumParts = text
    .split("、")
    .map((part) => part.trim())
    .filter(Boolean);
  return enumParts.length >= 3;
}

function mapPhaseLabel(phase: string, idx: number): string {
  const p = phase.trim().toLowerCase();
  if (p === "hook") return "痛点钩子";
  if (p === "comparison") return "实测对比";
  if (p === "cta") return "行动引导";
  return idx === 0 ? "痛点钩子" : idx === 1 ? "实测对比" : "行动引导";
}

function buildStrategyMainImagesForPack(ctx: StoreIsolationContext): StrategyMediaImageSlot[] {
  const { brand } = resolvePackForContext(ctx);
  const fixture = getBrandStrategyFixture(brand);
  return fixture.main_image_specs.map((item) => ({
    slot: item.slot,
    title: item.title,
    scene_label: item.scene_label,
    resolution: "1600x1600",
    border_purity_label: "边缘纯白 100.0%",
    passed: true,
    status_label: "实审通过",
  }));
}

function buildStrategyShortVideosForPack(
  ctx: StoreIsolationContext,
  durations?: number[],
): StrategyMediaShortVideo[] {
  const { brand } = resolvePackForContext(ctx);
  const fixture = getBrandStrategyFixture(brand);
  const dur = (idx: number): number => {
    const raw = durations?.[idx];
    return typeof raw === "number" && Number.isFinite(raw) ? roundHalfUpNumber(raw, 2) : 15;
  };
  return fixture.short_videos.map((vid, idx) => {
    const total = dur(idx);
    const passed = total > 0 && total <= MAX_SHORT_VIDEO_DURATION_SEC;
    const d1 = roundHalfUpNumber(Math.max(0.1, (3 * total) / 15), 2);
    const d2 = roundHalfUpNumber(Math.max(0.1, (7 * total) / 15), 2);
    const d3 = roundHalfUpNumber(Math.max(0.1, total - d1 - d2), 2);
    const segDurs = [d1, d2, d3];
    const segWindows = [
      "0–3s",
      "4–10s",
      total > MAX_SHORT_VIDEO_DURATION_SEC ? `11–${total.toFixed(1)}s` : "11–15s",
    ];
    return {
      video_id: vid.video_id,
      title: vid.title,
      aspect_ratio: vid.aspect_ratio || "9:16",
      total_duration_sec: total,
      duration_label: `${total.toFixed(1)}s`,
      segments: vid.segments.map((seg, sIdx) => ({
        window_label: segWindows[sIdx] ?? seg.time_range_label,
        stage_label: mapPhaseLabel(seg.phase, sIdx),
        script: seg.voiceover_script,
        duration_sec: segDurs[sIdx] ?? seg.duration_sec,
      })),
      compliance_passed: passed,
      status_label: passed ? "分镜合规" : "待整改",
    };
  });
}

function buildStrategyMediaPayload(
  ctx: StoreIsolationContext,
  opts?: {
    sku?: string;
    coreSellingPoint?: string;
    targetPrice?: number;
    couponDiscountPct?: number;
    videoDurations?: number[];
  },
): CatalogStrategyMediaPayload {
  const normalized = ensureCtx(ctx);
  const { brand } = resolvePackForContext(normalized);
  const fixture = getBrandStrategyFixture(brand);
  const currency = resolveStrategyCurrencyForContext(normalized);
  const sku = opts?.sku?.trim() || fixture.hero_sku;
  const sellingPoint = opts?.coreSellingPoint?.trim() || fixture.core_selling_point;
  const counts = getPendingCountsForStore(normalized);

  const pricing = computeExactStrategyPricingMatrix(
    normalized,
    sku,
    opts?.targetPrice,
    opts?.couponDiscountPct,
  );
  const valleyResult = computeExactValleyAnalysis(normalized);

  return {
    context: {
      tenant_id: normalized.tenant_id,
      store_id: normalized.store_id,
      currency_code: currency.currency_code,
      currency_symbol: currency.currency_symbol,
      display_name: normalized.display_name,
    },
    hero_product: {
      sku,
      product_name: fixture.product_name,
      entity_gid: fixture.entity_gid,
      target_status: "DRAFT",
      core_selling_point: sellingPoint,
      selling_point_converged: !isMultiClaimSellingPoint(sellingPoint),
    },
    decision_cards: {
      opportunity_band_display: valleyResult.valley_analysis.opportunity_band_label,
      opportunity_band_note: `仅 ${valleyResult.opportunity_band_competitor_count} 款竞品（占比 ${valleyResult.opportunity_band_share_pct_text}%），HHI ${valleyResult.hhi_index_text}`,
      breakeven_and_target_display: `${pricing.main_breakeven_display} / ${pricing.main_target_display}`,
      breakeven_price: pricing.main_breakeven,
      target_price: pricing.main_target,
      cm3_floor_pct: pricing.cm3_floor_pct,
      media_pack_display: "9 张主图 + 3 条短视频",
      media_pack_note: "全部 1600×1600 白底像素实审通过 · 9:16 竖版 ≤15s",
    },
    valley_analysis: valleyResult.valley_analysis,
    pricing_matrix: pricing.rows,
    main_images: buildStrategyMainImagesForPack(normalized),
    short_videos: buildStrategyShortVideosForPack(normalized, opts?.videoDurations),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function getCatalogStrategyMedia(
  ctx: StoreIsolationContext,
): CatalogStrategyMediaPayload {
  return buildStrategyMediaPayload(ctx);
}

export function createStrategyMediaPackageDraft(
  body: StrategyMediaPackageDraftRequest,
  ctx: StoreIsolationContext,
): StrategyMediaPackageDraftResponse {
  const normalized = ensureCtx(ctx);
  const { brand, vertical, cm3FloorPct } = resolvePackForContext(normalized);
  const fixture = getBrandStrategyFixture(brand);
  const forbiddenTerms = vertical.compliance_profile.forbidden_claim_terms;
  const floorText = cm3FloorPct.toFixed(1);
  const sku = body.sku?.trim() || fixture.hero_sku;

  if (body.selling_points && body.selling_points.length > 1) {
    throw new ControlPlaneHttpError(
      422,
      "主卖点必须收敛为单一核心卖点，请勿同时提交多条并列卖点。",
    );
  }

  const rawSellingPoint =
    body.core_selling_point !== undefined
      ? body.core_selling_point
      : body.selling_points && body.selling_points.length === 1
        ? body.selling_points[0]
        : fixture.core_selling_point;
  const sellingPoint = typeof rawSellingPoint === "string" ? rawSellingPoint.trim() : "";
  if (!sellingPoint) {
    throw new ControlPlaneHttpError(422, "核心卖点不能为空，请填写 1 条明确的主卖点。");
  }
  if (body.selling_points && body.selling_points.length === 1) {
    const singlePt = body.selling_points[0].trim();
    if (!singlePt || singlePt !== sellingPoint) {
      throw new ControlPlaneHttpError(
        422,
        "selling_points 条目必须非空且与 core_selling_point 完全一致。",
      );
    }
  }
  if (isMultiClaimSellingPoint(sellingPoint)) {
    throw new ControlPlaneHttpError(
      422,
      "核心卖点检测到多条卖点堆砌，请收敛为 1 条最能打动买家的单一卖点。",
    );
  }
  const spClaim = containsForbiddenClaim(sellingPoint, forbiddenTerms);
  if (spClaim) {
    throw new ControlPlaneHttpError(
      422,
      `核心卖点包含${vertical.short_label}违禁宣称「${spClaim}」，请修改为客观使用体验描述。`,
    );
  }

  if (body.video_scripts) {
    if (body.video_scripts.length === 0 || body.video_scripts.length > 3) {
      throw new ControlPlaneHttpError(422, "video_scripts 须为 1–3 条非空脚本。");
    }
    for (const script of body.video_scripts) {
      if (typeof script === "string") {
        const hit = containsForbiddenClaim(script, forbiddenTerms);
        if (hit) {
          throw new ControlPlaneHttpError(
            422,
            `短视频脚本包含${vertical.short_label}违禁宣称「${hit}」，已拦截打包生成。`,
          );
        }
      }
    }
  }

  const durations = body.video_durations_sec;
  if (durations) {
    if (durations.length !== 3) {
      throw new ControlPlaneHttpError(422, "video_durations_sec 必须包含 3 条短视频时长。");
    }
    for (let idx = 0; idx < durations.length; idx += 1) {
      const sec = durations[idx];
      if (
        typeof sec !== "number" ||
        !Number.isFinite(sec) ||
        sec <= 0 ||
        sec > MAX_SHORT_VIDEO_DURATION_SEC
      ) {
        throw new ControlPlaneHttpError(
          422,
          `第 ${idx + 1} 条短视频时长为 ${String(sec)}s，超出 15.0s 上限，请裁剪后再打包。`,
        );
      }
    }
  }

  if (
    body.target_price !== undefined &&
    (typeof body.target_price !== "number" || !Number.isFinite(body.target_price) || body.target_price <= 0)
  ) {
    throw new ControlPlaneHttpError(422, "目标售价必须为大于 0 的数字。");
  }

  if (
    body.coupon_discount_pct !== undefined &&
    (typeof body.coupon_discount_pct !== "number" ||
      !Number.isFinite(body.coupon_discount_pct) ||
      body.coupon_discount_pct < 0 ||
      body.coupon_discount_pct >= 100)
  ) {
    throw new ControlPlaneHttpError(422, "优惠券折扣需在 0%–99% 之间。");
  }

  const preview = buildStrategyMediaPayload(normalized, {
    sku,
    coreSellingPoint: sellingPoint,
    targetPrice: body.target_price,
    couponDiscountPct: body.coupon_discount_pct,
    videoDurations: durations,
  });

  const violatedRow = preview.pricing_matrix.find((row) => row.role !== "GIFT" && row.below_floor);
  if (violatedRow) {
    throw new ControlPlaneHttpError(
      422,
      `${violatedRow.title} 券后净利率为 ${violatedRow.net_margin_display}，低于 ${floorText}% 安全底线（CM3_FLOOR_BREACH），已拦截生成上架草稿。`,
    );
  }

  const sym = preview.context.currency_symbol;
  const mainRow = preview.pricing_matrix[0];
  const now = new Date();
  const nowIso = now.toISOString();
  const hh = String(now.getUTCHours()).padStart(2, "0");
  const mm = String(now.getUTCMinutes()).padStart(2, "0");
  const proposalId = generateProposalId("PROP-STRAT");

  const proposal: ProposalRecord = {
    proposal_id: proposalId,
    tenant_id: normalized.tenant_id,
    store_id: normalized.store_id,
    entity_gid: fixture.entity_gid,
    sku_code: sku,
    market: marketOf(normalized),
    title: `新品草稿包：${fixture.product_name}（9 图 + 3 短视频分镜）`,
    plain_title: `上架草稿：${fixture.product_name}（${mainRow.target_price_display}）`,
    summary: "已打包 4 角色 SKU 定价、9 张合规主图与 3 条 15s 竖版短视频分镜，仅写入草稿态等待确认。",
    plain_summary: `单一主卖点「${sellingPoint}」，券后净利率 ${mainRow.net_margin_display}，默认草稿态不直接开售。`,
    plain_category_label: "新品上架草稿",
    plain_impact_label: `目标价 ${mainRow.target_price_display} · 净利率 ${mainRow.net_margin_display}`,
    plain_time_label: `${hh}:${mm}`,
    is_urgent_ad_stop: false,
    plain_exception_note: null,
    plain_comparisons: [
      { label: "核心卖点", before_text: "尚未创建商品", after_text: sellingPoint },
      {
        label: "定价与素材包",
        before_text: "无上架素材包",
        after_text: `${mainRow.target_price_display}（券后 ${mainRow.after_coupon_price_display}）· 9 张主图 + 3 条 15s 竖版短视频（草稿态）`,
      },
    ],
    checkout_check_steps: [
      { title: "违禁宣称扫描", passed: true, detail: "卖点与短视频分镜未检出违规宣称词。" },
      { title: "券后净利率底线核对", passed: true, detail: `主推单品券后净利率 ${mainRow.net_margin_display}，高于 ${floorText}% 红线。` },
      { title: "主图尺寸与纯底检验", passed: true, detail: "9 张 1600×1600 主图全部合规通过。" },
      { title: "草稿态安全隔离", passed: true, detail: "目标状态锁定 DRAFT，确认后也不直接对外开售。" },
    ],
    operator_family: "strategy_media_ops",
    autonomy_level: "L2",
    status: "WAITING_APPROVAL",
    affected_sku_count: 4,
    waitpoint_timeout_label: "12:00:00",
    waitpoint_expires_at: new Date(now.getTime() + 12 * 3600 * 1000).toISOString(),
    exception_rule_ref: null,
    exception_banner_text: null,
    dry_run_diff: {
      status: { before: "NEW", after: "DRAFT" },
      core_selling_point: { before: "", after: sellingPoint },
      target_price: { before: `${sym}0.00`, after: mainRow.target_price_display },
      media_pack: { before: "0 图 / 0 视频", after: "9 张主图 + 3 条 15s 短视频分镜" },
    },
    diff_entries: [
      { field: "上架状态", label: "上架状态", before: "未建档", after: "DRAFT（草稿态）" },
      { field: "核心卖点", label: "核心卖点", before: "—", after: sellingPoint },
      { field: "券后净利率", label: "券后净利率", before: "—", after: mainRow.net_margin_display },
      { field: "素材包", label: "素材包", before: "—", after: "9 张主图 + 3 条 15s 竖版短视频" },
    ],
    gate_results: [
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: "单一卖点与短视频分镜均无违规宣称" },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: `券后净利率 ${mainRow.net_margin_display} >= ${floorText}%` },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "仅写入草稿态（DRAFT），不影响线上商品" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "4 角色 SKU 定价与赠品规则校验通过" },
    ],
    evidences: [
      {
        evidence_id: `EV-${proposalId}`,
        grade: "E",
        source: "选品定价与素材工厂",
        summary: `机会带 ${preview.decision_cards.opportunity_band_display}，保本 ${formatMoney2(preview.decision_cards.breakeven_price, sym)}`,
      },
    ],
    cm3_impact: {
      before_cm3_pct: cm3FloorPct + 0.4,
      after_cm3_pct: mainRow.net_margin_pct,
      guardrail_floor_pct: cm3FloorPct,
      delta_pp: roundHalfUpNumber(mainRow.net_margin_pct - (cm3FloorPct + 0.4), 1),
      estimated_revenue_impact_usd: Math.round(preview.decision_cards.target_price * 120),
      note: "草稿包生成后需负责人确认，支持随时退回修改或撤回。",
    },
    before_snapshot: { sku, status: "NONE", media_pack: "0" },
    after_snapshot: {
      sku,
      status: "DRAFT",
      core_selling_point: sellingPoint,
      target_price: mainRow.target_price_display,
      media_pack: "9_images_3_videos",
      actor_id: body.actor_id?.trim() || brand.operator_handle,
    },
    committed_mutation_id: null,
    pre_commit_mutation_id: null,
    before_state_hash: null,
    after_state_hash: null,
    delay_reverify_waitpoint_id: null,
    delay_reverify_expires_at: null,
    review_notes: [],
    created_at: nowIso,
    updated_at: nowIso,
  };

  addProposalToStore(normalized, proposal);
  const counts = getPendingCountsForStore(normalized);
  const refreshed: CatalogStrategyMediaPayload = {
    ...preview,
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };

  return {
    status: "DRAFT_PROPOSAL_CREATED",
    proposal_id: proposal.proposal_id,
    proposal: clone(proposal),
    draft_status: "DRAFT",
    message: `已打包 9 张主图与 3 条 15s 短视频分镜，生成草稿申请（${proposal.proposal_id}），请前往「待我确认」。`,
    pending_count: counts.total,
    pending_l2_count: counts.l2,
    strategy_media: refreshed,
  };
}
