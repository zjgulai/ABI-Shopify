import type {
  AdActionProposalRequest,
  AdActionProposalResponse,
  AdGroupProfitRow,
  ApproveProposalRequest,
  ApproveProposalResponse,
  CatalogMergeRequest,
  CatalogMergeResponse,
  CatalogOverviewPayload,
  CatalogRevertRequest,
  CatalogRevertResponse,
  CockpitOverviewPayload,
  GrowthOverviewPayload,
  LedgerListResponse,
  ProductDraftProposalRequest,
  ProductDraftProposalResponse,
  ProposalRecord,
  ProposalsListResponse,
  RejectProposalRequest,
  RejectProposalResponse,
  RollbackMutationRequest,
  RollbackMutationResponse,
  StoreIsolationContext,
  VocRewriteProposalRequest,
  VocRewriteProposalResponse,
} from "@/lib/types";
import { proxyControlPlaneJson, resolveControlPlaneBaseUrl } from "./controlPlaneHttp";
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
import { resolveRequestStoreContext, resolveServerPageContext } from "./packLoader";
import {
  normalizeCatalogOverview,
  normalizeCockpitOverview,
  normalizeGrowthOverview,
  normalizeLedgerList,
  normalizeProposalRecord,
  normalizeProposalsList,
} from "./proxyNormalizers";
import { DEFAULT_STORE_CONTEXT } from "./seedData";

export { resolveRequestStoreContext, resolveServerPageContext, ControlPlaneHttpError };
export * from "./controlPlaneWaveClient";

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
    const raw = await proxyControlPlaneJson<unknown>(baseUrl, "/api/v2/cockpit/overview", ctx);
    return normalizeCockpitOverview(raw, ctx);
  }
  return attachPriorityIssues(getOverview(ctx));
}

export async function fetchProposals(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ProposalsListResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyControlPlaneJson<unknown>(baseUrl, "/api/v2/proposals", ctx);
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
    const raw = await proxyControlPlaneJson<unknown>(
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
    return proxyControlPlaneJson<ApproveProposalResponse>(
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
    return proxyControlPlaneJson<RejectProposalResponse>(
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
    return proxyControlPlaneJson<RollbackMutationResponse>(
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
    const raw = await proxyControlPlaneJson<unknown>(baseUrl, "/api/v2/ledger", ctx);
    return normalizeLedgerList(raw, ctx);
  }
  return listLedger(ctx);
}

export async function fetchCatalogOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CatalogOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyControlPlaneJson<unknown>(baseUrl, "/api/v2/catalog/overview", ctx);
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
    return proxyControlPlaneJson<CatalogMergeResponse>(baseUrl, "/api/v2/catalog/recipes/merge", ctx, {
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
    return proxyControlPlaneJson<CatalogRevertResponse>(baseUrl, "/api/v2/catalog/recipes/revert", ctx, {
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
    return proxyControlPlaneJson<ProductDraftProposalResponse>(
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
    const raw = await proxyControlPlaneJson<unknown>(baseUrl, "/api/v2/growth/overview", ctx);
    return normalizeGrowthOverview(raw, ctx);
  }
  return getGrowthOverview(ctx);
}

const AD_ACTION_TO_CONTROL_PLANE: Record<
  AdActionProposalRequest["action"],
  "PAUSE" | "CUT_30" | "SCALE_UP"
> = {
  pause: "PAUSE",
  reduce: "CUT_30",
  scale: "SCALE_UP",
};

export async function submitAdActionProposal(
  body: AdActionProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<AdActionProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const upstreamPayload = {
      campaign_id: body.ad_group_id,
      action_override: AD_ACTION_TO_CONTROL_PLANE[body.action],
      reason: "",
    };
    const rawResp = await proxyControlPlaneJson<Record<string, unknown>>(
      baseUrl,
      "/api/v2/growth/proposals/ad-action",
      ctx,
      { method: "POST", body: JSON.stringify(upstreamPayload) },
    );

    const proposal = normalizeProposalRecord(rawResp.proposal ?? rawResp, ctx);
    const proposalId =
      (typeof rawResp.proposal_id === "string" && rawResp.proposal_id.trim()) ||
      proposal.proposal_id;

    const [freshGrowth, freshProposals] = await Promise.all([
      rawResp.growth && typeof rawResp.growth === "object"
        ? Promise.resolve(normalizeGrowthOverview(rawResp.growth, ctx))
        : fetchGrowthOverview(ctx),
      fetchProposals(ctx),
    ]);

    const pendingCount =
      typeof rawResp.pending_count === "number"
        ? rawResp.pending_count
        : freshProposals.pending_count;
    const pendingL2Count =
      typeof rawResp.pending_l2_count === "number"
        ? rawResp.pending_l2_count
        : freshProposals.pending_l2_count;

    const syncedAdGroups: AdGroupProfitRow[] = freshGrowth.ad_groups.map((row) =>
      row.ad_group_id === body.ad_group_id
        ? { ...row, pending_proposal_id: row.pending_proposal_id ?? proposalId }
        : row,
    );
    const syncedGrowth: GrowthOverviewPayload = {
      ...freshGrowth,
      ad_groups: syncedAdGroups,
      pending_count: pendingCount,
      pending_l2_count: pendingL2Count,
    };
    const matchedGroup: AdGroupProfitRow =
      syncedAdGroups.find((row) => row.ad_group_id === body.ad_group_id) ?? {
        ad_group_id: body.ad_group_id,
        name: proposal.plain_title ?? proposal.title,
        channel: "广告渠道",
        market: proposal.market,
        spend_7d_usd: 0,
        spend_7d_display: `${ctx.currency_symbol ?? "$"}0`,
        real_roas: 0,
        profit_verdict: "已送审",
        verdict_tone: body.action === "scale" ? "PROFIT" : body.action === "reduce" ? "WATCH" : "LOSS",
        recommended_action: body.action,
        recommended_label:
          typeof rawResp.action_label === "string" ? rawResp.action_label : "广告调整",
        action_button_label: "已送审",
        monthly_impact_usd: proposal.cm3_impact.estimated_revenue_impact_usd,
        pending_proposal_id: proposalId,
      };

    return {
      ad_group: matchedGroup,
      proposal,
      growth: syncedGrowth,
      pending_count: pendingCount,
      pending_l2_count: pendingL2Count,
    };
  }
  return createAdActionProposal(body, ctx);
}

export async function submitVocRewriteProposal(
  body: VocRewriteProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<VocRewriteProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyControlPlaneJson<VocRewriteProposalResponse>(
      baseUrl,
      "/api/v2/growth/proposals/voc-rewrite",
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return createVocRewriteProposal(body, ctx);
}
