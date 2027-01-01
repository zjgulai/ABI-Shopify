export interface SmartLearningContext {
  tenant_id: string;
  store_id: string;
  brand_id: string;
  brand_name: string;
  vertical_id: string;
  currency_code: string;
  currency_symbol: string;
  market_code: string;
}
export interface ProvenStoreLesson {
  lesson_id: string;
  title_zh: string;
  actionable_rule: string;
  lift_label_zh: string;
  module_label_zh: string;
  source_label_zh: string;
  created_at: string;
}
export interface RememberedBoundaryRule {
  rule_id: string;
  title_zh: string;
  boundary_rule_zh: string;
  origin_label_zh: string;
  source_label_zh: string;
  created_at: string;
}
export interface SmartActivityRecord {
  record_id: string;
  module_label_zh: string;
  verdict_code: string;
  verdict_label_zh: string;
  cost_display_usd: string;
  referenced_lesson_count: number;
  override_label_zh: string;
  created_at: string;
}
export interface SmartLearningOverview {
  context: SmartLearningContext;
  acceptance_rate_pct: number;
  today_spent_usd: number;
  daily_budget_usd: number;
  month_spent_usd: number;
  monthly_budget_usd: number;
  blocked_missing_evidence_count: number;
  blocked_native_quality_count: number;
  blocked_budget_cap_count: number;
  empirical_sop_count: number;
  human_override_count: number;
  avoid_pattern_count: number;
  total_learned_count: number;
  proven_lessons: ProvenStoreLesson[];
  remembered_boundaries: RememberedBoundaryRule[];
  recent_records: SmartActivityRecord[];
}
export interface DraftCopyFactInput {
  fact_key: string;
  value: string;
  source_label: string;
  evidence_grade?: "R" | "E" | "M";
}
export interface DraftCopyRequest {
  sku?: string;
  module_id?: string;
  target_field?: string;
  locale?: "en-US" | "de-DE" | "fr-FR" | "zh-CN";
  autonomy_level?: "L0" | "L1" | "L2" | "L3";
  verified_facts?: DraftCopyFactInput[] | null;
  use_store_verified_defaults?: boolean;
  brief?: string;
  daily_budget_usd?: number | null;
  proposal_id?: string | null;
  candidate_copy_override?: string | null;
}
export interface DraftCopyQualityIssue {
  code: string;
  locale: string;
  matched_text: string;
  suggestion_plain: string;
}
export interface DraftCopyPreviewResponse {
  ok: boolean;
  guardrail_verdict: string;
  verdict_label_zh: string;
  effective_autonomy_level: string;
  draft_copy: string | null;
  cited_fact_sources: string[];
  cited_empirical_ids: string[];
  referenced_lesson_ids: string[];
  applied_rules_summary: string[];
  native_quality_issues: DraftCopyQualityIssue[];
  message_plain: string;
  detail: string;
  cost_display_usd: string;
}
export interface ReverifyLearnRequest {
  proposal_id?: string;
  mutation_id?: string;
  module_id?: string;
  title_zh?: string;
  actionable_rule?: string;
  avoid_rule?: string;
  control_visitors?: number;
  control_conversions?: number;
  variant_visitors?: number;
  variant_conversions?: number;
  expected_split_ratio?: number;
  degraded?: boolean;
  ab_experiment?: Record<string, unknown>;
}
export interface ReverifyLearnResponse {
  ok: boolean;
  status: string;
  status_label_zh: string;
  message_plain: string;
  learned_lesson: ProvenStoreLesson | null;
  learned_boundary: RememberedBoundaryRule | null;
  rollback_proposal_id: string | null;
  lift_pct: number | null;
  p_value: number | null;
  learned_entry?: Record<string, unknown> | null;
  rollback_proposal?: Record<string, unknown> | null;
}
