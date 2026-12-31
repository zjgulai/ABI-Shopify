import type {
  AdActionProposalRequest,
  AdActionProposalResponse,
  AddExceptionRequest,
  AddExceptionResponse,
  ApproveProposalRequest,
  ApproveProposalResponse,
  CatalogMergeRequest,
  CatalogMergeResponse,
  CatalogOverviewPayload,
  CatalogRevertRequest,
  CatalogRevertResponse,
  CatalogStrategyMediaPayload,
  ClearanceProposeResponse,
  CockpitOverviewPayload,
  FinancePeriod,
  FinanceReconciliationPayload,
  FulfillmentOverviewPayload,
  GovernanceOverviewPayload,
  GrowthOverviewPayload,
  LaunchpadCompleteResponse,
  LaunchpadMode,
  LaunchpadRunE2EResponse,
  LaunchpadStatePayload,
  LedgerListResponse,
  OnboardingActivationPlan,
  OnboardingApplyResponse,
  OnboardingProfileInput,
  OrderActionRequest,
  OrderActionResponse,
  PacksListResponse,
  ProductDraftProposalRequest,
  ProductDraftProposalResponse,
  ProposalRecord,
  ProposalsListResponse,
  RejectProposalRequest,
  RejectProposalResponse,
  RetentionActionRequest,
  RetentionActionResponse,
  RetentionOverviewPayload,
  ReturnRouteResponse,
  ReverifyTickResponse,
  RollbackMutationRequest,
  RollbackMutationResponse,
  RoutineDryRunResponse,
  RoutinesOverviewPayload,
  RoutineToggleResponse,
  SopSearchResponse,
  StoreIsolationContext,
  StoresListResponse,
  StrategyMediaPackageDraftRequest,
  StrategyMediaPackageDraftResponse,
  SyncSourcesResponse,
  VocRewriteProposalRequest,
  VocRewriteProposalResponse,
} from "@/lib/types";
import {
  ControlPlaneHttpError,
  approveProposal,
  createAdActionProposal,
  createProductDraftProposal,
  createVocRewriteProposal,
  getCatalogOverview,
  getGrowthOverview,
  getOverview,
  getProposal,
  listLedger,
  listProposals,
  mergeCatalogRecipes,
  rejectProposal,
  revertCatalogRecipes,
  rollbackMutation,
} from "./controlPlaneStore";
import {
  normalizeCatalogOverview,
  normalizeCockpitOverview,
  normalizeFinanceReconciliation,
  normalizeFulfillmentOverview,
  normalizeGovernanceOverview,
  normalizeGrowthOverview,
  normalizeLaunchpadState,
  normalizeLedgerList,
  normalizeProposalRecord,
  normalizeProposalsList,
  normalizeRetentionOverview,
  normalizeRoutinesOverview,
  normalizeStoresList,
  normalizeStrategyMediaPackageResponse,
  normalizeStrategyMediaPayload,
} from "./proxyNormalizers";
import { DEFAULT_STORE_CONTEXT } from "./seedData";
import { computeOnboardingPlanLocal } from "./onboardingLocal";
import {
  buildPacksListResponse,
  resolvePackForContext,
  resolveRequestStoreContext,
  resolveServerPageContext,
} from "./packLoader";
import {
  addGovernanceException,
  applyOnboardingPlanToScope,
  completeLaunchpad,
  createStrategyMediaPackageDraft,
  dryRunRoutine,
  getCatalogStrategyMedia,
  getFinanceReconciliation,
  getFulfillmentOverview,
  getGovernanceOverview,
  getLaunchpadState,
  getRetentionOverview,
  getRoutinesOverview,
  handleFulfillmentOrderAction,
  listStores,
  proposeClearanceForSku,
  routeReturnCategory,
  runLaunchpadStep5E2E,
  searchGovernanceSop,
  setLaunchpadMode,
  syncGovernanceSources,
  tickDueReverifyItems,
  toggleRoutineState,
  triggerRetentionAction,
} from "./wave4Store";

function resolveControlPlaneBaseUrl(): string | null {
  const raw = process.env.CONTROL_PLANE_URL?.trim();
  if (!raw) {
    return null;
  }
  return raw.replace(/\/+$/, "");
}

