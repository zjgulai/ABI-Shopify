"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import type {
  RetentionActionRequest,
  RetentionActionResponse,
  RetentionOverviewPayload,
} from "@/lib/types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

export function RetentionSubPanel() {
  const { activeStoreId, storeHeaders, setPendingCounts } = useWorkbenchState();
  const [data, setData] = useState<RetentionOverviewPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/v2/retention/overview", {
        cache: "no-store",
        headers: storeHeaders,
      });
      if (!res.ok) {
        return;
      }
      const payload = (await res.json()) as RetentionOverviewPayload;
      setData(payload);
    } finally {
      setLoading(false);
    }
  }, [storeHeaders]);

  useEffect(() => {
    void loadData();
  }, [activeStoreId, loadData]);

  const handleAction = async (
    actionType: RetentionActionRequest["action_type"],
    targetId: string,
  ) => {
    setBusyKey(targetId);
    setNotice(null);
    try {
      const res = await fetch("/api/v2/retention/actions", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ action_type: actionType, target_id: targetId }),
      });
      const payload = (await res.json()) as RetentionActionResponse & { detail?: string };
      if (!res.ok) {
        setNotice({ tone: "error", text: payload.detail ?? `发起失败（${res.status}）` });
        return;
      }
      if (payload.overview) {
        setData(payload.overview);
      } else {
        await loadData();
      }
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      setNotice({ tone: "success", text: payload.message });
    } catch {
      setNotice({ tone: "error", text: "网络异常，请稍后重试。" });
    } finally {
      setBusyKey(null);
    }
  };

  if (loading && !data) {
    return (
      <div className="rounded-lg bg-cream-soft border border-hairline-cream p-8 text-center text-xs text-on-cream-muted">
        正在加载复购、订阅与邮件流数据…
      </div>
    );
  }

  if (!data) {
    return null;
  }

  return (
    <div className="space-y-5">
      {/* 4 等高 LTV 指标卡 */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">老客复购贡献占比</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">
            {data.kpis.repeat_share_display}
          </div>
          <div className="text-xs text-primary font-medium">{data.kpis.repeat_delta_label}</div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">活跃耗材订阅会员</div>
          <div className="font-mono text-3xl font-semibold text-primary tabular-nums self-center">
            {data.kpis.active_subscribers_display}
          </div>
          <div className="text-xs text-on-cream-muted font-mono tabular-nums">
            {data.kpis.subscriber_revenue_display}
          </div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">邮件/短信自动流收入</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">
            {data.kpis.flow_revenue_display}
          </div>
          <div className="text-xs text-on-cream-muted">{data.kpis.flow_share_label}</div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">购物车增销提升客单价</div>
          <div className="font-mono text-3xl font-semibold text-primary tabular-nums self-center">
            {data.kpis.upsell_aov_display}
          </div>
          <div className="text-xs text-on-cream-muted">{data.kpis.upsell_attach_label}</div>
        </article>
      </section>

      {notice ? (
        <div
          role="status"
          className={[
            "rounded-card px-5 py-3.5 border flex items-center justify-between gap-3 text-xs font-semibold",
            notice.tone === "success"
              ? "bg-store-green text-on-store-green border-primary-40"
              : "bg-error-soft text-error border-error",
          ].join(" ")}
        >
          <span className="flex items-center gap-2">
            <StitchIcon name={notice.tone === "success" ? "check" : "alert"} size={14} />
            <span>{notice.text}</span>
          </span>
          <Link
            href="/approvals"
            className="underline text-secondary-80 whitespace-nowrap"
          >
            前往待我确认
          </Link>
        </div>
      ) : null}

      {/* 生命周期分层与耗材复购机会表 */}
      <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-xl font-semibold text-on-cream">
              生命周期分层与耗材复购机会
            </h2>
            <p className="text-xs text-on-cream-muted mt-0.5">
              依据用户购后使用周期自动触发，自动过滤已退订与停用客户
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">
            <StitchIcon name="check" size={12} />
            <span>智能分群运行中</span>
          </span>
        </div>

        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[660px] text-sm">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-3 px-5 font-semibold">人群与规模</th>
                <th className="py-3 px-4 font-semibold">当前需求阶段</th>
                <th className="py-3 px-4 font-semibold">预估增收 / 方案</th>
                <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream">
              {data.cohorts.map((cohort) => (
                <tr key={cohort.cohort_id} className="hover:bg-cream-soft/60 transition-colors motion-fast">
                  <td className="py-4 px-5">
                    <div className="font-semibold text-on-cream">{cohort.title}</div>
                    <div className="font-mono text-xs text-on-cream-muted tabular-nums mt-0.5">
                      {cohort.size_label}
                    </div>
                  </td>
                  <td className="py-4 px-4 text-xs text-on-cream-muted">{cohort.stage_label}</td>
                  <td className="py-4 px-4 text-xs font-semibold text-primary font-mono tabular-nums">
                    {cohort.opportunity_summary}
                  </td>
                  <td className="py-4 px-5 text-right whitespace-nowrap">
                    {cohort.pending_proposal_id ? (
                      <Link
                        href={`/approvals?proposal=${encodeURIComponent(cohort.pending_proposal_id)}`}
                        className="inline-flex items-center gap-1 px-4 py-1.5 rounded-pill bg-store-green text-on-store-green text-xs font-semibold whitespace-nowrap"
                      >
                        <span>已送审</span>
                        <StitchIcon name="arrowRight" size={12} />
                      </Link>
                    ) : (
                      <button
                        type="button"
                        disabled={busyKey === cohort.cohort_id}
                        onClick={() => void handleAction(cohort.action_type, cohort.cohort_id)}
                        className="min-h-[36px] px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                      >
                        {busyKey === cohort.cohort_id ? "提交中..." : cohort.action_label}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 3 张自动化私域流与加购增销健康度卡片 */}
      <section className="space-y-3">
        <h2 className="font-display text-xl font-semibold text-on-cream">
          自动化私域流与加购增销健康度
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {data.flows.map((flow) => (
            <article
              key={flow.flow_id}
              className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 flex flex-col justify-between gap-3.5"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="text-sm font-semibold text-on-cream leading-snug">
                    {flow.title}
                  </h3>
                  <span
                    className={[
                      "inline-flex px-2.5 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap shrink-0",
                      flow.status_tone === "GOOD"
                        ? "bg-primary-20 text-primary-80"
                        : "bg-gold text-on-gold",
                    ].join(" ")}
                  >
                    {flow.status_label}
                  </span>
                </div>
                <div className="font-mono text-xs font-semibold text-primary tabular-nums">
                  {flow.metrics_summary}
                </div>
                <p className="text-xs text-on-cream-muted leading-relaxed">{flow.hint_text}</p>
              </div>

              {flow.action_label ? (
                <div className="pt-2 border-t border-hairline-cream">
                  {flow.pending_proposal_id ? (
                    <Link
                      href={`/approvals?proposal=${encodeURIComponent(flow.pending_proposal_id)}`}
                      className="inline-flex items-center gap-1 px-4 py-1.5 rounded-pill bg-store-green text-on-store-green text-xs font-semibold whitespace-nowrap"
                    >
                      <span>已推送待确认</span>
                      <StitchIcon name="arrowRight" size={12} />
                    </Link>
                  ) : (
                    <button
                      type="button"
                      disabled={busyKey === flow.flow_id}
                      onClick={() => void handleAction("upsell_optimize", flow.flow_id)}
                      className="min-h-[38px] px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                    >
                      {busyKey === flow.flow_id ? "提交中..." : flow.action_label}
                    </button>
                  )}
                </div>
              ) : null}
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
