import { CockpitView } from "@/components/CockpitView";
import type { PriorityIssueRow } from "@/lib/types";
import { fetchCockpitOverview } from "@/server/controlPlaneClient";
import { resolveServerPageContext } from "@/server/packLoader";
import { SNAPSHOT_TIME_SHORT } from "@/server/seedData";

export const dynamic = "force-dynamic";

export default async function CockpitPage() {
  const ctx = await resolveServerPageContext();
  const overview = await fetchCockpitOverview(ctx);

  const priorityIssues: PriorityIssueRow[] = overview.scqa_rows.map((row) => ({
    priority: row.priority,
    title: row.plain_title ?? row.title,
    action_label: row.plain_action_label ?? "查看方案",
    action_href:
      row.action_href ?? `/approvals?proposal=${encodeURIComponent(row.linked_proposal_id)}`,
    market: row.market,
    summary: row.situation_summary,
    monthly_loss_usd: row.expected_value_usd,
    monthly_loss_display: row.expected_value_display,
    priority_label: row.status_label,
    affected_skus: row.affected_skus,
    linked_proposal_id: row.linked_proposal_id,
    status_label: row.status_label,
  }));

  return (
    <CockpitView
      storeLabel={overview.context.display_name}
      updatedTimeLabel={SNAPSHOT_TIME_SHORT}
      netRevenueDisplay={overview.kpis.net_revenue_display}
      netRevenueDeltaLabel={overview.kpis.net_revenue_delta_pct}
      netProfitPct={overview.kpis.cm3_pct}
      netProfitFloorPct={overview.kpis.cm3_guardrail_pct}
      remediatedCount={overview.denominator_ledger.true_remediated_count}
      ledger={overview.denominator_ledger}
      priorityIssues={priorityIssues}
      todayAlerts={overview.today_events}
      competitors={overview.competitor_geo}
      metricsDictionary={overview.tabs.metrics_dictionary}
      initialPendingCount={overview.kpis.pending_total_count}
      initialUrgentStopCount={overview.kpis.urgent_ad_stop_count ?? 1}
      initialLocalizationItems={overview.localization_items ?? []}
      initialEuComplianceRate={overview.eu_compliance_rate_pct}
      initialEuMissingCount={overview.eu_missing_count}
      initialVatStatusLabel={overview.vat_status_label}
      initialCurrencyCode={overview.context.currency_code}
      initialCurrencySymbol={overview.context.currency_symbol}
    />
  );
}