export { resolveRequestStoreContext, resolveServerPageContext };

async function proxyJson<T>(
  baseUrl: string,
  path: string,
  ctx: StoreIsolationContext,
  init?: RequestInit,
): Promise<T> {
  const resp = await fetch(`${baseUrl}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      "content-type": "application/json",
      "x-tenant-id": ctx.tenant_id,
      "x-store-id": ctx.store_id,
      "x-brand-id": ctx.brand_id,
      "x-myshopify-domain": ctx.myshopify_domain,
      ...(init?.headers ?? {}),
    },
  });
  const text = await resp.text();
  if (!resp.ok) {
    let detail = `控制服务异常 (${resp.status})`;
    try {
      const parsed = JSON.parse(text) as { detail?: unknown };
      if (typeof parsed.detail === "string" && parsed.detail.trim()) {
        detail = parsed.detail;
      }
    } catch {
      if (text.trim()) {
        detail = text.trim().slice(0, 240);
      }
    }
    throw new ControlPlaneHttpError(resp.status, detail);
  }
  return JSON.parse(text) as T;
}

function attachPriorityIssues(payload: CockpitOverviewPayload): CockpitOverviewPayload {
  if (Array.isArray(payload.priority_issues) && payload.priority_issues.length > 0) {
    return payload;
  }
  return {
    ...payload,
    priority_issues: payload.scqa_rows.map((row) => ({
      priority: row.priority,
      title: row.plain_title ?? row.title,
      action_label: row.plain_action_label ?? "查看方案",
      action_href:
        row.action_href ?? `/approvals?proposal=${encodeURIComponent(row.linked_proposal_id)}`,
      market: row.market,
      summary: row.situation_summary,
      monthly_loss_usd: row.expected_value_usd,
      monthly_loss_display: row.expected_value_display,
      priority_label: row.status_label,
      affected_skus: row.affected_skus,
      linked_proposal_id: row.linked_proposal_id,
      status_label: row.status_label,
    })),
  };
}

export async function fetchCockpitOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CockpitOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/cockpit/overview", ctx);
    return normalizeCockpitOverview(raw, ctx);
  }
  return attachPriorityIssues(getOverview(ctx));
}

export async function fetchProposals(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ProposalsListResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/proposals", ctx);
    return normalizeProposalsList(raw, ctx);
  }
  return listProposals(ctx);
}

export async function fetchProposalById(
  proposalId: string,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ProposalRecord> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(
      baseUrl,
      `/api/v2/proposals/${encodeURIComponent(proposalId)}`,
      ctx,
    );
    return normalizeProposalRecord(raw, ctx);
  }
  return getProposal(proposalId, ctx);
}

export async function submitProposalApproval(
  proposalId: string,
  body: ApproveProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ApproveProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<ApproveProposalResponse>(
      baseUrl,
      `/api/v2/proposals/${encodeURIComponent(proposalId)}/approve`,
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return approveProposal(proposalId, body, ctx);
}

export async function submitProposalRejection(
  proposalId: string,
  body: RejectProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<RejectProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<RejectProposalResponse>(
      baseUrl,
      `/api/v2/proposals/${encodeURIComponent(proposalId)}/reject`,
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return rejectProposal(proposalId, body, ctx);
}

export async function submitMutationRollback(
  mutationId: string,
  body: RollbackMutationRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<RollbackMutationResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<RollbackMutationResponse>(
      baseUrl,
      `/api/v2/ledger/${encodeURIComponent(mutationId)}/rollback`,
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return rollbackMutation(mutationId, body, ctx);
}

export async function fetchLedger(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<LedgerListResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/ledger", ctx);
    return normalizeLedgerList(raw, ctx);
  }
  return listLedger(ctx);
}

export async function fetchCatalogOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CatalogOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/catalog/overview", ctx);
    return normalizeCatalogOverview(raw, ctx);
  }
  return getCatalogOverview(ctx);
}

export async function submitCatalogRecipeMerge(
  body: CatalogMergeRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CatalogMergeResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<CatalogMergeResponse>(baseUrl, "/api/v2/catalog/recipes/merge", ctx, {
      method: "POST",
      body: JSON.stringify(body),
    });
  }
  return mergeCatalogRecipes(body, ctx);
}

export async function submitCatalogRecipeRevert(
  body: CatalogRevertRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CatalogRevertResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<CatalogRevertResponse>(baseUrl, "/api/v2/catalog/recipes/revert", ctx, {
      method: "POST",
      body: JSON.stringify(body),
    });
  }
  return revertCatalogRecipes(body, ctx);
}

export async function submitProductDraftProposal(
  sku: string,
  body: ProductDraftProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ProductDraftProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<ProductDraftProposalResponse>(
      baseUrl,
      `/api/v2/catalog/products/${encodeURIComponent(sku)}/draft-proposal`,
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return createProductDraftProposal(sku, body, ctx);
}

export async function fetchGrowthOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<GrowthOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/growth/overview", ctx);
    return normalizeGrowthOverview(raw, ctx);
  }
  return getGrowthOverview(ctx);
}

export async function submitAdActionProposal(
  body: AdActionProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<AdActionProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<AdActionProposalResponse>(
      baseUrl,
      "/api/v2/growth/proposals/ad-action",
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return createAdActionProposal(body, ctx);
}

export async function submitVocRewriteProposal(
  body: VocRewriteProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<VocRewriteProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<VocRewriteProposalResponse>(
      baseUrl,
      "/api/v2/growth/proposals/voc-rewrite",
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return createVocRewriteProposal(body, ctx);
}

/* ---------- Wave 4 Dual-Mode BFF Client Methods ---------- */

export async function fetchStoresList(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<StoresListResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/stores", ctx);
    return normalizeStoresList(raw, ctx);
  }
  return listStores(ctx);
}

export async function fetchFinanceReconciliation(
  period: FinancePeriod,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<FinanceReconciliationPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(
      baseUrl,
      `/api/v2/finance/reconciliation?period=${encodeURIComponent(period)}`,
      ctx,
    );
    return normalizeFinanceReconciliation(raw, period, ctx);
  }
  return getFinanceReconciliation(period, ctx);
}

export async function fetchLaunchpadState(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<LaunchpadStatePayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/launchpad/state", ctx);
    return normalizeLaunchpadState(raw, ctx);
  }
  return getLaunchpadState(ctx);
}

export async function submitLaunchpadMode(
  mode: LaunchpadMode,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<LaunchpadStatePayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/launchpad/mode", ctx, {
      method: "POST",
      body: JSON.stringify({ mode }),
    });
    return normalizeLaunchpadState(raw, ctx);
  }
  return setLaunchpadMode(mode, ctx);
}

export async function submitLaunchpadStep5E2E(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<LaunchpadRunE2EResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<Record<string, unknown>>(
      baseUrl,
      "/api/v2/launchpad/run-step5-e2e",
      ctx,
      { method: "POST", body: JSON.stringify({}) },
    );
    const state = normalizeLaunchpadState(raw.state ?? raw, ctx);
    const passed = Boolean(state.step5_e2e_result?.passed);
    return {
      passed,
      result: state.step5_e2e_result ?? {
        passed,
        ran_at: "刚刚",
        summary: "模拟下单压测完成",
        steps: [],
      },
      state,
    };
  }
  return runLaunchpadStep5E2E(ctx);
}

export async function submitLaunchpadComplete(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<LaunchpadCompleteResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<Record<string, unknown>>(
      baseUrl,
      "/api/v2/launchpad/complete",
      ctx,
      { method: "POST", body: JSON.stringify({}) },
    );
    const state = normalizeLaunchpadState(raw.state ?? raw, ctx);
    return {
      unlocked: Boolean(raw.unlocked ?? true),
      store_status: state.store_status,
      message: `${state.context.display_name} 已正式开站移交。`,
      state,
    };
  }
  return completeLaunchpad(ctx);
}

export async function fetchRoutinesOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<RoutinesOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/routines/overview", ctx);
    return normalizeRoutinesOverview(raw, ctx);
  }
  return getRoutinesOverview(ctx);
}

export async function submitRoutineToggle(
  routineId: string,
  enabled: boolean | undefined,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<RoutineToggleResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<RoutineToggleResponse>(
      baseUrl,
      `/api/v2/routines/${encodeURIComponent(routineId)}/toggle`,
      ctx,
      { method: "POST", body: JSON.stringify(enabled === undefined ? {} : { enabled }) },
    );
  }
  return toggleRoutineState(routineId, enabled, ctx);
}

export async function submitRoutineDryRun(
  routineId: string,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<RoutineDryRunResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<RoutineDryRunResponse>(
      baseUrl,
      `/api/v2/routines/${encodeURIComponent(routineId)}/dry-run`,
      ctx,
      { method: "POST", body: JSON.stringify({}) },
    );
  }
  return dryRunRoutine(routineId, ctx);
}

export async function submitReverifyTick(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ReverifyTickResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<ReverifyTickResponse>(baseUrl, "/api/v2/routines/reverify/tick", ctx, {
      method: "POST",
      body: JSON.stringify({}),
    });
  }
  return tickDueReverifyItems(ctx);
}

export async function fetchFulfillmentOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<FulfillmentOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/fulfillment/overview", ctx);
    return normalizeFulfillmentOverview(raw, ctx);
  }
  return getFulfillmentOverview(ctx);
}

function isWildcardLike(raw: string): boolean {
  const lower = raw.trim().toLowerCase();
  if (lower.includes("*") || lower === "all" || lower === "全部" || lower === "全部商品" || lower === "所有商品") {
    return true;
  }
  return /^all\b/.test(lower) || /\ball\s+products\b/.test(lower);
}

function toCanonicalOrderAction(action: string): string {
  const key = action.trim().toLowerCase();
  switch (key) {
    case "verify_release":
    case "release":
      return "RELEASE";
    case "verify":
      return "VERIFY";
    case "hold_review":
    case "hold":
      return "HOLD";
    case "escalate_3pl":
      return "ESCALATE_3PL";
    default:
      return action.trim().toUpperCase();
  }
}

function toCanonicalReturnCategory(category: string): string {
  const key = category.trim().toLowerCase();
  switch (key) {
    case "buyer_expectation":
    case "buyer_misunderstanding":
      return "BUYER_MISUNDERSTANDING";
    case "quality_defect":
      return "QUALITY_DEFECT";
    case "suspected_abuse":
    case "suspected_return_abuse":
      return "SUSPECTED_RETURN_ABUSE";
    case "normal_return":
      return "NORMAL_RETURN";
    default:
      return category.trim().toUpperCase();
  }
}

function toCanonicalSopGroup(group: string): string | null {
  const trimmed = group.trim();
  if (!trimmed || trimmed.toLowerCase() === "all" || trimmed === "全部") {
    return null;
  }
  switch (trimmed.toLowerCase()) {
    case "setup":
      return "建站与上架";
    case "growth":
      return "转化与广告";
    case "review":
      return "复盘与闭环";
    case "emergency":
      return "应急与安全";
    default:
      return trimmed;
  }
}

function toUiSopGroupKey(raw: string): "setup" | "growth" | "review" | "emergency" {
  switch (raw.trim()) {
    case "建站与上架":
    case "setup":
      return "setup";
    case "转化与广告":
    case "growth":
      return "growth";
    case "应急与安全":
    case "emergency":
      return "emergency";
    default:
      return "review";
  }
}

export async function submitFulfillmentOrderAction(
  orderId: string,
  body: OrderActionRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<OrderActionResponse> {
  let normalizedOrderId = orderId;
  try {
    normalizedOrderId = decodeURIComponent(orderId);
  } catch {
    normalizedOrderId = orderId;
  }
  normalizedOrderId = normalizedOrderId.trim();
  if (/^[A-Z]{2,4}-\d+$/i.test(normalizedOrderId)) {
    normalizedOrderId = `#${normalizedOrderId.toUpperCase()}`;
  }

  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const canonicalAction = toCanonicalOrderAction(body.action);
    const rawResp = await proxyJson<{
      order_id: string;
      action: string;
      note?: string;
      updated_at?: string;
    }>(
      baseUrl,
      `/api/v2/fulfillment/orders/${encodeURIComponent(normalizedOrderId)}/action`,
      ctx,
      {
        method: "POST",
        body: JSON.stringify({ action: canonicalAction, note: body.note ?? "" }),
      },
    );
    const label =
      rawResp.action === "ESCALATE_3PL"
        ? "已催办 3PL"
        : rawResp.action === "RELEASE"
          ? "已核验放行"
          : rawResp.action === "VERIFY"
            ? "已人工复核"
            : "已继续挂起";
    return {
      order_id: rawResp.order_id,
      action: rawResp.action,
      note: rawResp.note ?? "",
      updated_at: rawResp.updated_at,
      message: `${label}：${rawResp.order_id}`,
      item: {
        object_id: rawResp.order_id,
        object_kind: rawResp.action === "ESCALATE_3PL" ? "WAREHOUSE_SLA" : "ORDER",
        title: rawResp.order_id,
        subtitle: "",
        risk_type_label: label,
        risk_tone: rawResp.action === "HOLD" ? "HIGH" : "INFO",
        situation_summary: rawResp.note ?? "",
        suggestion: label,
        action_label: label,
        handled_status: label,
      },
    };
  }
  return handleFulfillmentOrderAction(normalizedOrderId, body, ctx);
}

