import type { ProposalRecord } from "@/lib/types";

export type NumLike = number | string;

export interface Wave10ContextInfo {
  tenant_id: string;
  store_id: string;
  brand_id: string;
  brand_name: string;
  vertical_id: string;
  currency_code: string;
  currency_symbol: string;
  market_code: string;
}

export interface CsvDiagnoseRequest {
  use_sample?: boolean;
  orders_csv?: string | null;
  products_csv?: string | null;
  ads_csv?: string | null;
  reviews_csv?: string | null;
  brand_id?: string | null;
}

export interface CsvRevenueProfitSummary {
  currency: string;
  currency_symbol: string;
  raw_row_count: number;
  unique_order_count: number;
  deduplicated_rows_count: number;
  total_units_sold: number;
  gross_subtotal: NumLike;
  total_discounts: NumLike;
  total_refunded: NumLike;
  net_total_collected: NumLike;
  estimated_ad_spend: NumLike;
  estimated_cm3_amount: NumLike;
  estimated_cm3_pct: NumLike;
  cm3_floor_pct: NumLike;
  is_above_floor: boolean;
}

export interface LeakedDiscountFinding {
  code: string;
  scope_type: string;
  expected_segment: string;
  leak_classes: string[];
  severity: string;
  total_redemptions: number;
  non_target_redemptions: number;
  non_target_share_pct: NumLike;
  daily_usage_cap: number;
  peak_daily_redemptions: number;
  max_discount_pct: NumLike;
  observed_max_discount_pct: NumLike;
  estimated_profit_bleed: NumLike;
  estimated_profit_bleed_display?: string;
  reason_plain: string;
  proposal_status?: "OPEN" | "PROPOSED";
  linked_proposal_id?: string | null;
}

export interface LeakedDiscountAuditData {
  tenant_id: string;
  store_id: string;
  currency: string;
  cm3_floor_pct: NumLike;
  audited_policy_count: number;
  total_redemptions_scanned: number;
  leaked_code_count: number;
  total_profit_bleed: NumLike;
  total_profit_bleed_display?: string;
  findings: LeakedDiscountFinding[];
  summary_plain: string;
}

export interface BurningAdDecisionRow {
  campaign_id: string;
  channel: string;
  campaign_name: string;
  sku: string;
  spend_7d_usd: number;
  spend_7d_label: string;
  real_net_margin_pct_label: string;
  stock_units: number;
  stock_label: string;
  tier: string;
  action_code: string;
  action_label: string;
  reason_plain: string;
}

export interface BurningAdGroupsData {
  decisions: BurningAdDecisionRow[];
  p0_count: number;
  p1_count: number;
  p2_count: number;
  watch_count: number;
  total_spend_7d_usd: number;
  estimated_avoided_loss_usd: number;
}

export interface CsvComplianceIssueItem {
  sku: string;
  title: string;
  passed: boolean;
  blocking_count: number;
  blocking_violations: Array<{ rule_code: string; message: string }>;
}

export interface FixableReviewClusterItem {
  cluster_id: string;
  sku: string;
  product_name: string;
  card_title: string;
  issue_phrase: string;
  review_count: number;
  root_cause_plain: string;
  after_copy: string;
  estimated_monthly_saving_label: string;
}

export interface FixableReviewsData {
  total_negative_reviews: number;
  fixable_count: number;
  fixable_count_label: string;
  misunderstanding_clusters: FixableReviewClusterItem[];
}

export interface SampleCsvBundle {
  orders_csv: string;
  products_csv: string;
  ads_csv: string;
  reviews_csv: string;
}

export interface CsvColdStartResponse {
  context: Wave10ContextInfo;
  mode_label: string;
  brand_mode: string;
  cm3_floor_pct: number;
  revenue_profit_summary: CsvRevenueProfitSummary;
  leaked_discounts: LeakedDiscountAuditData | null;
  burning_ad_groups: BurningAdGroupsData | null;
  product_compliance_issues: CsvComplianceIssueItem[];
  fixable_review_clusters: FixableReviewsData | null;
  day2_upgrade_checklist: string[];
  sample_csv_preview: SampleCsvBundle;
  summary_plain: string;
  used_sample: boolean;
}

export interface CreatorEconomicsRow {
  creator_id: string; creator_handle: string; channel: string;
  net_settled_revenue: NumLike; net_settled_revenue_display: string;
  effective_commission: NumLike; seeding_total_cost: NumLike; flat_retainer_fee: NumLike;
  total_all_in_cost: NumLike; total_all_in_cost_display: string;
  true_net_contribution: NumLike; true_net_contribution_display: string;
  true_net_margin_pct: NumLike; cm3_floor_pct: NumLike;
  verdict: "SCALE" | "RENEGOTIATE" | "STOP"; verdict_label_plain: string; reason_plain: string;
}

