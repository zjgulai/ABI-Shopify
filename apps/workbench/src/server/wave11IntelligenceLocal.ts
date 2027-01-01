import type { RejectMode, RejectProposalResponse, StoreIsolationContext } from "@/lib/types";
import type {
  DraftCopyFactInput, DraftCopyPreviewResponse, DraftCopyQualityIssue, DraftCopyRequest,
  ProvenStoreLesson, RememberedBoundaryRule, ReverifyLearnRequest, ReverifyLearnResponse,
  SmartActivityRecord, SmartLearningOverview,
} from "@/lib/wave11Types";
import { resolvePackForContext, type RawBrandPack, type ResolvedPackBundle } from "./packLoader";

type Obj = Record<string, unknown>;
interface ScopeLearningState {
  provenLessons: ProvenStoreLesson[];
  rememberedBoundaries: RememberedBoundaryRule[];
  records: SmartActivityRecord[];
  forbiddenPhrases: string[];
  totalCalls: number;
  acceptedCalls: number;
  blockedMissingEvidence: number;
  blockedNativeQuality: number;
  blockedBudgetCap: number;
  humanOverrideCount: number;
  avoidPatternCount: number;
  todaySpentUsd: number;
  dailyBudgetUsd: number;
  monthSpentUsd: number;
  monthlyBudgetUsd: number;
  seqCounter: number;
}

const GLOBAL_W11_KEY = "__abiShopifyWave11LearningV2";
type GlobalW11 = typeof globalThis & { [GLOBAL_W11_KEY]?: Map<string, ScopeLearningState> };
const MODULE_LABELS: Record<string, string> = {
  m00: "品牌定位与基线", m01: "站点与合规准备", m02: "商品资料与结构", m03: "商品内容与详情页",
  m04: "视觉素材与首屏", m05: "广告投放与获客", m06: "转化与复盘优化", m07: "履约与订单风控",
  m08: "复购与客户留存", m09: "经营复盘与归因",
};
const TRANSLATIONESE_RULES: Array<[string, string]> = [
  ["rest assured to buy", "改用具体质保条款或实测标准，避免生硬劝买表达"],
  ["very humanized design", "改用具体人体工学或操作便利参数描述"],
  ["give you a different experience", "改用可量化场景收益替代空泛体验表述"],
  ["factory direct sales", "改用品牌品控与直发服务说明"],
  ["100% best quality", "改用已核验材质或检测认证事实"],
  ["亲测好用放心买", "改用客观规格与售后保障说明"],
];

const asObj = (v: unknown): Obj => (v !== null && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {});
const asArr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const asStr = (v: unknown, fb = ""): string => (typeof v === "string" ? v : fb);
const asNum = (v: unknown, fb = 0): number => (typeof v === "number" && Number.isFinite(v) ? v : Number(v) || fb);
const slugify = (raw: string): string => raw.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 12) || "store";
const moduleLabelOf = (id?: string): string => (id ? MODULE_LABELS[id.toLowerCase()] ?? "全店经营策略" : "商品内容与详情页");

function extractPrimarySkus(brand: RawBrandPack) {
  const sm = asObj(brand.demo_fixtures.strategy_media);
  const roles = new Map<string, Obj>();
  for (const item of asArr(sm.sku_roles)) {
    const obj = asObj(item);
    if (asStr(obj.role)) roles.set(asStr(obj.role).toUpperCase(), obj);
  }
  const code = brand.brand_id.replace(/[^a-zA-Z0-9]/g, "").slice(0, 3).toUpperCase() || "STD";
  const main = roles.get("MAIN") ?? { sku: `SKU-${code}-01`, title: `${brand.short_brand_name} Core Model`, target_price: "159.00" };
  const acc = roles.get("ACCESSORY") ?? { sku: `SKU-${code}-ACC`, title: `${brand.short_brand_name} Replacement Kit`, target_price: "39.00" };
  return {
    mainSku: asStr(main.sku, `SKU-${code}-01`), mainTitle: asStr(main.title, `${brand.short_brand_name} Core Model`),
    mainPrice: asStr(main.target_price, "159.00"), accSku: asStr(acc.sku, `SKU-${code}-ACC`),
    accTitle: asStr(acc.title, `${brand.short_brand_name} Replacement Kit`),
  };
}

function extractQuotedTerms(text: string): string[] {
  const found: string[] = [];
  const regex = /[「“"']([^「」“”"']{2,40})[」”"']/g;
  for (let match = regex.exec(text); match !== null; match = regex.exec(text)) {
    const term = match[1].trim();
    if (term && !found.includes(term)) found.push(term);
  }
  return found;
}