export async function submitFulfillmentClearancePropose(
  sku: string,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ClearanceProposeResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<ClearanceProposeResponse>(
      baseUrl,
      `/api/v2/fulfillment/clearance/${encodeURIComponent(sku)}/propose`,
      ctx,
      { method: "POST", body: JSON.stringify({}) },
    );
  }
  return proposeClearanceForSku(sku, ctx);
}

export async function submitFulfillmentReturnRoute(
  category: string,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ReturnRouteResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const canonicalCat = toCanonicalReturnCategory(category);
    const rawResp = await proxyJson<{
      category: string;
      action_type: string;
      bucket: Record<string, unknown>;
      proposal_id: string | null;
      pending_count: number;
    }>(
      baseUrl,
      `/api/v2/fulfillment/returns/${encodeURIComponent(canonicalCat)}/route`,
      ctx,
      { method: "POST", body: JSON.stringify({}) },
    );
    const uiBucketKey =
      rawResp.category === "QUALITY_DEFECT"
        ? "quality_defect"
        : rawResp.category === "SUSPECTED_RETURN_ABUSE"
          ? "suspected_abuse"
          : "buyer_expectation";
    const countVal = typeof rawResp.bucket?.count === "number" ? rawResp.bucket.count : 0;
    const shareVal = rawResp.bucket?.share_pct !== undefined ? String(rawResp.bucket.share_pct) : "0";
    const reasons = Array.isArray(rawResp.bucket?.sample_reasons)
      ? rawResp.bucket.sample_reasons.map((r) => String(r)).join("；")
      : "";
    return {
      category: rawResp.category,
      action_type: rawResp.action_type,
      proposal_id: rawResp.proposal_id,
      pending_count: rawResp.pending_count,
      pending_l2_count: rawResp.pending_count,
      message: rawResp.proposal_id
        ? `已将退货归因 ${rawResp.category} 转为待确认提案（${rawResp.proposal_id}）。`
        : `已完成退货归因 ${rawResp.category} 分流（${rawResp.action_type}）。`,
      bucket: {
        category_key: uiBucketKey,
        title: rawResp.category,
        share_label: `${shareVal}% · ${countVal} 单`,
        order_count: countVal,
        sample_reason: reasons,
        action_label: rawResp.action_type,
        routed_status: rawResp.proposal_id ? `已转改稿 (${rawResp.proposal_id})` : rawResp.action_type,
      },
    };
  }
  return routeReturnCategory(category, ctx);
}

