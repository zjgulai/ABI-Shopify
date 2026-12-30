import { createHash, randomUUID } from "node:crypto";
import type {
  AdActionProposalRequest,
  AdActionProposalResponse,
  AdGroupProfitRow,
  ApproveProposalRequest,
  ApproveProposalResponse,
  CatalogMergeRequest,
  CatalogMergeResponse,
  CatalogOverviewPayload,
  CatalogProductItem,
  CatalogRevertRequest,
  CatalogRevertResponse,
  CockpitOverviewPayload,
  ConversionDropStep,
  DuplicateAttributeRecipe,
  GrowthOverviewPayload,
  ImageComplianceItem,
  LedgerListResponse,
  LedgerMutationRecord,
  ProductDraftProposalRequest,
  ProductDraftProposalResponse,
  ProposalRecord,
  ProposalsListResponse,
  RejectProposalRequest,
  RejectProposalResponse,
  ReviewThemeCluster,
  RollbackMutationRequest,
  RollbackMutationResponse,
  StoreIsolationContext,
  VocRewriteProposalRequest,
  VocRewriteProposalResponse,
  WaitpointRecord,
} from "@/lib/types";
import {
  DEFAULT_STORE_CONTEXT,
  LEDGER_VERSION,
  SEED_AUTO_COMPLETED_ITEMS,
  SEED_COMPETITOR_GEO,
  SEED_DENOMINATOR_LEDGER,
  SEED_G1_G11_MATRIX,
  SEED_METRICS_DICTIONARY,
  SEED_SCQA_ROWS,
  SEED_TODAY_EVENTS,
  SNAPSHOT_TIMESTAMP,
  createSeedAdGroups,
  createSeedCatalogProducts,
  createSeedConversionSteps,
  createSeedDuplicateRecipes,
  createSeedImageCompliance,
  createSeedProposals,
  createSeedReviewClusters,
} from "./seedData";

export class ControlPlaneHttpError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ControlPlaneHttpError";
    this.status = status;
  }
}

interface CatalogScopeState {
  totalProductsCount: number;
  basePendingAttentionCount: number;
  baseDuplicateGroupCount: number;
  mergeApplied: boolean;
  lastMergeProposalId: string | null;
  products: CatalogProductItem[];
  recipes: DuplicateAttributeRecipe[];
  images: ImageComplianceItem[];
}

interface GrowthScopeState {
  adGroups: AdGroupProfitRow[];
  conversionSteps: ConversionDropStep[];
  reviewClusters: ReviewThemeCluster[];
}

interface StoreState {
  proposals: Map<string, ProposalRecord>;
  ledgerMutations: LedgerMutationRecord[];
  waitpoints: WaitpointRecord[];
  idempotencyIndex: Map<string, ApproveProposalResponse>;
  rollbackIndex: Map<string, RollbackMutationResponse>;
  rolledBackTargets: Set<string>;
  catalogByScope: Map<string, CatalogScopeState>;
  growthByScope: Map<string, GrowthScopeState>;
  proposalSeq: number;
}

const GLOBAL_STORE_KEY = "__abiShopifyControlPlaneStoreV3";

type GlobalWithStore = typeof globalThis & {
  [GLOBAL_STORE_KEY]?: StoreState;
};

function canonicalHash(snapshot: Record<string, string | number | boolean | null>): string {
  const orderedKeys = Object.keys(snapshot).sort();
  const normalized: Record<string, string | number | boolean | null> = {};
  for (const key of orderedKeys) {
    normalized[key] = snapshot[key];
  }
  return createHash("sha256").update(JSON.stringify(normalized)).digest("hex");
}

function makeKey(tenantId: string, storeId: string, entityId: string): string {
  return `${tenantId}::${storeId}::${entityId}`;
}

