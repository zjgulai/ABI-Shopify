import crypto from "node:crypto";
import type {
  OperatorProfile,
  OperatorRoleCode,
  OperatorSessionResponse,
  OperatorSessionSource,
} from "@/lib/operatorTypes";

export const OPERATOR_SESSION_COOKIE_NAME = "abi_demo_operator";
const COOKIE_VERSION_PREFIX = "abi-op-v1:";
const COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24 * 7;

export const OPERATOR_ROSTER: readonly OperatorProfile[] = [
  {
    operator_id: "op_lin",
    role: "OPERATOR",
    name_zh: "林晨",
    title_zh: "运营专员",
    display_label: "运营专员（林晨）",
    compact_label: "林晨 · 运营专员",
    initials: "LC",
    permissions_summary: "可查看经营数据、运行离线体检与起草送审；确认上线需由审批主管复核",
  },
  {
    operator_id: "appr_zhou",
    role: "APPROVER",
    name_zh: "周明",
    title_zh: "审批主管",
    display_label: "审批主管（周明）",
    compact_label: "周明 · 审批主管",
    initials: "ZM",
    permissions_summary: "可审批他人提交的提案并执行撤回；不能审批自己提交的申请",
  },
  {
    operator_id: "admin_chen",
    role: "ADMIN",
    name_zh: "陈岚",
    title_zh: "站点管理员",
    display_label: "站点管理员（陈岚）",
    compact_label: "陈岚 · 站点管理员",
    initials: "CL",
    permissions_summary: "可配置特殊商品白名单、应用店铺画像与启停巡检开关",
  },
] as const;

export const DEFAULT_OPERATOR: OperatorProfile = OPERATOR_ROSTER[0];

export const ROLE_TITLE_ZH: Record<OperatorRoleCode, string> = {
  OPERATOR: "运营专员",
  APPROVER: "审批主管",
  ADMIN: "站点管理员",
};

const OPERATOR_BY_ID = new Map<string, OperatorProfile>(
  OPERATOR_ROSTER.map((item) => [item.operator_id, item]),
);

const SSO_ALLOWLIST_MAP = new Map<string, OperatorProfile>([
  ["op_lin", OPERATOR_ROSTER[0]],
  ["lin.chen", OPERATOR_ROSTER[0]],
  ["linchen", OPERATOR_ROSTER[0]],
  ["appr_zhou", OPERATOR_ROSTER[1]],
  ["zhou.ming", OPERATOR_ROSTER[1]],
  ["zhouming", OPERATOR_ROSTER[1]],
  ["admin_chen", OPERATOR_ROSTER[2]],
  ["chen.lan", OPERATOR_ROSTER[2]],
  ["chenlan", OPERATOR_ROSTER[2]],
]);

interface CookieStoreLike {
  get(name: string): { value: string } | undefined;
}

const EPHEMERAL_KEY_SYMBOL = Symbol.for("abi.workbench.ephemeralSessionKey");

function getSigningKey(): string {
  const envKey = process.env.SESSION_SIGNING_KEY?.trim();
  if (envKey) return envKey;
  const holder = globalThis as Record<symbol, string | undefined>;
  if (!holder[EPHEMERAL_KEY_SYMBOL]) {
    holder[EPHEMERAL_KEY_SYMBOL] = crypto.randomBytes(32).toString("hex");
  }
  return holder[EPHEMERAL_KEY_SYMBOL];
}

export function isShadowReadonlyMode(): boolean {
  const raw = process.env.SHADOW_READONLY_MODE?.trim().toLowerCase();
  if (!raw) return true;
  return raw === "1" || raw === "true" || raw === "yes" || raw === "on";
}

export function getOperatorById(operatorId: string | null | undefined): OperatorProfile | null {
  if (!operatorId) return null;
  return OPERATOR_BY_ID.get(operatorId.trim()) ?? null;
}

function computeSignature(operatorId: string): string {
  return crypto
    .createHmac("sha256", getSigningKey())
    .update(`${COOKIE_VERSION_PREFIX}${operatorId}`)
    .digest("base64url");
}

export function createSignedOperatorCookieValue(operatorId: string): string {
  const profile = getOperatorById(operatorId);
  if (!profile) {
    throw new Error(`Unsupported operatorId: ${operatorId}`);
  }
  return `${profile.operator_id}.${computeSignature(profile.operator_id)}`;
}