export async function fetchRetentionOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<RetentionOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/retention/overview", ctx);
    return normalizeRetentionOverview(raw, ctx);
  }
  return getRetentionOverview(ctx);
}

export async function submitRetentionAction(
  body: RetentionActionRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<RetentionActionResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const actionKey =
      body.action_key?.trim() ||
      (body.action_type && body.target_id
        ? `${body.action_type}:${body.target_id}`
        : body.action_type || "");
    const rawResp = await proxyJson<{
      status: string;
      action_key: string;
      proposal_id: string;
      pending_count: number;
    }>(baseUrl, "/api/v2/retention/actions", ctx, {
      method: "POST",
      body: JSON.stringify({
        action_key: actionKey,
        title: body.title ?? null,
        note: body.note ?? "",
      }),
    });
    return {
      status: rawResp.status,
      action_key: rawResp.action_key,
      proposal_id: rawResp.proposal_id,
      pending_count: rawResp.pending_count,
      pending_l2_count: rawResp.pending_count,
      message: `已创建复购留存方案（${rawResp.proposal_id}），请前往「待我确认」。`,
    };
  }
  return triggerRetentionAction(body, ctx);
}

export async function fetchGovernanceOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<GovernanceOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/governance/overview", ctx);
    return normalizeGovernanceOverview(raw, ctx);
  }
  return getGovernanceOverview(ctx);
}