export interface CommercialLeaksResponse {
  context: Wave10ContextInfo; cm3_floor_pct: number;
  leaked_discounts: LeakedDiscountAuditData; total_profit_bleed_display: string;
  creator_economics: {
    total_creators: number; scale_count: number; renegotiate_count: number; stop_count: number;
    total_true_net_contribution_display: string; portfolio_true_net_margin_pct: NumLike;
    rows: CreatorEconomicsRow[]; summary_plain: string;
  };
  pending_count: number; pending_l2_count: number;
}

export interface DisableLeakedCodeRequest { code: string; reason?: string; actor_id?: string; }
export interface DisableLeakedCodeResponse {
  proposal_id: string; proposal: ProposalRecord | Record<string, unknown>;
  commercial_leaks: CommercialLeaksResponse; pending_count: number; pending_l2_count: number;
}

export interface PoRecommendationRow {
  sku: string; title: string; freight_mode: string; landed_cost: NumLike; landed_cost_display: string;
  cost_delta_pct: NumLike; cost_surge_alert: boolean; on_hand_qty: number; in_transit_qty: number;
  available_qty: number; reorder_point: number; days_until_stockout: NumLike; moq: number;
  recommended_po_qty: number; estimated_po_capital_display: string; needs_replenishment: boolean;
  summary_plain: string; proposal_status: "OPEN" | "PROPOSED"; linked_proposal_id: string | null;
}

export interface CartonCheckFinding {
  order_id: string; bundle_sku: string; issue_type: string; carton_code: string;
  expected_sku: string; expected_qty: number; actual_qty: number; reason_plain: string;
}

export interface CartonCheckAuditData {
  total_shipments: number; passed_shipments: number; blocked_shipments: number;
  blocked_order_ids: string[]; release_allowed: boolean; findings: CartonCheckFinding[]; summary_plain: string;
}

export interface AddressFixFinding {
  order_id: string; recipient_name: string; issue_codes: string[]; severity: string;
  original_address: string; suggested_fix: string; reason_plain: string;
  proposal_status: "OPEN" | "PROPOSED"; linked_proposal_id: string | null;
}

export interface ChargebackPackRow {
  order_id: string; dispute_reason: string; dispute_amount: NumLike; dispute_amount_display: string;
  status: "READY_TO_SUBMIT" | "INCOMPLETE_HOLD"; status_label_plain: string; win_readiness_score: number;
  missing_evidence_items: string[]; rebuttal_sections: string[]; summary_plain: string;
}

export interface SupplyDefenseResponse {
  context: Wave10ContextInfo; cm3_floor_pct: number;
  po_recommendations: {
    evaluated_sku_count: number; replenishment_sku_count: number; cost_surge_alert_count: number;
    total_estimated_po_capital_display: string; rows: PoRecommendationRow[]; summary_plain: string;
  };
  multi_carton_bom: CartonCheckAuditData; carton_check_summary?: CartonCheckAuditData;
  address_fixes: { total_audited: number; clean_count: number; flagged_count: number; findings: AddressFixFinding[]; summary_plain: string; };
  chargeback_packs: ChargebackPackRow[]; pending_count: number; pending_l2_count: number;
}

export interface AddressFixProposalRequest { order_id: string; suggested_address?: string; actor_id?: string; }
export interface AddressFixProposalResponse {
  proposal_id: string; proposal: ProposalRecord | Record<string, unknown>;
  supply_defense: SupplyDefenseResponse; pending_count: number; pending_l2_count: number;
}

export interface PoReplenishProposalRequest { sku: string; po_qty?: number; actor_id?: string; }
export interface PoReplenishProposalResponse {
  proposal_id: string; proposal: ProposalRecord | Record<string, unknown>;
  supply_defense: SupplyDefenseResponse; pending_count: number; pending_l2_count: number;
}

export interface AbEvaluateResponse {
  context: Wave10ContextInfo; tenant_id: string; store_id: string; experiment_id: string;
  is_valid: boolean; srm_detected: boolean; srm_chi2: number; srm_p_value: number;
  control_cvr: number; variant_cvr: number; absolute_lift: number; relative_lift_pct: number;
  z_score: number; p_value: number; ci95_low: number; ci95_high: number;
  min_sample_size_per_arm: number; is_powered: boolean; verdict: string; summary_plain: string;
}

export interface AeoEntityResponse {
  context: Wave10ContextInfo; tenant_id: string; store_id: string; sku: string;
  status: "READY" | "HOLD_MISSING_VERIFIED_SPECS"; aeo_entity_score: number;
  required_specs: string[]; missing_specs: string[]; remediation_checklist: string[];
  json_ld: Record<string, unknown> | null; summary_plain: string;
}