function createInitialState(pack: ResolvedPackBundle): ScopeLearningState {
  const { brand, vertical, store, cm3FloorPct } = pack;
  const { mainSku, mainTitle, accSku, accTitle } = extractPrimarySkus(brand);
  const bSlug = slugify(brand.brand_id);
  const sSlug = slugify(store.store_id);
  const specSummary = vertical.compliance_profile.required_specs.slice(0, 2).join(" / ") || "核心规格参数";
  const certs = vertical.compliance_profile.market_required_certs[store.market_code] ?? store.compliance_tags ?? [];
  const certSummary = certs.slice(0, 2).join(" / ") || "站点合规资质";
  const neutralPrefix = vertical.compliance_profile.neutral_compatibility_prefixes[0] ?? "Designed for";
  const forbiddenTerms = vertical.compliance_profile.forbidden_claim_terms.slice(0, 4);
  const forbiddenPreview = forbiddenTerms.slice(0, 2).join(" / ") || "未经证实的绝对化表述";
  const nowIso = new Date().toISOString();
  return {
    provenLessons: [
      {
        lesson_id: `les-${bSlug}-${sSlug}-01`, title_zh: `${brand.short_brand_name} 主推款首屏前置实测参数与站点认证`,
        actionable_rule: `在 ${mainSku}（${mainTitle}）首屏首句写明「${specSummary}」与「${certSummary}」核验事实，禁用空泛形容词。`,
        lift_label_zh: "+6.4% 转化提升", module_label_zh: moduleLabelOf("m03"), source_label_zh: "本店对照实测沉淀", created_at: nowIso,
      },
      {
        lesson_id: `les-${bSlug}-${sSlug}-02`, title_zh: `${brand.short_brand_name} 配件兼容说明采用中性句式降低退货`,
        actionable_rule: `为 ${accSku}（${accTitle}）标注适配信息时统一使用「${neutralPrefix}」中性句式，并联动 ${cm3FloorPct.toFixed(1)}% 净利底线核验组合折扣。`,
        lift_label_zh: "-4.2% 退货与客诉", module_label_zh: moduleLabelOf("m06"), source_label_zh: "本店复核验证通过", created_at: nowIso,
      },
    ],
    rememberedBoundaries: [
      {
        rule_id: `bnd-${bSlug}-${sSlug}-01`, title_zh: `禁止在 ${brand.short_brand_name} 对外文案使用高风险夸大词`,
        boundary_rule_zh: `严禁出现「${forbiddenPreview}」等越界承诺；所有卖点必须绑定 ${vertical.compliance_profile.compliance_gate_label} 或本店实测数据。`,
        origin_label_zh: "人工打回沉淀", source_label_zh: "审批打回已记住", created_at: nowIso,
      },
    ],
    records: [
      { record_id: `rec-${bSlug}-${sSlug}-01`, module_label_zh: moduleLabelOf("m03"), verdict_code: "PASSED", verdict_label_zh: "智能起草质量已通过", cost_display_usd: "$0.0042", referenced_lesson_count: 2, override_label_zh: "一次采纳", created_at: nowIso },
      { record_id: `rec-${bSlug}-${sSlug}-02`, module_label_zh: moduleLabelOf("m06"), verdict_code: "HOLD_MISSING_EVIDENCE", verdict_label_zh: "依据不足已暂停", cost_display_usd: "$0.0000", referenced_lesson_count: 0, override_label_zh: "自动拦截", created_at: nowIso },
    ],
    forbiddenPhrases: [...forbiddenTerms],
    totalCalls: 9, acceptedCalls: 8, blockedMissingEvidence: 1, blockedNativeQuality: 1,
    blockedBudgetCap: 0, humanOverrideCount: 1, avoidPatternCount: 0,
    todaySpentUsd: 1.42, dailyBudgetUsd: 25.0, monthSpentUsd: 14.2, monthlyBudgetUsd: 750.0, seqCounter: 3,
  };
}

function getScopeState(ctx: StoreIsolationContext, pack: ResolvedPackBundle): ScopeLearningState {
  const g = globalThis as GlobalW11;
  if (!g[GLOBAL_W11_KEY]) g[GLOBAL_W11_KEY] = new Map<string, ScopeLearningState>();
  const key = `${ctx.tenant_id}::${ctx.store_id}`;
  let st = g[GLOBAL_W11_KEY].get(key);
  if (!st) {
    st = createInitialState(pack);
    g[GLOBAL_W11_KEY].set(key, st);
  }
  return st;
}

