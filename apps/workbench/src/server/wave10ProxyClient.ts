import type { StoreIsolationContext } from "@/lib/types";
import type {
  AbEvaluateResponse,
  AddressFixProposalRequest,
  AddressFixProposalResponse,
  AeoEntityResponse,
  CommercialLeaksResponse,
  CsvColdStartResponse,
  CsvDiagnoseRequest,
  DisableLeakedCodeRequest,
  DisableLeakedCodeResponse,
  PoReplenishProposalRequest,
  PoReplenishProposalResponse,
  SupplyDefenseResponse,
} from "@/lib/wave10Types";
import { ControlPlaneHttpError } from "./httpError";
import {
  buildAeoProductEntityLocal,
  evaluateAbExperimentLocal,
  getCommercialLeaksLocal,
  getSupplyDefenseLocal,
  proposeAddressFixLocal,
  proposeDisableLeakedCodeLocal,
  proposePoReplenishLocal,
  runCsvColdStartLocal,
} from "./wave10CommercialLocal";

function resolveControlPlaneBaseUrl(): string | null {
  const raw = process.env.CONTROL_PLANE_URL?.trim();
  if (!raw) return null;
  return raw.replace(/\/+$/, "");
}

async function proxyWave10Json<T>(
  baseUrl: string,
  routePath: string,
  ctx: StoreIsolationContext,
  init?: RequestInit,
): Promise<T> {
  const resp = await fetch(`${baseUrl}${routePath}`, {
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
      if (text.trim()) detail = text.trim().slice(0, 240);
    }
    throw new ControlPlaneHttpError(resp.status, detail);
  }
  return JSON.parse(text) as T;
}

function attachCartonAlias(payload: SupplyDefenseResponse): SupplyDefenseResponse {
  return {
    ...payload,
    carton_check_summary: payload.carton_check_summary ?? payload.multi_carton_bom,
  };
}

export async function submitCsvDiagnose(
  body: CsvDiagnoseRequest,
  ctx: StoreIsolationContext,
): Promise<CsvColdStartResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyWave10Json<CsvColdStartResponse>(
      baseUrl,
      "/api/v2/launchpad/csv-diagnose",
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return runCsvColdStartLocal(body, ctx);
}

export async function fetchCommercialLeaks(
  ctx: StoreIsolationContext,
): Promise<CommercialLeaksResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyWave10Json<CommercialLeaksResponse>(
      baseUrl,
      "/api/v2/growth/commercial-leaks",
      ctx,
    );
  }
  return getCommercialLeaksLocal(ctx);
}

export async function submitDisableLeakedCode(
  body: DisableLeakedCodeRequest,
  ctx: StoreIsolationContext,
): Promise<DisableLeakedCodeResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const cleanPayload: Record<string, string> = { code: body.code };
    if (body.reason !== undefined) cleanPayload.reason = body.reason;
    if (body.actor_id !== undefined) cleanPayload.actor_id = body.actor_id;
    return proxyWave10Json<DisableLeakedCodeResponse>(
      baseUrl,
      "/api/v2/growth/proposals/disable-leaked-code",
      ctx,
      { method: "POST", body: JSON.stringify(cleanPayload) },
    );
  }
  return proposeDisableLeakedCodeLocal(body, ctx);
}

export async function fetchSupplyDefense(
  ctx: StoreIsolationContext,
): Promise<SupplyDefenseResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const raw = await proxyWave10Json<SupplyDefenseResponse>(
      baseUrl,
      "/api/v2/fulfillment/supply-defense",
      ctx,
    );
    return attachCartonAlias(raw);
  }
  return attachCartonAlias(getSupplyDefenseLocal(ctx));
}

export async function submitAddressFixProposal(
  body: AddressFixProposalRequest,
  ctx: StoreIsolationContext,
): Promise<AddressFixProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const cleanPayload: Record<string, string | null> = { order_id: body.order_id };
    if (body.suggested_address !== undefined) cleanPayload.suggested_address = body.suggested_address;
    if (body.actor_id !== undefined) cleanPayload.actor_id = body.actor_id;
    const raw = await proxyWave10Json<AddressFixProposalResponse>(
      baseUrl,
      "/api/v2/fulfillment/proposals/address-fix",
      ctx,
      { method: "POST", body: JSON.stringify(cleanPayload) },
    );
    return { ...raw, supply_defense: attachCartonAlias(raw.supply_defense) };
  }
  const local = proposeAddressFixLocal(body, ctx);
  return { ...local, supply_defense: attachCartonAlias(local.supply_defense) };
}

export async function submitPoReplenishProposal(
  body: PoReplenishProposalRequest,
  ctx: StoreIsolationContext,
): Promise<PoReplenishProposalResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    const cleanPayload: Record<string, string | number> = { sku: body.sku };
    if (body.po_qty !== undefined) cleanPayload.po_qty = body.po_qty;
    if (body.actor_id !== undefined) cleanPayload.actor_id = body.actor_id;
    const raw = await proxyWave10Json<PoReplenishProposalResponse>(
      baseUrl,
      "/api/v2/fulfillment/proposals/po-replenish",
      ctx,
      { method: "POST", body: JSON.stringify(cleanPayload) },
    );
    return { ...raw, supply_defense: attachCartonAlias(raw.supply_defense) };
  }
  const local = proposePoReplenishLocal(body, ctx);
  return { ...local, supply_defense: attachCartonAlias(local.supply_defense) };
}

export async function submitAbEvaluate(
  body: Record<string, unknown>,
  ctx: StoreIsolationContext,
): Promise<AbEvaluateResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyWave10Json<AbEvaluateResponse>(
      baseUrl,
      "/api/v2/cro/ab-evaluate",
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return evaluateAbExperimentLocal(body, ctx);
}

export async function submitAeoEntity(
  body: Record<string, unknown>,
  ctx: StoreIsolationContext,
): Promise<AeoEntityResponse> {
  const baseUrl = resolveControlPlaneBaseUrl();
  if (baseUrl) {
    return proxyWave10Json<AeoEntityResponse>(
      baseUrl,
      "/api/v2/cro/aeo-entity",
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return buildAeoProductEntityLocal(body, ctx);
}
