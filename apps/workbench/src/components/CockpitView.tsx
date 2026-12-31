"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import type {
  CockpitOverviewPayload,
  CompetitorGeoItem,
  DenominatorLedgerSnapshot,
  LocalizationCheckItem,
  MetricDictionaryItem,
  PriorityIssueRow,
  TodayEventItem,
} from "@/lib/types";
import { FinanceReconciliationPanel } from "./FinanceReconciliationPanel";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

interface CockpitViewProps {
  storeLabel: string;
  updatedTimeLabel: string;
  netRevenueDisplay: string;
  netRevenueDeltaLabel: string;
  netProfitPct: number;
  netProfitFloorPct: number;
  remediatedCount: number;
  ledger: DenominatorLedgerSnapshot;
  priorityIssues: PriorityIssueRow[];
  todayAlerts: TodayEventItem[];
  competitors: CompetitorGeoItem[];
  metricsDictionary: MetricDictionaryItem[];
  initialPendingCount: number;
  initialUrgentStopCount: number;
  initialLocalizationItems?: LocalizationCheckItem[];
  initialEuComplianceRate?: number;
  initialEuMissingCount?: number;
  initialVatStatusLabel?: string;
  initialCurrencyCode?: string;
  initialCurrencySymbol?: string;
}

function priorityPillClass(label: string): string {
  if (label.includes("紧急") || label === "高") {
    return "bg-error-soft text-error border-error/30";
  }
  if (label === "中") {
    return "bg-secondary-80/35 text-secondary-20 border-gold/50";
  }
  return "bg-cream-soft text-on-cream-muted border-hairline-cream";
}

function toPriorityBadge(priority: string, statusLabel: string): string {
  if (statusLabel.includes("紧急")) {
    return "紧急";
  }
  if (priority === "P1" || priority === "P2" || priority === "P3") {
    return "高";
  }
  if (priority === "P4" || priority === "P5" || priority === "P6") {
    return "中";
  }
  return "低";
}

