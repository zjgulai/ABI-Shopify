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

export type MarketCode = "ALL" | "US" | "EU" | "UK" | "CA" | "DE" | "FR" | "IT" | "ES" | "SE";
export type HorizonTag = "Now" | "Next" | "Later";
export type RejectMode = "REJECT" | "RETURN_FOR_REWRITE";

export interface StoreIsolationContext {
  tenant_id: string;
  brand_id: string;
  store_id: string;
  myshopify_domain: string;
  display_name: string;
  currency_code?: string;
  currency_symbol?: string;
  tax_label?: string;
  vertical_id?: string;
  cm3_floor_pct?: number;
  operator_handle?: string;
}

export interface StoreSummary {
  store_id: string;
  slug: string;
  tenant_id: string;
  brand_id: string;
  myshopify_domain: string;
  display_name: string;
  currency_code: string;
  currency_symbol: string;
  status_label: string;
  status_code: "ACTIVE" | "READY" | "PROVISIONING";
  sku_count_label: string;
  tax_note: string;
  market_label: string;
  isolation_note: string;
  market_code?: string;
  market_pill?: string;
  markets?: string[];
  compliance_tags?: string[];
  fx_rate_from_usd?: string;
}

export interface BrandSummary {
  brand_id: string;
  legacy_brand_ids: string[];
  vertical_id: string;
  vertical_display_name: string;
  tenant_id: string;
  brand_name: string;
  short_brand_name: string;
  workbench_title: string;
  operator_handle: string;
  operator_display_name: string;
  operator_initials: string;
  cm3_floor: number;
  cm3_floor_pct: number;
  default_store_id: string;
  launchpad_default_store_id: string;
  stores: StoreSummary[];
}

export interface VerticalSummary {
  vertical_id: string;
  display_name: string;
  short_label: string;
  compliance_gate_label: string;
  market_required_certs: Record<string, string[]>;
  required_specs: string[];
}

export interface PacksListResponse {
  active_brand_id: string;
  active_store_id: string;
  verticals: VerticalSummary[];
  brands: BrandSummary[];
}

export type StoreStage =
  | "LAUNCHING_0_TO_1"
  | "GROWING_SINGLE_STORE"
  | "MULTI_MARKET_SCALE";

export type BusinessModel =
  | "CONSUMABLE_REPEAT"
  | "SEASONAL_CATALOG"
  | "HIGH_TICKET_DURABLE";

export type AutonomyPreference =
  | "OBSERVE_ONLY"
  | "HUMAN_APPROVAL_FIRST"
  | "GUARDRAILED_L3";

export interface OnboardingProfileInput {
  store_stage: StoreStage;
  business_model: BusinessModel;
  autonomy_preference: AutonomyPreference;
  tenant_id?: string;
  store_id?: string;
  brand_id?: string;
}

export interface OnboardingModuleRecommendation {
  route: string;
  title: string;
  priority_rank: number;
  reason_plain: string;
}

export interface RoutineActivationDecision {
  routine_id: string;
  tier: string;
  plain_title: string;
  enabled: boolean;
  reason_plain: string;
}

export interface OnboardingActivationPlan {
  store_stage: StoreStage;
  business_model: BusinessModel;
  autonomy_preference: AutonomyPreference;
  stage_label: string;
  business_model_label: string;
  autonomy_label: string;
  brand_id: string | null;
  vertical_id: string | null;
  cm3_floor: number;
  cm3_floor_pct: number;
  total_routine_count: number;
  enabled_routine_count: number;
  paused_routine_count: number;
  enabled_routine_ids: string[];
  paused_routine_ids: string[];
  allowed_l3_actions: string[];
  recommended_autonomy_ceiling: "L1" | "L2" | "L3";
  priority_modules: OnboardingModuleRecommendation[];
  routine_decisions: RoutineActivationDecision[];
  headline_plain: string;
  summary_plain: string;
}