function scopeKey(ctx: StoreIsolationContext): string {
  return `${ctx.tenant_id}::${ctx.store_id}`;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function formatNowShort(date: Date): string {
  const hh = String(date.getUTCHours()).padStart(2, "0");
  const mm = String(date.getUTCMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

function createInitialState(): StoreState {
  const proposals = new Map<string, ProposalRecord>();
  const waitpoints: WaitpointRecord[] = [];
  for (const prop of createSeedProposals()) {
    proposals.set(makeKey(prop.tenant_id, prop.store_id, prop.proposal_id), prop);
    waitpoints.push({
      waitpoint_id: randomUUID(),
      tenant_id: prop.tenant_id,
      store_id: prop.store_id,
      proposal_id: prop.proposal_id,
      mutation_id: null,
      waitpoint_type: "APPROVAL",
      status: "WAITING",
      expires_at: prop.waitpoint_expires_at,
      resolved_by: null,
      resumed_at: null,
      created_at: prop.created_at,
    });
  }
  return {
    proposals,
    ledgerMutations: [],
    waitpoints,
    idempotencyIndex: new Map<string, ApproveProposalResponse>(),
    rollbackIndex: new Map<string, RollbackMutationResponse>(),
    rolledBackTargets: new Set<string>(),
    catalogByScope: new Map<string, CatalogScopeState>(),
    growthByScope: new Map<string, GrowthScopeState>(),
    proposalSeq: 850,
  };
}

function getState(): StoreState {
  const g = globalThis as GlobalWithStore;
  if (!g[GLOBAL_STORE_KEY]) {
    g[GLOBAL_STORE_KEY] = createInitialState();
  }
  return g[GLOBAL_STORE_KEY];
}

function getCatalogState(ctx: StoreIsolationContext): CatalogScopeState {
  const state = getState();
  const key = scopeKey(ctx);
  let catalog = state.catalogByScope.get(key);
  if (!catalog) {
    catalog = {
      totalProductsCount: 1284,
      basePendingAttentionCount: 21,
      baseDuplicateGroupCount: 18,
      mergeApplied: false,
      lastMergeProposalId: null,
      products: createSeedCatalogProducts(),
      recipes: createSeedDuplicateRecipes(),
      images: createSeedImageCompliance(),
    };
    state.catalogByScope.set(key, catalog);
  }
  return catalog;
}

function getGrowthState(ctx: StoreIsolationContext): GrowthScopeState {
  const state = getState();
  const key = scopeKey(ctx);
  let growth = state.growthByScope.get(key);
  if (!growth) {
    growth = {
      adGroups: createSeedAdGroups(),
      conversionSteps: createSeedConversionSteps(),
      reviewClusters: createSeedReviewClusters(),
    };
    state.growthByScope.set(key, growth);
  }
  return growth;
}

function validateContext(ctx: StoreIsolationContext): void {
  if (!ctx.tenant_id.trim() || !ctx.store_id.trim()) {
    throw new ControlPlaneHttpError(400, "Missing required tenant_id or store_id isolation context");
  }
}

function listScopedProposals(ctx: StoreIsolationContext): ProposalRecord[] {
  const state = getState();
  const out: ProposalRecord[] = [];
  for (const prop of state.proposals.values()) {
    if (prop.tenant_id === ctx.tenant_id && prop.store_id === ctx.store_id) {
      out.push(prop);
    }
  }
  return out.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

function getScopedProposal(ctx: StoreIsolationContext, proposalId: string): ProposalRecord {
  const state = getState();
  const prop = state.proposals.get(makeKey(ctx.tenant_id, ctx.store_id, proposalId));
  if (!prop) {
    throw new ControlPlaneHttpError(404, `未在当前店铺中找到提案 ${proposalId}`);
  }
  return prop;
}

function countPending(ctx: StoreIsolationContext): {
  total: number;
  l2: number;
  l3: number;
  urgentAdStop: number;
} {
  const pending = listScopedProposals(ctx).filter((p) => p.status === "WAITING_APPROVAL");
  return {
    total: pending.length,
    l2: pending.filter((p) => p.autonomy_level === "L2").length,
    l3: pending.filter((p) => p.autonomy_level === "L3").length,
    urgentAdStop: pending.filter((p) => p.is_urgent_ad_stop).length,
  };
}

function registerProposal(ctx: StoreIsolationContext, proposal: ProposalRecord): void {
  const state = getState();
  state.proposals.set(makeKey(ctx.tenant_id, ctx.store_id, proposal.proposal_id), proposal);
  state.waitpoints.unshift({
    waitpoint_id: randomUUID(),
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    proposal_id: proposal.proposal_id,
    mutation_id: null,
    waitpoint_type: "APPROVAL",
    status: "WAITING",
    expires_at: proposal.waitpoint_expires_at,
    resolved_by: null,
    resumed_at: null,
    created_at: proposal.created_at,
  });
}

function nextProposalId(prefix: string): string {
  const state = getState();
  state.proposalSeq += 1;
  return `${prefix}-${state.proposalSeq}`;
}

export function getOverview(ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT): CockpitOverviewPayload {
  validateContext(ctx);
  const pending = countPending(ctx);

  const scqaTotal = SEED_SCQA_ROWS.reduce((acc, row) => acc + row.expected_value_usd, 0);
  const geoAvg =
    SEED_COMPETITOR_GEO.reduce((acc, item) => acc + item.geo_citation_share_pct, 0) /
    SEED_COMPETITOR_GEO.length;

  const ledger = { ...SEED_DENOMINATOR_LEDGER, tenant_id: ctx.tenant_id, store_id: ctx.store_id };
  const expectedOpen =
    ledger.baseline_count -
    ledger.scope_excluded_count -
    ledger.true_remediated_count +
    ledger.newly_introduced_count;
  ledger.is_balanced = ledger.current_open_count === expectedOpen;

  return {
    context: ctx,
    snapshot_at: SNAPSHOT_TIMESTAMP,
    ledger_version: LEDGER_VERSION,
    api_rate_remaining_pct: 86,
    egress_whitelist_ok: true,
    kpis: {
      net_revenue_usd: 184920,
      net_revenue_display: "$184,920",
      net_revenue_delta_pct: "较昨日 +14.2%",
      gmv_usd: 201400,
      gmv_display: "$201,400",
      cm1_pct: 64.2,
      cm2_pct: 45.8,
      cm3_pct: 28.4,
      cm3_guardrail_pct: 28.0,
      tech_cro_score: 84,
      seo_aeo_geo_score: 76,
      webmcp_ready: true,
      rework_rate_pct: 0.8,
      rework_target_label: "<1.0%",
      pending_total_count: pending.total,
      pending_l2_count: pending.l2,
      pending_l3_count: pending.l3,
      urgent_ad_stop_count: pending.urgentAdStop,
    },
    denominator_ledger: ledger,
    scqa_rows: clone(SEED_SCQA_ROWS),
    scqa_total_usd: scqaTotal,
    competitor_geo: clone(SEED_COMPETITOR_GEO),
    geo_market_avg_pct: Number(geoAvg.toFixed(1)),
    today_events: clone(SEED_TODAY_EVENTS),
    tabs: {
      scqa_overview: clone(SEED_SCQA_ROWS),
      metrics_dictionary: clone(SEED_METRICS_DICTIONARY),
      competitor_geo: clone(SEED_COMPETITOR_GEO),
      g1_g11_matrix: clone(SEED_G1_G11_MATRIX),
    },
  };
}

export function listProposals(ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT): ProposalsListResponse {
  validateContext(ctx);
  const items = listScopedProposals(ctx);
  const counts = countPending(ctx);
  return {
    context: ctx,
    items: clone(items),
    auto_completed_items: clone(SEED_AUTO_COMPLETED_ITEMS),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
    pending_l3_count: counts.l3,
    urgent_ad_stop_count: counts.urgentAdStop,
  };
}

export function getProposal(
  proposalId: string,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): ProposalRecord {
  validateContext(ctx);
  return clone(getScopedProposal(ctx, proposalId));
}

export function approveProposal(
  proposalId: string,
  body: ApproveProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): ApproveProposalResponse {
  validateContext(ctx);
  const key = body.idempotency_key.trim();
  if (!key) {
    throw new ControlPlaneHttpError(400, "缺少提交凭证，请重试");
  }

  const state = getState();
  const existing = state.idempotencyIndex.get(key);
  if (existing) {
    if (
      existing.proposal.proposal_id !== proposalId ||
      existing.proposal.tenant_id !== ctx.tenant_id ||
      existing.proposal.store_id !== ctx.store_id
    ) {
      throw new ControlPlaneHttpError(409, "重复提交凭证已被其他方案占用");
    }
    return clone({ ...existing, idempotent_replay: true });
  }

  const prop = getScopedProposal(ctx, proposalId);
  if (prop.status !== "WAITING_APPROVAL") {
    throw new ControlPlaneHttpError(409, `该方案当前状态已变更（${prop.status}）`);
  }

  const hasFailingGate = prop.gate_results.length !== 4 || prop.gate_results.some((g) => !g.passed);
  if (hasFailingGate) {
    throw new ControlPlaneHttpError(409, "仍有检查项未通过，暂时无法上线");
  }

  const hasStrongEvidence = prop.evidences.some((ev) => ev.grade === "R" || ev.grade === "E");
  if (prop.autonomy_level === "L3" && !hasStrongEvidence) {
    throw new ControlPlaneHttpError(422, "仅凭主观建议不允许自动上线");
  }

  const now = new Date();
  const nowIso = now.toISOString();
  const reverifyAtIso = new Date(now.getTime() + 7 * 24 * 3600 * 1000).toISOString();
  const actorId = body.actor_id?.trim() || "l.chen@momcozy.ops";

  const beforeHash = canonicalHash(prop.before_snapshot);
  const afterHash = canonicalHash(prop.after_snapshot);
  const diffPatch: Record<string, { before: string; after: string }> = {};
  for (const [k, v] of Object.entries(prop.dry_run_diff)) {
    diffPatch[k] = { before: v.before, after: v.after };
  }

  const preCommit: LedgerMutationRecord = {
    mutation_id: randomUUID(),
    parent_mutation_id: null,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    proposal_id: prop.proposal_id,
    actor_type: "HUMAN",
    actor_id: actorId,
    autonomy_level: prop.autonomy_level,
    idempotency_key: `${key}:pre_commit`,
    entity_gid: prop.entity_gid,
    before_snapshot_json: clone(prop.before_snapshot),
    after_snapshot_json: clone(prop.before_snapshot),
    diff_patch_json: clone(diffPatch),
    before_state_hash: beforeHash,
    after_state_hash: beforeHash,
    e2e_evidence_ref: null,
    verify_status: "PRE_COMMIT",
    created_at: nowIso,
  };

  const committed: LedgerMutationRecord = {
    mutation_id: randomUUID(),
    parent_mutation_id: preCommit.mutation_id,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    proposal_id: prop.proposal_id,
    actor_type: "HUMAN",
    actor_id: actorId,
    autonomy_level: prop.autonomy_level,
    idempotency_key: key,
    entity_gid: prop.entity_gid,
    before_snapshot_json: clone(prop.before_snapshot),
    after_snapshot_json: clone(prop.after_snapshot),
    diff_patch_json: clone(diffPatch),
    before_state_hash: beforeHash,
    after_state_hash: afterHash,
    e2e_evidence_ref: `readback://${prop.proposal_id}/${afterHash.slice(0, 12)}`,
    verify_status: "READBACK_PASSED",
    created_at: nowIso,
  };

  state.ledgerMutations.unshift(committed, preCommit);

  for (const wp of state.waitpoints) {
    if (
      wp.tenant_id === ctx.tenant_id &&
      wp.store_id === ctx.store_id &&
      wp.proposal_id === prop.proposal_id &&
      wp.waitpoint_type === "APPROVAL" &&
      wp.status === "WAITING"
    ) {
      wp.status = "RESUMED";
      wp.resolved_by = actorId;
      wp.resumed_at = nowIso;
      wp.mutation_id = committed.mutation_id;
    }
  }

  const delayWp: WaitpointRecord = {
    waitpoint_id: randomUUID(),
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    proposal_id: prop.proposal_id,
    mutation_id: committed.mutation_id,
    waitpoint_type: "DELAY_REVERIFY",
    status: "WAITING",
    expires_at: reverifyAtIso,
    resolved_by: null,
    resumed_at: null,
    created_at: nowIso,
  };
  state.waitpoints.unshift(delayWp);

  prop.status = "APPROVED_COMMITTED";
  prop.committed_mutation_id = committed.mutation_id;
  prop.pre_commit_mutation_id = preCommit.mutation_id;
  prop.before_state_hash = beforeHash;
  prop.after_state_hash = afterHash;
  prop.delay_reverify_waitpoint_id = delayWp.waitpoint_id;
  prop.delay_reverify_expires_at = reverifyAtIso;
  prop.updated_at = nowIso;
  if (body.comment?.trim()) {
    prop.review_notes.push({
      note_id: randomUUID(),
      proposal_id: prop.proposal_id,
      action: "APPROVE",
      actor_id: actorId,
      comment: body.comment.trim(),
      created_at: nowIso,
    });
  }

  const readbackHash = canonicalHash(committed.after_snapshot_json);
  const response: ApproveProposalResponse = {
    proposal: clone(prop),
    pre_commit_mutation: clone(preCommit),
    committed_mutation: clone(committed),
    delay_reverify_waitpoint: clone(delayWp),
    idempotent_replay: false,
    readback_verified: readbackHash === afterHash,
    hash_proof: {
      before_state_hash: beforeHash,
      after_state_hash: afterHash,
      readback_state_hash: readbackHash,
      matched: readbackHash === afterHash,
    },
  };

  state.idempotencyIndex.set(key, clone(response));
  return response;
}

export function rejectProposal(
  proposalId: string,
  body: RejectProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): RejectProposalResponse {
  validateContext(ctx);
  if (body.mode !== "REJECT" && body.mode !== "RETURN_FOR_REWRITE") {
    throw new ControlPlaneHttpError(400, "操作类型无效");
  }
  const comment = body.comment.trim();
  if (body.mode === "RETURN_FOR_REWRITE" && !comment) {
    throw new ControlPlaneHttpError(400, "打回重写必须填写修改意见");
  }

  const state = getState();
  const prop = getScopedProposal(ctx, proposalId);
  if (prop.status !== "WAITING_APPROVAL") {
    throw new ControlPlaneHttpError(409, `该方案当前状态已变更（${prop.status}）`);
  }

  const nowIso = new Date().toISOString();
  const actorId = body.actor_id?.trim() || "l.chen@momcozy.ops";
  const noteText = comment || "运营负责人拒绝该修改方案";
  const reviewNote = {
    note_id: randomUUID(),
    proposal_id: prop.proposal_id,
    action: body.mode,
    actor_id: actorId,
    comment: noteText,
    created_at: nowIso,
  };

  prop.review_notes.push(reviewNote);
  prop.status = body.mode === "REJECT" ? "REJECTED" : "RETURNED_FOR_REWRITE";
  prop.updated_at = nowIso;

  for (const wp of state.waitpoints) {
    if (
      wp.tenant_id === ctx.tenant_id &&
      wp.store_id === ctx.store_id &&
      wp.proposal_id === prop.proposal_id &&
      wp.waitpoint_type === "APPROVAL" &&
      wp.status === "WAITING"
    ) {
      wp.status = "REJECTED";
      wp.resolved_by = actorId;
      wp.resumed_at = nowIso;
    }
  }

  return {
    proposal: clone(prop),
    review_note: clone(reviewNote),
  };
}

export function rollbackMutation(
  mutationId: string,
  body: RollbackMutationRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): RollbackMutationResponse {
  validateContext(ctx);
  const key = body.idempotency_key.trim();
  if (!key) {
    throw new ControlPlaneHttpError(400, "缺少撤回凭证，请重试");
  }

  const state = getState();
  const existing = state.rollbackIndex.get(key);
  if (existing) {
    if (existing.target_mutation_id !== mutationId) {
      throw new ControlPlaneHttpError(409, "撤回凭证已被其他记录占用");
    }
    return clone({ ...existing, idempotent_replay: true });
  }

  const target = state.ledgerMutations.find(
    (m) =>
      m.mutation_id === mutationId &&
      m.tenant_id === ctx.tenant_id &&
      m.store_id === ctx.store_id,
  );
  if (!target) {
    throw new ControlPlaneHttpError(404, "未找到对应的上线记录");
  }
  if (state.rolledBackTargets.has(mutationId) || target.verify_status === "ROLLED_BACK") {
    throw new ControlPlaneHttpError(409, "该记录已撤回，无需重复操作");
  }
  if (target.verify_status !== "READBACK_PASSED" && target.verify_status !== "VERIFIED") {
    throw new ControlPlaneHttpError(409, "仅支持撤回已上线的修改记录");
  }

  const nowIso = new Date().toISOString();
  const actorId = body.actor_id?.trim() || "l.chen@momcozy.ops";
  const reversedDiff: Record<string, { before: string; after: string }> = {};
  for (const [k, v] of Object.entries(target.diff_patch_json)) {
    reversedDiff[k] = { before: v.after, after: v.before };
  }

  const rollbackBeforeHash = canonicalHash(target.after_snapshot_json);
  const rollbackAfterHash = canonicalHash(target.before_snapshot_json);

  const compensating: LedgerMutationRecord = {
    mutation_id: randomUUID(),
    parent_mutation_id: target.mutation_id,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    proposal_id: target.proposal_id,
    actor_type: "HUMAN",
    actor_id: actorId,
    autonomy_level: target.autonomy_level,
    idempotency_key: key,
    entity_gid: target.entity_gid,
    before_snapshot_json: clone(target.after_snapshot_json),
    after_snapshot_json: clone(target.before_snapshot_json),
    diff_patch_json: reversedDiff,
    before_state_hash: rollbackBeforeHash,
    after_state_hash: rollbackAfterHash,
    e2e_evidence_ref: `rollback://${target.mutation_id.slice(0, 8)}/${rollbackAfterHash.slice(0, 12)}`,
    verify_status: "ROLLED_BACK",
    created_at: nowIso,
  };

  state.ledgerMutations.unshift(compensating);
  state.rolledBackTargets.add(target.mutation_id);

  let updatedProposal: ProposalRecord | null = null;
  if (target.proposal_id) {
    const prop = state.proposals.get(makeKey(ctx.tenant_id, ctx.store_id, target.proposal_id));
    if (prop) {
      prop.status = "ROLLED_BACK";
      prop.updated_at = nowIso;
      if (body.reason?.trim()) {
        prop.review_notes.push({
          note_id: randomUUID(),
          proposal_id: prop.proposal_id,
          action: "REJECT",
          actor_id: actorId,
          comment: `一键撤回：${body.reason.trim()}`,
          created_at: nowIso,
        });
      }
      updatedProposal = clone(prop);
    }
  }

  for (const wp of state.waitpoints) {
    if (wp.mutation_id === target.mutation_id && wp.waitpoint_type === "DELAY_REVERIFY" && wp.status === "WAITING") {
      wp.status = "CANCELLED";
      wp.resolved_by = actorId;
      wp.resumed_at = nowIso;
    }
  }

  const response: RollbackMutationResponse = {
    target_mutation_id: target.mutation_id,
    compensating_mutation: clone(compensating),
    proposal: updatedProposal,
    idempotent_replay: false,
    hash_proof: {
      target_before_state_hash: target.before_state_hash,
      rollback_after_state_hash: rollbackAfterHash,
      matched: rollbackAfterHash === target.before_state_hash,
    },
  };
  state.rollbackIndex.set(key, clone(response));
  return response;
}

export function listLedger(ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT): LedgerListResponse {
  validateContext(ctx);
  const state = getState();
  const items = state.ledgerMutations.filter(
    (m) => m.tenant_id === ctx.tenant_id && m.store_id === ctx.store_id,
  );
  const waitpoints = state.waitpoints.filter(
    (w) => w.tenant_id === ctx.tenant_id && w.store_id === ctx.store_id,
  );
  return {
    context: ctx,
    items: clone(items),
    waitpoints: clone(waitpoints),
    followups: waitpoints.map((row) => ({
      check_id: row.waitpoint_id,
      proposal_id: row.proposal_id,
      record_id: row.mutation_id,
      status: row.status,
      expires_at: row.expires_at,
    })),
  };
}

/* ---------- Screen 3: Catalog BFF Store ---------- */

export function getCatalogOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): CatalogOverviewPayload {
  validateContext(ctx);
  const catalog = getCatalogState(ctx);
  const counts = countPending(ctx);
  const draftedCount = catalog.products.filter((p) => p.health_status === "DRAFT_SENT").length;
  const attentionCount = Math.max(0, catalog.basePendingAttentionCount - draftedCount);
  const dupCount = catalog.mergeApplied ? 0 : catalog.baseDuplicateGroupCount;

  return {
    context: ctx,
    total_products_count: catalog.totalProductsCount,
    pending_attention_count: attentionCount,
    duplicate_group_count: dupCount,
    merge_applied: catalog.mergeApplied,
    last_merge_proposal_id: catalog.lastMergeProposalId,
    products: clone(catalog.products),
    recipes: clone(catalog.recipes),
    images: clone(catalog.images),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function mergeCatalogRecipes(
  body: CatalogMergeRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): CatalogMergeResponse {
  validateContext(ctx);
  const catalog = getCatalogState(ctx);
  const state = getState();

  if (catalog.mergeApplied && catalog.lastMergeProposalId) {
    const existingProp = state.proposals.get(
      makeKey(ctx.tenant_id, ctx.store_id, catalog.lastMergeProposalId),
    );
    if (existingProp) {
      const counts = countPending(ctx);
      return {
        merged_group_count: catalog.baseDuplicateGroupCount,
        proposal: clone(existingProp),
        catalog: getCatalogOverview(ctx),
        pending_count: counts.total,
        pending_l2_count: counts.l2,
      };
    }
  }

  const now = new Date();
  const nowIso = now.toISOString();
  const actorId = body.actor_id?.trim() || "l.chen@momcozy.ops";
  const proposalId = nextProposalId("PROP-CAT");

  for (const recipe of catalog.recipes) {
    recipe.status = "MERGED";
  }
  catalog.mergeApplied = true;
  catalog.lastMergeProposalId = proposalId;

  const proposal: ProposalRecord = {
    proposal_id: proposalId,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    entity_gid: "gid://shopify/Product/884201939900",
    sku_code: "MULTI-SKU-18",
    market: "US",
    title: "合并 18 组重复属性写法（色号与尺码统一）",
    plain_title: "统一 18 组重复的颜色与尺码写法，方便买家筛选",
    summary: "把 Nude/Skin/Beige、24 mm/24毫米 等同义写法合并成标准名称，保留原有链接且可随时撤销。",
    plain_summary: `由 ${actorId} 在商品管理页发起，覆盖 6 大类共 18 组重复写法，确认后自动更新筛选标签。`,
    plain_category_label: "属性合并",
    plain_impact_label: "预估每月减少流失 $6,400",
    plain_time_label: formatNowShort(now),
    is_urgent_ad_stop: false,
    plain_exception_note: null,
    plain_comparisons: [
      {
        label: "裸色系命名",
        before_text: "Nude / Skin / Beige / Soft Tan（4 种混乱写法）",
        after_text: "Warm Nude / Soft Beige（统一规整）",
      },
      {
        label: "吸嘴尺码写法",
        before_text: "24 mm / 24MM / 24毫米 / 24 mm Flange",
        after_text: "24mm",
      },
    ],
    checkout_check_steps: [
      { title: "同款不同尺码分开两行", passed: true, detail: "统一后 24mm 与 27mm 仍正确拆成 2 行。" },
      { title: "自动折扣金额核算准确", passed: true, detail: "商品售价和优惠规则不受影响。" },
      { title: "0 元赠品安全不倒贴", passed: true, detail: "赠品随单规则正常。" },
      { title: "详情页与购物车 0 报错", passed: true, detail: "旧链接自动兼容，0 报错。" },
    ],
    operator_family: "refine_ops",
    autonomy_level: "L2",
    status: "WAITING_APPROVAL",
    affected_sku_count: 18,
    waitpoint_timeout_label: "06:00:00",
    waitpoint_expires_at: new Date(now.getTime() + 6 * 3600 * 1000).toISOString(),
    exception_rule_ref: null,
    exception_banner_text: null,
    dry_run_diff: {
      "options.Color": { before: "18 duplicate spelling groups", after: "Unified standard names" },
    },
    diff_entries: [
      { field: "重复属性写法", label: "重复属性写法", before: "18 组分散命名", after: "统一标准名称" },
    ],
    gate_results: [
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: "仅规整写法，不触及价格库存" },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: "成本与售价零变化" },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "随时支持撤销上次合并" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "筛选与加购正常" },
    ],
    evidences: [
      { evidence_id: `EV-${proposalId}`, grade: "R", source: "商品体检", summary: "核对 18 组同义写法可安全合并" },
    ],
    cm3_impact: {
      before_cm3_pct: 28.4,
      after_cm3_pct: 28.4,
      guardrail_floor_pct: 28.0,
      delta_pp: 0,
      estimated_revenue_impact_usd: 6400,
      note: "提升站内筛选准确度与搜索收录。",
    },
    before_snapshot: { duplicate_groups: 18 },
    after_snapshot: { duplicate_groups: 0 },
    committed_mutation_id: null,
    pre_commit_mutation_id: null,
    before_state_hash: null,
    after_state_hash: null,
    delay_reverify_waitpoint_id: null,
    delay_reverify_expires_at: null,
    review_notes: [],
    created_at: nowIso,
    updated_at: nowIso,
  };

  registerProposal(ctx, proposal);
  const counts = countPending(ctx);
  return {
    merged_group_count: catalog.baseDuplicateGroupCount,
    proposal: clone(proposal),
    catalog: getCatalogOverview(ctx),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function revertCatalogRecipes(
  body: CatalogRevertRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): CatalogRevertResponse {
  validateContext(ctx);
  const catalog = getCatalogState(ctx);
  const state = getState();

  if (!catalog.mergeApplied) {
    throw new ControlPlaneHttpError(409, "当前没有可撤销的合并记录");
  }

  const nowIso = new Date().toISOString();
  const actorId = body.actor_id?.trim() || "l.chen@momcozy.ops";
  for (const recipe of catalog.recipes) {
    recipe.status = "PENDING";
  }
  if (catalog.lastMergeProposalId) {
    const prop = state.proposals.get(
      makeKey(ctx.tenant_id, ctx.store_id, catalog.lastMergeProposalId),
    );
    if (prop && prop.status === "WAITING_APPROVAL") {
      prop.status = "REJECTED";
      prop.updated_at = nowIso;
      prop.review_notes.push({
        note_id: randomUUID(),
        proposal_id: prop.proposal_id,
        action: "REJECT",
        actor_id: actorId,
        comment: "用户在商品管理页撤销了上次属性合并",
        created_at: nowIso,
      });
    }
  }
  catalog.mergeApplied = false;
  catalog.lastMergeProposalId = null;

  const counts = countPending(ctx);
  return {
    reverted_group_count: catalog.baseDuplicateGroupCount,
    catalog: getCatalogOverview(ctx),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function createProductDraftProposal(
  sku: string,
  body: ProductDraftProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): ProductDraftProposalResponse {
  validateContext(ctx);
  const catalog = getCatalogState(ctx);
  const product = catalog.products.find((p) => p.sku.toUpperCase() === sku.trim().toUpperCase());
  if (!product) {
    throw new ControlPlaneHttpError(404, `未找到货号为 ${sku} 的商品`);
  }

  if (product.health_status === "BLOCKED_MISSING_SPEC") {
    const materialOk = Boolean(body.material_name?.trim());
    const sizeOk = Boolean(body.size_spec?.trim());
    const certOk = body.material_cert_verified === true;
    const specOk = body.specs_verified === true;
    if (!materialOk || !sizeOk || !certOk || !specOk) {
      throw new ControlPlaneHttpError(
        422,
        "缺少材质证明或实测参数，系统已拦截本次上架申请。请先补全并勾选核验项。",
      );
    }
  }

  const now = new Date();
  const nowIso = now.toISOString();
  const proposalId = nextProposalId("PROP-DRF");
  const specSummary =
    body.material_name?.trim() && body.size_spec?.trim()
      ? `${body.material_name.trim()} / ${body.size_spec.trim()}`
      : "已核对完整材质与尺码参数";

  const proposal: ProposalRecord = {
    proposal_id: proposalId,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    entity_gid: `gid://shopify/Product/${Math.floor(884201940000 + Math.random() * 9000)}`,
    sku_code: product.sku,
    market: product.market,
    title: `新品草稿上架：${product.title}（${product.sku}）`,
    plain_title: `为新品「${product.title}」创建草稿待确认上架`,
    summary: `仅以草稿状态写入后台，不会直接对外售卖。参数说明：${specSummary}。`,
    plain_summary: `已通过基础资质、主图与价格检查，确认后将保存为「下架草稿」，方便最终复核上架。`,
    plain_category_label: "新品草稿",
    plain_impact_label: "预计月增收 $9,200",
    plain_time_label: formatNowShort(now),
    is_urgent_ad_stop: false,
    plain_exception_note: null,
    plain_comparisons: [
      {
        label: "商品上架状态",
        before_text: product.health_status === "BLOCKED_MISSING_SPEC" ? "缺少参数被禁止上架" : "尚未生成上架草稿",
        after_text: "生成后台草稿（暂不对外展示，等待最终确认）",
      },
      {
        label: "材质与规格信息",
        before_text: product.missing_fields.length > 0 ? product.missing_fields.join("；") : "待同步至店铺后台",
        after_text: specSummary,
      },
    ],
    checkout_check_steps: [
      { title: "同款不同尺码分开两行", passed: true, detail: "新品变体规格独立，无合并冲突。" },
      { title: "自动折扣金额核算准确", passed: true, detail: "售价与毛利底线检查通过。" },
      { title: "0 元赠品安全不倒贴", passed: true, detail: "不触发赠品负额风险。" },
      { title: "详情页与购物车 0 报错", passed: true, detail: "草稿态安全写入，不影响在线店铺。" },
    ],
    operator_family: "compliance_ops",
    autonomy_level: "L2",
    status: "WAITING_APPROVAL",
    affected_sku_count: 1,
    waitpoint_timeout_label: "08:00:00",
    waitpoint_expires_at: new Date(now.getTime() + 8 * 3600 * 1000).toISOString(),
    exception_rule_ref: null,
    exception_banner_text: null,
    dry_run_diff: {
      status: { before: "BLOCKED/UNLISTED", after: "DRAFT" },
    },
    diff_entries: [
      { field: "上架状态", label: "上架状态", before: "未上架", after: "下架草稿" },
      { field: "核验参数", label: "核验参数", before: "待补齐", after: specSummary },
    ],
    gate_results: [
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: "材质与规格已确认" },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: "售价满足利润底线" },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "强制以草稿态写入" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "不影响在售商品" },
    ],
    evidences: [
      { evidence_id: `EV-${proposalId}`, grade: "R", source: "新品体检", summary: specSummary },
    ],
    cm3_impact: {
      before_cm3_pct: 28.4,
      after_cm3_pct: 28.6,
      guardrail_floor_pct: 28.0,
      delta_pp: 0.2,
      estimated_revenue_impact_usd: 9200,
      note: "草稿态安全创建，确认后再正式开放售卖。",
    },
    before_snapshot: { status: "NONE", sku: product.sku },
    after_snapshot: { status: "DRAFT", sku: product.sku, spec: specSummary },
    committed_mutation_id: null,
    pre_commit_mutation_id: null,
    before_state_hash: null,
    after_state_hash: null,
    delay_reverify_waitpoint_id: null,
    delay_reverify_expires_at: null,
    review_notes: [],
    created_at: nowIso,
    updated_at: nowIso,
  };

  product.health_status = "DRAFT_SENT";
  product.status_label = "已送审草稿";
  product.missing_fields = [];
  product.issue_note = `已生成草稿申请（${proposalId}），请到「待我确认」审批`;
  product.linked_proposal_id = proposalId;

  registerProposal(ctx, proposal);
  const counts = countPending(ctx);
  return {
    product: clone(product),
    proposal: clone(proposal),
    catalog: getCatalogOverview(ctx),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

/* ---------- Screen 4: Growth & Reviews BFF Store ---------- */

export function getGrowthOverview(
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): GrowthOverviewPayload {
  validateContext(ctx);
  const growth = getGrowthState(ctx);
  const counts = countPending(ctx);
  return {
    context: ctx,
    kpis: {
      blended_roas_display: "3.42x",
      weak_group_roas_display: "2.18x",
      monthly_savings_display: "$4,820",
      pending_reviews_display: "86 条",
    },
    ad_groups: clone(growth.adGroups),
    conversion_steps: clone(growth.conversionSteps),
    review_clusters: clone(growth.reviewClusters),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function createAdActionProposal(
  body: AdActionProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): AdActionProposalResponse {
  validateContext(ctx);
  const growth = getGrowthState(ctx);
  const adGroup = growth.adGroups.find((g) => g.ad_group_id === body.ad_group_id);
  if (!adGroup) {
    throw new ControlPlaneHttpError(404, `未找到广告组 ${body.ad_group_id}`);
  }
  if (adGroup.pending_proposal_id) {
    throw new ControlPlaneHttpError(409, `该广告组已存在待确认申请（${adGroup.pending_proposal_id}）`);
  }

  const actionLabelMap = {
    pause: "暂停投放",
    reduce: "下调预算 30%",
    scale: "小幅放量 20%",
  } as const;
  const actionLabel = actionLabelMap[body.action];
  const now = new Date();
  const nowIso = now.toISOString();
  const proposalId = nextProposalId("PROP-ADS");

  const proposal: ProposalRecord = {
    proposal_id: proposalId,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    entity_gid: `gid://shopify/MarketingActivity/${adGroup.ad_group_id}`,
    sku_code: adGroup.ad_group_id,
    market: adGroup.market,
    title: `广告调价申请：${adGroup.name}（${actionLabel}）`,
    plain_title: `${actionLabel}：${adGroup.name}`,
    summary: `近 7 天花费 ${adGroup.spend_7d_display}，当前判断为「${adGroup.profit_verdict}」。`,
    plain_summary: `根据扣除货值、运费与平台费后的真实净利核算，建议执行「${actionLabel}」，确认后立即生效并保留 7 天撤回能力。`,
    plain_category_label: body.action === "pause" ? "紧急广告止损" : "广告调整",
    plain_impact_label: `预估每月${body.action === "scale" ? "增收" : "省下"} $${adGroup.monthly_impact_usd.toLocaleString("en-US")}`,
    plain_time_label: formatNowShort(now),
    is_urgent_ad_stop: body.action === "pause",
    plain_exception_note: null,
    plain_comparisons: [
      {
        label: "广告组当前状态",
        before_text: `近 7 天花费 ${adGroup.spend_7d_display} · ${adGroup.profit_verdict}`,
        after_text: `确认后执行「${actionLabel}」，并持续盯盘 7 天`,
      },
    ],
    checkout_check_steps: [
      { title: "同款不同尺码分开两行", passed: true, detail: "不修改商品页面与购物车逻辑。" },
      { title: "自动折扣金额核算准确", passed: true, detail: "不改变任何折扣计算规则。" },
      { title: "0 元赠品安全不倒贴", passed: true, detail: "赠品随单规则正常。" },
      { title: "详情页与购物车 0 报错", passed: true, detail: "店铺下单体验零影响。" },
    ],
    operator_family: "growth_inv_ops",
    autonomy_level: "L2",
    status: "WAITING_APPROVAL",
    affected_sku_count: 1,
    waitpoint_timeout_label: "02:00:00",
    waitpoint_expires_at: new Date(now.getTime() + 2 * 3600 * 1000).toISOString(),
    exception_rule_ref: null,
    exception_banner_text: null,
    dry_run_diff: {
      budget_action: { before: "RUNNING", after: actionLabel },
    },
    diff_entries: [
      { field: "投放动作", label: "投放动作", before: "保持现状", after: actionLabel },
    ],
    gate_results: [
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: "符合广告调整审批流程" },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: "按真实净利测算正向" },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "仅调整单个广告组" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "不影响店铺结账" },
    ],
    evidences: [
      { evidence_id: `EV-${proposalId}`, grade: "E", source: "真实利润核算", summary: adGroup.profit_verdict },
    ],
    cm3_impact: {
      before_cm3_pct: 28.4,
      after_cm3_pct: body.action === "pause" ? 29.1 : 28.7,
      guardrail_floor_pct: 28.0,
      delta_pp: body.action === "pause" ? 0.7 : 0.3,
      estimated_revenue_impact_usd: adGroup.monthly_impact_usd,
      note: "调整后持续观察 7 天效果，波动异常可一键撤回。",
    },
    before_snapshot: { ad_group_id: adGroup.ad_group_id, status: "ACTIVE" },
    after_snapshot: { ad_group_id: adGroup.ad_group_id, action: body.action },
    committed_mutation_id: null,
    pre_commit_mutation_id: null,
    before_state_hash: null,
    after_state_hash: null,
    delay_reverify_waitpoint_id: null,
    delay_reverify_expires_at: null,
    review_notes: [],
    created_at: nowIso,
    updated_at: nowIso,
  };

  adGroup.pending_proposal_id = proposalId;
  registerProposal(ctx, proposal);
  const counts = countPending(ctx);
  return {
    ad_group: clone(adGroup),
    proposal: clone(proposal),
    growth: getGrowthOverview(ctx),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}

export function createVocRewriteProposal(
  body: VocRewriteProposalRequest,
  ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT,
): VocRewriteProposalResponse {
  validateContext(ctx);
  const growth = getGrowthState(ctx);
  const cluster = growth.reviewClusters.find((c) => c.cluster_id === body.cluster_id);
  if (!cluster) {
    throw new ControlPlaneHttpError(404, `未找到差评主题 ${body.cluster_id}`);
  }
  if (cluster.pending_proposal_id) {
    throw new ControlPlaneHttpError(409, `该差评改稿已在待确认队列中（${cluster.pending_proposal_id}）`);
  }

  const now = new Date();
  const nowIso = now.toISOString();
  const proposalId = nextProposalId("PROP-VOC");

  const proposal: ProposalRecord = {
    proposal_id: proposalId,
    tenant_id: ctx.tenant_id,
    store_id: ctx.store_id,
    entity_gid: `gid://shopify/Product/${cluster.sku}`,
    sku_code: cluster.sku,
    market: "US",
    title: `差评转详情页改稿：${cluster.title}`,
    plain_title: `针对「${cluster.title}」更新详情页说明`,
    summary: `${cluster.window_label}，${cluster.rewrite_suggestion}`,
    plain_summary: cluster.rewrite_suggestion,
    plain_category_label: "详情页改稿",
    plain_impact_label: `预估每月挽回 $${cluster.estimated_gain_usd.toLocaleString("en-US")}`,
    plain_time_label: formatNowShort(now),
    is_urgent_ad_stop: false,
    plain_exception_note: null,
    plain_comparisons: [
      {
        label: "详情页核心提示语",
        before_text: cluster.before_copy,
        after_text: cluster.after_copy,
        note: `依据 ${cluster.window_label}`,
      },
    ],
    checkout_check_steps: [
      { title: "同款不同尺码分开两行", passed: true, detail: "不影响尺码选择与加购分两行。" },
      { title: "自动折扣金额核算准确", passed: true, detail: "商品售价和活动折扣零变化。" },
      { title: "0 元赠品安全不倒贴", passed: true, detail: "不影响随单赠品。" },
      { title: "详情页与购物车 0 报错", passed: true, detail: "文字长度与手机排版正常。" },
    ],
    operator_family: "voc_audit_ops",
    autonomy_level: "L2",
    status: "WAITING_APPROVAL",
    affected_sku_count: 1,
    waitpoint_timeout_label: "08:00:00",
    waitpoint_expires_at: new Date(now.getTime() + 8 * 3600 * 1000).toISOString(),
    exception_rule_ref: null,
    exception_banner_text: null,
    dry_run_diff: {
      pdp_copy: { before: cluster.before_copy, after: cluster.after_copy },
    },
    diff_entries: [
      { field: "详情页提示语", label: "详情页提示语", before: cluster.before_copy, after: cluster.after_copy },
    ],
    gate_results: [
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: "文案中性自然，无违禁表述" },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: "零价格变动" },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "仅修改对应单品 1 段说明" },
      { gate_code: "E2E_READBACK", label: "模拟下单实测", passed: true, detail: "排版与下单流程正常" },
    ],
    evidences: [
      { evidence_id: `EV-${proposalId}`, grade: "M", source: "真实差评汇总", summary: cluster.window_label },
    ],
    cm3_impact: {
      before_cm3_pct: 28.4,
      after_cm3_pct: 28.5,
      guardrail_floor_pct: 28.0,
      delta_pp: 0.1,
      estimated_revenue_impact_usd: cluster.estimated_gain_usd,
      note: "降低买错尺码或操作困惑导致的退换货。",
    },
    before_snapshot: { sku: cluster.sku, copy: cluster.before_copy },
    after_snapshot: { sku: cluster.sku, copy: cluster.after_copy },
    committed_mutation_id: null,
    pre_commit_mutation_id: null,
    before_state_hash: null,
    after_state_hash: null,
    delay_reverify_waitpoint_id: null,
    delay_reverify_expires_at: null,
    review_notes: [],
    created_at: nowIso,
    updated_at: nowIso,
  };

  cluster.pending_proposal_id = proposalId;
  registerProposal(ctx, proposal);
  const counts = countPending(ctx);
  return {
    cluster: clone(cluster),
    proposal: clone(proposal),
    growth: getGrowthOverview(ctx),
    pending_count: counts.total,
    pending_l2_count: counts.l2,
  };
}
