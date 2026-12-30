import type {
  AdActionProposalRequest,
  AdActionProposalResponse,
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
import { DEFAULT_STORE_CONTEXT } from "./seedData";

function resolveControlPlaneBaseUrl(): string | null {
  const raw = process.env.CONTROL_PLANE_URL?.trim();
  if (!raw) {
    return null;
  }
  return raw.replace(/\/+$/, "");
}

export function resolveRequestStoreContext(headers?: Headers): StoreIsolationContext {
  if (!headers) {
    return DEFAULT_STORE_CONTEXT;
  }
  const tenantId = headers.get("x-tenant-id")?.trim() || DEFAULT_STORE_CONTEXT.tenant_id;
  const storeId = headers.get("x-store-id")?.trim() || DEFAULT_STORE_CONTEXT.store_id;
  const brandId = headers.get("x-brand-id")?.trim() || DEFAULT_STORE_CONTEXT.brand_id;
  const domain =
    headers.get("x-myshopify-domain")?.trim() || DEFAULT_STORE_CONTEXT.myshopify_domain;
  return {
    tenant_id: tenantId,
    brand_id: brandId,
    store_id: storeId,
    myshopify_domain: domain,
    display_name:
      storeId === DEFAULT_STORE_CONTEXT.store_id
        ? DEFAULT_STORE_CONTEXT.display_name
        : `${storeId} (${domain})`,
  };
}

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

export async function fetchCockpitOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CockpitOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<CockpitOverviewPayload>(baseUrl, "/api/v2/cockpit/overview", ctx);
  }
  return getOverview(ctx);
}

export async function fetchProposals(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ProposalsListResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<ProposalsListResponse>(baseUrl, "/api/v2/proposals", ctx);
  }
  return listProposals(ctx);
}

export async function fetchProposalById(
  proposalId: string,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<ProposalRecord> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<ProposalRecord>(
      baseUrl,
      `/api/v2/proposals/${encodeURIComponent(proposalId)}`,
      ctx,
    );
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
    return proxyJson<LedgerListResponse>(baseUrl, "/api/v2/ledger", ctx);
  }
  return listLedger(ctx);
}

export async function fetchCatalogOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): Promise<CatalogOverviewPayload> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyJson<CatalogOverviewPayload>(baseUrl, "/api/v2/catalog/overview", ctx);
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
    return proxyJson<GrowthOverviewPayload>(baseUrl, "/api/v2/growth/overview", ctx);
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

export { ControlPlaneHttpError };
