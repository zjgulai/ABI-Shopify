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
import { proxyControlPlaneJson } from "./controlPlaneHttp";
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
    return proxyControlPlaneJson<CsvColdStartResponse>(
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
    return proxyControlPlaneJson<CommercialLeaksResponse>(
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
    return proxyControlPlaneJson<DisableLeakedCodeResponse>(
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
    const raw = await proxyControlPlaneJson<SupplyDefenseResponse>(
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
    const raw = await proxyControlPlaneJson<AddressFixProposalResponse>(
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
    const raw = await proxyControlPlaneJson<PoReplenishProposalResponse>(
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
    return proxyControlPlaneJson<AbEvaluateResponse>(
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
    return proxyControlPlaneJson<AeoEntityResponse>(
      baseUrl,
      "/api/v2/cro/aeo-entity",
      ctx,
      { method: "POST", body: JSON.stringify(body) },
    );
  }
  return buildAeoProductEntityLocal(body, ctx);
}