function buildDefaultStoreFacts(pack: ResolvedPackBundle): DraftCopyFactInput[] {
  const { brand, vertical, store, cm3FloorPct } = pack;
  const { mainSku, mainTitle, mainPrice } = extractPrimarySkus(brand);
  const spec = vertical.compliance_profile.required_specs[0] ?? "verified build spec";
  const certs = vertical.compliance_profile.market_required_certs[store.market_code] ?? store.compliance_tags ?? [];
  const certVal = certs[0] ?? vertical.compliance_profile.compliance_gate_label;
  return [
    { fact_key: "primary_product", value: `${mainTitle} (${mainSku}, ${store.currency_symbol}${mainPrice})`, source_label: `${brand.short_brand_name} 站点主档核验`, evidence_grade: "R" },
    { fact_key: "verified_spec", value: `${spec} · ${certVal}`, source_label: `${vertical.short_label} 合规清单 (${store.market_code})`, evidence_grade: "R" },
    { fact_key: "margin_guard", value: `${cm3FloorPct.toFixed(1)}% net margin floor`, source_label: `${brand.short_brand_name} 财务底线账本`, evidence_grade: "E" },
  ];
}

function synthesizeNativeDraft(locale: string, pack: ResolvedPackBundle, facts: DraftCopyFactInput[], lessons: ProvenStoreLesson[]): string {
  const factLine = facts.slice(0, 2).map((f) => f.value).join(" | ");
  const prefix = pack.vertical.compliance_profile.neutral_compatibility_prefixes[0] ?? "Designed for";
  const ref = lessons[0]?.lesson_id ?? "store-baseline";
  if (locale === "de-DE") return `${pack.brand.short_brand_name} (${pack.store.market_code}): ${factLine}. ${prefix} den Alltag entwickelt und geprueft [${ref}].`;
  if (locale === "fr-FR") return `${pack.brand.short_brand_name} (${pack.store.market_code}) : ${factLine}. ${prefix} un usage quotidien fiable [${ref}].`;
  if (locale === "zh-CN") return `${pack.brand.short_brand_name}（${pack.store.market_code}站）：核心核验事实 ${factLine}，严格按本店实测有效经验起草。`;
  return `${pack.brand.short_brand_name} (${pack.store.market_code}): ${factLine}. ${prefix} everyday reliability with verified specifications upfront.`;
}

function checkCopyQuality(copy: string, locale: string, forbiddenPhrases: string[]): DraftCopyQualityIssue[] {
  const lower = copy.toLowerCase();
  const issues: DraftCopyQualityIssue[] = [];
  for (const [phrase, suggestion] of TRANSLATIONESE_RULES) {
    if (lower.includes(phrase.toLowerCase())) issues.push({ code: "STIFF_TRANSLATION", locale, matched_text: phrase, suggestion_plain: suggestion });
  }
  for (const term of forbiddenPhrases) {
    const clean = term.trim();
    if (clean.length >= 2 && lower.includes(clean.toLowerCase())) {
      issues.push({ code: "STORE_BOUNDARY_HIT", locale, matched_text: clean, suggestion_plain: `命中本店合规禁词或人工打回规矩「${clean}」，请移除后重写` });
    }
  }
  return issues;
}

function normalCdfApprox(z: number): number {
  const a = Math.abs(z);
  const t = 1 / (1 + 0.2316419 * a);
  const p = t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  const tail = (Math.exp(-0.5 * a * a) / Math.sqrt(2 * Math.PI)) * p;
  return z >= 0 ? 1 - tail : tail;
}

function makeBlockedDraft(
  verdict: string, label: string, level: string, msg: string, cost: string, extra?: Partial<DraftCopyPreviewResponse>,
): DraftCopyPreviewResponse {
  return {
    ok: false, guardrail_verdict: verdict, verdict_label_zh: label, effective_autonomy_level: level,
    draft_copy: null, cited_fact_sources: [], cited_empirical_ids: [], referenced_lesson_ids: [],
    applied_rules_summary: [], native_quality_issues: [], message_plain: msg, detail: msg, cost_display_usd: cost, ...extra,
  };
}

