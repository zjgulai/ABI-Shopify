import type {
  ApproveProposalRequest,
  ApproveProposalResponse,
  CockpitOverviewPayload,
  LedgerListResponse,
  ProposalRecord,
  ProposalsListResponse,
  RejectProposalRequest,
  RejectProposalResponse,
  RollbackMutationRequest,
  RollbackMutationResponse,
  StoreIsolationContext,
} from "@/lib/types";
import {
  ControlPlaneHttpError,
  approveProposal,
  getOverview,
  getProposal,
  listLedger,
  listProposals,
  rejectProposal,
  rollbackMutation,
} from "./controlPlaneStore";
import { DEFAULT_STORE_CONTEXT } from "./seedData";

/**
 * Server-only BFF client.
 * Browser bundles never receive Shopify tokens or upstream control-plane credentials.
 * When CONTROL_PLANE_URL is set, requests are forwarded server-side with injected
 * x-tenant-id / x-store-id isolation headers.
 */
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
    let detail = `Control plane error (${resp.status})`;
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

export { ControlPlaneHttpError };
