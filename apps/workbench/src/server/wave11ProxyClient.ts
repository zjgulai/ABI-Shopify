import type { StoreIsolationContext } from "@/lib/types";
import type {
  DraftCopyPreviewResponse,
  DraftCopyRequest,
  ProvenStoreLesson,
  RememberedBoundaryRule,
  ReverifyLearnRequest,
  ReverifyLearnResponse,
  SmartActivityRecord,
  SmartLearningOverview,
} from "@/lib/wave11Types";
import { ControlPlaneHttpError } from "./httpError";
import { getSmartLearningOverviewLocal, runControlledDraftLocal, runReverifyLearnLocal } from "./wave11IntelligenceLocal";

type Obj = Record<string, unknown>;
const asObj = (v: unknown): Obj => (v !== null && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {});
const asArr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const asStr = (v: unknown, fb = ""): string => (typeof v === "string" ? v : fb);
const asNum = (v: unknown, fb = 0): number => (typeof v === "number" && Number.isFinite(v) ? v : Number(v) || fb);
const asStrArr = (v: unknown): string[] => asArr(v).filter((x): x is string => typeof x === "string" && x.trim().length > 0);
const resolveBaseUrl = (): string | null => process.env.CONTROL_PLANE_URL?.trim().replace(/\/+$/, "") || null;

async function fetchUpstream(baseUrl: string, routePath: string, ctx: StoreIsolationContext, init?: RequestInit) {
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
  let parsed: Obj | null = null;
  try {
    const raw = JSON.parse(text) as unknown;
    if (raw && typeof raw === "object" && !Array.isArray(raw)) parsed = raw as Obj;
  } catch {
    parsed = null;
  }
  return { status: resp.status, parsed, text };
}

function throwUpstream(status: number, parsed: Obj | null, text: string): never {
  const detail =
    (parsed && asStr(parsed.detail).trim()) ||
    (parsed && asStr(parsed.message_plain).trim()) ||
    (text.trim() ? text.trim().slice(0, 240) : `控制服务异常 (${status})`);
  throw new ControlPlaneHttpError(status, detail);
}

function normalizeOverview(raw: Obj, ctx: StoreIsolationContext): SmartLearningOverview {
  const c = asObj(raw.context);
  const lessons: ProvenStoreLesson[] = asArr(raw.proven_lessons).map((item, i) => {
    const o = asObj(item);
    return {
      lesson_id: asStr(o.lesson_id, `les-${i + 1}`), title_zh: asStr(o.title_zh, "本店实测有效经验"),
      actionable_rule: asStr(o.actionable_rule), lift_label_zh: asStr(o.lift_label_zh, "复核有效"),
      module_label_zh: asStr(o.module_label_zh, "全店经营策略"), source_label_zh: asStr(o.source_label_zh, "本店实测沉淀"),
      created_at: asStr(o.created_at),
    };
  });
  const boundaries: RememberedBoundaryRule[] = asArr(raw.remembered_boundaries).map((item, i) => {
    const o = asObj(item);
    return {
      rule_id: asStr(o.rule_id, `bnd-${i + 1}`), title_zh: asStr(o.title_zh, "人工打回规矩"),
      boundary_rule_zh: asStr(o.boundary_rule_zh), origin_label_zh: asStr(o.origin_label_zh, "人工打回沉淀"),
      source_label_zh: asStr(o.source_label_zh, "审批打回已记住"), created_at: asStr(o.created_at),
    };
  });
  const records: SmartActivityRecord[] = asArr(raw.recent_records).map((item, i) => {
    const o = asObj(item);
    return {
      record_id: asStr(o.record_id, `rec-${i + 1}`), module_label_zh: asStr(o.module_label_zh, "商品内容与详情页"),
      verdict_code: asStr(o.verdict_code, "PASSED"), verdict_label_zh: asStr(o.verdict_label_zh, "智能起草质量已通过"),
      cost_display_usd: asStr(o.cost_display_usd, "$0.0000"), referenced_lesson_count: asNum(o.referenced_lesson_count),
      override_label_zh: asStr(o.override_label_zh, "一次采纳"), created_at: asStr(o.created_at),
    };
  });
  return {
    context: {
      tenant_id: asStr(c.tenant_id, ctx.tenant_id), store_id: asStr(c.store_id, ctx.store_id),
      brand_id: asStr(c.brand_id, ctx.brand_id), brand_name: asStr(c.brand_name, ctx.display_name),
      vertical_id: asStr(c.vertical_id, ctx.vertical_id ?? "general"), currency_code: asStr(c.currency_code, ctx.currency_code ?? "USD"),
      currency_symbol: asStr(c.currency_symbol, ctx.currency_symbol ?? "$"), market_code: asStr(c.market_code, "US"),
    },
    acceptance_rate_pct: asNum(raw.acceptance_rate_pct), today_spent_usd: asNum(raw.today_spent_usd),
    daily_budget_usd: asNum(raw.daily_budget_usd, 25), month_spent_usd: asNum(raw.month_spent_usd),
    monthly_budget_usd: asNum(raw.monthly_budget_usd, 750), blocked_missing_evidence_count: asNum(raw.blocked_missing_evidence_count),
    blocked_native_quality_count: asNum(raw.blocked_native_quality_count), blocked_budget_cap_count: asNum(raw.blocked_budget_cap_count),
    empirical_sop_count: asNum(raw.empirical_sop_count, lessons.length), human_override_count: asNum(raw.human_override_count, boundaries.length),
    avoid_pattern_count: asNum(raw.avoid_pattern_count), total_learned_count: asNum(raw.total_learned_count, lessons.length + boundaries.length),
    proven_lessons: lessons, remembered_boundaries: boundaries, recent_records: records,
  };
}

