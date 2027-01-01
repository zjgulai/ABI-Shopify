"use client";

import { useState } from "react";
import type {
  ClearanceProposeResponse,
  FulfillmentOverviewPayload,
  OrderActionResponse,
  ReturnLoopBucket,
  ReturnRouteResponse,
} from "@/lib/types";
import { SupplyDefensePanel } from "./SupplyDefensePanel";
import { useWorkbenchState } from "./WorkbenchContext";

export interface RoutinesNoticePayload {
  tone: "success" | "error" | "info";
  title: string;
  detail: string;
  proposalId?: string | null;
}

interface FulfillmentReturnsTabProps {
  fulfillmentData: FulfillmentOverviewPayload;
  onFulfillmentChange: (next: FulfillmentOverviewPayload) => void;
  onReloadAll: () => Promise<void>;
  onNotice: (notice: RoutinesNoticePayload | null) => void;
}

export function FulfillmentReturnsTab({
  fulfillmentData,
  onFulfillmentChange,
  onReloadAll,
  onNotice,
}: FulfillmentReturnsTabProps) {
  const { storeHeaders, setPendingCounts } = useWorkbenchState();
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const runAction = async (
    key: string,
    url: string,
    body: Record<string, unknown>,
    failTitle: string,
    onSuccess: (payload: Record<string, unknown>) => void,
  ) => {
    setBusyKey(key);
    onNotice(null);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify(body),
      });
      const payload = (await res.json()) as Record<string, unknown>;
      if (!res.ok) {
        onNotice({ tone: "error", title: failTitle, detail: String(payload.detail ?? "请重试") });
        return;
      }
      if (payload.overview) {
        onFulfillmentChange(payload.overview as FulfillmentOverviewPayload);
      } else {
        await onReloadAll();
      }
      onSuccess(payload);
    } catch {
      onNotice({ tone: "error", title: "网络异常", detail: "请稍后再试。" });
    } finally {
      setBusyKey(null);
    }
  };

  const handleOrderAction = (orderId: string, action: "verify_release" | "escalate_3pl") =>
    runAction(
      `ord:${orderId}`,
      `/api/v2/fulfillment/orders/${encodeURIComponent(orderId)}/action`,
      { action },
      "处理失败",
      (p) => {
        const resp = p as unknown as OrderActionResponse;
        onNotice({ tone: "success", title: resp.message, detail: "履约表状态已即时更新。" });
      },
    );

  const handleClearancePropose = (sku: string) =>
    runAction(
      `clr:${sku}`,
      `/api/v2/fulfillment/clearance/${encodeURIComponent(sku)}/propose`,
      {},
      "送审失败",
      (p) => {
        const resp = p as unknown as ClearanceProposeResponse;
        setPendingCounts(resp.pending_count, resp.pending_l2_count);
        onNotice({ tone: "success", title: resp.message, detail: "清仓方案已进入待确认列表，确认后生效。", proposalId: resp.proposal_id });
      },
    );

  const handleReturnRoute = (bucket: ReturnLoopBucket) =>
    runAction(
      `ret:${bucket.category_key}`,
      `/api/v2/fulfillment/returns/${encodeURIComponent(bucket.category_key)}/route`,
      {},
      "分流失败",
      (p) => {
        const resp = p as unknown as ReturnRouteResponse;
        setPendingCounts(resp.pending_count, resp.pending_l2_count);
        onNotice({
          tone: "success",
          title: resp.message,
          detail: resp.proposal_id ? "改稿提案已同步推送至「待我确认」。" : "已归档到对应处理队列。",
          proposalId: resp.proposal_id,
        });
      },
    );

  const kpis = fulfillmentData.kpis;

  return (
    <div className="space-y-5">
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">待复核高危/异常大单</div>
          <div className="font-mono text-3xl font-semibold text-error tabular-nums self-center">{kpis.high_risk_orders_count} 笔</div>
          <div className="text-xs text-on-cream-muted font-mono tabular-nums">已自动挂起防欺诈损失 {kpis.high_risk_savings_display}</div>
        </article>
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">海外仓超期未揽收</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">{kpis.overdue_3pl_count} 笔</div>
          <div className="text-xs text-on-cream-muted">超过 48 小时 · 建议催办 3PL</div>
        </article>
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">库龄超 90 天滞销款</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">{kpis.aged_clearance_sku_count} 个商品</div>
          <div className="text-xs text-on-cream-muted font-mono tabular-nums">占用资金 {kpis.aged_capital_display} · 已算清仓价</div>
        </article>
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">近 14 天退货率</div>
          <div className="font-mono text-3xl font-semibold text-primary tabular-nums self-center">{kpis.return_rate_display}</div>
          <div className="text-xs text-on-cream-muted">其中 {kpis.recoverable_share_display} 靠改详情页可挽回</div>
        </article>
      </section>

      <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream">
          <h2 className="font-display text-xl font-semibold text-on-cream">异常订单与滞销清仓处理表</h2>
          <p className="text-xs text-on-cream-muted mt-0.5">每 30 分钟自动扫描一次</p>
        </div>
        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[720px] text-sm">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-3 px-5 font-semibold">对象与单号/货号</th>
                <th className="py-3 px-4 font-semibold whitespace-nowrap">风险类型</th>
                <th className="py-3 px-4 font-semibold">关键情况</th>
                <th className="py-3 px-4 font-semibold">系统建议</th>
                <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream">
              {fulfillmentData.items.map((row) => (
                <tr key={row.object_id} className="hover:bg-cream-soft/50">
                  <td className="py-4 px-5">
                    <div className="font-semibold text-on-cream">{row.title}</div>
                    <div className="text-xs text-on-cream-muted mt-0.5">{row.subtitle}</div>
                  </td>
                  <td className="py-4 px-4 whitespace-nowrap">
                    <span
                      className={[
                        "inline-flex px-3 py-0.5 rounded-pill text-xs font-semibold border whitespace-nowrap",
                        row.risk_tone === "HIGH"
                          ? "bg-error-soft text-error border-error/40"
                          : row.risk_tone === "WARN"
                            ? "bg-secondary-80/35 text-secondary-20 border-gold/50"
                            : "bg-cream-soft text-on-cream border-hairline-cream",
                      ].join(" ")}
                    >
                      {row.risk_type_label}
                    </span>
                  </td>
                  <td className="py-4 px-4 text-xs text-on-cream-muted max-w-[240px]">{row.situation_summary}</td>
                  <td className="py-4 px-4 text-xs text-on-cream">{row.suggestion}</td>
                  <td className="py-4 px-5 text-right whitespace-nowrap">
                    {row.handled_status ? (
                      <span className="inline-flex px-3 py-1 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">
                        {row.handled_status}
                      </span>
                    ) : row.object_kind === "CLEARANCE_SKU" ? (
                      <button
                        type="button"
                        disabled={busyKey === `clr:${row.sku ?? row.object_id}`}
                        onClick={() => void handleClearancePropose(row.sku ?? row.object_id)}
                        className="px-4 py-1.5 rounded-pill bg-gold text-on-gold text-xs font-semibold cursor-pointer hover:bg-secondary-80 whitespace-nowrap"
                      >
                        {row.action_label}
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={busyKey === `ord:${row.object_id}`}
                        onClick={() =>
                          void handleOrderAction(
                            row.object_id,
                            row.object_kind === "WAREHOUSE_SLA" ? "escalate_3pl" : "verify_release",
                          )
                        }
                        className="px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap"
                      >
                        {row.action_label}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-lg bg-store-green text-on-store-green border border-hairline p-6 space-y-4">
        <div>
          <h2 className="font-display text-xl font-semibold">退货原因三分闭环（让每笔退货流向正确责任人）</h2>
          <p className="text-xs text-neutral-90/85 mt-0.5 font-mono tabular-nums">
            近 14 天共 {fulfillmentData.return_total_count} 笔退货已自动归因
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {fulfillmentData.return_buckets.map((bucket) => (
            <article key={bucket.category_key} className="rounded-card bg-forest-elevated border border-hairline p-5 flex flex-col justify-between gap-3.5">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-on-store-green">{bucket.title}</h3>
                  <span className="font-mono text-xs text-secondary-80 font-semibold tabular-nums whitespace-nowrap">{bucket.share_label}</span>
                </div>
                <p className="text-xs text-neutral-90/85 leading-relaxed">{bucket.sample_reason}</p>
              </div>
              <div>
                {bucket.routed_status ? (
                  <span className="inline-flex px-3 py-1.5 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">
                    {bucket.routed_status}
                  </span>
                ) : (
                  <button
                    type="button"
                    disabled={busyKey === `ret:${bucket.category_key}`}
                    onClick={() => void handleReturnRoute(bucket)}
                    className="min-h-[38px] px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap"
                  >
                    {bucket.action_label}
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      </section>

      <SupplyDefensePanel onNotice={onNotice} />
    </div>
  );
}