function pushRecord(
  st: ScopeLearningState, id: string, moduleId: string, verdict: string, label: string,
  cost: string, refs: number, overrideLabel: string, nowIso: string,
): void {
  st.records.unshift({
    record_id: id, module_label_zh: moduleLabelOf(moduleId), verdict_code: verdict,
    verdict_label_zh: label, cost_display_usd: cost, referenced_lesson_count: refs,
    override_label_zh: overrideLabel, created_at: nowIso,
  });
}

export function getSmartLearningOverviewLocal(ctx: StoreIsolationContext): SmartLearningOverview {
  const pack = resolvePackForContext(ctx);
  const st = getScopeState(ctx, pack);
  const rate = st.totalCalls > 0 ? Math.round((st.acceptedCalls / st.totalCalls) * 1000) / 10 : 100.0;
  return {
    context: {
      tenant_id: ctx.tenant_id, store_id: pack.store.store_id, brand_id: pack.brand.brand_id,
      brand_name: pack.brand.brand_name, vertical_id: pack.vertical.vertical_id,
      currency_code: pack.store.currency_code, currency_symbol: pack.store.currency_symbol, market_code: pack.store.market_code,
    },
    acceptance_rate_pct: rate, today_spent_usd: Number(st.todaySpentUsd.toFixed(4)),
    daily_budget_usd: st.dailyBudgetUsd, month_spent_usd: Number(st.monthSpentUsd.toFixed(2)),
    monthly_budget_usd: st.monthlyBudgetUsd, blocked_missing_evidence_count: st.blockedMissingEvidence,
    blocked_native_quality_count: st.blockedNativeQuality, blocked_budget_cap_count: st.blockedBudgetCap,
    empirical_sop_count: st.provenLessons.length, human_override_count: st.humanOverrideCount,
    avoid_pattern_count: st.avoidPatternCount, total_learned_count: st.provenLessons.length + st.rememberedBoundaries.length,
    proven_lessons: [...st.provenLessons], remembered_boundaries: [...st.rememberedBoundaries], recent_records: st.records.slice(0, 12),
  };
}

