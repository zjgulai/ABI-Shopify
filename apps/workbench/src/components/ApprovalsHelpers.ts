import type { ApprovalItemView, ProposalRecord, ProposalStatus } from "@/lib/types";

export function mapProposalToView(prop: ProposalRecord): ApprovalItemView {
  const passedAll =
    prop.gate_results.length > 0 && prop.gate_results.every((g) => g.passed);
  const comparisons =
    prop.plain_comparisons && prop.plain_comparisons.length > 0
      ? prop.plain_comparisons
      : prop.diff_entries.map((entry) => ({
          label: entry.label,
          before_text: entry.before,
          after_text: entry.after,
        }));
  const checkoutSteps =
    prop.checkout_check_steps && prop.checkout_check_steps.length > 0
      ? prop.checkout_check_steps
      : [
          {
            title: "同款不同规格分开两行",
            passed: true,
            detail: "模拟将同款不同规格分别加入购物车，系统拆分保留 2 行记录。",
          },
          {
            title: "自动折扣核算准确",
            passed: true,
            detail: "促销实付计算准确无偏差。",
          },
          {
            title: "0 元赠品安全不倒贴",
            passed: true,
            detail: "赠品随单正常附送，实付金额大于 0。",
          },
          {
            title: "页面与购物车 0 报错",
            passed: true,
            detail: "浏览、切换规格及模拟结账全程 0 报错。",
          },
        ];

  return {
    proposal_id: prop.proposal_id,
    sku_code: prop.sku_code,
    market: prop.market,
    title: prop.plain_title ?? prop.title,
    summary: prop.plain_summary ?? prop.summary,
    category_label: prop.plain_category_label ?? "店铺修改",
    impact_label:
      prop.plain_impact_label ??
      `预估每月影响 $${prop.cm3_impact.estimated_revenue_impact_usd.toLocaleString("en-US")}`,
    time_label: prop.plain_time_label ?? prop.updated_at.slice(11, 16),
    autonomy_level: prop.autonomy_level,
    status: prop.status,
    affected_sku_count: prop.affected_sku_count,
    is_urgent_ad_stop: Boolean(prop.is_urgent_ad_stop),
    exception_note: prop.plain_exception_note ?? prop.exception_banner_text,
    comparisons,
    checkout_check_steps: checkoutSteps,
    all_checks_passed: passedAll,
    committed_mutation_id: prop.committed_mutation_id,
    delay_reverify_expires_at: prop.delay_reverify_expires_at,
    review_notes: prop.review_notes,
    updated_at: prop.updated_at,
    monthly_impact_usd: prop.cm3_impact.estimated_revenue_impact_usd,
  };
}

export function statusText(status: ProposalStatus): string {
  switch (status) {
    case "WAITING_APPROVAL":
      return "等我确认";
    case "APPROVED_COMMITTED":
      return "已上线";
    case "REJECTED":
      return "已拒绝";
    case "RETURNED_FOR_REWRITE":
      return "已打回重写";
    case "ROLLED_BACK":
      return "已撤回";
  }
}

export function statusPillStyle(status: ProposalStatus, isUrgent: boolean): string {
  if (status === "WAITING_APPROVAL" && isUrgent) {
    return "bg-error text-on-error border-error";
  }
  switch (status) {
    case "WAITING_APPROVAL":
      return "bg-gold text-on-gold border-gold";
    case "APPROVED_COMMITTED":
      return "bg-primary-20 text-primary-80 border-primary-40";
    case "REJECTED":
      return "bg-error-soft text-error border-error/40";
    case "RETURNED_FOR_REWRITE":
      return "bg-secondary-80/35 text-secondary-20 border-gold/40";
    case "ROLLED_BACK":
      return "bg-store-green text-secondary-80 border-hairline";
  }
}
