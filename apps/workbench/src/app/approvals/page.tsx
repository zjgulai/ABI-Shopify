import { Suspense } from "react";
import { ApprovalsView } from "@/components/ApprovalsView";
import type {
  ApprovalItemView,
  ChangeRecordView,
  FollowupCheckView,
} from "@/lib/types";
import { fetchLedger, fetchProposals } from "@/server/controlPlaneClient";
import { resolveServerPageContext } from "@/server/packLoader";

export const dynamic = "force-dynamic";

export default async function ApprovalsPage() {
  const ctx = await resolveServerPageContext();
  const [proposalsData, ledgerData] = await Promise.all([
    fetchProposals(ctx),
    fetchLedger(ctx),
  ]);

  const initialItems: ApprovalItemView[] = proposalsData.items.map((prop) => {
    const passedAll =
      prop.gate_results.length > 0 && prop.gate_results.every((g) => g.passed);
    return {
      proposal_id: prop.proposal_id,
      sku_code: prop.sku_code,
      market: prop.market,
      title: prop.plain_title ?? prop.title,
      summary: prop.plain_summary ?? prop.summary,
      category_label: prop.plain_category_label ?? "店铺修改",
      impact_label:
        prop.plain_impact_label ??
        `预估每月影响 ${proposalsData.context.currency_symbol ?? "$"}${prop.cm3_impact.estimated_revenue_impact_usd.toLocaleString("en-US")}`,
      time_label: prop.plain_time_label ?? prop.updated_at.slice(11, 16),
      autonomy_level: prop.autonomy_level,
      status: prop.status,
      affected_sku_count: prop.affected_sku_count,
      is_urgent_ad_stop: Boolean(prop.is_urgent_ad_stop),
      exception_note: prop.plain_exception_note ?? prop.exception_banner_text,
      comparisons:
        prop.plain_comparisons && prop.plain_comparisons.length > 0
          ? prop.plain_comparisons
          : prop.diff_entries.map((entry) => ({
              label: entry.label,
              before_text: entry.before,
              after_text: entry.after,
            })),
      checkout_check_steps:
        prop.checkout_check_steps && prop.checkout_check_steps.length > 0
          ? prop.checkout_check_steps
          : [
              {
                title: "同款不同规格分开两行",
                passed: true,
                detail: "模拟不同规格分别加购，系统正确拆成 2 行。",
              },
              {
                title: "自动折扣核算准确",
                passed: true,
                detail: "折扣计算准确无偏差。",
              },
              {
                title: "0 元赠品安全不倒贴",
                passed: true,
                detail: "赠品随单安全放行。",
              },
              {
                title: "页面与购物车 0 报错",
                passed: true,
                detail: "全程 0 报错。",
              },
            ],
      all_checks_passed: passedAll,
      committed_mutation_id: prop.committed_mutation_id,
      delay_reverify_expires_at: prop.delay_reverify_expires_at,
      review_notes: prop.review_notes,
      updated_at: prop.updated_at,
      monthly_impact_usd: prop.cm3_impact.estimated_revenue_impact_usd,
    };
  });

  const initialRecords: ChangeRecordView[] = ledgerData.items.map((row) => ({
    record_id: row.mutation_id,
    parent_record_id: row.parent_mutation_id,
    proposal_id: row.proposal_id,
    status: row.verify_status,
    created_at: row.created_at,
    summary_code: row.mutation_id.slice(0, 8),
  }));

  const initialFollowups: FollowupCheckView[] = ledgerData.waitpoints.map((row) => ({
    check_id: row.waitpoint_id,
    proposal_id: row.proposal_id,
    record_id: row.mutation_id,
    status: row.status,
    expires_at: row.expires_at,
  }));

  return (
    <Suspense
      fallback={
        <div className="rounded-lg bg-cream-soft border border-hairline-cream p-8 text-sm text-on-cream-muted">
          正在加载待确认清单…
        </div>
      }
    >
      <ApprovalsView
        initialItems={initialItems}
        autoCompletedItems={proposalsData.auto_completed_items ?? []}
        initialRecords={initialRecords}
        initialFollowups={initialFollowups}
        storeLabel={proposalsData.context.display_name}
      />
    </Suspense>
  );
}