export function runControlledDraftLocal(
  body: DraftCopyRequest, ctx: StoreIsolationContext,
): { status: number; payload: DraftCopyPreviewResponse } {
  const pack = resolvePackForContext(ctx);
  const st = getScopeState(ctx, pack);
  const moduleId = body.module_id?.trim() || "m03";
  const locale = body.locale ?? "en-US";
  const autonomy = body.autonomy_level ?? "L2";
  const nowIso = new Date().toISOString();
  const recId = `rec-${slugify(pack.brand.brand_id)}-${String(st.seqCounter++).padStart(3, "0")}`;
  const callCost = 0.0042;
  const cap = typeof body.daily_budget_usd === "number" && body.daily_budget_usd >= 0 ? body.daily_budget_usd : st.dailyBudgetUsd;
  if (st.todaySpentUsd + callCost > cap) {
    st.blockedBudgetCap += 1;
    pushRecord(st, recId, moduleId, "BLOCKED_BUDGET_CAP", "超出今日费用上限已暂停", "$0.0000", 0, "预算拦截", nowIso);
    return { status: 429, payload: makeBlockedDraft("BLOCKED_BUDGET_CAP", "超出今日费用上限已暂停", autonomy, "今日智能分析费用已触及上限，系统自动暂停起草，防止预算超支。", "$0.0000") };
  }
  const facts: DraftCopyFactInput[] =
    body.use_store_verified_defaults === true && body.verified_facts == null
      ? buildDefaultStoreFacts(pack) : Array.isArray(body.verified_facts) ? body.verified_facts : [];
  if (facts.length === 0) {
    st.blockedMissingEvidence += 1;
    pushRecord(st, recId, moduleId, "HOLD_MISSING_EVIDENCE", "依据不足已暂停", "$0.0000", 0, "依据不足拦截", nowIso);
    return { status: 422, payload: makeBlockedDraft("HOLD_MISSING_EVIDENCE", "依据不足已暂停", autonomy, "缺少本店已核验商品参数或合规依据，依据不足已暂停自动起草。", "$0.0000") };
  }
  if (autonomy === "L3" && facts.every((f) => (f.evidence_grade ?? "R") === "M")) {
    return {
      status: 422,
      payload: makeBlockedDraft("DOWNGRADED_PURE_M", "依据不足已降级人工确认", "L1", "仅有参考类经验依据时禁止自动生效，已自动降级为 L1 人工草稿。", "$0.0000", { cited_fact_sources: facts.map((f) => f.source_label) }),
    };
  }
  const lessons = st.provenLessons.slice(0, 3);
  const lessonIds = lessons.map((l) => l.lesson_id);
  const candidate = typeof body.candidate_copy_override === "string" && body.candidate_copy_override.trim()
    ? body.candidate_copy_override.trim() : synthesizeNativeDraft(locale, pack, facts, lessons);
  const issues = checkCopyQuality(candidate, locale, st.forbiddenPhrases);
  if (issues.length > 0) {
    st.blockedNativeQuality += 1;
    pushRecord(st, recId, moduleId, "BLOCKED_NATIVE_QUALITY", "地道表达或本店规矩未通过", `$${callCost.toFixed(4)}`, lessonIds.length, "质量拦截", nowIso);
    return {
      status: 422,
      payload: makeBlockedDraft("BLOCKED_NATIVE_QUALITY", "地道表达或本店规矩未通过", autonomy, "试跑改稿命中生硬翻译腔或本店已记住的禁词规矩，已自动拦截。", `$${callCost.toFixed(4)}`, {
        cited_fact_sources: facts.map((f) => f.source_label), cited_empirical_ids: lessonIds,
        referenced_lesson_ids: lessonIds, applied_rules_summary: lessons.map((l) => l.title_zh), native_quality_issues: issues,
      }),
    };
  }
  st.todaySpentUsd = Number((st.todaySpentUsd + callCost).toFixed(4));
  st.monthSpentUsd = Number((st.monthSpentUsd + callCost).toFixed(4));
  st.totalCalls += 1;
  st.acceptedCalls += 1;
  pushRecord(st, recId, moduleId, "PASSED", "智能起草质量已通过", `$${callCost.toFixed(4)}`, lessonIds.length, "试跑通过", nowIso);
  return {
    status: 200,
    payload: {
      ok: true, guardrail_verdict: "PASSED", verdict_label_zh: "智能起草质量已通过", effective_autonomy_level: autonomy,
      draft_copy: candidate, cited_fact_sources: facts.map((f) => f.source_label), cited_empirical_ids: lessonIds,
      referenced_lesson_ids: lessonIds,
      applied_rules_summary: [...lessons.map((l) => l.title_zh), ...st.rememberedBoundaries.slice(0, 2).map((b) => b.title_zh)],
      native_quality_issues: [], message_plain: "已按本店实测有效经验与已记住规矩完成试跑改稿，各项核验通过。",
      detail: "已通过", cost_display_usd: `$${callCost.toFixed(4)}`,
    },
  };
}

