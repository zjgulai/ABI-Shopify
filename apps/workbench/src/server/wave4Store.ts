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
  StrategyMediaPricingRow,
  StrategyMediaShortVideo,
  SyncSourcesResponse,
  WhitelistExceptionItem,
} from "@/lib/types";
import {
  ControlPlaneHttpError,
  addProposalToStore,
  generateProposalId,
  getPendingCountsForStore,
} from "./controlPlaneStore";
import {
  SEED_COMPLIANCE_RULES,
  SEED_SOP_LIBRARY,
  STORE_CATALOG,
  buildFinanceWaterfall,
  createSeedExceptions,
  createSeedFreshnessSources,
  createSeedFulfillmentItems,
  createSeedLaunchpadChecklist,
  createSeedLaunchpadSafety,
  createSeedPostLaunchItems,
  createSeedRetentionCohorts,
  createSeedRetentionFlows,
  createSeedReturnBuckets,
  createSeedRoutines,
  findStoreSummary,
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
  stores: StoreSummary[];
  launchpadByScope: Map<string, LaunchpadScopeState>;
  routinesByScope: Map<string, RoutinesScopeState>;
  fulfillmentByScope: Map<string, FulfillmentScopeState>;
  retentionByScope: Map<string, RetentionScopeState>;
  governanceByScope: Map<string, GovernanceScopeState>;
}

const GLOBAL_WAVE4_KEY = "__abiShopifyWave4StoreV1";