export async function submitGovernanceException(
  body: AddExceptionRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<AddExceptionResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const scopeText = body.scope_label?.trim() ?? "";
    const rawTarget = body.target_field?.trim() || body.field_rule?.trim() || "";
    const targetField =
      scopeText && isWildcardLike(scopeText) ? "*" : rawTarget;
    const expiresRaw = body.expires_at.trim();
    const expiresAt = /^\d{4}-\d{2}-\d{2}$/.test(expiresRaw)
      ? `${expiresRaw}T23:59:59+00:00`
      : expiresRaw;
    const entitySelector =
      body.entity_selector && Object.keys(body.entity_selector).length > 0
        ? body.entity_selector
        : { scope: scopeText || rawTarget };
    const canonicalBody = {
      tenant_id: body.tenant_id?.trim() || ctx.tenant_id,
      store_id: body.store_id?.trim() || ctx.store_id,
      entity_selector: entitySelector,
      rule_code: body.rule_code?.trim() || "UI_SCOPED_EXCEPTION",
      target_field: targetField,
      reason_code: body.reason_code?.trim() || body.note?.trim() || "TEMPORARY_OPS_EXEMPTION",
      approved_by: body.approved_by?.trim() || resolvePackForContext(ctx).brand.operator_handle,
      expires_at: expiresAt,
    };
    const rawResp = await proxyJson<{
      entity_selector?: Record<string, unknown>;
      rule_code?: string;
      target_field?: string;
      reason_code?: string;
      approved_by?: string;
      expires_at?: string;
      exception_id?: string;
    }>(baseUrl, "/api/v2/governance/exceptions", ctx, {
      method: "POST",
      body: JSON.stringify(canonicalBody),
    });
    const outExpiry = String(rawResp.expires_at ?? expiresAt);
    const outScope =
      scopeText ||
      Object.entries(rawResp.entity_selector ?? entitySelector)
        .map(([k, v]) => `${k}=${String(v)}`)
        .join(", ");
    const outRule = String(rawResp.target_field ?? targetField);
    return {
      ...rawResp,
      exception: {
        exception_id: rawResp.exception_id ?? `EXC-${Date.now()}`,
        scope_label: outScope,
        field_rule: outRule,
        expires_at: outExpiry.slice(0, 10),
        expires_display: outExpiry.slice(0, 10),
        is_expiring_soon: false,
        note: String(rawResp.reason_code ?? canonicalBody.reason_code),
      },
    };
  }
  return addGovernanceException(body, ctx);
}

