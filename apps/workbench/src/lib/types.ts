export type AutonomyLevel = "L0" | "L1" | "L2" | "L3";
export type EvidenceGrade = "R" | "E" | "M";
export type GateCode =
  | "INTAKE_COMPLIANCE"
  | "FINANCE_BOUNDARY"
  | "SANDBOX_DIFF"
  | "E2E_READBACK";

export type ProposalStatus =
  | "WAITING_APPROVAL"
  | "APPROVED_COMMITTED"
  | "REJECTED"
  | "RETURNED_FOR_REWRITE"
  | "ROLLED_BACK";

export type LedgerVerifyStatus =
  | "PENDING"
  | "PRE_COMMIT"
  | "READBACK_PASSED"
  | "VERIFIED"
  | "FAILED"
  | "ROLLED_BACK";

export type MarketCode = "ALL" | "US" | "EU" | "UK";
export type HorizonTag = "Now" | "Next" | "Later";
export type RejectMode = "REJECT" | "RETURN_FOR_REWRITE";

export interface StoreIsolationContext {
  tenant_id: string;
  brand_id: string;
  store_id: string;
  myshopify_domain: string;
  display_name: string;
}

export interface KpiSummary {
  net_revenue_usd: number;
  net_revenue_display: string;
  net_revenue_delta_pct: string;
  gmv_usd: number;
  gmv_display: string;
  cm1_pct: number;
  cm2_pct: number;
  cm3_pct: number;
  cm3_guardrail_pct: number;
  tech_cro_score: number;
  seo_aeo_geo_score: number;
  webmcp_ready: boolean;
  rework_rate_pct: number;
  rework_target_label: string;
  pending_total_count: number;
  pending_l2_count: number;
  pending_l3_count: number;
}

export interface DenominatorLedgerSnapshot {
  tenant_id: string;
  store_id: string;
  audit_scope: string;
  baseline_count: number;
  scope_excluded_count: number;
  true_remediated_count: number;
  newly_introduced_count: number;
  current_open_count: number;
  is_balanced: boolean;
}

export interface ScqaRow {
  priority: string;
  title: string;
  domain: string;
  market: Exclude<MarketCode, "ALL">;
  situation_summary: string;
  expected_value_usd: number;
  expected_value_display: string;
  evidence_grade: EvidenceGrade;
  horizon: HorizonTag;
  affected_skus: number;
  linked_proposal_id: string;
  status_label: string;
}

export interface CompetitorGeoItem {
  rank: number;
  brand: string;
  is_self: boolean;
  geo_citation_share_pct: number;
  ai_answer_presence_pct: number;
  schema_readiness: string;
  webmcp_status: string;
  avg_mention_position: number;
  delta_vs_momcozy_pp: number;
}

export interface TodayEventItem {
  event_id: string;
  severity: "P0" | "ROUTINE" | "HEAL";
  timestamp: string;
  title: string;
  detail: string;
  actor: string;
  linked_proposal_id?: string;
}

export interface MetricDictionaryItem {
  code: string;
  name: string;
  category: string;
  formula: string;
  current_value: string;
  target_value: string;
  evidence_grade: EvidenceGrade;
  owner_operator: string;
  status: "OK" | "WATCH" | "ALERT";
}

export interface GovernanceMatrixItem {
  gate_id: string;
  name: string;
  domain: string;
  owner_operator: string;
  autonomy_level: AutonomyLevel;
  evidence_grade: EvidenceGrade;
  coverage_pct: number;
  enforce_mode: string;
  status: "ENFORCED" | "ACTIVE" | "READY";
}

export interface CockpitOverviewPayload {
  context: StoreIsolationContext;
  snapshot_at: string;
  ledger_version: string;
  api_rate_remaining_pct: number;
  egress_whitelist_ok: boolean;
  kpis: KpiSummary;
  denominator_ledger: DenominatorLedgerSnapshot;
  scqa_rows: ScqaRow[];
  scqa_total_usd: number;
  competitor_geo: CompetitorGeoItem[];
  geo_market_avg_pct: number;
  today_events: TodayEventItem[];
  tabs: {
    scqa_overview: ScqaRow[];
    metrics_dictionary: MetricDictionaryItem[];
    competitor_geo: CompetitorGeoItem[];
    g1_g11_matrix: GovernanceMatrixItem[];
  };
}

export interface GateResult {
  gate_code: GateCode;
  label?: string;
  passed: boolean;
  detail: string;
}

export interface EvidenceRef {
  evidence_id: string;
  grade: EvidenceGrade;
  source: string;
  summary: string;
}

