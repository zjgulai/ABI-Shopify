"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { formatPlainActionError } from "@/lib/plainError";
import type {
  FulfillmentOverviewPayload,
  ReverifyTickResponse,
  RoutineDryRunResponse,
  RoutineItem,
  RoutinesOverviewPayload,
  RoutineTier,
  RoutineToggleResponse,
} from "@/lib/types";
import {
  FulfillmentReturnsTab,
  type RoutinesNoticePayload,
} from "./FulfillmentReturnsTab";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

type RoutinesTab = "realtime" | "scheduled" | "tracking" | "fulfillment";
type ScheduleFilter = "ALL" | "DAILY" | "WEEKLY" | "MONTHLY";

interface RoutinesViewProps {
  initialRoutines: RoutinesOverviewPayload;
  initialFulfillment: FulfillmentOverviewPayload;
}

export function RoutinesView({
  initialRoutines,
  initialFulfillment,
}: RoutinesViewProps) {
  const { activeStoreId, storeHeaders, setPendingCounts, sessionRevision } = useWorkbenchState();
  const [routinesData, setRoutinesData] = useState<RoutinesOverviewPayload>(initialRoutines);
  const [fulfillmentData, setFulfillmentData] =
    useState<FulfillmentOverviewPayload>(initialFulfillment);
  const [activeTab, setActiveTab] = useState<RoutinesTab>("realtime");
  const [scheduleFilter, setScheduleFilter] = useState<ScheduleFilter>("ALL");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<RoutinesNoticePayload | null>(null);

  const reloadAll = useCallback(async () => {
    const [rRes, fRes] = await Promise.all([
      fetch("/api/v2/routines/overview", { cache: "no-store", headers: storeHeaders }),
      fetch("/api/v2/fulfillment/overview", { cache: "no-store", headers: storeHeaders }),
    ]);
    if (rRes.ok) {
      const rPayload = (await rRes.json()) as RoutinesOverviewPayload;
      setRoutinesData(rPayload);
      setPendingCounts(rPayload.pending_count, rPayload.pending_l2_count);
    }
    if (fRes.ok) {
      const fPayload = (await fRes.json()) as FulfillmentOverviewPayload;
      setFulfillmentData(fPayload);
    }
  }, [storeHeaders, setPendingCounts]);

  useEffect(() => {
    void reloadAll();
  }, [activeStoreId, sessionRevision, reloadAll]);

  const realtimeRoutines = useMemo(
    () => routinesData.routines.filter((item) => item.tier === "REALTIME"),
    [routinesData.routines],
  );

  const scheduledRoutines = useMemo(() => {
    const base = routinesData.routines.filter((item) => item.tier !== "REALTIME");
    if (scheduleFilter === "ALL") {
      return base;
    }
    return base.filter((item) => item.tier === (scheduleFilter as RoutineTier));
  }, [routinesData.routines, scheduleFilter]);

  const handleToggle = async (item: RoutineItem) => {
    setBusyKey(`toggle:${item.routine_id}`);
    setNotice(null);
    try {
      const res = await fetch(
        `/api/v2/routines/${encodeURIComponent(item.routine_id)}/toggle`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({ enabled: !item.enabled }),
        },
      );
      const payload = (await res.json()) as RoutineToggleResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "巡检开关切换失败，请稍后重试。", "config");
        setNotice({
          tone: "error",
          title: plain.title,
          detail: plain.detail,
        });
        return;
      }
      setRoutinesData(payload.overview);
      setNotice({
        tone: "info",
        title: `${payload.routine.title} 已${payload.routine.enabled ? "开启" : "暂停"}`,
        detail: "该设置仅作用于当前站点，不会影响其他国家店铺。",
      });
    } catch {
      setNotice({ tone: "error", title: "网络异常", detail: "请稍后再试。" });
    } finally {
      setBusyKey(null);
    }
  };

  const handleDryRun = async (item: RoutineItem) => {
    setBusyKey(`dry:${item.routine_id}`);
    setNotice(null);
    try {
      const res = await fetch(
        `/api/v2/routines/${encodeURIComponent(item.routine_id)}/dry-run`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({}),
        },
      );
      const payload = (await res.json()) as RoutineDryRunResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "试跑未完成，请稍后重试。", "submit");
        setNotice({
          tone: "error",
          title: plain.title,
          detail: plain.detail,
        });
        return;
      }
      setRoutinesData(payload.overview);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      setNotice({
        tone: payload.status === "BLOCKED_STALE_SOURCE" ? "error" : "success",
        title: payload.summary,
        detail: payload.detail,
        proposalId: payload.proposal_id,
      });
    } catch {
      setNotice({ tone: "error", title: "网络异常", detail: "试跑请求失败。" });
    } finally {
      setBusyKey(null);
    }
  };

  const handleReverifyTick = async () => {
    setBusyKey("reverify-tick");
    setNotice(null);
    try {
      const res = await fetch("/api/v2/routines/reverify/tick", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({}),
      });
      const payload = (await res.json()) as ReverifyTickResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "推进复查未完成，请稍后重试。", "reject");
        setNotice({
          tone: "error",
          title: plain.title,
          detail: plain.detail,
        });
        return;
      }
      setRoutinesData(payload.overview);
      setNotice({
        tone: "success",
        title: payload.summary,
        detail: payload.denominator_balanced ? "账目核对无误。" : "请复核问题账目。",
      });
    } catch {
      setNotice({ tone: "error", title: "网络异常", detail: "请稍后重试。" });
    } finally {
      setBusyKey(null);
    }
  };

  const scheduledTotal =
    routinesData.daily_count + routinesData.weekly_count + routinesData.monthly_count;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
            自动巡检
          </h1>
          <p className="text-sm text-on-cream-muted">
            {routinesData.context.display_name} · 按频率分级的全天候店铺巡检、效果跟踪与订单履约闭环
          </p>
        </div>
        <Link
          href="/approvals"
          className="inline-flex items-center gap-2 min-h-[40px] px-4 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold hover:bg-forest-elevated whitespace-nowrap"
        >
          <span>前往待我确认</span>
          <span className="font-mono tabular-nums text-secondary-80">
            ({routinesData.pending_count})
          </span>
          <StitchIcon name="arrowRight" size={13} />
        </Link>
      </header>

      {/* 4 个单行胶囊主 Tab */}
      <div role="tablist" aria-label="自动巡检模块" className="flex flex-wrap items-center gap-2">
        {(
          [
            { id: "realtime", label: `实时预警 (${routinesData.realtime_count})` },
            { id: "scheduled", label: `定时巡检 (${scheduledTotal})` },
            { id: "tracking", label: `上线后效果跟踪 (${routinesData.post_launch_count})` },
            { id: "fulfillment", label: "订单履约与退货" },
          ] as Array<{ id: RoutinesTab; label: string }>
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={[
              "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
              activeTab === tab.id
                ? "bg-store-green text-on-store-green border-store-green"
                : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
            ].join(" ")}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* 顶部 3 概览卡（前 3 Tab） */}
      {activeTab !== "fulfillment" ? (
        <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
            <div className="text-xs font-medium text-on-cream-muted">运行中巡检项</div>
            <div className="font-mono text-3xl font-semibold text-primary tabular-nums self-center">
              {routinesData.enabled_count} / {routinesData.total_count} 正常
            </div>
            <div className="text-xs text-on-cream-muted font-mono tabular-nums">
              实时 {routinesData.realtime_count} · 每日 {routinesData.daily_count} · 每周{" "}
              {routinesData.weekly_count} · 月度 {routinesData.monthly_count}
            </div>
          </article>

          <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
            <div className="text-xs font-medium text-on-cream-muted">今日已拦截风险</div>
            <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">
              {routinesData.intercepted_today_count} 项
            </div>
            <div className="text-xs text-on-cream-muted">已推送至待我确认</div>
          </article>

          <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
            <div className="text-xs font-medium text-on-cream-muted">上线后盯盘追踪</div>
            <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">
              {routinesData.post_launch_count} 项修改
            </div>
            <div className="text-xs text-on-cream-muted">达标自动结案，变差提醒撤回</div>
          </article>
        </section>
      ) : null}

      {notice ? (
        <div
          role="status"
          className={[
            "rounded-card px-5 py-3.5 border flex flex-wrap items-center justify-between gap-3",
            notice.tone === "success"
              ? "bg-store-green text-on-store-green border-primary-40"
              : notice.tone === "error"
                ? "bg-error-soft text-error border-error"
                : "bg-cream-soft text-on-cream border-gold",
          ].join(" ")}
        >
          <div className="space-y-0.5 min-w-0">
            <div className="text-sm font-semibold flex items-center gap-2">
              <StitchIcon name={notice.tone === "error" ? "alert" : "check"} size={15} />
              <span>{notice.title}</span>
            </div>
            <div className="text-xs opacity-90">{notice.detail}</div>
          </div>
          <div className="flex items-center gap-2">
            {notice.proposalId ? (
              <Link
                href={`/approvals?proposal=${encodeURIComponent(notice.proposalId)}`}
                className="px-3.5 py-1 rounded-pill bg-gold text-on-gold text-xs font-semibold whitespace-nowrap"
              >
                去确认
              </Link>
            ) : null}
            <button
              type="button"
              onClick={() => setNotice(null)}
              aria-label="关闭通知"
              className="p-1 rounded-pill border border-current/25 cursor-pointer"
            >
              <StitchIcon name="close" size={14} />
            </button>
          </div>
        </div>
      ) : null}

      {/* Tab 1: 实时预警 (4) */}
      {activeTab === "realtime" ? (
        <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream">
            <h2 className="font-display text-xl font-semibold text-on-cream">实时预警规则</h2>
            <p className="text-xs text-on-cream-muted mt-0.5">
              订单、改价或主题发生异常时毫秒级介入保护，不擅自删除商品
            </p>
          </div>
          <div className="divide-y divide-hairline-cream">
            {realtimeRoutines.map((item) => (
              <div
                key={item.routine_id}
                className="px-5 py-4 flex flex-wrap items-center justify-between gap-4 hover:bg-cream-soft/50 transition-colors motion-fast"
              >
                <div className="space-y-1 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-on-cream">{item.title}</span>
                    <span
                      className={[
                        "px-2.5 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap",
                        item.enabled
                          ? "bg-primary-20 text-primary-80"
                          : "bg-cream-soft text-on-cream-muted border border-hairline-cream",
                      ].join(" ")}
                    >
                      {item.enabled ? "运行中" : "已暂停"}
                    </span>
                  </div>
                  <div className="text-xs text-on-cream-muted">
                    触发时机：{item.trigger_desc} · 动作：{item.action_desc}
                  </div>
                  <div className="font-mono text-[11px] text-on-cream-muted tabular-nums">
                    最近运行：{item.last_run_label} · {item.last_result_label}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    disabled={busyKey === `toggle:${item.routine_id}`}
                    onClick={() => void handleToggle(item)}
                    className="min-h-[38px] px-4 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer hover:border-store-green whitespace-nowrap"
                  >
                    {item.enabled ? "暂停" : "开启"}
                  </button>
                  <button
                    type="button"
                    disabled={busyKey === `dry:${item.routine_id}`}
                    onClick={() => void handleDryRun(item)}
                    className="min-h-[38px] px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                  >
                    {busyKey === `dry:${item.routine_id}` ? "试跑中..." : "试跑一次"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Tab 2: 定时巡检 (20) */}
      {activeTab === "scheduled" ? (
        <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-xl font-semibold text-on-cream">定时巡检清单</h2>
              <p className="text-xs text-on-cream-muted mt-0.5">
                涵盖每日、每周与月度例行体检，开关与试跑按站点独立隔离
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  { id: "ALL", label: "全部" },
                  { id: "DAILY", label: `每日巡检 (${routinesData.daily_count})` },
                  { id: "WEEKLY", label: `每周复盘 (${routinesData.weekly_count})` },
                  { id: "MONTHLY", label: `月度核对 (${routinesData.monthly_count})` },
                ] as Array<{ id: ScheduleFilter; label: string }>
              ).map((flt) => (
                <button
                  key={flt.id}
                  type="button"
                  onClick={() => setScheduleFilter(flt.id)}
                  className={[
                    "px-3 py-1 rounded-pill text-xs font-semibold border cursor-pointer whitespace-nowrap",
                    scheduleFilter === flt.id
                      ? "bg-primary text-on-primary border-primary"
                      : "bg-cream text-on-cream-muted border-hairline-cream hover:border-store-green",
                  ].join(" ")}
                >
                  {flt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto workbench-scroll">
            <table className="w-full text-left border-collapse min-w-[680px] text-sm">
              <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                <tr>
                  <th className="py-3 px-5 font-semibold">巡检项</th>
                  <th className="py-3 px-4 font-semibold whitespace-nowrap">频率</th>
                  <th className="py-3 px-4 font-semibold">最近结果</th>
                  <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream">
                {scheduledRoutines.map((item) => (
                  <tr key={item.routine_id} className="hover:bg-cream-soft/50">
                    <td className="py-3.5 px-5">
                      <div className="font-semibold text-on-cream">{item.title}</div>
                      <div className="text-xs text-on-cream-muted mt-0.5">
                        {item.trigger_desc} · {item.action_desc}
                      </div>
                    </td>
                    <td className="py-3.5 px-4 whitespace-nowrap">
                      <span className="px-2.5 py-0.5 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold">
                        {item.tier_label}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-xs text-on-cream-muted font-mono tabular-nums">
                      <div>{item.last_run_label}</div>
                      <div className="text-on-cream mt-0.5 font-sans">{item.last_result_label}</div>
                    </td>
                    <td className="py-3.5 px-5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          disabled={busyKey === `toggle:${item.routine_id}`}
                          onClick={() => void handleToggle(item)}
                          className={[
                            "px-3.5 py-1.5 rounded-pill text-xs font-semibold border cursor-pointer whitespace-nowrap",
                            item.enabled
                              ? "bg-primary-20 text-primary-80 border-primary-40"
                              : "bg-cream-soft text-on-cream-muted border-hairline-cream",
                          ].join(" ")}
                        >
                          {item.enabled ? "已开启" : "已暂停"}
                        </button>
                        <button
                          type="button"
                          disabled={busyKey === `dry:${item.routine_id}`}
                          onClick={() => void handleDryRun(item)}
                          className="px-3.5 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap"
                        >
                          {busyKey === `dry:${item.routine_id}` ? "试跑中..." : "试跑一次"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Tab 3: 上线后效果跟踪 (7) */}
      {activeTab === "tracking" ? (
        <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-xl font-semibold text-on-cream">上线后效果跟踪</h2>
              <p className="text-xs text-on-cream-muted mt-0.5">
                每次修改上线后自动盯盘，达标结案、变差提醒撤回
              </p>
            </div>
            <button
              type="button"
              disabled={busyKey === "reverify-tick"}
              onClick={() => void handleReverifyTick()}
              className="inline-flex items-center gap-1.5 min-h-[40px] px-5 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
            >
              <StitchIcon name="sync" size={14} />
              <span>{busyKey === "reverify-tick" ? "复查中..." : "推进到期复查"}</span>
            </button>
          </div>
          <div className="divide-y divide-hairline-cream">
            {routinesData.post_launch_items.map((item) => (
              <div
                key={item.track_id}
                className="px-5 py-4 flex flex-wrap items-center justify-between gap-3 hover:bg-cream-soft/50"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-on-cream">{item.title}</span>
                    <span className="font-mono text-xs text-on-cream-muted tabular-nums">
                      {item.sku_code}
                    </span>
                  </div>
                  <div className="text-xs text-on-cream-muted">
                    {item.day_label} · {item.metric_summary}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {item.due_now ? (
                    <span className="px-2.5 py-0.5 rounded-pill bg-gold text-on-gold text-[11px] font-semibold whitespace-nowrap">
                      已到期可复查
                    </span>
                  ) : null}
                  <span
                    className={[
                      "px-3 py-1 rounded-pill text-xs font-semibold whitespace-nowrap",
                      item.status === "VERIFIED_DONE" || item.status === "TARGET_MET"
                        ? "bg-primary-20 text-primary-80"
                        : item.status === "ROLLBACK_SUGGESTED"
                          ? "bg-error text-on-error"
                          : "bg-cream-soft border border-hairline-cream text-on-cream-muted",
                    ].join(" ")}
                  >
                    {item.status_label}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Tab 4: 订单履约与退货（Screen 15 + 供应链与拒付防线） */}
      {activeTab === "fulfillment" ? (
        <FulfillmentReturnsTab
          fulfillmentData={fulfillmentData}
          onFulfillmentChange={setFulfillmentData}
          onReloadAll={reloadAll}
          onNotice={setNotice}
        />
      ) : null}
    </div>
  );
}