export function verifySignedOperatorToken(rawToken: string | null | undefined): OperatorProfile | null {
  if (!rawToken || typeof rawToken !== "string") return null;
  const dotIdx = rawToken.indexOf(".");
  if (dotIdx <= 0 || dotIdx === rawToken.length - 1) return null;
  const profile = getOperatorById(rawToken.slice(0, dotIdx));
  if (!profile) return null;
  const provided = Buffer.from(rawToken.slice(dotIdx + 1), "utf8");
  const expected = Buffer.from(computeSignature(profile.operator_id), "utf8");
  if (provided.length !== expected.length || !crypto.timingSafeEqual(provided, expected)) {
    return null;
  }
  return profile;
}

function parseCookieHeader(raw: string | null): Map<string, string> {
  const map = new Map<string, string>();
  if (!raw) return map;
  for (const part of raw.split(";")) {
    const idx = part.indexOf("=");
    if (idx <= 0) continue;
    const key = part.slice(0, idx).trim();
    const val = part.slice(idx + 1).trim();
    if (!key) continue;
    try {
      map.set(key, decodeURIComponent(val));
    } catch {
      map.set(key, val);
    }
  }
  return map;
}

function mapUpstreamSsoToOperator(rawUser: string): OperatorProfile {
  const lower = rawUser.trim().toLowerCase();
  const localPart = lower.includes("@") ? lower.split("@")[0] : lower;
  return SSO_ALLOWLIST_MAP.get(lower) ?? SSO_ALLOWLIST_MAP.get(localPart) ?? DEFAULT_OPERATOR;
}

export function shouldUseSecureCookie(hdrs?: Headers | null, requestUrl?: string): boolean {
  const proto = hdrs?.get("x-forwarded-proto")?.split(",")[0]?.trim().toLowerCase();
  if (proto === "https") return true;
  if (proto === "http") return false;
  if (requestUrl) {
    try {
      const parsed = new URL(requestUrl);
      if (parsed.protocol === "https:") return true;
      if (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost") return false;
    } catch {
      // ignore malformed URL
    }
  }
  return false;
}

export function buildOperatorCookieOptions(hdrs?: Headers | null, requestUrl?: string) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    path: "/",
    maxAge: COOKIE_MAX_AGE_SECONDS,
    secure: shouldUseSecureCookie(hdrs, requestUrl),
  };
}

export function resolveOperatorFromRequest(
  hdrs?: Headers | null,
  cookieStore?: CookieStoreLike | null,
): OperatorSessionResponse {
  const ssoUser =
    hdrs?.get("x-forwarded-user")?.trim() ||
    hdrs?.get("x-remote-user")?.trim() ||
    "";
  if (ssoUser) {
    return {
      operator: mapUpstreamSsoToOperator(ssoUser),
      operators: [...OPERATOR_ROSTER],
      source: "upstream_sso",
      can_switch: false,
    };
  }

  const parsedHeaderCookies = parseCookieHeader(hdrs?.get("cookie") ?? null);
  const rawToken =
    cookieStore?.get(OPERATOR_SESSION_COOKIE_NAME)?.value ??
    parsedHeaderCookies.get(OPERATOR_SESSION_COOKIE_NAME) ??
    null;

  const verified = verifySignedOperatorToken(rawToken);
  const source: OperatorSessionSource = verified ? "signed_session" : "default_fallback";
  return {
    operator: verified ?? DEFAULT_OPERATOR,
    operators: [...OPERATOR_ROSTER],
    source,
    can_switch: isShadowReadonlyMode() || !ssoUser,
  };
}

export async function resolveServerOperatorSession(): Promise<OperatorSessionResponse> {
  try {
    const nextHeaders = await import("next/headers");
    const [hdrs, cookieStore] = await Promise.all([
      nextHeaders.headers(),
      nextHeaders.cookies(),
    ]);
    return resolveOperatorFromRequest(hdrs, cookieStore);
  } catch {
    return {
      operator: DEFAULT_OPERATOR,
      operators: [...OPERATOR_ROSTER],
      source: "default_fallback",
      can_switch: true,
    };
  }
}

export async function getUpstreamOperatorHeaders(
  hdrs?: Headers | null,
  cookieStore?: CookieStoreLike | null,
): Promise<Record<string, string>> {
  const session =
    hdrs || cookieStore
      ? resolveOperatorFromRequest(hdrs, cookieStore)
      : await resolveServerOperatorSession();
  return {
    "x-operator-id": session.operator.operator_id,
    "x-operator-role": session.operator.role,
  };
}
