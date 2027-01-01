"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { formatPlainActionError } from "@/lib/plainError";
import type {
  AdActionProposalResponse,
  AdGroupProfitRow,
  GrowthOverviewPayload,
  ReviewThemeCluster,
  VocRewriteProposalResponse,
} from "@/lib/types";
import { CommercialLeakagePanel } from "./CommercialLeakagePanel";
import { RetentionSubPanel } from "./RetentionSubPanel";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

type GrowthTab = "ads" | "reviews" | "funnel" | "retention";

interface GrowthNotice {
  tone: "success" | "error";
  title: string;
  detail: string;
}

interface GrowthViewProps {
  initialData: GrowthOverviewPayload;
}

function verdictPillStyle(tone: AdGroupProfitRow["verdict_tone"]): string {
  switch (tone) {
    case "LOSS":
      return "bg-error-soft text-error border-error/40";
    case "WATCH":
      return "bg-secondary-80/35 text-secondary-20 border-gold/50";
    case "PROFIT":
      return "bg-primary-20 text-primary-80 border-primary-40";
  }
}

export function GrowthView({ initialData }: GrowthViewProps) {
  const {
    marketFilter,
    setPendingCounts,
    activeStoreId,
    storeHeaders,
    currentOperator,
    sessionRevision,
  } = useWorkbenchState();
  const [data, setData] = useState<GrowthOverviewPayload>(initialData);
  const [activeTab, setActiveTab] = useState<GrowthTab>("ads");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<GrowthNotice | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/v2/growth/overview", { cache: "no-store", headers: storeHeaders })
      .then((res) => (res.ok ? res.json() : null))
      .then((payload: GrowthOverviewPayload | null) => {
        if (!active || !payload) {
          return;
        }
        setData(payload);
        setPendingCounts(payload.pending_count, payload.pending_l2_count);
      })
      .catch(() => {
        // 保持当前展示数据
      });
    return () => {
      active = false;
    };
  }, [activeStoreId, sessionRevision, storeHeaders, setPendingCounts]);

  const visibleAdGroups = useMemo(() => {
    if (marketFilter === "ALL") {
      return data.ad_groups;
    }
    return data.ad_groups.filter((item) => item.market === marketFilter);
  }, [data.ad_groups, marketFilter]);

  const handleAdAction = async (group: AdGroupProfitRow) => {
    setBusyKey(group.ad_group_id);
    setNotice(null);
    try {
      const res = await fetch("/api/v2/growth/proposals/ad-action", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({
          ad_group_id: group.ad_group_id,
          action: group.recommended_action,
          actor_id: currentOperator.operator_id,
        }),
      });
      const payload = (await res.json()) as AdActionProposalResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "请稍后重试。", "submit");
        setNotice({
          tone: "error",
          title: plain.title,
          detail: plain.detail,
        });
        return;
      }
      setData(payload.growth);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      setNotice({
        tone: "success",
        title: `已提交「${group.action_button_label}」申请：${group.name}`,
        detail: "已加入左侧「待我确认」，确认后立即执行并支持 7 天内撤回。",
      });
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法提交广告调整申请。",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleVocRewrite = async (cluster: ReviewThemeCluster) => {
    setBusyKey(cluster.cluster_id);
    setNotice(null);
    try {
      const res = await fetch("/api/v2/growth/proposals/voc-rewrite", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({
          cluster_id: cluster.cluster_id,
          actor_id: currentOperator.operator_id,
        }),
      });
      const payload = (await res.json()) as VocRewriteProposalResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "请稍后重试。", "submit");
        setNotice({
          tone: "error",
          title: plain.title,
          detail: plain.detail,
        });
        return;
      }
      setData(payload.growth);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      setNotice({
        tone: "success",
        title: `已为「${cluster.title}」生成详情页改稿`,
        detail: "已送入「待我确认」，左侧角标已实时更新。",
      });
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法生成详情页改稿。",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const showAdsSection = activeTab === "ads" || activeTab === "funnel" || activeTab === "reviews";

  return (
    <div className="space-y-5">
      {/* 顶部标题区 */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
            广告与评价
          </h1>
          <p className="text-sm text-on-cream-muted">
            {data.context.display_name} · 按真实利润管广告预算，把高频差评直接变成详情页改稿
          </p>
        </div>

        <Link
          href="/approvals"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold hover:bg-forest-elevated transition-colors motion-fast whitespace-nowrap"
        >
          <span>前往待我确认</span>
          <span className="font-mono tabular-nums text-secondary-80">
            ({data.pending_count})
          </span>
          <StitchIcon name="arrowRight" size={13} />
        </Link>
      </header>

      {/* 3 单行胶囊 Tabs */}
      <div
        role="tablist"
        aria-label="广告与评价视图"
        className="flex flex-wrap items-center gap-2"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "ads"}
          onClick={() => setActiveTab("ads")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "ads"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          广告止损与调价
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "reviews"}
          onClick={() => setActiveTab("reviews")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "reviews"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          差评转详情页改稿
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "funnel"}
          onClick={() => setActiveTab("funnel")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "funnel"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          转化下滑排查
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "retention"}
          onClick={() => setActiveTab("retention")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "retention"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          复购、订阅与邮件流
        </button>
      </div>

      {activeTab === "retention" ? (
        <RetentionSubPanel />
      ) : (
        <>

      {/* 4 等高 KPI 卡 */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">整体广告回报</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">
            {data.kpis.blended_roas_display}
          </div>
          <div className="text-xs text-primary font-medium">高于 3.20x 健康参考线</div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">低效广告组回报</div>
          <div className="font-mono text-3xl font-semibold text-error tabular-nums self-center">
            {data.kpis.weak_group_roas_display}
          </div>
          <div className="text-xs text-on-cream-muted">扣除成本与运费后处于边缘</div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">本月可省无效花费</div>
          <div className="font-mono text-3xl font-semibold text-primary tabular-nums self-center">
            {data.kpis.monthly_savings_display}
          </div>
          <div className="text-xs text-on-cream-muted">暂停或降额亏损词组即可挽回</div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">近 14 天待处理差评</div>
          <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">
            {data.kpis.pending_reviews_display}
          </div>
          <div className="text-xs text-on-cream-muted">已归纳出 2 类最值得改稿的问题</div>
        </article>
      </section>

      {/* 结果通知条 */}
      {notice ? (
        <div
          role="status"
          className={[
            "rounded-card px-5 py-3.5 border flex items-center justify-between gap-3",
            notice.tone === "success"
              ? "bg-store-green text-on-store-green border-primary-40"
              : "bg-error-soft text-error border-error",
          ].join(" ")}
        >
          <div className="space-y-0.5 min-w-0">
            <div className="text-sm font-semibold flex items-center gap-2">
              <StitchIcon name={notice.tone === "error" ? "alert" : "check"} size={15} />
              <span>{notice.title}</span>
            </div>
            <div className="text-xs opacity-90">{notice.detail}</div>
          </div>
          <button
            type="button"
            onClick={() => setNotice(null)}
            aria-label="关闭通知"
            className="p-1.5 rounded-pill border border-current/25 cursor-pointer"
          >
            <StitchIcon name="close" size={14} />
          </button>
        </div>
      ) : null}

      {/* 全宽 5 列表格：高消耗广告组真实利润排查 */}
      {showAdsSection ? (
        <section
          className={[
            "rounded-lg bg-cream border overflow-hidden",
            activeTab === "ads" ? "border-store-green" : "border-hairline-cream",
          ].join(" ")}
        >
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2
                id="ad-groups-heading"
                className="font-display text-xl font-semibold text-on-cream"
              >
                高消耗广告组真实利润排查
              </h2>
              <p className="text-xs text-on-cream-muted mt-0.5">
                按扣除货值、运费与平台手续费后的真实利润判断，避免被表面成交额误导
              </p>
            </div>
            <span className="font-mono text-xs text-on-cream-muted tabular-nums whitespace-nowrap">
              共 {visibleAdGroups.length} 组
            </span>
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-labelledby="ad-groups-heading"
            className="overflow-x-auto workbench-scroll"
          >
            <table className="w-full text-left border-collapse min-w-[700px]">
              <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                <tr>
                  <th className="py-3 px-5 font-semibold">广告组名称</th>
                  <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">
                    近 7 天花费
                  </th>
                  <th className="py-3 px-4 font-semibold whitespace-nowrap">真实净利判断</th>
                  <th className="py-3 px-4 font-semibold whitespace-nowrap">建议动作</th>
                  <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream text-sm">
                {visibleAdGroups.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-xs text-on-cream-muted">
                      当前市场暂无广告组数据。
                    </td>
                  </tr>
                ) : (
                  visibleAdGroups.map((group) => (
                    <tr
                      key={group.ad_group_id}
                      className="hover:bg-cream-soft/60 transition-colors motion-fast"
                    >
                      <td className="py-4 px-5">
                        <div className="font-semibold text-on-cream">{group.name}</div>
                        <div className="text-xs text-on-cream-muted mt-0.5 font-mono tabular-nums">
                          {group.channel} · 真实回报 {group.real_roas.toFixed(2)}x
                        </div>
                      </td>
                      <td className="py-4 px-4 text-right font-mono font-semibold text-on-cream tabular-nums whitespace-nowrap">
                        {group.spend_7d_display}
                      </td>
                      <td className="py-4 px-4 whitespace-nowrap">
                        <span
                          className={[
                            "inline-flex px-3 py-0.5 rounded-pill border text-xs font-semibold whitespace-nowrap",
                            verdictPillStyle(group.verdict_tone),
                          ].join(" ")}
                        >
                          {group.profit_verdict}
                        </span>
                      </td>
                      <td className="py-4 px-4 text-xs text-on-cream font-medium whitespace-nowrap">
                        {group.recommended_label}
                      </td>
                      <td className="py-4 px-5 text-right whitespace-nowrap">
                        {group.pending_proposal_id ? (
                          <Link
                            href={`/approvals?proposal=${encodeURIComponent(group.pending_proposal_id)}`}
                            className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-pill bg-store-green text-on-store-green text-xs font-semibold hover:bg-forest-elevated whitespace-nowrap"
                          >
                            <span>已送审</span>
                            <StitchIcon name="arrowRight" size={12} />
                          </Link>
                        ) : (
                          <button
                            type="button"
                            disabled={busyKey === group.ad_group_id}
                            onClick={() => void handleAdAction(group)}
                            className={[
                              "px-3.5 py-1.5 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted",
                              group.recommended_action === "pause"
                                ? "bg-error text-on-error hover:bg-error/90"
                                : group.recommended_action === "reduce"
                                  ? "bg-gold text-on-gold hover:bg-secondary-80"
                                  : "bg-primary text-on-primary hover:bg-primary-30",
                            ].join(" ")}
                          >
                            {busyKey === group.ad_group_id
                              ? "提交中..."
                              : group.action_button_label}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Wave 10：私密折扣码泄露拦截 + 达人合作真实盈亏 */}
      {activeTab === "ads" ? <CommercialLeakagePanel onNotice={setNotice} /> : null}

      {/* 均衡底部 2 列：深林绿 5 步转化定位 + 2 类差评改稿卡 */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-stretch">
        {/* 左侧：核心主品转化下滑定位（深林绿 5 步卡） */}
        <section
          className={[
            "xl:col-span-6 rounded-lg bg-store-green text-on-store-green border p-6 flex flex-col justify-between gap-4",
            activeTab === "funnel" ? "border-gold" : "border-hairline",
          ].join(" ")}
        >
          <div className="space-y-1">
            <h2 className="font-display text-xl font-semibold">核心主品转化下滑定位</h2>
            <p className="text-xs text-neutral-90/80">
              从曝光到付款的 5 步留存排查，红标处为本周掉量最大环节
            </p>
          </div>

          <ol className="space-y-3 list-none p-0 m-0">
            {data.conversion_steps.map((step) => (
              <li
                key={step.step_key}
                className={[
                  "rounded-card p-3.5 border space-y-2",
                  step.is_bottleneck
                    ? "bg-neutral-10 border-gold"
                    : "bg-forest-elevated border-hairline",
                ].join(" ")}
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-on-store-green">{step.step_label}</span>
                  <div className="flex items-center gap-2 font-mono tabular-nums whitespace-nowrap">
                    <span className="text-neutral-90">{step.rate_pct}%</span>
                    <span
                      className={
                        step.is_bottleneck ? "text-secondary-80 font-semibold" : "text-primary-80"
                      }
                    >
                      {step.delta_label}
                    </span>
                  </div>
                </div>

                <div className="h-2 rounded-pill bg-neutral-10 overflow-hidden">
                  <div
                    className={[
                      "h-full rounded-pill",
                      step.is_bottleneck ? "bg-gold" : "bg-primary-80",
                    ].join(" ")}
                    style={{ width: `${step.rate_pct}%` }}
                  />
                </div>

                <p className="text-xs text-neutral-90/85 leading-relaxed">{step.note}</p>
              </li>
            ))}
          </ol>
        </section>

        {/* 右侧：值得立刻改详情页的 2 类差评 */}
        <section
          className={[
            "xl:col-span-6 rounded-lg bg-cream-soft border p-6 flex flex-col gap-4",
            activeTab === "reviews" ? "border-store-green" : "border-hairline-cream",
          ].join(" ")}
        >
          <div className="space-y-1">
            <h2 className="font-display text-xl font-semibold text-on-cream">
              值得立刻改详情页的 2 类差评
            </h2>
            <p className="text-xs text-on-cream-muted">
              依据近 14 天真实买家反馈提炼，一键生成详情页改稿并送审确认
            </p>
          </div>

          <div className="flex-1 flex flex-col gap-4 justify-between">
            {data.review_clusters.map((cluster) => (
              <article
                key={cluster.cluster_id}
                className="rounded-card bg-cream border border-hairline-cream p-5 flex flex-col justify-between gap-3.5"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-pill bg-secondary-80/35 text-secondary-20 border border-gold/40 font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
                      <StitchIcon name="message" size={12} />
                      <span>{cluster.window_label}</span>
                    </span>
                    <span className="font-mono text-xs text-on-cream-muted tabular-nums whitespace-nowrap">
                      {cluster.sku}
                    </span>
                  </div>

                  <h3 className="font-display text-lg font-semibold text-on-cream leading-snug">
                    {cluster.title}
                  </h3>

                  <blockquote className="text-xs text-on-cream-muted bg-cream-soft rounded-card p-3 border border-hairline-cream m-0 leading-relaxed">
                    {cluster.sample_quote}
                  </blockquote>

                  <p className="text-xs text-on-cream leading-relaxed">
                    <strong className="text-primary">建议改法：</strong>
                    {cluster.rewrite_suggestion}
                  </p>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-hairline-cream">
                  <span className="font-mono text-xs text-primary font-semibold tabular-nums whitespace-nowrap">
                    预估每月挽回 ${cluster.estimated_gain_usd.toLocaleString("en-US")}
                  </span>

                  {cluster.pending_proposal_id ? (
                    <Link
                      href={`/approvals?proposal=${encodeURIComponent(cluster.pending_proposal_id)}`}
                      className="inline-flex items-center gap-1 px-4 py-1.5 rounded-pill bg-store-green text-on-store-green text-xs font-semibold hover:bg-forest-elevated whitespace-nowrap"
                    >
                      <span>已生成改稿</span>
                      <StitchIcon name="arrowRight" size={12} />
                    </Link>
                  ) : (
                    <button
                      type="button"
                      disabled={busyKey === cluster.cluster_id}
                      onClick={() => void handleVocRewrite(cluster)}
                      className="px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                    >
                      {busyKey === cluster.cluster_id ? "生成中..." : "一键生成改稿"}
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
        </>
      )}
    </div>
  );
}
