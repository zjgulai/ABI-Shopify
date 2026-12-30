"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import type {
  CockpitOverviewPayload,
  EvidenceGrade,
  HorizonTag,
  ScqaRow,
} from "@/lib/types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

type BottomTabId = "scqa" | "metrics" | "geo" | "matrix";

const BOTTOM_TABS: { id: BottomTabId; label: string }[] = [
  { id: "scqa", label: "SCQA 总览" },
  { id: "metrics", label: "30 指标字典" },
  { id: "geo", label: "竞品 GEO 对标" },
  { id: "matrix", label: "G1–G11 覆盖矩阵" },
];

function gradeBadgeClass(grade: EvidenceGrade): string {
  switch (grade) {
    case "R":
      return "bg-store-green text-on-store-green border-hairline";
    case "E":
      return "bg-primary-20 text-primary-80 border-primary-40";
    case "M":
      return "bg-secondary-20 text-secondary-80 border-gold/40";
  }
}

function horizonBadgeClass(horizon: HorizonTag): string {
  switch (horizon) {
    case "Now":
      return "bg-gold text-on-gold border-gold";
    case "Next":
      return "bg-cream-soft text-on-cream border-hairline-cream";
    case "Later":
      return "bg-cream text-on-cream-muted border-hairline-cream";
  }
}

interface CockpitViewProps {
  overview: CockpitOverviewPayload;
}