export function CockpitView({
  storeLabel,
  updatedTimeLabel,
  netRevenueDisplay,
  netRevenueDeltaLabel,
  netProfitPct,
  netProfitFloorPct,
  remediatedCount,
  ledger,
  priorityIssues,
  todayAlerts,
  competitors,
  metricsDictionary,
  initialPendingCount,
  initialUrgentStopCount,
  initialLocalizationItems = [],
  initialEuComplianceRate,
  initialEuMissingCount,
  initialVatStatusLabel,
  initialCurrencyCode,
  initialCurrencySymbol,
}: CockpitViewProps) {
  const { marketFilter, pendingCount, urgentStopCount, activeStoreId, storeHeaders, setPendingCounts } =
    useWorkbenchState();
  const [cockpitTab, setCockpitTab] = useState<"overview" | "finance">("overview");
  const [showAllIssues, setShowAllIssues] = useState(false);
  const [detailTab, setDetailTab] = useState<"closed" | "metrics" | "competitors">("closed");
  const [liveState, setLiveState] = useState<{
    storeLabel: string;
    netRevenueDisplay: string;
    netRevenueDeltaLabel: string;
    netProfitPct: number;
    netProfitFloorPct: number;
    remediatedCount: number;
    ledger: DenominatorLedgerSnapshot;
    priorityIssues: PriorityIssueRow[];
    todayAlerts: TodayEventItem[];
    competitors: CompetitorGeoItem[];
    metricsDictionary: MetricDictionaryItem[];
    localizationItems: LocalizationCheckItem[];
    euComplianceRate?: number;
    euMissingCount?: number;
    vatStatusLabel?: string;
    currencyCode?: string;
    currencySymbol?: string;
  }>({
    storeLabel,
    netRevenueDisplay,
    netRevenueDeltaLabel,
    netProfitPct,
    netProfitFloorPct,
    remediatedCount,
    ledger,
    priorityIssues,
    todayAlerts,
    competitors,
    metricsDictionary,
    localizationItems: initialLocalizationItems,
    euComplianceRate: initialEuComplianceRate,
    euMissingCount: initialEuMissingCount,
    vatStatusLabel: initialVatStatusLabel,
    currencyCode: initialCurrencyCode,
    currencySymbol: initialCurrencySymbol,
  });

  useEffect(() => {
    let active = true;
    fetch("/api/v2/cockpit/overview", { cache: "no-store", headers: storeHeaders })
      .then((res) => (res.ok ? res.json() : null))
      .then((overview: CockpitOverviewPayload | null) => {
        if (!active || !overview) {
          return;
        }
        const mappedIssues: PriorityIssueRow[] = overview.priority_issues ?? [];
        setLiveState({
          storeLabel: overview.context.display_name,
          netRevenueDisplay: overview.kpis.net_revenue_display,
          netRevenueDeltaLabel: overview.kpis.net_revenue_delta_pct,
          netProfitPct: overview.kpis.cm3_pct,
          netProfitFloorPct: overview.kpis.cm3_guardrail_pct,
          remediatedCount: overview.denominator_ledger.true_remediated_count,
          ledger: overview.denominator_ledger,
          priorityIssues: mappedIssues,
          todayAlerts: overview.today_events ?? [],
          competitors: overview.competitor_geo ?? [],
          metricsDictionary: overview.tabs?.metrics_dictionary ?? [],
          localizationItems: overview.localization_items ?? [],
          euComplianceRate: overview.eu_compliance_rate_pct,
          euMissingCount: overview.eu_missing_count,
          vatStatusLabel: overview.vat_status_label,
          currencyCode: overview.context.currency_code,
          currencySymbol: overview.context.currency_symbol,
        });
        setPendingCounts(
          overview.kpis.pending_total_count,
          overview.kpis.pending_l2_count,
          overview.kpis.urgent_ad_stop_count,
        );
      })
      .catch(() => {
        // 保留当前快照
      });
    return () => {
      active = false;
    };
  }, [activeStoreId, storeHeaders, setPendingCounts]);

  const activeLedger = liveState.ledger;
  const displayPending = pendingCount ?? initialPendingCount;
  const displayUrgent = urgentStopCount ?? initialUrgentStopCount;

  const expectedOpen =
    activeLedger.baseline_count -
    activeLedger.scope_excluded_count -
    activeLedger.true_remediated_count +
    activeLedger.newly_introduced_count;
  const accountsBalanced = expectedOpen === activeLedger.current_open_count;

  const filteredIssues = useMemo(() => {
    if (marketFilter === "ALL") {
      return liveState.priorityIssues;
    }
    return liveState.priorityIssues.filter((item) => item.market === marketFilter);
  }, [marketFilter, liveState.priorityIssues]);

  const filteredEuItems = useMemo(() => {
    if (marketFilter === "ALL" || marketFilter === "EU") {
      return liveState.localizationItems;
    }
    return liveState.localizationItems.filter((item) => item.target_market === marketFilter);
  }, [marketFilter, liveState.localizationItems]);

  const visibleIssues = showAllIssues ? filteredIssues : filteredIssues.slice(0, 5);
  const topThreeCompetitors = useMemo(
    () => liveState.competitors.slice(0, 3),
    [liveState.competitors],
  );
  const selfCompetitor = useMemo(
    () => liveState.competitors.find((item) => item.is_self) ?? liveState.competitors[0],
    [liveState.competitors],
  );

  const aboveFloor = liveState.netProfitPct >= liveState.netProfitFloorPct;
  const isEuStore =
    (liveState.currencyCode === "EUR" || liveState.currencySymbol === "€") &&
    liveState.localizationItems.length > 0;

  return (
    <div className="space-y-5">
      {/* 顶部标题区 */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
              经营概览
            </h1>
            {isEuStore ? (
              <span className="px-3 py-0.5 rounded-pill bg-store-green text-secondary-80 font-mono text-xs font-semibold whitespace-nowrap">
                欧元计价 EUR € · 含 VAT / IOSS
              </span>
            ) : null}
          </div>
          <p className="text-sm text-on-cream-muted font-mono tabular-nums">
            {liveState.storeLabel} · 更新于 {updatedTimeLabel}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div
            role="tablist"
            aria-label="经营概览视图切换"
            className="inline-flex items-center gap-1 p-1 rounded-pill bg-cream-soft border border-hairline-cream"
          >
            <button
              type="button"
              role="tab"
              aria-selected={cockpitTab === "overview"}
              onClick={() => setCockpitTab("overview")}
              className={[
                "px-4 py-1.5 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap",
                cockpitTab === "overview"
                  ? "bg-store-green text-on-store-green"
                  : "text-on-cream-muted hover:text-on-cream",
              ].join(" ")}
            >
              经营总览
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={cockpitTab === "finance"}
              onClick={() => setCockpitTab("finance")}
              className={[
                "px-4 py-1.5 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap",
                cockpitTab === "finance"
                  ? "bg-store-green text-on-store-green"
                  : "text-on-cream-muted hover:text-on-cream",
              ].join(" ")}
            >
              利润与回款对账
            </button>
          </div>

          <Link
            href="/approvals"
            className="inline-flex items-center gap-2 min-h-[42px] px-5 py-2 rounded-pill bg-primary text-on-primary text-sm font-semibold hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap"
          >
            <span>去处理待确认</span>
            <span className="font-mono tabular-nums">({displayPending})</span>
            <StitchIcon name="arrowRight" size={14} />
          </Link>
        </div>
      </header>

      {cockpitTab === "finance" ? (
        <FinanceReconciliationPanel />
      ) : (
        <>

      {/* 4 等高 3 行 KPI 卡 */}
      <section
        aria-label="核心经营指标"
        className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"
      >
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">今日净销售额</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums tracking-tight self-center">
            {liveState.netRevenueDisplay}
          </div>
          <div className="text-xs font-mono font-medium text-primary tabular-nums">
            {liveState.netRevenueDeltaLabel}
          </div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">广告后真实净利</div>
          <div className="font-mono text-3xl font-semibold text-primary tabular-nums tracking-tight self-center">
            {`${liveState.netProfitPct.toFixed(1)}%`}
          </div>
          <div className="text-xs font-mono tabular-nums text-on-cream-muted">
            {aboveFloor
              ? `高于 ${liveState.netProfitFloorPct.toFixed(1)}% 底线 · 正常`
              : `低于 ${liveState.netProfitFloorPct.toFixed(1)}% 底线 · 需关注`}
          </div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">待我确认的修改</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums tracking-tight self-center">
            {displayPending} 项
          </div>
          <div className="text-xs text-error font-medium font-mono tabular-nums">
            含 {displayUrgent} 项紧急广告止损
          </div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">近 7 天真修好问题</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums tracking-tight self-center">
            {liveState.remediatedCount} 项
          </div>
          <div className="text-xs text-on-cream-muted font-mono tabular-nums">
            当前剩余 {activeLedger.current_open_count} 项待处理
          </div>
        </article>
      </section>

      {/* 深林绿紧凑真实进度条 */}
      <section
        aria-label="问题清理真实进度"
        className="rounded-lg bg-store-green text-on-store-green border border-hairline px-5 py-4 flex flex-wrap items-center justify-between gap-3"
      >
        <div className="space-y-1 min-w-0">
          <div className="text-sm font-semibold text-on-store-green">
            问题清理真实进度（不把重复剔除算作功劳）
          </div>
          <div className="font-mono text-xs text-neutral-90/90 tabular-nums">
            原有 {activeLedger.baseline_count} 项 → 合并重复 {activeLedger.scope_excluded_count} → 真实修好{" "}
            {activeLedger.true_remediated_count} → 新发现 {activeLedger.newly_introduced_count} → 现存{" "}
            {activeLedger.current_open_count} 项
          </div>
        </div>

        <span
          data-testid="accounts-check-pill"
          className={[
            "inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-pill text-xs font-semibold border whitespace-nowrap shrink-0",
            accountsBalanced
              ? "bg-primary-20 text-primary-80 border-primary-40"
              : "bg-error text-on-error border-error",
          ].join(" ")}
        >
          <StitchIcon name={accountsBalanced ? "check" : "alert"} size={13} />
          <span>{accountsBalanced ? "账目核对无误" : "账目待复核"}</span>
        </span>
      </section>

      {/* 8 / 4 主内容分栏 */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* 左侧 8 列：4 列表格 最影响赚钱的 5 个问题 */}
        <section className="xl:col-span-8 rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2
                id="top-issues-heading"
                className="font-display text-xl font-semibold text-on-cream"
              >
                最影响赚钱的 5 个问题
              </h2>
              <p className="text-xs text-on-cream-muted mt-0.5 font-mono tabular-nums">
                当前展示 {visibleIssues.length} / {filteredIssues.length} 项
                {marketFilter !== "ALL" ? ` · 已按站点筛选` : ""}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {filteredIssues.length > 5 ? (
                <button
                  type="button"
                  onClick={() => setShowAllIssues((open) => !open)}
                  className="px-3.5 py-1.5 rounded-pill bg-cream border border-hairline-cream text-xs font-semibold text-on-cream hover:border-store-green cursor-pointer transition-colors motion-fast whitespace-nowrap"
                >
                  {showAllIssues ? "收起至前 5 项" : `查看全部 ${filteredIssues.length} 项`}
                </button>
              ) : null}
            </div>
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-labelledby="top-issues-heading"
            className="overflow-x-auto workbench-scroll"
          >
            <table className="w-full text-left border-collapse min-w-[600px]">
              <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                <tr>
                  <th className="py-3 px-5 font-semibold">问题说明</th>
                  <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">
                    预估每月少赚
                  </th>
                  <th className="py-3 px-4 font-semibold text-center whitespace-nowrap">优先级</th>
                  <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream text-sm">
                {visibleIssues.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="py-8 px-5 text-center text-xs text-on-cream-muted">
                      当前市场暂无待处理重点问题。
                    </td>
                  </tr>
                ) : (
                  visibleIssues.map((item) => {
                    const badge = toPriorityBadge(item.priority, item.status_label);
                    return (
                      <tr
                        key={item.priority}
                        className="hover:bg-cream-soft/60 transition-colors motion-fast"
                      >
                        <td className="py-4 px-5 max-w-[340px]">
                          <div className="font-semibold text-on-cream leading-snug">
                            {item.title}
                          </div>
                          <div className="text-xs text-on-cream-muted mt-1 leading-relaxed">
                            {item.summary}
                          </div>
                        </td>
                        <td className="py-4 px-4 text-right font-mono font-semibold text-on-cream tabular-nums whitespace-nowrap">
                          {item.monthly_loss_display}
                        </td>
                        <td className="py-4 px-4 text-center whitespace-nowrap">
                          <span
                            className={[
                              "inline-flex items-center px-3 py-0.5 rounded-pill border text-xs font-semibold whitespace-nowrap",
                              priorityPillClass(badge),
                            ].join(" ")}
                          >
                            {badge}
                          </span>
                        </td>
                        <td className="py-4 px-5 text-right whitespace-nowrap">
                          <Link
                            href={item.action_href}
                            className={[
                              "inline-flex items-center justify-center px-3.5 py-1.5 rounded-pill text-xs font-semibold transition-colors motion-fast whitespace-nowrap",
                              badge === "紧急"
                                ? "bg-error text-on-error hover:bg-error/90"
                                : "bg-primary text-on-primary hover:bg-primary-30",
                            ].join(" ")}
                          >
                            {item.action_label}
                          </Link>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {/* 折叠拓展数据抽屉入口（保持首屏干净） */}
          <div className="px-5 py-3 bg-cream-soft/50 border-t border-hairline-cream flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-on-cream-muted">
              需要核对更细指标或竞品明细？
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  setDetailTab((prev) => (prev === "metrics" ? "closed" : "metrics"))
                }
                className={[
                  "px-3 py-1 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
                  detailTab === "metrics"
                    ? "bg-store-green text-on-store-green border-store-green"
                    : "bg-cream text-on-cream border-hairline-cream hover:border-store-green",
                ].join(" ")}
              >
                全部 30 项经营指标
              </button>
              <button
                type="button"
                onClick={() =>
                  setDetailTab((prev) => (prev === "competitors" ? "closed" : "competitors"))
                }
                className={[
                  "px-3 py-1 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
                  detailTab === "competitors"
                    ? "bg-store-green text-on-store-green border-store-green"
                    : "bg-cream text-on-cream border-hairline-cream hover:border-store-green",
                ].join(" ")}
              >
                10 家竞品对比明细
              </button>
            </div>
          </div>

          {detailTab === "metrics" ? (
            <div className="border-t border-hairline-cream p-5 bg-cream-soft/30 overflow-x-auto workbench-scroll">
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-display text-lg font-semibold text-on-cream">
                  全部 30 项经营指标
                </h3>
                <button
                  type="button"
                  onClick={() => setDetailTab("closed")}
                  className="px-3 py-1 rounded-pill border border-hairline-cream text-xs text-on-cream-muted hover:text-on-cream cursor-pointer whitespace-nowrap"
                >
                  收起
                </button>
              </div>
              <table className="w-full text-left border-collapse min-w-[640px] text-xs">
                <thead className="border-b border-hairline-cream text-on-cream-muted">
                  <tr>
                    <th className="py-2 pr-3 font-semibold">指标</th>
                    <th className="py-2 px-3 font-semibold">分类</th>
                    <th className="py-2 px-3 font-semibold">计算说明</th>
                    <th className="py-2 px-3 font-semibold text-right">当前值</th>
                    <th className="py-2 px-3 font-semibold text-right">参考目标</th>
                    <th className="py-2 pl-3 font-semibold text-center">状态</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline-cream">
                  {liveState.metricsDictionary.map((m) => (
                    <tr key={m.code}>
                      <td className="py-2.5 pr-3 font-semibold text-on-cream whitespace-nowrap">
                        {m.plain_name ?? m.name}
                      </td>
                      <td className="py-2.5 px-3 text-on-cream-muted whitespace-nowrap">
                        {m.category}
                      </td>
                      <td className="py-2.5 px-3 text-on-cream-muted">{m.formula}</td>
                      <td className="py-2.5 px-3 text-right font-mono font-semibold text-on-cream tabular-nums whitespace-nowrap">
                        {m.current_value}
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono text-on-cream-muted tabular-nums whitespace-nowrap">
                        {m.target_value}
                      </td>
                      <td className="py-2.5 pl-3 text-center whitespace-nowrap">
                        <span
                          className={[
                            "inline-flex px-2.5 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap",
                            m.status === "ALERT"
                              ? "bg-error text-on-error"
                              : m.status === "WATCH"
                                ? "bg-gold text-on-gold"
                                : "bg-primary-20 text-primary-80",
                          ].join(" ")}
                        >
                          {m.status === "ALERT"
                            ? "需处理"
                            : m.status === "WATCH"
                              ? "关注"
                              : "正常"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}

          {detailTab === "competitors" ? (
            <div className="border-t border-hairline-cream p-5 bg-cream-soft/30 overflow-x-auto workbench-scroll">
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-display text-lg font-semibold text-on-cream">
                  {liveState.competitors.length} 家行业竞品搜索曝光对比
                </h3>
                <button
                  type="button"
                  onClick={() => setDetailTab("closed")}
                  className="px-3 py-1 rounded-pill border border-hairline-cream text-xs text-on-cream-muted hover:text-on-cream cursor-pointer whitespace-nowrap"
                >
                  收起
                </button>
              </div>
              <table className="w-full text-left border-collapse min-w-[540px] text-xs">
                <thead className="border-b border-hairline-cream text-on-cream-muted">
                  <tr>
                    <th className="py-2 pr-3 font-semibold">排名</th>
                    <th className="py-2 px-3 font-semibold">品牌</th>
                    <th className="py-2 px-3 font-semibold text-right">搜索曝光占比</th>
                    <th className="py-2 px-3 font-semibold text-right">问答提及率</th>
                    <th className="py-2 pl-3 font-semibold text-right">差距</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline-cream">
                  {liveState.competitors.map((item) => (
                    <tr
                      key={item.brand}
                      className={
                        item.is_self ? "bg-store-green text-on-store-green font-semibold" : ""
                      }
                    >
                      <td className="py-2.5 pr-3 pl-2 font-mono tabular-nums whitespace-nowrap">
                        第 {item.rank} 名
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">{item.brand}</td>
                      <td className="py-2.5 px-3 text-right font-mono tabular-nums whitespace-nowrap">
                        {item.geo_citation_share_pct.toFixed(1)}%
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono tabular-nums whitespace-nowrap">
                        {item.ai_answer_presence_pct.toFixed(1)}%
                      </td>
                      <td className="py-2.5 pl-3 pr-2 text-right font-mono tabular-nums whitespace-nowrap">
                        {item.is_self
                          ? "基准"
                          : `${item.delta_vs_self_pp > 0 ? "+" : ""}${item.delta_vs_self_pp.toFixed(1)}%`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>

        {/* 右侧 4 列：今日自动提醒 + 核心竞品搜索曝光对比 */}
        <div className="xl:col-span-4 space-y-5">
          <section className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4">
            <h2 className="font-display text-lg font-semibold text-on-cream">今日自动提醒</h2>
            <ul className="space-y-3 list-none p-0 m-0">
              {liveState.todayAlerts.slice(0, 3).map((evt) => (
                <li
                  key={evt.event_id}
                  className="rounded-card bg-cream border border-hairline-cream p-3.5 space-y-1"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs font-semibold text-on-cream leading-snug">
                      {evt.plain_title ?? evt.title}
                    </span>
                    <span className="font-mono text-[11px] text-on-cream-muted tabular-nums whitespace-nowrap shrink-0">
                      {evt.timestamp}
                    </span>
                  </div>
                  <p className="text-xs text-on-cream-muted leading-relaxed">{evt.detail}</p>
                  {evt.linked_proposal_id ? (
                    <Link
                      href={`/approvals?proposal=${encodeURIComponent(evt.linked_proposal_id)}`}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline pt-0.5 whitespace-nowrap"
                    >
                      <span>去处理</span>
                      <StitchIcon name="arrowRight" size={12} />
                    </Link>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold text-on-cream">
                核心竞品搜索曝光对比
              </h2>
              <span className="px-2.5 py-0.5 rounded-pill bg-store-green text-secondary-80 font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
                {selfCompetitor ? `第${selfCompetitor.rank}名` : "监控中"}
              </span>
            </div>

            <div className="space-y-3.5">
              {topThreeCompetitors.map((item) => {
                const barWidth = Math.min(
                  100,
                  Math.round((item.geo_citation_share_pct / 45) * 100),
                );
                const label = item.is_self ? `${item.brand} · 第${item.rank}名` : item.brand;
                return (
                  <div key={item.brand} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs gap-2">
                      <span
                        className={
                          item.is_self
                            ? "font-semibold text-primary whitespace-nowrap"
                            : "font-medium text-on-cream whitespace-nowrap"
                        }
                      >
                        {label}
                      </span>
                      <span className="font-mono font-semibold text-on-cream tabular-nums whitespace-nowrap">
                        {item.geo_citation_share_pct.toFixed(1)}%
                      </span>
                    </div>
                    <div className="h-2.5 rounded-pill bg-cream border border-hairline-cream overflow-hidden">
                      <div
                        className={[
                          "h-full rounded-pill transition-all motion-standard",
                          item.is_self
                            ? "bg-primary"
                            : item.rank === 1
                              ? "bg-gold"
                              : "bg-neutral-70",
                        ].join(" ")}
                        style={{ width: `${barWidth}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      </div>

      {/* 欧洲站专属：欧盟多市场本地化体检表（Screen 11） */}
      {isEuStore ? (
        <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-xl font-semibold text-on-cream">
                欧洲多市场本地化体检表
              </h2>
              <p className="text-xs text-on-cream-muted mt-0.5">
                自动核查欧盟安全资质、电源插头制式、VAT 含税价与多语种说明 · 合规率{" "}
                <span className="font-mono tabular-nums font-semibold">
                  {liveState.euComplianceRate ?? 94.8}%
                </span>
                （缺项 {liveState.euMissingCount ?? 14} 个 · 税率口径 {liveState.vatStatusLabel ?? "已对齐"}）
              </p>
            </div>
            <span className="px-3 py-1 rounded-pill bg-store-green text-secondary-80 font-mono text-xs font-semibold whitespace-nowrap">
              欧元计价 EUR €
            </span>
          </div>
          <div className="overflow-x-auto workbench-scroll">
            <table className="w-full text-left border-collapse min-w-[680px] text-sm">
              <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                <tr>
                  <th className="py-3 px-5 font-semibold">商品与货号</th>
                  <th className="py-3 px-4 font-semibold whitespace-nowrap">目标市场</th>
                  <th className="py-3 px-4 font-semibold whitespace-nowrap">本地化与合规状态</th>
                  <th className="py-3 px-4 font-semibold">主要问题 / 说明</th>
                  <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream">
                {filteredEuItems.map((row) => (
                  <tr key={row.sku}>
                    <td className="py-3.5 px-5">
                      <div className="font-semibold text-on-cream">{row.product_name}</div>
                      <div className="font-mono text-xs text-on-cream-muted tabular-nums">
                        {row.sku} · {row.price_display}
                      </div>
                    </td>
                    <td className="py-3.5 px-4 text-xs whitespace-nowrap">{row.market_label}</td>
                    <td className="py-3.5 px-4 whitespace-nowrap">
                      <span
                        className={[
                          "inline-flex px-3 py-0.5 rounded-pill text-xs font-semibold border whitespace-nowrap",
                          row.compliance_status === "BLOCKED"
                            ? "bg-error-soft text-error border-error/40"
                            : row.compliance_status === "READY"
                              ? "bg-primary-20 text-primary-80 border-primary-40"
                              : "bg-gold text-on-gold border-gold",
                        ].join(" ")}
                      >
                        {row.status_label}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-xs text-on-cream-muted">{row.issue_note}</td>
                    <td className="py-3.5 px-5 text-right whitespace-nowrap">
                      <Link
                        href="/catalog"
                        className="inline-flex px-3.5 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold whitespace-nowrap hover:bg-primary-30"
                      >
                        {row.action_label}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
        </>
      )}
    </div>
  );
}
