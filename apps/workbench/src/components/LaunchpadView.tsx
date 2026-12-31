"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { formatPlainActionError } from "@/lib/plainError";
import type {
  LaunchpadCompleteResponse,
  LaunchpadMode,
  LaunchpadRunE2EResponse,
  LaunchpadStatePayload,
  OnboardingActivationPlan,
} from "@/lib/types";
import { CsvColdStartCard } from "./CsvColdStartCard";
import { OperatorSwitcher } from "./OperatorSwitcher";
import { SmartOnboardingCard } from "./SmartOnboardingCard";
import { E2EReplayDrawer } from "./StateFeedbackCards";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

interface LaunchpadViewProps {
  initialState: LaunchpadStatePayload;
  initialOnboardingPlan?: OnboardingActivationPlan | null;
}

export function LaunchpadView({
  initialState,
  initialOnboardingPlan,
}: LaunchpadViewProps) {
  const { activeStoreId, storeHeaders, refreshStores, sessionRevision } = useWorkbenchState();
  const [state, setState] = useState<LaunchpadStatePayload>(initialState);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [notice, setNotice] = useState<{
    tone: "success" | "error" | "info";
    text: string;
  } | null>(null);

  const loadState = useCallback(async () => {
    try {
      const res = await fetch("/api/v2/launchpad/state", {
        cache: "no-store",
        headers: storeHeaders,
      });
      if (!res.ok) {
        return;
      }
      const payload = (await res.json()) as LaunchpadStatePayload;
      setState(payload);
    } catch {
      // 保留当前状态
    }
  }, [storeHeaders]);

  useEffect(() => {
    void loadState();
  }, [activeStoreId, sessionRevision, loadState]);

  const handleModeSwitch = async (mode: LaunchpadMode) => {
    setBusyKey(`mode:${mode}`);
    setNotice(null);
    try {
      const res = await fetch("/api/v2/launchpad/mode", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ mode }),
      });
      const payload = (await res.json()) as LaunchpadStatePayload & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "模式切换失败。", "config");
        setNotice({ tone: "error", text: plain.detail });
        return;
      }
      setState(payload);
      setNotice({
        tone: "info",
        text:
          mode === "migration"
            ? "已切换为「老站迁移到 Shopify（含 301 跳转）」模式。"
            : "已切换为「从零开新站」模式。",
      });
    } catch {
      setNotice({ tone: "error", text: "网络异常，请稍后重试。" });
    } finally {
      setBusyKey(null);
    }
  };

  const handleRunStep5 = async () => {
    setBusyKey("step5");
    setNotice(null);
    try {
      const res = await fetch("/api/v2/launchpad/run-step5-e2e", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({}),
      });
      const payload = (await res.json()) as LaunchpadRunE2EResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "模拟下单压测失败。", "submit");
        setNotice({ tone: "error", text: plain.detail });
        return;
      }
      setState(payload.state);
      setDrawerOpen(true);
      setNotice({ tone: "success", text: payload.result.summary });
    } catch {
      setNotice({ tone: "error", text: "网络异常，压测请求未完成。" });
    } finally {
      setBusyKey(null);
    }
  };

  const handleComplete = async () => {
    setBusyKey("complete");
    setNotice(null);
    try {
      const res = await fetch("/api/v2/launchpad/complete", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({}),
      });
      const payload = (await res.json()) as LaunchpadCompleteResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "暂不可开站，请检查权限与前置步骤。", "config");
        setNotice({ tone: "error", text: plain.detail });
        return;
      }
      setState(payload.state);
      await refreshStores();
      setNotice({ tone: "success", text: payload.message });
    } catch {
      setNotice({ tone: "error", text: "网络异常，无法完成移交。" });
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="min-h-screen bg-cream text-on-cream">
      {/* 独立全屏顶部条（无侧栏干扰） */}
      <header className="sticky top-0 z-20 bg-cream border-b border-hairline-cream px-4 md:px-8 py-4">
        <div className="max-w-[1320px] mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href="/cockpit"
              className="inline-flex items-center gap-1.5 min-h-[38px] px-4 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream hover:border-store-green whitespace-nowrap"
            >
              <StitchIcon name="arrowLeft" size={14} />
              <span>返回运营台</span>
            </Link>
            <div className="flex items-center gap-2">
              <h1 className="font-display text-xl md:text-2xl font-semibold text-on-cream">
                新建独立站向导 · {state.context.display_name}
              </h1>
              <span
                className={[
                  "px-3 py-0.5 rounded-pill text-xs font-semibold whitespace-nowrap",
                  state.store_status === "ACTIVE"
                    ? "bg-primary-20 text-primary-80"
                    : "bg-gold text-on-gold",
                ].join(" ")}
              >
                {state.store_status_label}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div
              role="group"
              aria-label="开站模式切换"
              className="inline-flex flex-wrap items-center gap-1 p-1 rounded-pill bg-cream-soft border border-hairline-cream"
            >
              <button
                type="button"
                disabled={busyKey !== null}
                onClick={() => void handleModeSwitch("new_store")}
                className={[
                  "px-3.5 py-1.5 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap",
                  state.mode === "new_store"
                    ? "bg-store-green text-on-store-green"
                    : "text-on-cream-muted hover:text-on-cream",
                ].join(" ")}
              >
                从零开新站
              </button>
              <button
                type="button"
                disabled={busyKey !== null}
                onClick={() => void handleModeSwitch("migration")}
                className={[
                  "px-3.5 py-1.5 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap",
                  state.mode === "migration"
                    ? "bg-store-green text-on-store-green"
                    : "text-on-cream-muted hover:text-on-cream",
                ].join(" ")}
              >
                老站迁移到 Shopify（含 301 跳转）
              </button>
            </div>
            <OperatorSwitcher />
          </div>
        </div>
      </header>

      <main className="max-w-[1320px] mx-auto px-4 md:px-8 py-6 space-y-6">
        {/* 深林绿 6 步进度条 */}
        <section className="rounded-lg bg-store-green text-on-store-green border border-hairline p-5 space-y-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-semibold">全流程安全开站检查</span>
            <span className="font-mono text-xs text-secondary-80 font-semibold tabular-nums">
              已完成 {state.completed_steps} / {state.total_steps} 步
            </span>
          </div>
          <ol className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2.5 list-none p-0 m-0">
            {state.steps.map((step) => (
              <li
                key={step.step_number}
                className={[
                  "rounded-card px-3.5 py-2.5 border text-xs space-y-1",
                  step.status === "DONE"
                    ? "bg-primary-20 border-primary-40 text-primary-80"
                    : step.status === "ACTIVE"
                      ? "bg-forest-elevated border-gold text-on-store-green"
                      : "bg-neutral-10 border-hairline text-neutral-70",
                ].join(" ")}
              >
                <div className="font-semibold">
                  {step.step_number}. {step.title}
                </div>
                <div className="text-[11px] opacity-90">{step.status_label}</div>
              </li>
            ))}
          </ol>
        </section>

        {notice ? (
          <div
            role="status"
            className={[
              "rounded-card px-5 py-3.5 border flex items-center justify-between gap-3 text-xs font-semibold",
              notice.tone === "success"
                ? "bg-store-green text-on-store-green border-primary-40"
                : notice.tone === "error"
                  ? "bg-error-soft text-error border-error"
                  : "bg-cream-soft text-on-cream border-gold",
            ].join(" ")}
          >
            <span className="flex items-center gap-2">
              <StitchIcon name={notice.tone === "error" ? "alert" : "check"} size={14} />
              <span>{notice.text}</span>
            </span>
            {state.step5_e2e_result ? (
              <button
                type="button"
                onClick={() => setDrawerOpen(true)}
                className="underline text-secondary-80 cursor-pointer whitespace-nowrap"
              >
                查看压测报告
              </button>
            ) : null}
          </div>
        ) : null}

        {/* 离线导出表格冷启动体检（默认折叠，零授权先体验） */}
        <CsvColdStartCard onStatusNotice={setNotice} />

        {/* 第 1 步：3 问智能画像启用器 */}
        <SmartOnboardingCard
          initialPlan={initialOnboardingPlan}
          onApplied={(result) =>
            setNotice({ tone: "success", text: result.message })
          }
        />

        {/* 左 8 / 右 4 向导主布局 */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* 左侧：第 4 步核心商品上架与渠道预检 */}
          <section className="lg:col-span-8 rounded-lg bg-cream-soft border border-hairline-cream p-6 space-y-4">
            <div className="space-y-1">
              <h2 className="font-display text-2xl font-semibold text-on-cream">
                第 4 步 · 首批核心商品上架与渠道预检
              </h2>
              <p className="text-xs text-on-cream-muted">
                完成至少 10 个核心商品的合规检查与草稿建档，通过后运行第 5 步「模拟下单压测」。
              </p>
            </div>

            <div className="space-y-3">
              {state.step4_checklist.map((item) => (
                <article
                  key={item.item_id}
                  className="rounded-card bg-cream border border-hairline-cream p-4 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="flex items-start gap-3 min-w-0 flex-1">
                    <span
                      className={[
                        "inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full mt-0.5",
                        item.status === "PASS"
                          ? "bg-primary text-on-primary"
                          : "bg-gold text-on-gold",
                      ].join(" ")}
                    >
                      <StitchIcon name={item.status === "PASS" ? "check" : "alert"} size={13} />
                    </span>
                    <div className="space-y-0.5 min-w-0">
                      <div className="text-sm font-semibold text-on-cream">{item.title}</div>
                      <div className="text-xs text-on-cream-muted">{item.detail}</div>
                    </div>
                  </div>
                  <span
                    className={[
                      "px-3 py-1 rounded-pill text-xs font-semibold whitespace-nowrap",
                      item.status === "PASS"
                        ? "bg-primary-20 text-primary-80"
                        : "bg-secondary-80/35 text-secondary-20 border border-gold/50",
                    ].join(" ")}
                  >
                    {item.action_label ?? item.status_label}
                  </span>
                </article>
              ))}
            </div>

            {state.mode === "migration" ? (
              <div className="rounded-card bg-store-green text-on-store-green border border-primary-40 p-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 text-xs">
                  <StitchIcon name="sync" size={15} className="text-primary-80 shrink-0" />
                  <span>{state.redirect_check_summary}</span>
                </div>
                <span className="px-3 py-0.5 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">
                  {state.redirect_all_valid ? "全部有效" : "需修复"}
                </span>
              </div>
            ) : null}

            {/* 压测结果反馈卡 */}
            {state.step5_e2e_result ? (
              <div className="rounded-card bg-cream border border-primary p-4 flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-0.5">
                  <div className="text-sm font-semibold text-primary flex items-center gap-1.5">
                    <StitchIcon name="check" size={15} />
                    <span>第 5 步模拟下单压测已通过（{state.step5_e2e_result.ran_at}）</span>
                  </div>
                  <div className="text-xs text-on-cream-muted">
                    {state.step5_e2e_result.summary}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setDrawerOpen(true)}
                  className="px-4 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer whitespace-nowrap"
                >
                  查看详情
                </button>
              </div>
            ) : null}
          </section>

          {/* 右侧：前 3 步硬性安全体检卡 */}
          <aside className="lg:col-span-4 rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold text-on-cream">开站前硬性安全体检</h2>
              <span className="px-2.5 py-0.5 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">
                前 3 步已通过
              </span>
            </div>
            <div className="space-y-3">
              {state.safety_checks.map((chk) => (
                <article
                  key={chk.item_id}
                  className="rounded-card bg-cream border border-hairline-cream p-4 space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-on-cream">{chk.title}</span>
                    <span className="text-xs font-semibold text-primary whitespace-nowrap">
                      {chk.status_label}
                    </span>
                  </div>
                  <p className="text-xs text-on-cream-muted leading-relaxed">{chk.detail}</p>
                </article>
              ))}
            </div>
            <p className="text-xs text-on-cream-muted leading-relaxed pt-1 border-t border-hairline-cream">
              全部 6 步验收通过后，一键切换为正式营业态并自动开启 24 项日常巡检。
            </p>
          </aside>
        </div>

        {/* 底部动作条 */}
        <footer className="rounded-lg bg-cream-soft border border-hairline-cream px-6 py-4 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() =>
              setNotice({
                tone: "info",
                text: "当前向导进度已保存，随时可从运营台左上角切换站点继续。",
              })
            }
            className="min-h-[44px] px-5 py-2 rounded-pill bg-cream border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer hover:border-store-green whitespace-nowrap"
          >
            保存进度稍后继续
          </button>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={busyKey === "step5"}
              onClick={() => void handleRunStep5()}
              data-testid="run-step5-e2e-button"
              className="min-h-[46px] px-5 py-2 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs font-semibold cursor-pointer hover:bg-forest-elevated whitespace-nowrap"
            >
              {busyKey === "step5" ? "正在压测..." : "运行第 5 步模拟下单压测"}
            </button>

            <button
              type="button"
              disabled={busyKey === "complete"}
              onClick={() => void handleComplete()}
              data-testid="complete-launchpad-button"
              className={[
                "min-h-[46px] px-6 py-2 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap",
                state.step6_unlocked
                  ? "bg-primary text-on-primary hover:bg-primary-30"
                  : "bg-cream border border-hairline-cream text-on-cream-muted hover:border-error hover:text-error",
              ].join(" ")}
            >
              {state.store_status === "ACTIVE" && state.step6_unlocked
                ? "已正式开站移交"
                : state.step6_unlocked
                  ? "正式开站移交"
                  : "正式开站移交（待完成压测）"}
            </button>
          </div>
        </footer>
      </main>

      <E2EReplayDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title="第 5 步模拟下单压测报告"
        subtitle={`${state.context.display_name} · 加购、折扣、赠品与跳转校验`}
        badgeText={state.step5_e2e_result?.passed ? "压测全部通过" : "待压测"}
        steps={state.step5_e2e_result?.steps ?? []}
      />
    </div>
  );
}