export function runReverifyLearnLocal(body: ReverifyLearnRequest, ctx: StoreIsolationContext): ReverifyLearnResponse {
  const pack = resolvePackForContext(ctx);
  const st = getScopeState(ctx, pack);
  const exp = asObj(body.ab_experiment);
  const cVis = Math.max(0, Math.floor(asNum(body.control_visitors ?? exp.control_visitors)));
  const cConv = Math.max(0, Math.floor(asNum(body.control_conversions ?? exp.control_conversions)));
  const vVis = Math.max(0, Math.floor(asNum(body.variant_visitors ?? exp.variant_visitors)));
  const vConv = Math.max(0, Math.floor(asNum(body.variant_conversions ?? exp.variant_conversions)));
  const split = Math.min(0.95, Math.max(0.05, asNum(body.expected_split_ratio ?? exp.expected_split_ratio, 0.5)));
  const totalVis = cVis + vVis;
  if (totalVis > 0) {
    const expC = totalVis * split;
    const expV = totalVis * (1 - split);
    if (((cVis - expC) ** 2) / Math.max(expC, 1) + ((vVis - expV) ** 2) / Math.max(expV, 1) > 6.635) {
      return { ok: true, status: "HOLD_SPLIT_INVALID", status_label_zh: "分流异常已暂停记功", message_plain: "对照组与实验组流量比例显著失衡，已暂停沉淀经验并保持原状。", learned_lesson: null, learned_boundary: null, rollback_proposal_id: null, lift_pct: null, p_value: null };
    }
  }
  const pC = cVis > 0 ? cConv / cVis : 0;
  const pV = vVis > 0 ? vConv / vVis : 0;
  const liftPct = pC > 0 ? Number((((pV - pC) / pC) * 100).toFixed(2)) : 0;
  const pooled = totalVis > 0 ? (cConv + vConv) / totalVis : 0;
  const se = cVis > 0 && vVis > 0 ? Math.sqrt(Math.max(pooled * (1 - pooled) * (1 / cVis + 1 / vVis), 1e-12)) : 1;
  const pValue = Number((2 * (1 - normalCdfApprox(Math.abs(pV - pC) / se))).toFixed(6));
  const nowIso = new Date().toISOString();
  const seq = String(st.seqCounter++).padStart(3, "0");
  if (body.degraded === true || (liftPct < 0 && pValue < 0.05)) {
    const boundary: RememberedBoundaryRule = {
      rule_id: `bnd-${slugify(pack.brand.brand_id)}-avd-${seq}`,
      title_zh: body.title_zh?.trim() || `${pack.brand.short_brand_name} 复核效果回落避坑规矩`,
      boundary_rule_zh: body.avoid_rule?.trim() || `复核转化变化 ${liftPct.toFixed(1)}%，禁止再次上线该改法。`,
      origin_label_zh: "复核避坑沉淀", source_label_zh: "效果变差自动记住", created_at: nowIso,
    };
    st.rememberedBoundaries.unshift(boundary);
    st.avoidPatternCount += 1;
    return { ok: true, status: "LEARNED_AVOID_PATTERN", status_label_zh: "效果变差已生成撤回并记住避坑", message_plain: "复核显示改动后转化下降，已生成撤回建议并将该做法写入本店避坑规矩。", learned_lesson: null, learned_boundary: boundary, rollback_proposal_id: `prop-rb-${seq}`, lift_pct: liftPct, p_value: pValue };
  }
  if (liftPct > 0 && pValue < 0.05) {
    const lesson: ProvenStoreLesson = {
      lesson_id: `les-${slugify(pack.brand.brand_id)}-ab-${seq}`,
      title_zh: body.title_zh?.trim() || `${pack.brand.short_brand_name} 复核验证有效改法`,
      actionable_rule: body.actionable_rule?.trim() || `复核确认转化提升 +${liftPct.toFixed(1)}%，后续改稿优先沿用。`,
      lift_label_zh: `+${liftPct.toFixed(1)}% 转化提升`, module_label_zh: moduleLabelOf(body.module_id),
      source_label_zh: "本店对照实测沉淀", created_at: nowIso,
    };
    st.provenLessons.unshift(lesson);
    return { ok: true, status: "LEARNED_PROVEN_LESSON", status_label_zh: "已沉淀本店实测经验", message_plain: "复核确认转化显著提升，已自动沉淀为本店实测有效经验。", learned_lesson: lesson, learned_boundary: null, rollback_proposal_id: null, lift_pct: liftPct, p_value: pValue };
  }
  return { ok: true, status: "INCONCLUSIVE_KEEP_WATCHING", status_label_zh: "样本尚不足继续观察", message_plain: "当前对照差异未达到显著结论，暂不沉淀为正式经验。", learned_lesson: null, learned_boundary: null, rollback_proposal_id: null, lift_pct: liftPct, p_value: pValue };
}

export function recordStandaloneRejectLesson(
  ctx: StoreIsolationContext, proposalId: string, data: RejectProposalResponse, mode: RejectMode, comment: string,
): RememberedBoundaryRule {
  const pack = resolvePackForContext(ctx);
  const st = getScopeState(ctx, pack);
  const seq = String(st.seqCounter++).padStart(3, "0");
  const titleBase = data.proposal.plain_title || data.proposal.title || proposalId;
  const cleanComment = comment.trim() || `已打回提案「${titleBase}」，后续起草需规避该做法。`;
  const rule: RememberedBoundaryRule = {
    rule_id: `bnd-${slugify(pack.brand.brand_id)}-rej-${seq}`,
    title_zh: `${mode === "RETURN_FOR_REWRITE" ? "打回重写规矩" : "审批驳回规矩"}：${titleBase.slice(0, 26)}`,
    boundary_rule_zh: `提案 ${proposalId}（${data.proposal.sku_code}）：${cleanComment}`,
    origin_label_zh: mode === "RETURN_FOR_REWRITE" ? "打回重写沉淀" : "人工驳回沉淀",
    source_label_zh: "人工打回已记住", created_at: new Date().toISOString(),
  };
  st.rememberedBoundaries.unshift(rule);
  st.humanOverrideCount += 1;
  st.totalCalls += 1;
  for (const phrase of extractQuotedTerms(cleanComment)) {
    if (!st.forbiddenPhrases.includes(phrase)) st.forbiddenPhrases.push(phrase);
  }
  return rule;
}
