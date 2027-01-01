import type { StoreIsolationContext } from "@/lib/types";
import type { OperatorRoleCode } from "@/lib/operatorTypes";
import { ControlPlaneHttpError } from "./httpError";
import {
  DEFAULT_OPERATOR,
  ROLE_TITLE_ZH,
  resolveServerOperatorSession,
} from "./operatorSession";

type JsonObject = Record<string, unknown>;

const TECHNICAL_LEAK_RE =
  /RBAC_FORBIDDEN|SOD_SELF_APPROVAL_FORBIDDEN|x-operator-(?:role|id)|required\s+role|strict\s+mode|\bRBAC\b|\bSoD\b/i;

export function resolveControlPlaneBaseUrl(): string | null {
  const raw = process.env.CONTROL_PLANE_URL?.trim();
  if (!raw) {
    return null;
  }
  return raw.replace(/\/+$/, "");
}

export function translateUpstreamErrorDetail(
  status: number,
  rawDetail: string | undefined,
  errorCode: string | undefined,
  routePath: string,
  currentRole: OperatorRoleCode = DEFAULT_OPERATOR.role,
): string {
  const detail = (rawDetail ?? "").trim();
  const code = (errorCode ?? "").trim().toUpperCase();
  const hasTechnicalLeak = TECHNICAL_LEAK_RE.test(detail);

  if (status === 403) {
    if (
      code === "SOD_SELF_APPROVAL_FORBIDDEN" ||
      /SOD_SELF_APPROVAL_FORBIDDEN|cannot\s+approve\s+own/i.test(detail)
    ) {
      return "不能审批自己提交的申请，请切换审批主管复核";
    }
    if (detail && !hasTechnicalLeak) {
      return detail;
    }
    const roleTitle = ROLE_TITLE_ZH[currentRole] ?? "运营专员";
    if (
      /\/approve$/.test(routePath) ||
      /\/reject$/.test(routePath) ||
      /\/rollback$/.test(routePath) ||
      /reverify/.test(routePath) ||
      /\bAPPROVER\b/.test(detail)
    ) {
      if (/\/approve$/.test(routePath)) {
        return `当前身份为${roleTitle}，仅审批主管可执行上线`;
      }
      if (/\/rollback$/.test(routePath)) {
        return `当前身份为${roleTitle}，仅审批主管可执行撤回`;
      }
      return `当前身份为${roleTitle}，仅审批主管可执行审批或复核操作`;
    }
    if (
      /governance\/exceptions|onboarding\/apply|launchpad\/(?:mode|complete)|routines\/[^/]+\/toggle|governance\/sync-sources/.test(
        routePath,
      ) ||
      /\bADMIN\b/.test(detail)
    ) {
      return `当前身份为${roleTitle}，仅站点管理员可修改该项系统配置`;
    }
    return `当前身份为${roleTitle}，暂无权执行该操作，请切换对应身份后再试`;
  }

  if (detail && !hasTechnicalLeak) {
    return detail;
  }
  return `控制服务异常 (${status})`;
}

export interface UpstreamFetchResult {
  status: number;
  ok: boolean;
  parsed: JsonObject | null;
  rawJson: unknown;
  text: string;
  operatorRole: OperatorRoleCode;
}

export async function fetchControlPlaneUpstream(
  baseUrl: string,
  routePath: string,
  ctx: StoreIsolationContext,
  init?: RequestInit,
): Promise<UpstreamFetchResult> {
  const session = await resolveServerOperatorSession();
  const operatorHeaders: Record<string, string> = {
    "x-operator-id": session.operator.operator_id,
    "x-operator-role": session.operator.role,
  };
  const resp = await fetch(`${baseUrl}${routePath}`, {
    ...init,
    cache: "no-store",
    headers: {
      "content-type": "application/json",
      "x-tenant-id": ctx.tenant_id,
      "x-store-id": ctx.store_id,
      "x-brand-id": ctx.brand_id,
      "x-myshopify-domain": ctx.myshopify_domain,
      ...operatorHeaders,
      ...(init?.headers ?? {}),
    },
  });
  const text = await resp.text();
  let rawJson: unknown = null;
  let parsed: JsonObject | null = null;
  try {
    rawJson = JSON.parse(text) as unknown;
    if (rawJson !== null && typeof rawJson === "object" && !Array.isArray(rawJson)) {
      parsed = rawJson as JsonObject;
    }
  } catch {
    rawJson = null;
    parsed = null;
  }
  return {
    status: resp.status,
    ok: resp.ok,
    parsed,
    rawJson,
    text,
    operatorRole: session.operator.role ?? DEFAULT_OPERATOR.role,
  };
}

export function throwUpstreamControlPlaneError(
  status: number,
  parsed: JsonObject | null,
  text: string,
  routePath: string,
  operatorRole: OperatorRoleCode = DEFAULT_OPERATOR.role,
): never {
  const rawDetail =
    (parsed && typeof parsed.detail === "string" && parsed.detail.trim()) ||
    (parsed && typeof parsed.message_plain === "string" && parsed.message_plain.trim()) ||
    (text.trim() ? text.trim().slice(0, 240) : undefined);
  const errorCode =
    parsed && typeof parsed.error_code === "string" ? parsed.error_code : undefined;
  const friendlyDetail = translateUpstreamErrorDetail(
    status,
    rawDetail,
    errorCode,
    routePath,
    operatorRole,
  );
  throw new ControlPlaneHttpError(status, friendlyDetail);
}

export async function proxyControlPlaneJson<T>(
  baseUrl: string,
  routePath: string,
  ctx: StoreIsolationContext,
  init?: RequestInit,
): Promise<T> {
  const result = await fetchControlPlaneUpstream(baseUrl, routePath, ctx, init);
  if (!result.ok) {
    throwUpstreamControlPlaneError(
      result.status,
      result.parsed,
      result.text,
      routePath,
      result.operatorRole,
    );
  }
  return result.rawJson as T;
}