type GlobalWithWave4 = typeof globalThis & {
  [GLOBAL_WAVE4_KEY]?: Wave4StoreState;
};

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function getWave4State(): Wave4StoreState {
  const g = globalThis as GlobalWithWave4;
  if (!g[GLOBAL_WAVE4_KEY]) {
    g[GLOBAL_WAVE4_KEY] = {
      stores: clone(STORE_CATALOG),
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
  return `${ctx.tenant_id}::${normalizeStoreId(ctx.store_id)}`;
}

function ensureCtx(ctx: StoreIsolationContext): StoreIsolationContext {
  const normalizedId = normalizeStoreId(ctx.store_id);
  return toStoreContext(normalizedId, {
    tenant_id: ctx.tenant_id,
    brand_id: ctx.brand_id,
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
  const now = new Date();
  const nowIso = now.toISOString();
  const hh = String(now.getUTCHours()).padStart(2, "0");
  const mm = String(now.getUTCMinutes()).padStart(2, "0");
  const proposalId = generateProposalId(opts.prefix);
  const market =
    ctx.store_id === "str_momcozy_eu"
      ? "EU"
      : ctx.store_id === "str_momcozy_uk"
        ? "UK"
        : ctx.store_id === "str_momcozy_ca"
          ? "CA"
          : "US";

  return {
    proposal_id: proposalId,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    entity_gid: `gid://shopify/Product/${opts.skuCode}`,
    sku_code: opts.skuCode,
    market,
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
      { title: "同款不同尺码分开两行", passed: true, detail: "加购拆分规则正常。" },
      { title: "自动折扣金额核算准确", passed: true, detail: "价格与利润底线核对一致。" },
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
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: "母婴规范校验通过" },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: "高于 28% 安全底线" },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "范围可控，支持撤回" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "模拟结账零报错" },
    ],
    evidences: [
      { evidence_id: `EV-${proposalId}`, grade: "E", source: "系统巡检", summary: opts.summary },
    ],
    cm3_impact: {
      before_cm3_pct: 28.4,
      after_cm3_pct: 28.8,
      guardrail_floor_pct: 28.0,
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
  const state = getWave4State();
  return {
    active_store_id: normalized.store_id,
    stores: clone(state.stores),
  };
}

/* ---------- Screen 12: Finance Reconciliation ---------- */

export function getFinanceReconciliation(
  period: FinancePeriod,
  ctx: StoreIsolationContext,
): FinanceReconciliationPayload {
  const normalized = ensureCtx(ctx);
  const validPeriod: FinancePeriod =
    period === "7d" || period === "month" ? period : "today";
  const summary = findStoreSummary(normalized.store_id);
  const symbol = summary?.currency_symbol ?? "$";
  const scale =
    normalized.store_id === "str_momcozy_eu"
      ? 0.68
      : normalized.store_id === "str_momcozy_uk"
        ? 0.42
        : normalized.store_id === "str_momcozy_ca"
          ? 0.12
          : 1;

  const built = buildFinanceWaterfall(validPeriod, symbol, scale);
  return {
    context: normalized,
    period: validPeriod,
    period_label: built.periodLabel,
    synced_at_label: "09:30 自动核对",
    currency_symbol: symbol,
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
    const storeRow = state.stores.find((s) => s.store_id === ctx.store_id);
    lp = {
      mode: "migration",
      storeStatus: storeRow?.status_code === "ACTIVE" ? "ACTIVE" : "PROVISIONING",
      step5Result: null,
    };
    state.launchpadByScope.set(key, lp);
  }
  return lp;
}

export function getLaunchpadState(ctx: StoreIsolationContext): LaunchpadStatePayload {
  const normalized = ensureCtx(ctx);
  const lp = getLaunchpadScope(normalized);
  const isCanada = normalized.store_id === "str_momcozy_ca";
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
      { step_number: 1, title: "选品与定位", status: "DONE", status_label: "已通过" },
      { step_number: 2, title: "主题与合规页", status: "DONE", status_label: "已通过" },
      { step_number: 3, title: "支付与税费", status: "DONE", status_label: "已通过" },
      { step_number: 4, title: "首批商品上架", status: step5Done ? "DONE" : "ACTIVE", status_label: step5Done ? "已通过" : "进行中" },
      { step_number: 5, title: "模拟下单压测", status: step5Done ? "DONE" : "ACTIVE", status_label: step5Done ? "压测通过" : "待压测" },
      { step_number: 6, title: "正式开站移交", status: step6Done ? "DONE" : step5Done ? "ACTIVE" : "LOCKED", status_label: step6Done ? "已移交" : step5Done ? "可移交" : "未解锁" },
    ],
    step4_checklist: createSeedLaunchpadChecklist(normalized.display_name, isCanada),
    redirect_rule_count: 142,
    redirect_check_summary: "老站迁移模式校验：已导入 142 条旧链接 301 重定向规则，防止老客搜索流量流失",
    redirect_all_valid: true,
    safety_checks: createSeedLaunchpadSafety(normalized.currency_code ?? "USD"),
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
  const now = new Date();
  const timeLabel = `${String(now.getUTCHours()).padStart(2, "0")}:${String(now.getUTCMinutes()).padStart(2, "0")}`;
  const result: LaunchpadE2EResult = {
    passed: true,
    ran_at: timeLabel,
    summary: `${normalized.display_name} 模拟下单压测全部通过，已解锁第 6 步正式开站移交。`,
    steps: [
      {
        title: "同款不同配件自动分两行",
        passed: true,
        detail: "同时加购 24mm 与 27mm 喇叭口，购物车独立分两行、属性互不覆盖。",
      },
      {
        title: "满减折扣与 0 元赠品实付准确",
        passed: true,
        detail: "实测满减后误差 0.00，赠品未拉穿订单总价。",
      },
      {
        title: "桌面端与手机端结账全程零报错",
        passed: true,
        detail: "首屏打开 1.4 秒，加购与支付流程顺畅。",
      },
      {
        title: "旧链接 301 重定向与税费核验通过",
        passed: true,
        detail: lp.mode === "migration" ? "142 条旧链接 301 规则无死链与循环。" : "新站默认链接结构与当地税率匹配。",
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
  const storeRow = state.stores.find((s) => s.store_id === normalized.store_id);
  if (storeRow) {
    storeRow.status_code = "ACTIVE";
    storeRow.status_label = "运行中";
  }
  return {
    unlocked: true,
    store_status: "ACTIVE",
    message: `${normalized.display_name} 已正式开站移交，24 项日常巡检已自动启用。`,
    state: getLaunchpadState(normalized),
  };
}

/* ---------- Screen 05: Routines & Reverify ---------- */

function getRoutinesScope(ctx: StoreIsolationContext): RoutinesScopeState {
  const state = getWave4State();
  const key = scopeKey(ctx);
  let rs = state.routinesByScope.get(key);
  if (!rs) {
    rs = {
      routines: createSeedRoutines(),
      postLaunchItems: createSeedPostLaunchItems(),
      interceptedToday: 2,
    };
    state.routinesByScope.set(key, rs);
  }
  return rs;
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
    const symbol = normalized.currency_symbol ?? "$";
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RTN",
      skuCode: item.routine_id === "RT-03" ? "SKU-MC-S9P" : "SKU-MC-V1P",
      title: `巡检拦截：${item.title}`,
      summary: `${item.trigger_desc}触发阈值，已生成待确认保护方案。`,
      categoryLabel: item.routine_id === "RT-03" ? "紧急广告止损" : "自动巡检建议",
      impactLabel: `预估保护毛利 ${symbol}1,840`,
      impactUsd: 1840,
      beforeText: "存在低于 28% 毛利或断货广告浪费风险",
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
    const symbol = findStoreSummary(ctx.store_id)?.currency_symbol ?? "$";
    fs = {
      items: createSeedFulfillmentItems(symbol),
      returnBuckets: createSeedReturnBuckets(),
    };
    state.fulfillmentByScope.set(key, fs);
  }
  return fs;
}

export function getFulfillmentOverview(ctx: StoreIsolationContext): FulfillmentOverviewPayload {
  const normalized = ensureCtx(ctx);
  const fs = getFulfillmentScope(normalized);
  const symbol = normalized.currency_symbol ?? "$";
  const counts = getPendingCountsForStore(normalized);
  return {
    context: normalized,
    kpis: {
      high_risk_orders_count: fs.items.filter((i) => i.object_kind === "ORDER" && !i.handled_status).length,
      high_risk_savings_display: `${symbol}2,640`,
      overdue_3pl_count: fs.items.some((i) => i.object_kind === "WAREHOUSE_SLA" && !i.handled_status) ? 11 : 0,
      aged_clearance_sku_count: 6,
      aged_capital_display: `${symbol}34,800`,
      return_rate_display: "4.6%",
      recoverable_share_display: "38%",
    },
    items: clone(fs.items),
    return_total_count: 129,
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
  const item = fs.items.find(
    (i) => i.object_kind === "CLEARANCE_SKU" && (i.sku === sku || i.object_id === sku),
  );
  if (!item) {
    throw new ControlPlaneHttpError(404, `未找到待清仓商品 ${sku}`);
  }
  const symbol = normalized.currency_symbol ?? "$";
  const prop = makeSimpleProposal(normalized, {
    prefix: "PROP-CLR",
    skuCode: sku,
    title: `滞销清仓方案：${item.title} 降价 25% 捆绑清仓`,
    summary: "按保本底价测算无亏损，确认后启动限时清仓。",
    categoryLabel: "滞销清仓",
    impactLabel: `预计回笼资金 ${symbol}12,800`,
    impactUsd: 12800,
    beforeText: "原价在售，库龄 112 天动销缓慢",
    afterText: "降价 25% 捆绑热销配件清仓，高于保本底价",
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
        share_label: "29% · 37 单",
        order_count: 37,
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
    const symbol = normalized.currency_symbol ?? "$";
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RTB",
      skuCode: "SKU-MC-S12P",
      title: "退货闭环改稿：优化口径与鸭嘴阀安装提示",
      summary: `基于近 14 天 ${bucket.order_count} 笔预期误解退货自动起草详情页改稿。`,
      categoryLabel: "详情页改稿",
      impactLabel: `预估每月挽回 ${symbol}4,200`,
      impactUsd: 4200,
      beforeText: "安装步骤藏在说明书末尾，口径说明不醒目",
      afterText: "首屏增加 24mm/27mm 对照提示与 15 秒防漏奶安装图",
    });
    addProposalToStore(normalized, prop);
    proposalId = prop.proposal_id;
    bucket.routed_status = `已转改稿 (${proposalId})`;
    message = "已将 49 单买家预期误解退货转为详情页改稿提案，请前往「待我确认」。";
  } else if (bucket.category_key === "quality_defect") {
    actionType = "SUPPLY_CHAIN_TICKET";
    bucket.routed_status = "已推送供应链";
    message = "已将 31 单质量缺陷反馈整理为批次核查工单并推送供应链。";
  } else {
    actionType = "RISK_WATCHLIST";
    bucket.routed_status = "已加入风控名单";
    message = "已将 12 单疑似恶意退货账号加入风控重点核验名单。";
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
    const symbol = findStoreSummary(ctx.store_id)?.currency_symbol ?? "$";
    rt = {
      cohorts: createSeedRetentionCohorts(symbol),
      flows: createSeedRetentionFlows(symbol),
    };
    state.retentionByScope.set(key, rt);
  }
  return rt;
}

export function getRetentionOverview(ctx: StoreIsolationContext): RetentionOverviewPayload {
  const normalized = ensureCtx(ctx);
  const rt = getRetentionScope(normalized);
  const symbol = normalized.currency_symbol ?? "$";
  const counts = getPendingCountsForStore(normalized);
  return {
    context: normalized,
    kpis: {
      repeat_share_display: "31.8%",
      repeat_delta_label: "较上月 +3.4%",
      active_subscribers_display: "4,620 人",
      subscriber_revenue_display: `月均稳定回款 ${symbol}78,540`,
      flow_revenue_display: `${symbol}41,280`,
      flow_share_label: "占近 30 天全店营收 18.2%",
      upsell_aov_display: `+${symbol}16.40`,
      upsell_attach_label: "配件顺手买加购率 24.5%",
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
  const symbol = normalized.currency_symbol ?? "$";

  // 兼容控制面标准请求体：{ action_key, title?, note? }
  if (body.action_key?.trim() && (!body.action_type || !body.target_id)) {
    const actionKey = body.action_key.trim();
    const title = (body.title?.trim() || `复购留存动作：${actionKey}（自动排除断奶退订客户）`);
    const note = body.note?.trim() || "已排除已断奶退订用户，确认后按分群触达。";
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RET",
      skuCode: actionKey,
      title,
      summary: note,
      categoryLabel: "复购运营",
      impactLabel: `预估增收 ${symbol}18,600`,
      impactUsd: 18600,
      beforeText: `复购动作 ${actionKey} 尚未提交上线`,
      afterText: "排除已断奶退订客户后按分群触达，上线后盯盘 7 天",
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

  let title = "";
  let summary = "";
  let impactUsd = 0;
  let beforeText = "";
  let afterText = "";

  if (!body.action_type || !body.target_id?.trim()) {
    throw new ControlPlaneHttpError(400, "缺少有效的 action_key 或 action_type + target_id");
  }

  if (body.action_type === "upsell_optimize") {
    const flow = rt.flows.find((f) => f.flow_id === body.target_id);
    if (!flow) {
      throw new ControlPlaneHttpError(404, `未找到自动化流 ${body.target_id}`);
    }
    title = "优化购物车配件增销：新增 27mm 适配推荐";
    summary = "根据主机尺码自动匹配 24mm 或 27mm 备用阀推荐，提升客单价。";
    impactUsd = 8600;
    beforeText = "仅推荐 24mm 备用阀，忽略 27mm 主机用户";
    afterText = "按购物车主机口径动态推荐对应尺寸备用阀";
    const prop = makeSimpleProposal(normalized, {
      prefix: "PROP-RET",
      skuCode: flow.flow_id,
      title,
      summary,
      categoryLabel: "增销优化",
      impactLabel: `预估月增收 ${symbol}${impactUsd.toLocaleString("en-US")}`,
      impactUsd,
      beforeText,
      afterText,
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
  title = `${cohort.action_label}：${cohort.title}（${cohort.size_label}）`;
  summary = `针对「${cohort.stage_label}」人群发起精准触达，已排除已断奶退订用户。`;
  impactUsd = cohort.estimated_revenue_usd;
  beforeText = "暂无自动化触达方案，部分老客错过换新期";
  afterText = `确认后按宝宝月龄精准发送「${cohort.action_label}」`;
  const prop = makeSimpleProposal(normalized, {
    prefix: "PROP-RET",
    skuCode: cohort.cohort_id,
    title,
    summary,
    categoryLabel: "复购运营",
    impactLabel: `预估增收 ${symbol}${impactUsd.toLocaleString("en-US")}`,
    impactUsd,
    beforeText,
    afterText,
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
    gov = {
      exceptions: createSeedExceptions(),
      sources: createSeedFreshnessSources(),
      exceptionSeq: 4,
    };
    state.governanceByScope.set(key, gov);
  }
  return gov;
}

export function getGovernanceOverview(ctx: StoreIsolationContext): GovernanceOverviewPayload {
  const normalized = ensureCtx(ctx);
  const gov = getGovernanceScope(normalized);
  const state = getWave4State();
  const counts = getPendingCountsForStore(normalized);

  return {
    context: normalized,
    security_cards: [
      {
        card_id: "SEC-01",
        title: "已隔离店铺数",
        value_display: `${state.stores.length} 个站点`,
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
    stores: clone(state.stores),
    exceptions: clone(gov.exceptions),
    sources: clone(gov.sources),
    sop_items: clone(SEED_SOP_LIBRARY),
    compliance_rules: clone(SEED_COMPLIANCE_RULES),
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
  if (/^all\b/.test(lower) || /\ball\s+products\b/.test(lower)) {
    return true;
  }
  return false;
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
    approved_by: body.approved_by?.trim() || "l.chen@momcozy.ops",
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
): SopSearchResponse {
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
    if (!q) {
      return true;
    }
    if (shortAsciiRegex) {
      return shortAsciiRegex.test(text);
    }
    return text.toLowerCase().includes(q);
  };

  const sopItems = SEED_SOP_LIBRARY.filter((item) => {
    if (validGroup && item.group_key !== validGroup) {
      return false;
    }
    if (!q) {
      return true;
    }
    return (
      matchesQuery(item.title) ||
      matchesQuery(item.code) ||
      matchesQuery(item.bound_summary) ||
      matchesQuery(item.group_label)
    );
  });

  const complianceRules = SEED_COMPLIANCE_RULES.filter((rule) => {
    if (validGroup && rule.group_key !== validGroup) {
      return false;
    }
    if (!q) {
      return true;
    }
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

const DEFAULT_HERO_SKU = "SKU-MC-M10";
const DEFAULT_HERO_NAME = "M10 静音无痛吸奶器";
const DEFAULT_HERO_SELLING_POINT = "42dB 图书馆级轻音 · 微震贴合零拉扯吸乳";
const STRATEGY_CM3_FLOOR_PCT = 28.0;
const MAX_SHORT_VIDEO_DURATION_SEC = 15.0;

const FORBIDDEN_MEDICAL_OR_EXAGGERATED_TERMS = [
  "治疗",
  "治愈",
  "治病",
  "根治",
  "乳腺炎",
  "药效",
  "医疗级",
  "临床治愈",
  "100%有效",
  "永久",
  "第一品牌",
  "保证治愈",
  "cure",
  "diagnos",
  "prevent mastitis",
  "medical grade",
  "fda approved",
  "guaranteed",
];

function storeCurrencyRate(storeId: string): number {
  switch (normalizeStoreId(storeId)) {
    case "str_momcozy_eu":
      return 0.92;
    case "str_momcozy_uk":
      return 0.79;
    case "str_momcozy_ca":
      return 1.36;
    default:
      return 1.0;
  }
}

function roundMoney2(value: number): number {
  return Math.round(value * 100) / 100;
}

function formatMoney2(value: number, symbol: string): string {
  return `${symbol}${value.toFixed(2)}`;
}

function containsMedicalClaim(text: string): string | null {
  const lower = text.toLowerCase();
  for (const term of FORBIDDEN_MEDICAL_OR_EXAGGERATED_TERMS) {
    if (lower.includes(term)) {
      return term;
    }
  }
  return null;
}

function isMultiClaimSellingPoint(text: string): boolean {
  if (/[;；|]/.test(text)) {
    return true;
  }
  if (/\s\+\s|\s\/\s|\s&\s/.test(text)) {
    return true;
  }
  const enumParts = text
    .split("、")
    .map((part) => part.trim())
    .filter(Boolean);
  return enumParts.length >= 3;
}

function buildStrategyMainImages(): StrategyMediaImageSlot[] {
  const defs: Array<{ slot: number; title: string; scene: string; purity: string }> = [
    { slot: 1, title: "主图 01 · 首屏棚拍", scene: "纯底主体正面居中", purity: "纯底边距 98.4%" },
    { slot: 2, title: "主图 02 · 轻音实测", scene: "42dB 环境音对照", purity: "纯底边距 97.9%" },
    { slot: 3, title: "主图 03 · 贴合结构", scene: "微震杯体分解示意", purity: "纯底边距 98.1%" },
    { slot: 4, title: "主图 04 · 夜间场景", scene: "卧室弱光安静陪伴", purity: "纯底边距 96.8%" },
    { slot: 5, title: "主图 05 · 通勤便携", scene: "随身包隐形收纳", purity: "纯底边距 97.4%" },
    { slot: 6, title: "主图 06 · 口径对照", scene: "24mm/27mm 测量图", purity: "纯底边距 98.2%" },
    { slot: 7, title: "主图 07 · 配件清单", scene: "主机+礼盒配件全家福", purity: "纯底边距 98.6%" },
    { slot: 8, title: "主图 08 · 快拆洗护", scene: "3 步冲洗防漏提示", purity: "纯底边距 97.7%" },
    { slot: 9, title: "主图 09 · 材质安全", scene: "食品级液态硅胶说明", purity: "纯底边距 98.0%" },
  ];
  return defs.map((item) => ({
    slot: item.slot,
    title: item.title,
    scene_label: item.scene,
    resolution: "1600×1600",
    border_purity_label: item.purity,
    passed: true,
    status_label: "合格",
  }));
}

function buildStrategyShortVideos(durations?: number[]): StrategyMediaShortVideo[] {
  const dur = (idx: number): number => {
    const raw = durations?.[idx];
    return typeof raw === "number" && Number.isFinite(raw) ? roundMoney2(raw) : 15;
  };
  const scaleSegs = (
    total: number,
    s1: string,
    s2: string,
    s3: string,
  ): StrategyMediaShortVideo["segments"] => {
    const d1 = 3;
    const d2 = 7;
    const d3 = Math.max(0.5, roundMoney2(total - 10));
    const end2 = Math.min(10, total);
    return [
      { window_label: "0–3s", stage_label: "痛点钩子", script: s1, duration_sec: d1 },
      {
        window_label: `4–${end2}s`,
        stage_label: "实测对比",
        script: s2,
        duration_sec: d2,
      },
      {
        window_label: `11–${total}s`,
        stage_label: "行动引导",
        script: s3,
        duration_sec: d3,
      },
    ];
  };

  const defs = [
    {
      id: "VID-M10-01",
      title: "深夜轻音对比款",
      s1: "深夜吸乳怕吵醒宝宝？3 秒听 42dB 实测差异",
      s2: "对比普通机型 58dB，M10 图书馆级轻音贴合更稳",
      s3: "点击领新人礼遇，享 30 天居家安心试用",
    },
    {
      id: "VID-M10-02",
      title: "微震无拉扯穿戴款",
      s1: "传统硬拉扯总不适？微震贴合实拍演示",
      s2: "双尺码软硅胶边贴合曲线，双手解放同步办公",
      s3: "查看 24mm/27mm 口径对照表，一键选对型号",
    },
    {
      id: "VID-M10-03",
      title: "3 步快拆洗护款",
      s1: "配件太多洗到崩溃？M10 仅 4 件快拆实测",
      s2: "对齐卡扣轻推复位，装卸防漏奶比旧款快一倍",
      s3: "搭配备用鸭嘴阀套装下单，换新省心更划算",
    },
  ];

  return defs.map((item, idx) => {
    const total = dur(idx);
    const passed = total > 0 && total <= MAX_SHORT_VIDEO_DURATION_SEC;
    return {
      video_id: item.id,
      title: item.title,
      aspect_ratio: "9:16",
      total_duration_sec: total,
      duration_label: `${total}s`,
      segments: scaleSegs(total, item.s1, item.s2, item.s3),
      compliance_passed: passed,
      status_label: passed ? "合规通过" : "超时需裁剪",
    };
  });
}

function computeStrategyPricingMatrix(
  rate: number,
  symbol: string,
  heroSku: string,
  heroName: string,
  overrideTarget?: number,
  overrideCouponPct?: number,
): StrategyMediaPricingRow[] {
  const isUs = rate === 1.0;
  const mainCost = isUs ? 58.2 : roundMoney2(58.2 * rate);
  const mainBreakeven = isUs ? 94.2 : roundMoney2(94.2 * rate);
  const mainTarget =
    overrideTarget !== undefined
      ? roundMoney2(overrideTarget)
      : isUs
        ? 139.99
        : roundMoney2(139.99 * rate);
  const mainCoupon = overrideCouponPct !== undefined ? overrideCouponPct : 5;
  const mainAfter = roundMoney2(mainTarget * (1 - mainCoupon / 100));
  const mainMarginPct =
    mainAfter > 0
      ? Math.round(((mainAfter - mainBreakeven) / mainAfter) * 1000) / 10
      : 0;
  const mainBelow =
    mainAfter < mainBreakeven || mainMarginPct < STRATEGY_CM3_FLOOR_PCT;

  const bundleCost = roundMoney2(88.6 * rate);
  const bundleBreakeven = roundMoney2(142.0 * rate);
  const bundleTarget = isUs ? 229.99 : roundMoney2(229.99 * rate);
  const bundleCoupon = 8;
  const bundleAfter = roundMoney2(bundleTarget * (1 - bundleCoupon / 100));
  const bundleMarginPct =
    bundleAfter > 0
      ? Math.round(((bundleAfter - bundleBreakeven) / bundleAfter) * 1000) / 10
      : 0;
  const bundleBelow =
    bundleAfter < bundleBreakeven || bundleMarginPct < STRATEGY_CM3_FLOOR_PCT;

  const giftCost = roundMoney2(2.4 * rate);

  const accCost = roundMoney2(6.8 * rate);
  const accBreakeven = roundMoney2(11.5 * rate);
  const accTarget = isUs ? 19.99 : roundMoney2(19.99 * rate);
  const accCoupon = 10;
  const accAfter = roundMoney2(accTarget * (1 - accCoupon / 100));
  const accMarginPct =
    accAfter > 0
      ? Math.round(((accAfter - accBreakeven) / accAfter) * 1000) / 10
      : 0;
  const accBelow =
    accAfter < accBreakeven || accMarginPct < STRATEGY_CM3_FLOOR_PCT;

  return [
    {
      role: "MAIN",
      role_label: "主推单机",
      sku: heroSku,
      title: heroName,
      cost_and_fulfillment_display: formatMoney2(mainCost, symbol),
      breakeven_display: formatMoney2(mainBreakeven, symbol),
      target_price_display: formatMoney2(mainTarget, symbol),
      coupon_label: mainCoupon > 0 ? `减 ${mainCoupon}%` : "无券直卖",
      after_coupon_price_display: formatMoney2(mainAfter, symbol),
      net_margin_pct: mainMarginPct,
      net_margin_display: `${mainMarginPct.toFixed(1)}%`,
      below_floor: mainBelow,
      status_label: mainBelow ? "低于28%红线" : "利润安全",
    },
    {
      role: "BUNDLE",
      role_label: "组合礼盒",
      sku: `${heroSku}-BND`,
      title: "M10 双机+储奶袋礼盒",
      cost_and_fulfillment_display: formatMoney2(bundleCost, symbol),
      breakeven_display: formatMoney2(bundleBreakeven, symbol),
      target_price_display: formatMoney2(bundleTarget, symbol),
      coupon_label: `减 ${bundleCoupon}%`,
      after_coupon_price_display: formatMoney2(bundleAfter, symbol),
      net_margin_pct: bundleMarginPct,
      net_margin_display: `${bundleMarginPct.toFixed(1)}%`,
      below_floor: bundleBelow,
      status_label: bundleBelow ? "低于28%红线" : "高毛利主推",
    },
    {
      role: "GIFT",
      role_label: "0元赠品",
      sku: "SKU-MC-GIFT-BAG",
      title: "便携防尘收纳袋（随单赠）",
      cost_and_fulfillment_display: formatMoney2(giftCost, symbol),
      breakeven_display: formatMoney2(0, symbol),
      target_price_display: formatMoney2(0, symbol),
      coupon_label: "随主品赠送",
      after_coupon_price_display: formatMoney2(0, symbol),
      net_margin_pct: 0,
      net_margin_display: "随单豁免",
      below_floor: false,
      status_label: "0元赠品豁免",
    },
    {
      role: "ACCESSORY",
      role_label: "复购配件",
      sku: "SKU-MC-VALVE-24",
      title: "24mm 备用鸭嘴阀 6 只装",
      cost_and_fulfillment_display: formatMoney2(accCost, symbol),
      breakeven_display: formatMoney2(accBreakeven, symbol),
      target_price_display: formatMoney2(accTarget, symbol),
      coupon_label: `减 ${accCoupon}%`,
      after_coupon_price_display: formatMoney2(accAfter, symbol),
      net_margin_pct: accMarginPct,
      net_margin_display: `${accMarginPct.toFixed(1)}%`,
      below_floor: accBelow,
      status_label: accBelow ? "低于28%红线" : "复购稳健",
    },
  ];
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
  const symbol = normalized.currency_symbol ?? "$";
  const currencyCode = normalized.currency_code ?? "USD";
  const rate = storeCurrencyRate(normalized.store_id);
  const isUs = rate === 1.0;

  const bandMin = isUs ? 119 : Math.round(119 * rate);
  const bandMax = isUs ? 149 : Math.round(149 * rate);
  const breakeven = isUs ? 94.2 : roundMoney2(94.2 * rate);
  const targetPrice =
    opts?.targetPrice !== undefined
      ? roundMoney2(opts.targetPrice)
      : isUs
        ? 139.99
        : roundMoney2(139.99 * rate);
  const sku = opts?.sku?.trim() || DEFAULT_HERO_SKU;
  const sellingPoint = opts?.coreSellingPoint?.trim() || DEFAULT_HERO_SELLING_POINT;
  const counts = getPendingCountsForStore(normalized);

  const bands = [
    {
      band_label: `${symbol}${Math.round(59 * rate)}–${symbol}${Math.round(89 * rate)}`,
      min_price: Math.round(59 * rate),
      max_price: Math.round(89 * rate),
      competitor_count: 14,
      share_pct: 35,
      is_valley: false,
      is_profitable: false,
    },
    {
      band_label: `${symbol}${Math.round(90 * rate)}–${symbol}${Math.round(118 * rate)}`,
      min_price: Math.round(90 * rate),
      max_price: Math.round(118 * rate),
      competitor_count: 9,
      share_pct: 22.5,
      is_valley: false,
      is_profitable: true,
    },
    {
      band_label: `${symbol}${bandMin}–${symbol}${bandMax}`,
      min_price: bandMin,
      max_price: bandMax,
      competitor_count: 3,
      share_pct: 7.5,
      is_valley: true,
      is_profitable: true,
    },
    {
      band_label: `${symbol}${Math.round(150 * rate)}–${symbol}${Math.round(199 * rate)}`,
      min_price: Math.round(150 * rate),
      max_price: Math.round(199 * rate),
      competitor_count: 10,
      share_pct: 25,
      is_valley: false,
      is_profitable: true,
    },
    {
      band_label: `${symbol}${Math.round(200 * rate)}+`,
      min_price: Math.round(200 * rate),
      max_price: Math.round(299 * rate),
      competitor_count: 4,
      share_pct: 10,
      is_valley: false,
      is_profitable: true,
    },
  ];

  return {
    context: {
      tenant_id: normalized.tenant_id,
      store_id: normalized.store_id,
      currency_code: currencyCode,
      currency_symbol: symbol,
      display_name: normalized.display_name,
    },
    hero_product: {
      sku,
      product_name: DEFAULT_HERO_NAME,
      entity_gid: `gid://shopify/Product/${sku}`,
      target_status: "DRAFT",
      core_selling_point: sellingPoint,
      selling_point_converged: !isMultiClaimSellingPoint(sellingPoint),
    },
    decision_cards: {
      opportunity_band_display: `${symbol}${bandMin}–${symbol}${bandMax}`,
      opportunity_band_note: "竞品稀疏且高于保本价，共 3 款在售",
      breakeven_and_target_display: `${formatMoney2(breakeven, symbol)} / ${formatMoney2(targetPrice, symbol)}`,
      breakeven_price: breakeven,
      target_price: targetPrice,
      cm3_floor_pct: STRATEGY_CM3_FLOOR_PCT,
      media_pack_display: "9 张主图 + 3 条短视频",
      media_pack_note: "9 张 1600 方图合格 · 3 条 15s 竖版分镜合规",
    },
    valley_analysis: {
      sample_count: 40,
      top_band_share_pct: 35,
      hhi_index: 2550,
      opportunity_band_label: `${symbol}${bandMin}–${symbol}${bandMax}`,
      opportunity_band_min: bandMin,
      opportunity_band_max: bandMax,
      recommended_price: targetPrice,
      bands,
      summary: `已分析 40 款同类竞品，${symbol}${bandMin}–${symbol}${bandMax} 属于低竞争高毛利机会带，建议定价 ${formatMoney2(targetPrice, symbol)}。`,
    },
    pricing_matrix: computeStrategyPricingMatrix(
      rate,
      symbol,
      sku,
      DEFAULT_HERO_NAME,
      opts?.targetPrice,
      opts?.couponDiscountPct,
    ),
    main_images: buildStrategyMainImages(),
    short_videos: buildStrategyShortVideos(opts?.videoDurations),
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
  const sku = body.sku?.trim() || DEFAULT_HERO_SKU;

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
        : DEFAULT_HERO_SELLING_POINT;
  const sellingPoint = typeof rawSellingPoint === "string" ? rawSellingPoint.trim() : "";
  if (!sellingPoint) {
    throw new ControlPlaneHttpError(422, "核心卖点不能为空，请填写 1 条明确的主卖点。");
  }
  if (isMultiClaimSellingPoint(sellingPoint)) {
    throw new ControlPlaneHttpError(
      422,
      "核心卖点检测到多条卖点堆砌，请收敛为 1 条最能打动买家的单一卖点。",
    );
  }
  const spMedical = containsMedicalClaim(sellingPoint);
  if (spMedical) {
    throw new ControlPlaneHttpError(
      422,
      `核心卖点包含母婴违禁宣称「${spMedical}」，请修改为客观使用体验描述。`,
    );
  }

  if (body.video_scripts) {
    for (const script of body.video_scripts) {
      if (typeof script === "string") {
        const med = containsMedicalClaim(script);
        if (med) {
          throw new ControlPlaneHttpError(
            422,
            `短视频脚本包含母婴违禁宣称「${med}」，已拦截打包生成。`,
          );
        }
      }
    }
  }

  const durations = body.video_durations_sec;
  if (durations) {
    for (let idx = 0; idx < durations.length; idx += 1) {
      const sec = durations[idx];
      if (typeof sec !== "number" || !Number.isFinite(sec) || sec <= 0 || sec > MAX_SHORT_VIDEO_DURATION_SEC) {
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
      `${violatedRow.title} 券后净利率为 ${violatedRow.net_margin_display}，低于 28.0% 安全底线，已拦截生成上架草稿。`,
    );
  }

  const symbol = preview.context.currency_symbol;
  const mainRow = preview.pricing_matrix[0];
  const now = new Date();
  const nowIso = now.toISOString();
  const hh = String(now.getUTCHours()).padStart(2, "0");
  const mm = String(now.getUTCMinutes()).padStart(2, "0");
  const proposalId = generateProposalId("PROP-M10");
  const market =
    normalized.store_id === "str_momcozy_eu"
      ? "EU"
      : normalized.store_id === "str_momcozy_uk"
        ? "UK"
        : normalized.store_id === "str_momcozy_ca"
          ? "CA"
          : "US";

  const proposal: ProposalRecord = {
    proposal_id: proposalId,
    tenant_id: normalized.tenant_id,
    store_id: normalized.store_id,
    entity_gid: `gid://shopify/Product/${sku}`,
    sku_code: sku,
    market,
    title: `新品草稿包：${DEFAULT_HERO_NAME}（9 图 + 3 短视频分镜）`,
    plain_title: `上架草稿：${DEFAULT_HERO_NAME}（${mainRow.target_price_display}）`,
    summary: `已打包 4 角色 SKU 定价、9 张合规主图与 3 条 15s 竖版短视频分镜，仅写入草稿态等待确认。`,
    plain_summary: `单一主卖点「${sellingPoint}」，券后净利率 ${mainRow.net_margin_display}，默认草稿态不直接开售。`,
    plain_category_label: "新品上架草稿",
    plain_impact_label: `目标价 ${mainRow.target_price_display} · 净利率 ${mainRow.net_margin_display}`,
    plain_time_label: `${hh}:${mm}`,
    is_urgent_ad_stop: false,
    plain_exception_note: null,
    plain_comparisons: [
      {
        label: "核心卖点",
        before_text: "尚未创建商品",
        after_text: sellingPoint,
      },
      {
        label: "定价与素材包",
        before_text: "无上架素材包",
        after_text: `${mainRow.target_price_display}（券后 ${mainRow.after_coupon_price_display}）· 9 张主图 + 3 条 15s 竖版短视频（草稿态）`,
      },
    ],
    checkout_check_steps: [
      { title: "违禁医疗宣称扫描", passed: true, detail: "卖点与短视频分镜未检出违规疗效词。" },
      { title: "券后净利率底线核对", passed: true, detail: `主推单机券后净利率 ${mainRow.net_margin_display}，高于 28.0% 红线。` },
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
      target_price: { before: `${symbol}0.00`, after: mainRow.target_price_display },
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
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: `券后净利率 ${mainRow.net_margin_display} >= 28.0%` },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "仅写入草稿态（DRAFT），不影响线上商品" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "4 角色 SKU 定价与赠品规则校验通过" },
    ],
    evidences: [
      {
        evidence_id: `EV-${proposalId}`,
        grade: "E",
        source: "选品定价与素材工厂",
        summary: `机会带 ${preview.decision_cards.opportunity_band_display}，保本 ${formatMoney2(preview.decision_cards.breakeven_price, symbol)}`,
      },
    ],
    cm3_impact: {
      before_cm3_pct: 28.4,
      after_cm3_pct: mainRow.net_margin_pct,
      guardrail_floor_pct: STRATEGY_CM3_FLOOR_PCT,
      delta_pp: roundMoney2(mainRow.net_margin_pct - 28.4),
      estimated_revenue_impact_usd: Math.round(preview.decision_cards.target_price * 120),
      note: "草稿包生成后需负责人确认，支持随时退回修改或撤回。",
    },
    before_snapshot: {
      sku,
      status: "NONE",
      media_pack: "0",
    },
    after_snapshot: {
      sku,
      status: "DRAFT",
      core_selling_point: sellingPoint,
      target_price: mainRow.target_price_display,
      media_pack: "9_images_3_videos",
      actor_id: body.actor_id?.trim() || "l.chen@momcozy.ops",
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