export async function submitGovernanceSyncSources(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<SyncSourcesResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<SyncSourcesResponse>(baseUrl, "/api/v2/governance/sync-sources", ctx, {
      method: "POST",
      body: JSON.stringify({}),
    });
  }
  return syncGovernanceSources(ctx);
}

export async function fetchGovernanceSopSearch(
  query: string,
  group: string,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<SopSearchResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const qs = new URLSearchParams();
    if (query.trim()) {
      qs.set("q", query.trim());
    }
    const canonicalGroup = toCanonicalSopGroup(group);
    if (canonicalGroup) {
      qs.set("group", canonicalGroup);
    }
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    const rawResp = await proxyJson<{
      query?: string;
      group?: string | null;
      items?: Array<Record<string, unknown>>;
      featured_basis_cards?: Array<Record<string, unknown>>;
      basis_summary?: {
        platform_regulation_count: number;
        store_empirical_count: number;
        operational_guardrail_count: number;
        total_basis_count: number;
      };
    }>(baseUrl, `/api/v2/governance/sop-search${suffix}`, ctx);
    const items = Array.isArray(rawResp.items) ? rawResp.items : [];
    const cards = Array.isArray(rawResp.featured_basis_cards) ? rawResp.featured_basis_cards : [];
    const sopItems = items.map((item, idx) => {
      const grpRaw = String(item.group ?? "复盘与闭环");
      return {
        sop_id: String(item.item_id ?? `SOP-${idx}`),
        code: String(item.code ?? ""),
        group_key: toUiSopGroupKey(grpRaw),
        group_label: grpRaw,
        title: String(item.plain_title ?? item.raw_node_name ?? ""),
        bound_summary: String(item.gate_label ?? item.target_route ?? ""),
        action_label: "查看规则",
        kind: (String(item.kind ?? "").includes("LOOP") ? "LOOP" : "NODE") as "NODE" | "LOOP",
      };
    });
    const complianceRules = cards.map((card, idx) => {
      const badge = String(card.badge_label ?? card.rule_tier ?? "参考依据");
      const sourceText = String(card.source_label ?? card.tier_label ?? "合规依据");
      return {
        rule_id: String(card.card_id ?? `CMP-${idx}`),
        source_type: (sourceText.includes("实测") || sourceText.includes("经验")
          ? "EMPIRICAL"
          : "PLATFORM") as "PLATFORM" | "EMPIRICAL",
        source_label: sourceText,
        badge_label: badge,
        title: String(card.title ?? ""),
        summary: String(card.summary ?? card.detail ?? ""),
        group_key: toUiSopGroupKey(String(card.group ?? "setup")),
      };
    });
    return {
      query: String(rawResp.query ?? query.trim()),
      group: rawResp.group ? String(rawResp.group) : "all",
      sop_items: sopItems,
      compliance_rules: complianceRules,
      total_matches: sopItems.length + complianceRules.length,
      items,
      featured_basis_cards: cards,
      basis_summary: rawResp.basis_summary ?? {
        platform_regulation_count: 142,
        store_empirical_count: 89,
        operational_guardrail_count: 34,
        total_basis_count: 265,
      },
    };
  }
  return searchGovernanceSop(query, group, ctx);
}