export interface FieldDiffEntry {
  field: string;
  label: string;
  before: string;
  after: string;
  rule_ref?: string;
  is_exception_waived?: boolean;
}

export interface Cm3ImpactSummary {
  before_cm3_pct: number;
  after_cm3_pct: number;
  guardrail_floor_pct: number;
  delta_pp: number;
  estimated_revenue_impact_usd: number;
  note: string;
}

export interface ReviewNoteRecord {
  note_id: string;
  proposal_id: string;
  action: "APPROVE" | "REJECT" | "RETURN_FOR_REWRITE";
  actor_id: string;
  comment: string;
  created_at: string;
}

export interface ProposalRecord {
  proposal_id: string;
  tenant_id: string;
  store_id: string;
  entity_gid: string;
  sku_code: string;
  market: Exclude<MarketCode, "ALL">;
  title: string;
  summary: string;
  operator_family: string;
  autonomy_level: AutonomyLevel;
  status: ProposalStatus;
  affected_sku_count: number;
  waitpoint_timeout_label: string;
  waitpoint_expires_at: string;
  exception_rule_ref: string | null;
  exception_banner_text: string | null;
  dry_run_diff: Record<string, { before: string; after: string; rule_ref?: string }>;
  diff_entries: FieldDiffEntry[];
  gate_results: GateResult[];
  evidences: EvidenceRef[];
  cm3_impact: Cm3ImpactSummary;
  before_snapshot: Record<string, string | number | boolean | null>;
  after_snapshot: Record<string, string | number | boolean | null>;
  committed_mutation_id: string | null;
  pre_commit_mutation_id: string | null;
  before_state_hash: string | null;
  after_state_hash: string | null;
  delay_reverify_waitpoint_id: string | null;
  delay_reverify_expires_at: string | null;
  review_notes: ReviewNoteRecord[];
  created_at: string;
  updated_at: string;
}

export interface LedgerMutationRecord {
  mutation_id: string;
  parent_mutation_id: string | null;
  tenant_id: string;
  store_id: string;
  proposal_id: string | null;
  actor_type: "HUMAN" | "AGENT" | "ROUTINE";
  actor_id: string;
  autonomy_level: AutonomyLevel;
  idempotency_key: string;
  entity_gid: string;
  before_snapshot_json: Record<string, string | number | boolean | null>;
  after_snapshot_json: Record<string, string | number | boolean | null>;
  diff_patch_json: Record<string, { before: string; after: string }>;
  before_state_hash: string;
  after_state_hash: string;
  e2e_evidence_ref: string | null;
  verify_status: LedgerVerifyStatus;
  created_at: string;
}

export interface WaitpointRecord {
  waitpoint_id: string;
  tenant_id: string;
  store_id: string;
  proposal_id: string;
  mutation_id: string | null;
  waitpoint_type: "APPROVAL" | "DELAY_REVERIFY";
  status: "WAITING" | "RESUMED" | "REJECTED" | "EXPIRED" | "CANCELLED";
  expires_at: string;
  resolved_by: string | null;
  resumed_at: string | null;
  created_at: string;
}

export interface ApproveProposalRequest {
  idempotency_key: string;
  actor_id?: string;
  comment?: string;
}

export interface ApproveProposalResponse {
  proposal: ProposalRecord;
  pre_commit_mutation: LedgerMutationRecord;
  committed_mutation: LedgerMutationRecord;
  delay_reverify_waitpoint: WaitpointRecord;
  idempotent_replay: boolean;
  readback_verified: boolean;
  hash_proof: {
    before_state_hash: string;
    after_state_hash: string;
    readback_state_hash: string;
    matched: boolean;
  };
}

export interface RejectProposalRequest {
  mode: RejectMode;
  comment: string;
  actor_id?: string;
}

export interface RejectProposalResponse {
  proposal: ProposalRecord;
  review_note: ReviewNoteRecord;
}

export interface RollbackMutationRequest {
  idempotency_key: string;
  actor_id?: string;
  reason?: string;
}

export interface RollbackMutationResponse {
  target_mutation_id: string;
  compensating_mutation: LedgerMutationRecord;
  proposal: ProposalRecord | null;
  idempotent_replay: boolean;
  hash_proof: {
    target_before_state_hash: string;
    rollback_after_state_hash: string;
    matched: boolean;
  };
}

export interface ProposalsListResponse {
  context: StoreIsolationContext;
  items: ProposalRecord[];
  pending_count: number;
  pending_l2_count: number;
  pending_l3_count: number;
}

export interface LedgerListResponse {
  context: StoreIsolationContext;
  items: LedgerMutationRecord[];
  waitpoints: WaitpointRecord[];
}
