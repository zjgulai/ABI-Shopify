"use client";

import { useCallback, useEffect, useState } from "react";
import type { FinancePeriod, FinanceReconciliationPayload } from "@/lib/types";
import { E2EReplayDrawer } from "./StateFeedbackCards";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

const PERIOD_OPTIONS: Array<{ id: FinancePeriod; label: string }> = [
  { id: "today", label: "今日" },
  { id: "7d", label: "近 7 天" },
  { id: "month", label: "本月" },
];

export function FinanceReconciliationPanel() {
  const { activeStoreId, storeHeaders, activeBrand } = useWorkbenchState();
  const [period, setPeriod] = useState<FinancePeriod>("today");
  const [data, setData] = useState<FinanceReconciliationPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorText, setErrorText] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorText(null);
    try {
      const res = await fetch(
        `/api/v2/finance/reconciliation?period=${encodeURIComponent(period)}`,
        { cache: "no-store", headers: storeHeaders },
      );
      if (!res.ok) {
        const err = (await res.json().catch(() => ({}))) as { detail?: string };
        setErrorText(err.detail ?? `加载对账单失败（${res.status}）`);
        return;
      }
      const payload = (await res.json()) as FinanceReconciliationPayload;
      setData(payload);
    } catch {
      setErrorText("网络异常，暂时无法拉取利润与回款对账数据。");
    } finally {
      setLoading(false);
    }
  }, [period, storeHeaders]);

  useEffect(() => {
    void loadData();
  }, [activeStoreId, loadData]);

  const handleExportCsv = () => {
    if (!data) {
      return;
    }
    const header = "项目,金额,占比/结果,备注";
    const waterfallLines = data.waterfall_rows.map(
      (r) => `"${r.label}","${r.amount_display}","${r.ratio_label}","${r.note}"`,
    );
    const channelLines = data.payment_channels.map(
      (c) =>
        `"${c.channel_name}","${c.orders_captured_display}","${c.bank_settled_display}","${c.status_label}"`,
    );
    const csv = [header, ...waterfallLines, ...channelLines].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `reconciliation-${data.context.store_id}-${period}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-0.5">
          <h2 className="font-display text-2xl font-semibold text-on-cream">
            利润拆解与每日回款对账
          </h2>
          <p className="text-xs text-on-cream-muted">
            每天 09:30 自动核对平台订单实收与银行结算入账，讲透每一分净利去向
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="对账周期"
            className="inline-flex items-center gap-1 p-1 rounded-pill bg-cream-soft border border-hairline-cream"
          >
            {PERIOD_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setPeriod(opt.id)}
                className={[
                  "px-3.5 py-1 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap",
                  period === opt.id
                    ? "bg-store-green text-on-store-green"
                    : "text-on-cream-muted hover:text-on-cream",
                ].join(" ")}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            disabled={!data}
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 min-h-[38px] px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
          >
            <StitchIcon name="download" size={14} />
            <span>导出对账单</span>
          </button>
        </div>
      </div>

      {errorText ? (
        <div
          role="alert"
          className="rounded-card bg-error-soft border border-error p-4 text-xs text-error font-medium flex items-center justify-between gap-3"
        >
          <span>{errorText}</span>
          <button
            type="button"
            onClick={() => void loadData()}
            className="px-3.5 py-1 rounded-pill bg-error text-on-error font-semibold cursor-pointer whitespace-nowrap"
          >
            重试
          </button>
        </div>
      ) : null}

      {loading && !data ? (
        <div className="rounded-lg bg-cream-soft border border-hairline-cream p-8 text-center text-xs text-on-cream-muted">
          正在核算利润拆解与回款对账…
        </div>
      ) : null}

      {data ? (
        <>
          {/* 深林绿 4 级真实利润拆解卡 */}
          <section className="rounded-lg bg-store-green text-on-store-green border border-hairline p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1">
                <h3 className="font-display text-xl font-semibold">
                  四级真实利润拆解（{data.period_label} · 讲透净利去向）
                </h3>
                <p className="text-xs text-neutral-90/85">
                  全大白话账本 · 每一级扣减可追溯至对应账单
                </p>
              </div>
              <span
                className={[
                  "inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-pill text-xs font-semibold border whitespace-nowrap",
                  data.above_floor
                    ? "bg-primary-20 text-primary-80 border-primary-40"
                    : "bg-error text-on-error border-error",
                ].join(" ")}
              >
                <StitchIcon name={data.above_floor ? "check" : "alert"} size={13} />
                <span>{data.floor_badge_label}</span>
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3.5">
              {data.waterfall_rows.map((row) => (
                <article
                  key={row.step_key}
                  className={[
                    "rounded-card p-4 border flex flex-col justify-between gap-2.5",
                    row.is_floor_row
                      ? "bg-neutral-10 border-gold"
                      : "bg-forest-elevated border-hairline",
                  ].join(" ")}
                >
                  <div className="text-xs font-medium text-neutral-90/90 leading-snug">
                    {row.label}
                  </div>
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-mono text-2xl font-semibold tabular-nums text-on-store-green">
                      {row.amount_display}
                    </span>
                    <span
                      className={[
                        "font-mono text-xs font-semibold tabular-nums",
                        row.is_floor_row ? "text-secondary-80" : "text-primary-80",
                      ].join(" ")}
                    >
                      {row.ratio_label}
                    </span>
                  </div>
                  <div className="text-[11px] text-neutral-70 leading-relaxed">{row.note}</div>
                </article>
              ))}
            </div>
          </section>

          {/* 支付通道回款对账表 + 叠券风控校验 */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            <section className="xl:col-span-8 rounded-lg bg-cream border border-hairline-cream overflow-hidden">
              <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-display text-lg font-semibold text-on-cream">
                    双支付通道回款对账
                  </h3>
                  <p className="text-xs text-on-cream-muted mt-0.5">
                    {data.synced_at_label} · {data.reconcile_summary_text}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setDrawerOpen(true)}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-pill bg-gold text-on-gold text-xs font-semibold cursor-pointer hover:bg-secondary-80 transition-colors motion-fast whitespace-nowrap"
                >
                  <span>查看 {data.discrepancy_orders.length} 笔差异订单</span>
                  <StitchIcon name="arrowRight" size={12} />
                </button>
              </div>

              <div className="overflow-x-auto workbench-scroll">
                <table className="w-full text-left border-collapse min-w-[540px] text-sm">
                  <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                    <tr>
                      <th className="py-3 px-5 font-semibold">支付通道</th>
                      <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">
                        订单实收
                      </th>
                      <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">
                        银行入账
                      </th>
                      <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">
                        核对结果
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-hairline-cream">
                    {data.payment_channels.map((ch) => (
                      <tr key={ch.channel_id}>
                        <td className="py-4 px-5">
                          <div className="font-semibold text-on-cream">{ch.channel_name}</div>
                          <div className="text-xs text-on-cream-muted mt-0.5">{ch.sub_label}</div>
                        </td>
                        <td className="py-4 px-4 text-right font-mono tabular-nums font-semibold whitespace-nowrap">
                          {ch.orders_captured_display}
                        </td>
                        <td className="py-4 px-4 text-right font-mono tabular-nums whitespace-nowrap">
                          {ch.bank_settled_display}
                        </td>
                        <td className="py-4 px-5 text-right whitespace-nowrap">
                          <span
                            className={[
                              "inline-flex px-3 py-0.5 rounded-pill text-xs font-semibold border whitespace-nowrap",
                              ch.status === "MATCHED"
                                ? "bg-primary-20 text-primary-80 border-primary-40"
                                : "bg-secondary-80/35 text-secondary-20 border-gold/50",
                            ].join(" ")}
                          >
                            {ch.status_label}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="xl:col-span-4 rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-3.5">
              <div className="space-y-0.5">
                <h3 className="font-display text-lg font-semibold text-on-cream">
                  促销叠券利润体检
                </h3>
                <p className="text-xs text-on-cream-muted">
                  {`防止自动折扣与优惠码叠加击穿 ${activeBrand.cm3_floor_pct.toFixed(1)}% 利润红线`}
                </p>
              </div>
              <div className="space-y-3">
                {data.promo_checks.map((chk) => (
                  <article
                    key={chk.rule_id}
                    className="rounded-card bg-cream border border-hairline-cream p-3.5 space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-xs font-semibold text-on-cream leading-snug">
                        {chk.name}
                      </span>
                      <span
                        className={[
                          "inline-flex px-2.5 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap shrink-0",
                          chk.status === "SAFE"
                            ? "bg-primary-20 text-primary-80"
                            : "bg-error text-on-error",
                        ].join(" ")}
                      >
                        {chk.status_label}
                      </span>
                    </div>
                    <div className="font-mono text-[11px] text-on-cream-muted tabular-nums">
                      {chk.combined_discount_label} · 预估净利 {chk.estimated_profit_pct}
                    </div>
                    <p className="text-xs text-on-cream-muted leading-relaxed">{chk.note}</p>
                  </article>
                ))}
              </div>
            </section>
          </div>

          <E2EReplayDrawer
            open={drawerOpen}
            onClose={() => setDrawerOpen(false)}
            title="PayPal 通道差异订单明细"
            subtitle={`${data.period_label}共 ${data.discrepancy_orders.length} 笔在途退款时间差，无不明扣款`}
            badgeText="账目已查清"
            summaryCards={data.discrepancy_orders.map((ord) => ({
              label: `${ord.order_id} · ${ord.channel_name}`,
              value: ord.refund_amount_display,
              detail: `${ord.reason}（${ord.expected_settle_label}）`,
            }))}
          />
        </>
      ) : null}
    </div>
  );
}