/* ---------- Wave 8 Packs & Smart Onboarding Dual-Mode BFF Client Methods ---------- */

export async function fetchPacksList(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<PacksListResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    try {
      const raw = await proxyJson<Partial<PacksListResponse>>(baseUrl, "/api/v2/packs", ctx);
      if (Array.isArray(raw.brands) && raw.brands.length > 0) {
        const local = buildPacksListResponse(ctx);
        return {
          active_brand_id: raw.active_brand_id || local.active_brand_id,
          active_store_id: raw.active_store_id || local.active_store_id,
          verticals: Array.isArray(raw.verticals) && raw.verticals.length > 0 ? raw.verticals : local.verticals,
          brands: raw.brands.map((b) => {
            const matchLocal = local.brands.find((lb) => lb.brand_id === b.brand_id);
            const merged = matchLocal
              ? { ...matchLocal, ...b, stores: b.stores?.length ? b.stores : matchLocal.stores }
              : b;
            const floorNum = Number(merged.cm3_floor ?? matchLocal?.cm3_floor ?? 0.28);
            const floorPctNum = Number(
              merged.cm3_floor_pct ?? (Number.isFinite(floorNum) ? Math.round(floorNum * 1000) / 10 : 28.0),
            );
            return {
              ...merged,
              cm3_floor: Number.isFinite(floorNum) ? floorNum : 0.28,
              cm3_floor_pct: Number.isFinite(floorPctNum) ? floorPctNum : 28.0,
            };
          }),
        };
      }
    } catch {
      // Fall back to shared local packs/ JSON if upstream has not enabled /api/v2/packs
    }
  }
  return buildPacksListResponse(ctx);
}