export function CockpitView({ overview }: CockpitViewProps) {
  const { marketFilter, pendingCount, pendingL2Count } = useWorkbenchState();
  const [activeTab, setActiveTab] = useState<BottomTabId>("scqa");

  const ledger = overview.denominator_ledger;
  const computedOpen =
    ledger.baseline_count -
    ledger.scope_excluded_count -
    ledger.true_remediated_count +
    ledger.newly_introduced_count;
  const conservationBalanced = computedOpen === ledger.current_open_count;

  const filteredScqaRows = useMemo<ScqaRow[]>(() => {
    if (marketFilter === "ALL") {
      return overview.scqa_rows;
    }
    return overview.scqa_rows.filter((row) => row.market === marketFilter);
  }, [marketFilter, overview.scqa_rows]);

  const filteredScqaTotal = useMemo(
    () => filteredScqaRows.reduce((sum, row) => sum + row.expected_value_usd, 0),
    [filteredScqaRows],
  );

  const livePendingTotal = pendingCount;
  const livePendingL2 = pendingL2Count;

  const elvie = overview.competitor_geo.find((c) => c.brand === "Elvie");
  const momcozy = overview.competitor_geo.find((c) => c.is_self);

  return (
    <div className="space-y-6">
      {/* Header Row */}
      <header className="flex flex-wrap items-end justify-between gap-4 pb-3 border-b border-hairline-cream">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-3 py-0.5 rounded-pill bg-store-green text-on-store-green font-mono text-[11px] font-semibold">
              SCREEN 01
            </span>
            <span className="font-mono text-xs text-on-cream-muted tabular-nums">
              {overview.context.tenant_id} / {overview.context.store_id}
            </span>
          </div>
          <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
            经营驾驶舱与 360 总览
          </h1>
          <p className="text-sm text-on-cream-muted">
            单店损益护栏、分母守恒账本与 AI 搜索 GEO 引用基准态势
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream font-mono text-xs text-on-cream-muted tabular-nums">
            <StitchIcon name="clock" size={13} className="text-primary" />
            <span>快照 {overview.snapshot_at}</span>
          </span>
          <Link
            href="/approvals"
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold hover:bg-primary-30 transition-colors motion-fast"
          >
            <span>进入审批队列</span>
            <span className="font-mono tabular-nums">({livePendingTotal})</span>
            <StitchIcon name="arrowRight" size={14} />
          </Link>
        </div>
      </header>

      {/* 4 KPI Cards */}
      <section aria-label="核心经营指标" className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        <article className="rounded-card bg-cream-soft border border-hairline-cream p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-on-cream-muted">净销售收入 (Net Revenue)</span>
            <span className="px-2.5 py-0.5 rounded-pill bg-primary-20 text-primary-80 font-mono text-[11px] font-semibold tabular-nums">
              {overview.kpis.net_revenue_delta_pct}
            </span>
          </div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums tracking-tight">
            {overview.kpis.net_revenue_display}
          </div>
          <div className="flex items-center justify-between text-xs text-on-cream-muted font-mono tabular-nums">
            <span>GMV {overview.kpis.gmv_display}</span>
            <span>周期 30D</span>
          </div>
        </article>

        <article className="rounded-card bg-cream-soft border border-hairline-cream p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-on-cream-muted">CM3 净贡献毛利护栏</span>
            <span className="px-2.5 py-0.5 rounded-pill bg-store-green text-primary-80 font-mono text-[11px] font-semibold tabular-nums">
              vs {overview.kpis.cm3_guardrail_pct.toFixed(1)}%
            </span>
          </div>
          <div className="font-mono text-3xl font-semibold text-primary tabular-nums tracking-tight">
            CM3 {overview.kpis.cm3_pct.toFixed(1)}%
          </div>
          <div className="flex items-center justify-between text-xs text-on-cream-muted font-mono tabular-nums">
            <span>CM1 {overview.kpis.cm1_pct.toFixed(1)}%</span>
            <span>CM2 {overview.kpis.cm2_pct.toFixed(1)}%</span>
          </div>
        </article>

        <article className="rounded-card bg-cream-soft border border-hairline-cream p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-on-cream-muted">360 站点与 AI 就绪度</span>
            <span className="px-2.5 py-0.5 rounded-pill bg-gold text-on-gold text-[11px] font-semibold">
              {overview.kpis.webmcp_ready ? "WebMCP 就绪" : "待接入"}
            </span>
          </div>
          <div className="flex items-baseline gap-4 font-mono tabular-nums">
            <div>
              <div className="text-2xl font-semibold text-on-cream">
                {overview.kpis.tech_cro_score}/100
              </div>
              <div className="text-[11px] text-on-cream-muted font-sans">Tech / CRO</div>
            </div>
            <div className="border-l border-hairline-cream pl-4">
              <div className="text-2xl font-semibold text-on-cream">
                {overview.kpis.seo_aeo_geo_score}/100
              </div>
              <div className="text-[11px] text-on-cream-muted font-sans">SEO / AEO / GEO</div>
            </div>
          </div>
          <div className="text-xs text-on-cream-muted font-mono tabular-nums">
            Schema 81.2% · 阻塞脚本 4 处
          </div>
        </article>

        <article className="rounded-card bg-cream-soft border border-hairline-cream p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-on-cream-muted">14 天可信返工率</span>
            <Link
              href="/approvals"
              className="px-2.5 py-0.5 rounded-pill bg-gold text-on-gold font-mono text-[11px] font-semibold tabular-nums hover:bg-secondary-80 transition-colors motion-fast"
            >
              {livePendingTotal} 项 ({livePendingL2} L2)
            </Link>
          </div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums tracking-tight">
            {overview.kpis.rework_rate_pct.toFixed(1)}%
          </div>
          <div className="flex items-center justify-between text-xs text-on-cream-muted font-mono tabular-nums">
            <span>目标 {overview.kpis.rework_target_label}</span>
            <span>E2E 读回 100.0%</span>
          </div>
        </article>
      </section>

      {/* Dark #1E3932 5-Card Denominator Conservation Ledger */}
      <section
        aria-label="分母守恒校验账本"
        className="rounded-lg bg-store-green text-on-store-green border border-hairline p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <StitchIcon name="shield" size={18} className="text-gold" />
            <h2 className="font-display text-xl font-semibold">治理分母守恒账本</h2>
            <span className="font-mono text-xs text-neutral-70 tabular-nums">
              baseline - excluded - remediated + added === open
            </span>
          </div>
          <span
            data-testid="conservation-badge"
            className={[
              "inline-flex items-center gap-1.5 px-3.5 py-1 rounded-pill text-xs font-semibold border font-mono tabular-nums",
              conservationBalanced
                ? "bg-primary-20 text-primary-80 border-primary-40"
                : "bg-error text-on-error border-error",
            ].join(" ")}
          >
            <StitchIcon name={conservationBalanced ? "check" : "alert"} size={13} />
            <span>
              {conservationBalanced ? "守恒校验通过" : "守恒校验异常"} ({computedOpen} = {ledger.current_open_count})
            </span>
          </span>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <ConservationCard label="基线未结 (Baseline)" value={ledger.baseline_count} operator="" accent="text-on-store-green" />
          <ConservationCard label="合规排除 (Excluded)" value={ledger.scope_excluded_count} operator="−" accent="text-neutral-90" />
          <ConservationCard label="真实修复 (Remediated)" value={ledger.true_remediated_count} operator="−" accent="text-primary-80" />
          <ConservationCard label="新增异常 (Added)" value={ledger.newly_introduced_count} operator="+" accent="text-secondary-80" />
          <ConservationCard
            label="当前未结 (Current Open)"
            value={ledger.current_open_count}
            operator="="
            accent="text-gold"
            highlighted
          />
        </div>
      </section>

      {/* 65% / 35% Main Analytic Split */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left 65% (8 cols): SCQA P1-P8 Table */}
        <section className="xl:col-span-8 rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 id="scqa-table-heading" className="font-display text-xl font-semibold text-on-cream">
                SCQA 优先治理清单（P1–P8）
              </h2>
              <p className="text-xs text-on-cream-muted mt-0.5">
                市场筛选：<span className="font-mono font-semibold">{marketFilter}</span> · 共{" "}
                <span className="font-mono font-semibold tabular-nums">{filteredScqaRows.length}</span> 项
              </p>
            </div>
            <div className="flex items-center gap-2 px-3.5 py-1.5 rounded-pill bg-store-green text-on-store-green">
              <span className="text-xs text-neutral-70">预期释放总额</span>
              <span className="font-mono text-sm font-semibold text-secondary-80 tabular-nums">
                ${filteredScqaTotal.toLocaleString("en-US")}
              </span>
            </div>
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-labelledby="scqa-table-heading"
            className="overflow-x-auto workbench-scroll"
          >
            <table className="w-full text-left border-collapse min-w-[700px]">
              <thead className="bg-cream-soft sticky top-0 z-10 border-b border-hairline-cream text-[11px] uppercase tracking-wider text-on-cream-muted">
                <tr>
                  <th className="py-3 px-4 font-semibold">优先级</th>
                  <th className="py-3 px-3 font-semibold">问题与提案域</th>
                  <th className="py-3 px-3 font-semibold">市场</th>
                  <th className="py-3 px-3 font-semibold text-right">预期价值</th>
                  <th className="py-3 px-3 font-semibold">证据</th>
                  <th className="py-3 px-3 font-semibold">窗口</th>
                  <th className="py-3 px-4 font-semibold text-right">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream text-xs">
                {filteredScqaRows.map((row) => (
                  <tr key={row.priority} className="hover:bg-cream-soft/70 transition-colors motion-fast">
                    <th className="py-3.5 px-4 font-mono font-semibold text-primary tabular-nums whitespace-nowrap">
                      {row.priority}
                    </th>
                    <td className="py-3.5 px-3 max-w-[300px]">
                      <div className="font-semibold text-on-cream">{row.title}</div>
                      <div className="text-[11px] text-on-cream-muted mt-0.5 line-clamp-1">
                        {row.situation_summary}
                      </div>
                    </td>
                    <td className="py-3.5 px-3 font-mono tabular-nums whitespace-nowrap text-on-cream-muted">
                      {row.market}
                    </td>
                    <td className="py-3.5 px-3 text-right font-mono font-semibold text-on-cream tabular-nums whitespace-nowrap">
                      {row.expected_value_display}
                    </td>
                    <td className="py-3.5 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-pill border font-mono text-[11px] font-semibold ${gradeBadgeClass(row.evidence_grade)}`}
                      >
                        {row.evidence_grade} 级
                      </span>
                    </td>
                    <td className="py-3.5 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-pill border font-mono text-[11px] font-semibold ${horizonBadgeClass(row.horizon)}`}
                      >
                        {row.horizon}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-right whitespace-nowrap">
                      <Link
                        href={`/approvals?proposal=${encodeURIComponent(row.linked_proposal_id)}`}
                        className="inline-flex items-center gap-1 px-3 py-1 rounded-pill bg-primary text-on-primary text-[11px] font-semibold hover:bg-primary-30 transition-colors motion-fast"
                      >
                        <span>生成修复草案</span>
                        <StitchIcon name="arrowRight" size={12} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Right 35% (4 cols): GEO Progress Card + Today Events */}
        <div className="xl:col-span-4 space-y-5">
          {/* 10-Competitor GEO Progress */}
          <section className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-display text-lg font-semibold text-on-cream flex items-center gap-2">
                  <StitchIcon name="globe" size={16} className="text-primary" />
                  <span>10 竞品 GEO 引用对标</span>
                </h2>
                <p className="text-xs text-on-cream-muted mt-0.5">
                  Momcozy 位列 <span className="font-mono font-semibold text-primary">#2</span> · 行业均值{" "}
                  <span className="font-mono font-semibold tabular-nums">{overview.geo_market_avg_pct.toFixed(1)}%</span>
                </p>
              </div>
              <span className="px-2.5 py-1 rounded-pill bg-store-green text-secondary-80 font-mono text-xs font-semibold tabular-nums">
                #2
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-card bg-cream border border-hairline-cream p-2.5">
                <div className="text-[11px] text-on-cream-muted">Elvie #1</div>
                <div className="font-mono text-sm font-semibold text-on-cream tabular-nums">
                  {elvie?.geo_citation_share_pct.toFixed(1) ?? "38.6"}%
                </div>
              </div>
              <div className="rounded-card bg-store-green text-on-store-green border border-hairline p-2.5">
                <div className="text-[11px] text-neutral-70">Momcozy #2</div>
                <div className="font-mono text-sm font-semibold text-primary-80 tabular-nums">
                  {momcozy?.geo_citation_share_pct.toFixed(1) ?? "34.2"}%
                </div>
              </div>
              <div className="rounded-card bg-cream border border-hairline-cream p-2.5">
                <div className="text-[11px] text-on-cream-muted">行业均值</div>
                <div className="font-mono text-sm font-semibold text-on-cream-muted tabular-nums">
                  {overview.geo_market_avg_pct.toFixed(1)}%
                </div>
              </div>
            </div>

            <div className="space-y-2.5">
              {overview.competitor_geo.slice(0, 6).map((item) => {
                const widthPct = Math.min(100, Math.round((item.geo_citation_share_pct / 42) * 100));
                return (
                  <div key={item.brand} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className={item.is_self ? "font-semibold text-primary" : "text-on-cream"}>
                        <span className="font-mono tabular-nums mr-1.5 text-on-cream-muted">
                          #{item.rank}
                        </span>
                        {item.brand}
                      </span>
                      <span className="font-mono font-semibold tabular-nums text-on-cream">
                        {item.geo_citation_share_pct.toFixed(1)}%
                      </span>
                    </div>
                    <div className="h-2 rounded-pill bg-cream border border-hairline-cream overflow-hidden">
                      <div
                        className={[
                          "h-full rounded-pill transition-all motion-standard",
                          item.is_self ? "bg-primary" : item.rank === 1 ? "bg-gold" : "bg-neutral-70",
                        ].join(" ")}
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Today Events */}
          <section className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-semibold text-on-cream">今日 P0 与例程事件流</h2>
              <span className="font-mono text-[11px] text-on-cream-muted tabular-nums">
                {overview.today_events.length} EVENTS
              </span>
            </div>

            <div className="space-y-2.5">
              {overview.today_events.map((evt) => (
                <article
                  key={evt.event_id}
                  className="rounded-card bg-cream border border-hairline-cream p-3.5 space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={[
                        "px-2.5 py-0.5 rounded-pill font-mono text-[11px] font-semibold",
                        evt.severity === "P0"
                          ? "bg-error text-on-error"
                          : evt.severity === "HEAL"
                            ? "bg-gold text-on-gold"
                            : "bg-store-green text-primary-80",
                      ].join(" ")}
                    >
                      {evt.severity}
                    </span>
                    <span className="font-mono text-[11px] text-on-cream-muted tabular-nums">
                      {evt.timestamp}
                    </span>
                  </div>
                  <div className="text-xs font-semibold text-on-cream">{evt.title}</div>
                  <p className="text-[11px] text-on-cream-muted leading-relaxed">{evt.detail}</p>
                  {evt.linked_proposal_id ? (
                    <Link
                      href={`/approvals?proposal=${encodeURIComponent(evt.linked_proposal_id)}`}
                      className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-primary hover:underline"
                    >
                      <span>{evt.linked_proposal_id}</span>
                      <StitchIcon name="arrowRight" size={11} />
                    </Link>
                  ) : null}
                </article>
              ))}
            </div>
          </section>
        </div>
      </div>

      {/* Bottom 4 Horizontal 50px Pill Tabs */}
      <section className="rounded-lg bg-cream border border-hairline-cream p-5 space-y-4">
        <div
          role="tablist"
          aria-label="驾驶舱下钻视图"
          className="flex items-center gap-2 overflow-x-auto pb-1 workbench-scroll"
        >
          {BOTTOM_TABS.map((tab) => {
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                id={`cockpit-tab-${tab.id}`}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveTab(tab.id)}
                className={[
                  "shrink-0 px-4 py-2 rounded-pill text-xs font-semibold border transition-colors motion-fast cursor-pointer relative",
                  selected
                    ? "bg-store-green text-on-store-green border-store-green after:content-[''] after:absolute after:inset-x-4 after:bottom-1 after:border-b-2 after:border-gold"
                    : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
                ].join(" ")}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div
          role="tabpanel"
          aria-labelledby={`cockpit-tab-${activeTab}`}
          tabIndex={0}
          className="overflow-x-auto workbench-scroll"
        >
          {activeTab === "scqa" ? (
            <table className="w-full text-left border-collapse min-w-[760px] text-xs">
              <thead className="bg-cream-soft border-b border-hairline-cream text-[11px] uppercase tracking-wider text-on-cream-muted">
                <tr>
                  <th className="py-2.5 px-3">编号</th>
                  <th className="py-2.5 px-3">算子域</th>
                  <th className="py-2.5 px-3">治理事项</th>
                  <th className="py-2.5 px-3 text-right">涉及 SKU</th>
                  <th className="py-2.5 px-3 text-right">预期价值</th>
                  <th className="py-2.5 px-3">关联提案</th>
                  <th className="py-2.5 px-3">状态</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream">
                {overview.tabs.scqa_overview.map((row) => (
                  <tr key={`tab-${row.priority}`} className="hover:bg-cream-soft/60">
                    <th className="py-2.5 px-3 font-mono font-semibold text-primary tabular-nums">
                      {row.priority}
                    </th>
                    <td className="py-2.5 px-3 font-mono text-on-cream-muted">{row.domain}</td>
                    <td className="py-2.5 px-3 font-medium text-on-cream">{row.title}</td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">{row.affected_skus}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold tabular-nums">
                      {row.expected_value_display}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-primary">
                      <Link href={`/approvals?proposal=${encodeURIComponent(row.linked_proposal_id)}`} className="hover:underline">
                        {row.linked_proposal_id}
                      </Link>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="px-2.5 py-0.5 rounded-pill bg-cream-soft border border-hairline-cream text-[11px] font-medium">
                        {row.status_label}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}

          {activeTab === "metrics" ? (
            <table className="w-full text-left border-collapse min-w-[820px] text-xs">
              <thead className="bg-cream-soft border-b border-hairline-cream text-[11px] uppercase tracking-wider text-on-cream-muted">
                <tr>
                  <th className="py-2.5 px-3">代码</th>
                  <th className="py-2.5 px-3">指标名称</th>
                  <th className="py-2.5 px-3">分类</th>
                  <th className="py-2.5 px-3">计算口径</th>
                  <th className="py-2.5 px-3 text-right">当前值</th>
                  <th className="py-2.5 px-3 text-right">目标阈值</th>
                  <th className="py-2.5 px-3">证据</th>
                  <th className="py-2.5 px-3">状态</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream">
                {overview.tabs.metrics_dictionary.map((m) => (
                  <tr key={m.code} className="hover:bg-cream-soft/60">
                    <th className="py-2.5 px-3 font-mono font-semibold text-primary tabular-nums">{m.code}</th>
                    <td className="py-2.5 px-3 font-medium text-on-cream">{m.name}</td>
                    <td className="py-2.5 px-3 text-on-cream-muted">{m.category}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-on-cream-muted">{m.formula}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold tabular-nums text-on-cream">
                      {m.current_value}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums text-on-cream-muted">
                      {m.target_value}
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={`inline-flex px-2 py-0.5 rounded-pill border font-mono text-[11px] font-semibold ${gradeBadgeClass(m.evidence_grade)}`}>
                        {m.evidence_grade}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span
                        className={[
                          "inline-flex px-2.5 py-0.5 rounded-pill font-mono text-[11px] font-semibold",
                          m.status === "ALERT"
                            ? "bg-error text-on-error"
                            : m.status === "WATCH"
                              ? "bg-gold text-on-gold"
                              : "bg-primary-20 text-primary-80",
                        ].join(" ")}
                      >
                        {m.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}

          {activeTab === "geo" ? (
            <table className="w-full text-left border-collapse min-w-[760px] text-xs">
              <thead className="bg-cream-soft border-b border-hairline-cream text-[11px] uppercase tracking-wider text-on-cream-muted">
                <tr>
                  <th className="py-2.5 px-3">排名</th>
                  <th className="py-2.5 px-3">品牌</th>
                  <th className="py-2.5 px-3 text-right">GEO 引用份额</th>
                  <th className="py-2.5 px-3 text-right">AI 答案覆盖</th>
                  <th className="py-2.5 px-3 text-right">平均顺位</th>
                  <th className="py-2.5 px-3 text-right">较 Momcozy</th>
                  <th className="py-2.5 px-3">Schema</th>
                  <th className="py-2.5 px-3">WebMCP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream">
                {overview.tabs.competitor_geo.map((c) => (
                  <tr
                    key={c.brand}
                    className={c.is_self ? "bg-store-green text-on-store-green font-medium" : "hover:bg-cream-soft/60"}
                  >
                    <th className="py-2.5 px-3 font-mono tabular-nums">#{c.rank}</th>
                    <td className="py-2.5 px-3 font-semibold">{c.brand}</td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">
                      {c.geo_citation_share_pct.toFixed(1)}%
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">
                      {c.ai_answer_presence_pct.toFixed(1)}%
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">
                      {c.avg_mention_position.toFixed(1)}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">
                      {c.delta_vs_momcozy_pp === 0
                        ? "基准"
                        : `${c.delta_vs_momcozy_pp > 0 ? "+" : ""}${c.delta_vs_momcozy_pp.toFixed(1)} pp`}
                    </td>
                    <td className="py-2.5 px-3">{c.schema_readiness}</td>
                    <td className="py-2.5 px-3">
                      <span
                        className={[
                          "px-2.5 py-0.5 rounded-pill text-[11px] font-semibold",
                          c.webmcp_status === "就绪"
                            ? "bg-primary-20 text-primary-80"
                            : c.webmcp_status === "灰度"
                              ? "bg-gold text-on-gold"
                              : "bg-cream-soft text-on-cream-muted",
                        ].join(" ")}
                      >
                        {c.webmcp_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}

          {activeTab === "matrix" ? (
            <table className="w-full text-left border-collapse min-w-[780px] text-xs">
              <thead className="bg-cream-soft border-b border-hairline-cream text-[11px] uppercase tracking-wider text-on-cream-muted">
                <tr>
                  <th className="py-2.5 px-3">门禁</th>
                  <th className="py-2.5 px-3">治理控制项</th>
                  <th className="py-2.5 px-3">领域</th>
                  <th className="py-2.5 px-3">算子责任人</th>
                  <th className="py-2.5 px-3">自治等级</th>
                  <th className="py-2.5 px-3 text-right">覆盖率</th>
                  <th className="py-2.5 px-3">执行模式</th>
                  <th className="py-2.5 px-3">状态</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream">
                {overview.tabs.g1_g11_matrix.map((g) => (
                  <tr key={g.gate_id} className="hover:bg-cream-soft/60">
                    <th className="py-2.5 px-3 font-mono font-semibold text-primary tabular-nums">
                      {g.gate_id}
                    </th>
                    <td className="py-2.5 px-3 font-medium text-on-cream">{g.name}</td>
                    <td className="py-2.5 px-3 text-on-cream-muted">{g.domain}</td>
                    <td className="py-2.5 px-3 font-mono text-on-cream-muted">{g.owner_operator}</td>
                    <td className="py-2.5 px-3 font-mono font-semibold">{g.autonomy_level}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold tabular-nums">
                      {g.coverage_pct}%
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-on-cream-muted">{g.enforce_mode}</td>
                    <td className="py-2.5 px-3">
                      <span
                        className={[
                          "px-2.5 py-0.5 rounded-pill font-mono text-[11px] font-semibold",
                          g.status === "ENFORCED"
                            ? "bg-store-green text-primary-80"
                            : g.status === "ACTIVE"
                              ? "bg-primary text-on-primary"
                              : "bg-gold text-on-gold",
                        ].join(" ")}
                      >
                        {g.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      </section>
    </div>
  );
}

interface ConservationCardProps {
  label: string;
  value: number;
  operator: string;
  accent: string;
  highlighted?: boolean;
}

function ConservationCard({
  label,
  value,
  operator,
  accent,
  highlighted = false,
}: ConservationCardProps) {
  return (
    <article
      className={[
        "rounded-card p-3.5 border flex flex-col gap-1.5",
        highlighted
          ? "bg-neutral-10 border-gold"
          : "bg-forest-elevated border-hairline",
      ].join(" ")}
    >
      <div className="flex items-center justify-between text-[11px] text-neutral-70">
        <span>{label}</span>
        {operator ? (
          <span className="font-mono font-semibold text-secondary-80">{operator}</span>
        ) : null}
      </div>
      <div className={`font-mono text-2xl font-semibold tabular-nums ${accent}`}>
        {value}
      </div>
    </article>
  );
}