export interface OnboardingApplyResponse {
  applied: boolean;
  tenant_id: string;
  store_id: string;
  brand_id: string;
  enabled_routine_count: number;
  paused_routine_count: number;
  enabled_routine_ids: string[];
  paused_routine_ids: string[];
  allowed_l3_actions: string[];
  plan: OnboardingActivationPlan;
  message: string;
}

export interface StoresListResponse {
  active_store_id: string;
  stores: StoreSummary[];
}

export interface LocalizationCheckItem {
  sku: string;
  product_name: string;
  price_display: string;
  target_market: Exclude<MarketCode, "ALL">;
  market_label: string;
  compliance_status: "NEEDS_INFO" | "BLOCKED" | "READY";
  status_label: string;
  issue_note: string;
  action_label: string;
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
  urgent_ad_stop_count?: number;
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
  plain_title?: string;
  plain_action_label?: string;
  action_href?: string;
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

export interface PriorityIssueRow {
  priority: string;
  title: string;
  action_label: string;
  action_href: string;
  market: Exclude<MarketCode, "ALL">;
  summary: string;
  monthly_loss_usd: number;
  monthly_loss_display: string;
  priority_label: string;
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
  delta_vs_self_pp: number;
}

export interface TodayEventItem {
  event_id: string;
  severity: "P0" | "ROUTINE" | "HEAL";
  timestamp: string;
  title: string;
  plain_title?: string;
  detail: string;
  actor: string;
  linked_proposal_id?: string;
}

export interface MetricDictionaryItem {
  code: string;
  name: string;
  plain_name?: string;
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
  priority_issues?: PriorityIssueRow[];
  scqa_total_usd: number;
  competitor_geo: CompetitorGeoItem[];
  geo_market_avg_pct: number;
  today_events: TodayEventItem[];
  localization_items?: LocalizationCheckItem[];
  eu_compliance_rate_pct?: number;
  eu_missing_count?: number;
  vat_status_label?: string;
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

export interface PlainComparisonItem {
  label: string;
  before_text: string;
  after_text: string;
  note?: string;
}

export interface CheckoutCheckStep {
  title: string;
  passed: boolean;
  detail: string;
}

export interface AutoCompletedItem {
  item_id: string;
  completed_at: string;
  title: string;
  result_summary: string;
  category_label: string;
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
  plain_title?: string;
  summary: string;
  plain_summary?: string;
  plain_category_label?: string;
  plain_impact_label?: string;
  plain_time_label?: string;
  is_urgent_ad_stop?: boolean;
  plain_comparisons?: PlainComparisonItem[];
  checkout_check_steps?: CheckoutCheckStep[];
  plain_exception_note?: string | null;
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

export interface ApprovalItemView {
  proposal_id: string;
  sku_code: string;
  market: Exclude<MarketCode, "ALL">;
  title: string;
  summary: string;
  category_label: string;
  impact_label: string;
  time_label: string;
  autonomy_level: AutonomyLevel;
  status: ProposalStatus;
  affected_sku_count: number;
  is_urgent_ad_stop: boolean;
  exception_note: string | null;
  comparisons: PlainComparisonItem[];
  checkout_check_steps: CheckoutCheckStep[];
  all_checks_passed: boolean;
  committed_mutation_id: string | null;
  delay_reverify_expires_at: string | null;
  review_notes: ReviewNoteRecord[];
  updated_at: string;
  monthly_impact_usd: number;
}

export interface ChangeRecordView {
  record_id: string;
  parent_record_id: string | null;
  proposal_id: string | null;
  status: LedgerVerifyStatus;
  created_at: string;
  summary_code: string;
}

export interface FollowupCheckView {
  check_id: string;
  proposal_id: string;
  record_id: string | null;
  status: "WAITING" | "RESUMED" | "REJECTED" | "EXPIRED" | "CANCELLED";
  expires_at: string;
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
  auto_completed_items?: AutoCompletedItem[];
  pending_count: number;
  pending_l2_count: number;
  pending_l3_count: number;
  urgent_ad_stop_count?: number;
}

export interface LedgerListResponse {
  context: StoreIsolationContext;
  items: LedgerMutationRecord[];
  waitpoints: WaitpointRecord[];
  followups?: FollowupCheckView[];
}

/* ---------- Screen 3: Catalog ---------- */

export type CatalogHealthStatus =
  | "NORMAL"
  | "GIFT_EXEMPT"
  | "BLOCKED_MISSING_SPEC"
  | "READY_FOR_DRAFT"
  | "DRAFT_SENT";

export interface CatalogProductItem {
  sku: string;
  title: string;
  market: Exclude<MarketCode, "ALL">;
  product_type: string;
  price_display: string;
  health_status: CatalogHealthStatus;
  status_label: string;
  issue_note: string;
  detail_summary: string;
  missing_fields: string[];
  linked_proposal_id: string | null;
}

export interface DuplicateAttributeRecipe {
  recipe_id: string;
  attribute_name: string;
  raw_values: string[];
  merged_value: string;
  affected_skus: number;
  status: "PENDING" | "MERGED";
}

export interface ImageComplianceItem {
  sku: string;
  product_name: string;
  resolution: string;
  background_check: string;
  text_overlay_check: string;
  status: "PASS" | "NEEDS_FIX";
  status_label: string;
  note: string;
}

export interface CatalogOverviewPayload {
  context: StoreIsolationContext;
  total_products_count: number;
  pending_attention_count: number;
  duplicate_group_count: number;
  merge_applied: boolean;
  last_merge_proposal_id: string | null;
  products: CatalogProductItem[];
  recipes: DuplicateAttributeRecipe[];
  images: ImageComplianceItem[];
  pending_count: number;
  pending_l2_count: number;
}

export interface CatalogMergeRequest {
  actor_id?: string;
}

export interface CatalogMergeResponse {
  merged_group_count: number;
  proposal: ProposalRecord;
  catalog: CatalogOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
}

export interface CatalogRevertRequest {
  actor_id?: string;
}

export interface CatalogRevertResponse {
  reverted_group_count: number;
  catalog: CatalogOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
}

export interface ProductDraftProposalRequest {
  actor_id?: string;
  material_name?: string;
  size_spec?: string;
  material_cert_verified?: boolean;
  specs_verified?: boolean;
}

export interface ProductDraftProposalResponse {
  product: CatalogProductItem;
  proposal: ProposalRecord;
  catalog: CatalogOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
}

/* ---------- Screen 4: Growth & Reviews ---------- */

export type AdActionType = "pause" | "reduce" | "scale";

export interface AdGroupProfitRow {
  ad_group_id: string;
  name: string;
  channel: string;
  market: Exclude<MarketCode, "ALL">;
  spend_7d_usd: number;
  spend_7d_display: string;
  real_roas: number;
  profit_verdict: string;
  verdict_tone: "LOSS" | "WATCH" | "PROFIT";
  recommended_action: AdActionType;
  recommended_label: string;
  action_button_label: string;
  monthly_impact_usd: number;
  pending_proposal_id: string | null;
}

export interface ConversionDropStep {
  step_key: string;
  step_label: string;
  rate_pct: number;
  delta_label: string;
  note: string;
  is_bottleneck: boolean;
}

export interface ReviewThemeCluster {
  cluster_id: string;
  sku: string;
  title: string;
  mention_count: number;
  window_label: string;
  sample_quote: string;
  rewrite_suggestion: string;
  before_copy: string;
  after_copy: string;
  estimated_gain_usd: number;
  pending_proposal_id: string | null;
}

export interface GrowthOverviewPayload {
  context: StoreIsolationContext;
  kpis: {
    blended_roas_display: string;
    weak_group_roas_display: string;
    monthly_savings_display: string;
    pending_reviews_display: string;
  };
  ad_groups: AdGroupProfitRow[];
  conversion_steps: ConversionDropStep[];
  review_clusters: ReviewThemeCluster[];
  pending_count: number;
  pending_l2_count: number;
}

export interface AdActionProposalRequest {
  ad_group_id: string;
  action: AdActionType;
  actor_id?: string;
}

export interface AdActionProposalResponse {
  ad_group: AdGroupProfitRow;
  proposal: ProposalRecord;
  growth: GrowthOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
}

export interface VocRewriteProposalRequest {
  cluster_id: string;
  actor_id?: string;
}

export interface VocRewriteProposalResponse {
  cluster: ReviewThemeCluster;
  proposal: ProposalRecord;
  growth: GrowthOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
}

/* ---------- Screen 12: Finance Reconciliation ---------- */

export type FinancePeriod = "today" | "7d" | "month";

export interface ProfitWaterfallRow {
  step_key: string;
  label: string;
  amount_display: string;
  ratio_label: string;
  note: string;
  is_floor_row?: boolean;
}

export interface PaymentChannelRow {
  channel_id: string;
  channel_name: string;
  sub_label: string;
  orders_captured_display: string;
  bank_settled_display: string;
  variance_display: string;
  status: "MATCHED" | "TIMING_DIFF";
  status_label: string;
}

export interface DiscrepancyOrderItem {
  order_id: string;
  channel_name: string;
  refund_amount_display: string;
  reason: string;
  expected_settle_label: string;
}

export interface PromoStackingCheckItem {
  rule_id: string;
  name: string;
  combined_discount_label: string;
  estimated_profit_pct: string;
  status: "SAFE" | "BLOCKED";
  status_label: string;
  note: string;
}

export interface FinanceReconciliationPayload {
  context: StoreIsolationContext;
  period: FinancePeriod;
  period_label: string;
  synced_at_label: string;
  currency_symbol: string;
  above_floor: boolean;
  floor_badge_label: string;
  waterfall_rows: ProfitWaterfallRow[];
  payment_channels: PaymentChannelRow[];
  discrepancy_orders: DiscrepancyOrderItem[];
  reconcile_summary_text: string;
  promo_checks: PromoStackingCheckItem[];
}

/* ---------- Screen 13: Launchpad ---------- */

export type LaunchpadMode = "new_store" | "migration";

export interface LaunchpadStepItem {
  step_number: number;
  title: string;
  status: "DONE" | "ACTIVE" | "LOCKED";
  status_label: string;
}

export interface LaunchpadChecklistItem {
  item_id: string;
  title: string;
  detail: string;
  status: "PASS" | "ATTENTION";
  status_label: string;
  action_label?: string;
}

export interface LaunchpadSafetyItem {
  item_id: string;
  title: string;
  status_label: string;
  detail: string;
}

export interface LaunchpadE2EResult {
  passed: boolean;
  ran_at: string;
  summary: string;
  steps: CheckoutCheckStep[];
}

export interface LaunchpadStatePayload {
  context: StoreIsolationContext;
  mode: LaunchpadMode;
  store_status: "PROVISIONING" | "ACTIVE";
  store_status_label: string;
  completed_steps: number;
  total_steps: number;
  steps: LaunchpadStepItem[];
  step4_checklist: LaunchpadChecklistItem[];
  redirect_rule_count: number;
  redirect_check_summary: string;
  redirect_all_valid: boolean;
  safety_checks: LaunchpadSafetyItem[];
  step5_e2e_result: LaunchpadE2EResult | null;
  step6_unlocked: boolean;
}

export interface LaunchpadModeRequest {
  mode: LaunchpadMode;
}

export interface LaunchpadRunE2EResponse {
  passed: boolean;
  result: LaunchpadE2EResult;
  state: LaunchpadStatePayload;
}

export interface LaunchpadCompleteResponse {
  unlocked: boolean;
  store_status: "ACTIVE" | "PROVISIONING";
  message: string;
  state: LaunchpadStatePayload;
}

/* ---------- Screen 05: Routines & Reverify ---------- */

export type RoutineTier = "REALTIME" | "DAILY" | "WEEKLY" | "MONTHLY";

export interface RoutineItem {
  routine_id: string;
  tier: RoutineTier;
  tier_label: string;
  title: string;
  trigger_desc: string;
  action_desc: string;
  enabled: boolean;
  last_run_label: string;
  last_result_label: string;
}

export interface PostLaunchTrackItem {
  track_id: string;
  title: string;
  sku_code: string;
  day_label: string;
  metric_summary: string;
  status: "TARGET_MET" | "WAITING_REVIEW" | "VERIFIED_DONE" | "ROLLBACK_SUGGESTED";
  status_label: string;
  due_now: boolean;
}

export interface RoutinesOverviewPayload {
  context: StoreIsolationContext;
  total_count: number;
  enabled_count: number;
  realtime_count: number;
  daily_count: number;
  weekly_count: number;
  monthly_count: number;
  intercepted_today_count: number;
  post_launch_count: number;
  routines: RoutineItem[];
  post_launch_items: PostLaunchTrackItem[];
  pending_count: number;
  pending_l2_count: number;
}

export interface RoutineToggleRequest {
  enabled?: boolean;
}

export interface RoutineToggleResponse {
  routine: RoutineItem;
  overview: RoutinesOverviewPayload;
}

export interface RoutineDryRunResponse {
  routine_id: string;
  status: "PROPOSAL_READY" | "ALL_CLEAR" | "BLOCKED_STALE_SOURCE";
  summary: string;
  detail: string;
  proposal_id: string | null;
  pending_count: number;
  pending_l2_count: number;
  overview: RoutinesOverviewPayload;
}

export interface ReverifyTickResponse {
  processed_count: number;
  settled_count: number;
  summary: string;
  denominator_balanced: boolean;
  overview: RoutinesOverviewPayload;
}

/* ---------- Screen 15: Fulfillment & Returns ---------- */

export interface AbnormalOrderItem {
  object_id: string;
  object_kind: "ORDER" | "WAREHOUSE_SLA" | "CLEARANCE_SKU";
  title: string;
  subtitle: string;
  risk_type_label: string;
  risk_tone: "HIGH" | "WARN" | "INFO";
  situation_summary: string;
  suggestion: string;
  action_label: string;
  handled_status: string | null;
  sku?: string;
}

export interface ReturnLoopBucket {
  category_key: "buyer_expectation" | "quality_defect" | "suspected_abuse";
  title: string;
  share_label: string;
  order_count: number;
  sample_reason: string;
  action_label: string;
  routed_status: string | null;
}

export interface FulfillmentOverviewPayload {
  context: StoreIsolationContext;
  kpis: {
    high_risk_orders_count: number;
    high_risk_savings_display: string;
    overdue_3pl_count: number;
    aged_clearance_sku_count: number;
    aged_capital_display: string;
    return_rate_display: string;
    recoverable_share_display: string;
  };
  items: AbnormalOrderItem[];
  return_total_count: number;
  return_buckets: ReturnLoopBucket[];
  pending_count: number;
  pending_l2_count: number;
}

export interface OrderActionRequest {
  action:
    | "verify_release"
    | "hold_review"
    | "escalate_3pl"
    | "HOLD"
    | "RELEASE"
    | "VERIFY"
    | "ESCALATE_3PL";
  note?: string;
}

export interface OrderActionResponse {
  item: AbnormalOrderItem;
  message: string;
  overview?: FulfillmentOverviewPayload;
  order_id?: string;
  action?: string;
  note?: string;
  updated_at?: string;
}

export interface ClearanceProposeResponse {
  item: AbnormalOrderItem;
  proposal_id: string;
  message: string;
  overview: FulfillmentOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
}

export interface ReturnRouteResponse {
  bucket: ReturnLoopBucket;
  proposal_id: string | null;
  message: string;
  overview?: FulfillmentOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
  category?: string;
  action_type?: string;
}

/* ---------- Screen 16: Retention, Subscription & Email Flows ---------- */

export interface RetentionCohortItem {
  cohort_id: string;
  title: string;
  size_label: string;
  stage_label: string;
  opportunity_summary: string;
  action_label: string;
  action_type: "consumable_recall" | "postpartum_bundle" | "seasonal_bundle" | "skip_winback";
  estimated_revenue_usd: number;
  pending_proposal_id: string | null;
}

export interface RetentionFlowItem {
  flow_id: string;
  title: string;
  status_label: string;
  status_tone: "GOOD" | "OPTIMIZE";
  metrics_summary: string;
  hint_text: string;
  action_label?: string;
  pending_proposal_id: string | null;
}

export interface RetentionOverviewPayload {
  context: StoreIsolationContext;
  kpis: {
    repeat_share_display: string;
    repeat_delta_label: string;
    active_subscribers_display: string;
    subscriber_revenue_display: string;
    flow_revenue_display: string;
    flow_share_label: string;
    upsell_aov_display: string;
    upsell_attach_label: string;
  };
  cohorts: RetentionCohortItem[];
  flows: RetentionFlowItem[];
  pending_count: number;
  pending_l2_count: number;
}

export interface RetentionActionRequest {
  action_type?: "consumable_recall" | "postpartum_bundle" | "seasonal_bundle" | "skip_winback" | "upsell_optimize";
  target_id?: string;
  action_key?: string;
  title?: string;
  note?: string;
}

export interface RetentionActionResponse {
  proposal_id: string;
  message: string;
  overview?: RetentionOverviewPayload;
  pending_count: number;
  pending_l2_count: number;
  status?: string;
  action_key?: string;
}

/* ---------- Screen 06 & 17: Governance, SOP & Compliance ---------- */

export interface SecurityCardItem {
  card_id: string;
  title: string;
  value_display: string;
  detail: string;
}

export interface WhitelistExceptionItem {
  exception_id: string;
  scope_label: string;
  field_rule: string;
  expires_at: string;
  expires_display: string;
  is_expiring_soon: boolean;
  note: string;
}

export interface DataSourceFreshnessItem {
  source_id: string;
  name: string;
  synced_label: string;
  status_label: string;
  is_stale: boolean;
}

export interface SopLibraryItem {
  sop_id: string;
  code: string;
  group_key: "setup" | "growth" | "review" | "emergency";
  group_label: string;
  title: string;
  bound_summary: string;
  action_label: string;
  kind: "NODE" | "LOOP";
}

export interface ComplianceRuleItem {
  rule_id: string;
  source_type: "PLATFORM" | "EMPIRICAL";
  source_label: string;
  badge_label: string;
  title: string;
  summary: string;
  group_key: "setup" | "growth" | "review" | "emergency";
}

export interface GovernanceOverviewPayload {
  context: StoreIsolationContext;
  security_cards: SecurityCardItem[];
  stores: StoreSummary[];
  exceptions: WhitelistExceptionItem[];
  sources: DataSourceFreshnessItem[];
  sop_items: SopLibraryItem[];
  compliance_rules: ComplianceRuleItem[];
  basis_counts: {
    platform_count: number;
    empirical_count: number;
    guardrail_count: number;
    total_count: number;
  };
  pending_count: number;
  pending_l2_count: number;
}

export interface AddExceptionRequest {
  scope_label?: string;
  field_rule?: string;
  expires_at: string;
  note?: string;
  tenant_id?: string;
  store_id?: string;
  entity_selector?: Record<string, unknown>;
  rule_code?: string;
  target_field?: string;
  reason_code?: string;
  approved_by?: string;
}

export interface AddExceptionResponse {
  exception: WhitelistExceptionItem;
  overview?: GovernanceOverviewPayload;
  entity_selector?: Record<string, unknown>;
  rule_code?: string;
  target_field?: string;
  reason_code?: string;
  approved_by?: string;
  expires_at?: string;
}

export interface SyncSourcesResponse {
  synced_at: string;
  summary: string;
  sources: DataSourceFreshnessItem[];
}

export interface SopBasisSummary {
  platform_regulation_count: number;
  store_empirical_count: number;
  operational_guardrail_count: number;
  total_basis_count: number;
}

export interface SopSearchResponse {
  query: string;
  group: string;
  sop_items: SopLibraryItem[];
  compliance_rules: ComplianceRuleItem[];
  total_matches: number;
  items?: Array<Record<string, unknown>>;
  featured_basis_cards?: Array<Record<string, unknown>>;
  basis_summary?: SopBasisSummary;
}

/* ---------- Screen 14: Strategy, Pricing & Media Factory ---------- */

export interface StrategyMediaContext {
  tenant_id: string;
  store_id: string;
  currency_code: string;
  currency_symbol: string;
  display_name: string;
}

export interface StrategyMediaHeroProduct {
  sku: string;
  product_name: string;
  entity_gid: string;
  target_status: "DRAFT";
  core_selling_point: string;
  selling_point_converged: boolean;
}

export interface StrategyMediaDecisionCards {
  opportunity_band_display: string;
  opportunity_band_note: string;
  breakeven_and_target_display: string;
  breakeven_price: number;
  target_price: number;
  cm3_floor_pct: number;
  media_pack_display: string;
  media_pack_note: string;
}

export interface StrategyMediaPriceBand {
  band_label: string;
  min_price: number;
  max_price: number;
  competitor_count: number;
  share_pct: number;
  is_valley: boolean;
  is_profitable: boolean;
}

export interface StrategyMediaValleyAnalysis {
  sample_count: number;
  top_band_share_pct: number;
  hhi_index: number;
  opportunity_band_label: string;
  opportunity_band_min: number;
  opportunity_band_max: number;
  recommended_price: number;
  bands: StrategyMediaPriceBand[];
  summary: string;
}

export type SkuPricingRole = "MAIN" | "BUNDLE" | "GIFT" | "ACCESSORY";

export interface StrategyMediaPricingRow {
  role: SkuPricingRole;
  role_label: string;
  sku: string;
  title: string;
  cost_and_fulfillment_display: string;
  breakeven_display: string;
  target_price_display: string;
  coupon_label: string;
  after_coupon_price_display: string;
  net_margin_pct: number;
  net_margin_display: string;
  below_floor: boolean;
  status_label: string;
}

export interface StrategyMediaImageSlot {
  slot: number;
  title: string;
  scene_label: string;
  resolution: string;
  border_purity_label: string;
  passed: boolean;
  status_label: string;
}

export interface StrategyMediaVideoSegment {
  window_label: string;
  stage_label: string;
  script: string;
  duration_sec: number;
}

export interface StrategyMediaShortVideo {
  video_id: string;
  title: string;
  aspect_ratio: string;
  total_duration_sec: number;
  duration_label: string;
  segments: StrategyMediaVideoSegment[];
  compliance_passed: boolean;
  status_label: string;
}

export interface CatalogStrategyMediaPayload {
  context: StrategyMediaContext;
  hero_product: StrategyMediaHeroProduct;
  decision_cards: StrategyMediaDecisionCards;
  valley_analysis: StrategyMediaValleyAnalysis;
  pricing_matrix: StrategyMediaPricingRow[];
  main_images: StrategyMediaImageSlot[];
  short_videos: StrategyMediaShortVideo[];
  pending_count: number;
  pending_l2_count: number;
}

export interface StrategyMediaPackageDraftRequest {
  sku?: string;
  core_selling_point?: string;
  selling_points?: string[];
  target_price?: number;
  coupon_discount_pct?: number;
  video_durations_sec?: number[];
  video_scripts?: string[];
  actor_id?: string;
}

export interface StrategyMediaPackageDraftResponse {
  status: "DRAFT_PROPOSAL_CREATED";
  proposal_id: string;
  proposal: ProposalRecord;
  draft_status: "DRAFT";
  message: string;
  pending_count: number;
  pending_l2_count: number;
  strategy_media: CatalogStrategyMediaPayload;
}