export async function submitOnboardingRecommend(
  body: OnboardingProfileInput,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<OnboardingActivationPlan> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<Record<string, unknown>>(
      baseUrl,
      "/api/v2/onboarding/recommend",
      ctx,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    );
    const planObj = (raw.plan && typeof raw.plan === "object" ? raw.plan : raw) as Record<string, unknown>;
    const resolvedPack = resolvePackForContext(ctx);
    return {
      ...(planObj as unknown as OnboardingActivationPlan),
      cm3_floor: Number(planObj.cm3_floor ?? resolvedPack.brand.cm3_floor),
      cm3_floor_pct: Number(planObj.cm3_floor_pct ?? resolvedPack.cm3FloorPct),
    };
  }
  return computeOnboardingPlanLocal(body, ctx);
}

export async function submitOnboardingApply(
  body: OnboardingProfileInput,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<OnboardingApplyResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<Record<string, unknown>>(
      baseUrl,
      "/api/v2/onboarding/apply",
      ctx,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    );
    const planObj = (raw.plan && typeof raw.plan === "object" ? raw.plan : {}) as Record<string, unknown>;
    const fallbackPlan = computeOnboardingPlanLocal(body, ctx);
    const plan: OnboardingActivationPlan =
      typeof planObj.enabled_routine_count === "number"
        ? {
            ...(planObj as unknown as OnboardingActivationPlan),
            cm3_floor: Number(planObj.cm3_floor ?? fallbackPlan.cm3_floor),
            cm3_floor_pct: Number(planObj.cm3_floor_pct ?? fallbackPlan.cm3_floor_pct),
          }
        : fallbackPlan;
    return {
      applied: Boolean(raw.applied ?? true),
      tenant_id: typeof raw.tenant_id === "string" ? raw.tenant_id : ctx.tenant_id,
      store_id: typeof raw.store_id === "string" ? raw.store_id : ctx.store_id,
      brand_id: typeof raw.brand_id === "string" ? raw.brand_id : (plan.brand_id ?? ctx.brand_id),
      enabled_routine_count:
        typeof raw.enabled_routine_count === "number"
          ? raw.enabled_routine_count
          : plan.enabled_routine_count,
      paused_routine_count:
        typeof raw.paused_routine_count === "number"
          ? raw.paused_routine_count
          : plan.paused_routine_count,
      enabled_routine_ids: Array.isArray(raw.enabled_routine_ids)
        ? (raw.enabled_routine_ids as string[])
        : plan.enabled_routine_ids,
      paused_routine_ids: Array.isArray(raw.paused_routine_ids)
        ? (raw.paused_routine_ids as string[])
        : plan.paused_routine_ids,
      allowed_l3_actions: Array.isArray(raw.allowed_l3_actions)
        ? (raw.allowed_l3_actions as string[])
        : plan.allowed_l3_actions,
      plan,
      message:
        typeof raw.message === "string" && raw.message.trim()
          ? raw.message
          : `已应用画像方案：开启 ${plan.enabled_routine_count} 项、暂停 ${plan.paused_routine_count} 项巡检。`,
    };
  }
  const plan = computeOnboardingPlanLocal(body, ctx);
  return applyOnboardingPlanToScope(plan, ctx);
}

/* ---------- Wave 5 Screen 14 Dual-Mode BFF Client Methods ---------- */

export async function fetchCatalogStrategyMedia(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CatalogStrategyMediaPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(baseUrl, "/api/v2/catalog/strategy-media", ctx);
    return normalizeStrategyMediaPayload(raw, ctx);
  }
  return getCatalogStrategyMedia(ctx);
}

export async function submitCatalogStrategyMediaPackageDraft(
  body: StrategyMediaPackageDraftRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<StrategyMediaPackageDraftResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyJson<unknown>(
      baseUrl,
      "/api/v2/catalog/strategy-media/package-draft",
      ctx,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    );
    return normalizeStrategyMediaPackageResponse(raw, ctx);
  }
  return createStrategyMediaPackageDraft(body, ctx);
}

export { ControlPlaneHttpError };
