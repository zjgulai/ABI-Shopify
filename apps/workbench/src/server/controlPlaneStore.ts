import { createHash, randomUUID } from "node:crypto";
import type {
  ApproveProposalRequest,
  ApproveProposalResponse,
  CockpitOverviewPayload,
  LedgerListResponse,
  LedgerMutationRecord,
  ProposalRecord,
  ProposalsListResponse,
  RejectProposalRequest,
  RejectProposalResponse,
  RollbackMutationRequest,
  RollbackMutationResponse,
  StoreIsolationContext,
  WaitpointRecord,
} from "@/lib/types";
import {
  DEFAULT_STORE_CONTEXT,
  LEDGER_VERSION,
  SEED_COMPETITOR_GEO,
  SEED_DENOMINATOR_LEDGER,
  SEED_G1_G11_MATRIX,
  SEED_METRICS_DICTIONARY,
  SEED_SCQA_ROWS,
  SEED_TODAY_EVENTS,
  SNAPSHOT_TIMESTAMP,
  createSeedProposals,
} from "./seedData";

export class ControlPlaneHttpError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ControlPlaneHttpError";
    this.status = status;
  }
}

interface StoreState {
  proposals: Map<string, ProposalRecord>;
  ledgerMutations: LedgerMutationRecord[];
  waitpoints: WaitpointRecord[];
  idempotencyIndex: Map<string, ApproveProposalResponse>;
  rollbackIndex: Map<string, RollbackMutationResponse>;
  rolledBackTargets: Set<string>;
}

const GLOBAL_STORE_KEY = "__abiShopifyControlPlaneStoreV2";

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

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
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
  };
}

function getState(): StoreState {
  const g = globalThis as GlobalWithStore;
  if (!g[GLOBAL_STORE_KEY]) {
    g[GLOBAL_STORE_KEY] = createInitialState();
  }
  return g[GLOBAL_STORE_KEY];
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
  return out.sort((a, b) => a.proposal_id.localeCompare(b.proposal_id));
}

function getScopedProposal(ctx: StoreIsolationContext, proposalId: string): ProposalRecord {
  const state = getState();
  const prop = state.proposals.get(makeKey(ctx.tenant_id, ctx.store_id, proposalId));
  if (!prop) {
    throw new ControlPlaneHttpError(404, `Proposal ${proposalId} not found in isolated store scope`);
  }
  return prop;
}

export function getOverview(ctx: StoreIsolationContext = DEFAULT_STORE_CONTEXT): CockpitOverviewPayload {
  validateContext(ctx);
  const proposals = listScopedProposals(ctx);
  const pending = proposals.filter((p) => p.status === "WAITING_APPROVAL");
  const pendingL2 = pending.filter((p) => p.autonomy_level === "L2").length;
  const pendingL3 = pending.filter((p) => p.autonomy_level === "L3").length;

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
      net_revenue_usd: 184920.5,
      net_revenue_display: "$184,920.50",
      net_revenue_delta_pct: "+14.2%",
      gmv_usd: 201400,
      gmv_display: "$201,400.00",
      cm1_pct: 64.2,
      cm2_pct: 45.8,
      cm3_pct: 28.4,
      cm3_guardrail_pct: 28.0,
      tech_cro_score: 84,
      seo_aeo_geo_score: 76,
      webmcp_ready: true,
      rework_rate_pct: 0.8,
      rework_target_label: "<1.0%",
      pending_total_count: pending.length,
      pending_l2_count: pendingL2,
      pending_l3_count: pendingL3,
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
  const pending = items.filter((p) => p.status === "WAITING_APPROVAL");
  return {
    context: ctx,
    items: clone(items),
    pending_count: pending.length,
    pending_l2_count: pending.filter((p) => p.autonomy_level === "L2").length,
    pending_l3_count: pending.filter((p) => p.autonomy_level === "L3").length,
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
    throw new ControlPlaneHttpError(400, "idempotency_key is required");
  }

  const state = getState();
  const existing = state.idempotencyIndex.get(key);
  if (existing) {
    if (
      existing.proposal.proposal_id !== proposalId ||
      existing.proposal.tenant_id !== ctx.tenant_id ||
      existing.proposal.store_id !== ctx.store_id
    ) {
      throw new ControlPlaneHttpError(
        409,
        "idempotency_key already committed for a different proposal or store scope",
      );
    }
    return clone({ ...existing, idempotent_replay: true });
  }

  const prop = getScopedProposal(ctx, proposalId);
  if (prop.status !== "WAITING_APPROVAL") {
    throw new ControlPlaneHttpError(409, `Proposal ${proposalId} is in status ${prop.status}`);
  }

  const hasFailingGate = prop.gate_results.length !== 4 || prop.gate_results.some((g) => !g.passed);
  if (hasFailingGate) {
    throw new ControlPlaneHttpError(409, "All 4 hard gates must pass before commit");
  }

  const hasStrongEvidence = prop.evidences.some((ev) => ev.grade === "R" || ev.grade === "E");
  if (prop.autonomy_level === "L3" && !hasStrongEvidence) {
    throw new ControlPlaneHttpError(
      422,
      "Pure M-grade evidence cannot request L3 autonomous execution",
    );
  }

  const now = new Date();
  const nowIso = now.toISOString();
  const reverifyAtIso = new Date(now.getTime() + 48 * 3600 * 1000).toISOString();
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
    throw new ControlPlaneHttpError(400, "mode must be REJECT or RETURN_FOR_REWRITE");
  }
  const comment = body.comment.trim();
  if (body.mode === "RETURN_FOR_REWRITE" && !comment) {
    throw new ControlPlaneHttpError(400, "RETURN_FOR_REWRITE requires a non-blank comment");
  }

  const state = getState();
  const prop = getScopedProposal(ctx, proposalId);
  if (prop.status !== "WAITING_APPROVAL") {
    throw new ControlPlaneHttpError(409, `Proposal ${proposalId} is in status ${prop.status}`);
  }

  const nowIso = new Date().toISOString();
  const actorId = body.actor_id?.trim() || "l.chen@momcozy.ops";
  const noteText = comment || "运营官直接驳回该变更提案";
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
    throw new ControlPlaneHttpError(400, "idempotency_key is required");
  }

  const state = getState();
  const existing = state.rollbackIndex.get(key);
  if (existing) {
    if (existing.target_mutation_id !== mutationId) {
      throw new ControlPlaneHttpError(409, "idempotency_key already used for a different rollback");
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
    throw new ControlPlaneHttpError(404, `Mutation ${mutationId} not found in isolated store scope`);
  }
  if (state.rolledBackTargets.has(mutationId) || target.verify_status === "ROLLED_BACK") {
    throw new ControlPlaneHttpError(409, `Mutation ${mutationId} has already been rolled back`);
  }
  if (target.verify_status !== "READBACK_PASSED" && target.verify_status !== "VERIFIED") {
    throw new ControlPlaneHttpError(409, `Only committed mutations can be rolled back`);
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
          comment: `一键回滚：${body.reason.trim()}`,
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
  };
}