function normalizeDraftResponse(raw: Obj, status: number): DraftCopyPreviewResponse {
  const citedIds = asStrArr(raw.cited_empirical_ids);
  const refIds = asStrArr(raw.referenced_lesson_ids);
  const merged = refIds.length > 0 ? refIds : citedIds;
  const msg = asStr(raw.message_plain) || asStr(raw.detail, status === 200 ? "已通过" : "依据不足已暂停");
  return {
    ok: typeof raw.ok === "boolean" ? raw.ok : status === 200,
    guardrail_verdict: asStr(raw.guardrail_verdict, status === 200 ? "PASSED" : "HOLD_MISSING_EVIDENCE"),
    verdict_label_zh: asStr(raw.verdict_label_zh, status === 200 ? "智能起草质量已通过" : "依据不足已暂停"),
    effective_autonomy_level: asStr(raw.effective_autonomy_level, "L2"),
    draft_copy: typeof raw.draft_copy === "string" ? raw.draft_copy : null,
    cited_fact_sources: asStrArr(raw.cited_fact_sources), cited_empirical_ids: citedIds.length > 0 ? citedIds : merged,
    referenced_lesson_ids: merged, applied_rules_summary: asStrArr(raw.applied_rules_summary),
    native_quality_issues: asArr(raw.native_quality_issues).map((item) => {
      const o = asObj(item);
      return { code: asStr(o.code, "QUALITY_BLOCK"), locale: asStr(o.locale, "en-US"), matched_text: asStr(o.matched_text), suggestion_plain: asStr(o.suggestion_plain, "请按本店规矩调整表达") };
    }),
    message_plain: msg, detail: asStr(raw.detail, msg), cost_display_usd: asStr(raw.cost_display_usd, "$0.0000"),
  };
}

export async function fetchSmartLearningOverview(ctx: StoreIsolationContext): Promise<SmartLearningOverview> {
  const baseUrl = resolveBaseUrl();
  if (!baseUrl) return getSmartLearningOverviewLocal(ctx);
  const { status, parsed, text } = await fetchUpstream(baseUrl, "/api/v2/intelligence/overview", ctx);
  if (status < 200 || status >= 300 || !parsed) throwUpstream(status, parsed, text);
  return normalizeOverview(parsed, ctx);
}

export async function submitControlledDraftCopy(
  rawBody: Record<string, unknown>,
  ctx: StoreIsolationContext,
): Promise<{ status: number; payload: DraftCopyPreviewResponse }> {
  const baseUrl = resolveBaseUrl();
  if (!baseUrl) return runControlledDraftLocal(rawBody as DraftCopyRequest, ctx);
  const { status, parsed, text } = await fetchUpstream(baseUrl, "/api/v2/intelligence/draft-copy", ctx, { method: "POST", body: JSON.stringify(rawBody) });
  if ((status === 200 || status === 422 || status === 429) && parsed) return { status, payload: normalizeDraftResponse(parsed, status) };
  throwUpstream(status, parsed, text);
}

export async function submitReverifyLearn(rawBody: Record<string, unknown>, ctx: StoreIsolationContext): Promise<ReverifyLearnResponse> {
  const baseUrl = resolveBaseUrl();
  if (!baseUrl) return runReverifyLearnLocal(rawBody as ReverifyLearnRequest, ctx);
  const { status, parsed, text } = await fetchUpstream(baseUrl, "/api/v2/intelligence/reverify-learn", ctx, { method: "POST", body: JSON.stringify(rawBody) });
  if (status < 200 || status >= 300 || !parsed) throwUpstream(status, parsed, text);
  const entry = parsed.learned_entry ? asObj(parsed.learned_entry) : null;
  const rollback = parsed.rollback_proposal ? asObj(parsed.rollback_proposal) : null;
  const isLesson = entry !== null && asStr(entry.actionable_rule).length > 0 && asStr(entry.avoid_rule).length === 0;
  return {
    ok: true, status: asStr(parsed.status, "INCONCLUSIVE_KEEP_WATCHING"),
    status_label_zh: asStr(parsed.status_label_zh, "复核完成"),
    message_plain: asStr(parsed.message_plain) || asStr(parsed.status_label_zh, "复核完成"),
    learned_lesson: isLesson && entry ? {
      lesson_id: asStr(entry.entry_id, "les-remote"), title_zh: asStr(entry.title_zh, "本店实测有效经验"),
      actionable_rule: asStr(entry.actionable_rule), lift_label_zh: entry.lift_pct != null ? `+${asNum(entry.lift_pct).toFixed(1)}% 转化提升` : "复核有效",
      module_label_zh: "转化与复盘优化", source_label_zh: "本店对照实测沉淀", created_at: asStr(entry.created_at),
    } : null,
    learned_boundary: !isLesson && entry ? {
      rule_id: asStr(entry.entry_id, "bnd-remote"), title_zh: asStr(entry.title_zh, "复核避坑规矩"),
      boundary_rule_zh: asStr(entry.avoid_rule), origin_label_zh: "复核避坑沉淀",
      source_label_zh: "效果变差自动记住", created_at: asStr(entry.created_at),
    } : null,
    rollback_proposal_id: rollback ? asStr(rollback.proposal_id) || null : null,
    lift_pct: entry && entry.lift_pct != null ? asNum(entry.lift_pct) : null,
    p_value: entry && entry.p_value != null ? asNum(entry.p_value) : null,
    learned_entry: entry, rollback_proposal: rollback,
  };
}
