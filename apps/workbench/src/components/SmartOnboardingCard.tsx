"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatPlainActionError } from "@/lib/plainError";
import type {
  AutonomyPreference,
  BusinessModel,
  OnboardingActivationPlan,
  OnboardingApplyResponse,
  StoreStage,
} from "@/lib/types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

const STAGE_OPTIONS: Array<{ value: StoreStage; label: string; hint: string }> = [
  { value: "LAUNCHING_0_TO_1", label: "0→1 新店冷启动", hint: "精简 9 项核心巡检" },
  { value: "GROWING_SINGLE_STORE", label: "单站成长期", hint: "18–19 项增长与风控" },
  { value: "MULTI_MARKET_SCALE", label: "多站点规模化", hint: "24 项全量护航" },
];

const MODEL_OPTIONS: Array<{ value: BusinessModel; label: string; hint: string }> = [
  { value: "CONSUMABLE_REPEAT", label: "主品+耗材周期复购", hint: "侧重周期换新与订阅" },
  { value: "SEASONAL_CATALOG", label: "高频上新/尺码服饰", hint: "侧重属性归并与清仓" },
  { value: "HIGH_TICKET_DURABLE", label: "高客单耐用品", hint: "侧重价格带与指标校准" },
];

const AUTONOMY_OPTIONS: Array<{ value: AutonomyPreference; label: string; hint: string }> = [
  { value: "OBSERVE_ONLY", label: "仅巡检观察", hint: "只预警，不自动改动" },
  { value: "HUMAN_APPROVAL_FIRST", label: "人工审批优先", hint: "变更全部先确认" },
  { value: "GUARDRAILED_L3", label: "护栏内轻度自动", hint: "仅放行高危打标与断链清理" },
];

interface SmartOnboardingCardProps {
  initialPlan?: OnboardingActivationPlan | null;
  onApplied?: (result: OnboardingApplyResponse) => void;
}

export function SmartOnboardingCard({
  initialPlan,
  onApplied,
}: SmartOnboardingCardProps) {
  const { activeBrand, activeStore, storeHeaders } = useWorkbenchState();
  const [storeStage, setStoreStage] = useState<StoreStage>("LAUNCHING_0_TO_1");
  const [businessModel, setBusinessModel] = useState<BusinessModel>("CONSUMABLE_REPEAT");
  const [autonomyPreference, setAutonomyPreference] =
    useState<AutonomyPreference>("HUMAN_APPROVAL_FIRST");
  const [plan, setPlan] = useState<OnboardingActivationPlan | null>(initialPlan ?? null);
  const [loading, setLoading] = useState(false);
  const [applying, setApplying] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);
  const [appliedResult, setAppliedResult] = useState<OnboardingApplyResponse | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setErrorText(null);
    fetch("/api/v2/onboarding/recommend", {
      method: "POST",
      cache: "no-store",
      headers: { "content-type": "application/json", ...storeHeaders },
      body: JSON.stringify({
        store_stage: storeStage,
        business_model: businessModel,
        autonomy_preference: autonomyPreference,
      }),
    })
      .then(async (res) => {
        const data = (await res.json()) as OnboardingActivationPlan & { detail?: string };
        if (!res.ok) {
          throw new Error(data.detail ?? `获取画像方案失败（${res.status}）`);
        }
        return data;
      })
      .then((data) => {
        if (active) {
          setPlan(data);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorText(err instanceof Error ? err.message : "暂时无法生成智能画像建议");
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [storeStage, businessModel, autonomyPreference, storeHeaders]);

  const handleApply = async () => {
    setApplying(true);
    setErrorText(null);
    try {
      const res = await fetch("/api/v2/onboarding/apply", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({
          store_stage: storeStage,
          business_model: businessModel,
          autonomy_preference: autonomyPreference,
        }),
      });
      const payload = (await res.json()) as OnboardingApplyResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "应用画像方案失败，请稍后重试。", "config");
        setErrorText(plain.detail);
        return;
      }
      setAppliedResult(payload);
      setPlan(payload.plan);
      onApplied?.(payload);
    } catch {
      setErrorText("网络异常，暂时无法应用画像方案。");
    } finally {
      setApplying(false);
    }
  };

  return (
    <section
      aria-label="第 1 步 智能画像启用器"
      data-testid="smart-onboarding-card"
      className="rounded-lg bg-cream-soft border border-store-green p-6 space-y-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-pill bg-store-green text-secondary-80 text-xs font-semibold whitespace-nowrap">
              第 1 步 · 智能画像配置
            </span>
            <span className="font-mono text-xs text-on-cream-muted tabular-nums">
              {activeBrand.brand_name} · {activeStore.display_name}
            </span>
          </div>
          <h2 className="font-display text-2xl font-semibold text-on-cream">
            3 问自动编排 24 项自动巡检与安全护栏
          </h2>
          <p className="text-xs text-on-cream-muted">
            按当前店铺阶段、经营模式与自动化偏好，自动开启最合适的巡检项并锁死品牌利润底线。
          </p>
        </div>

        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-primary-20 text-primary-80 font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
          <StitchIcon name="shield" size={13} />
          <span>{`毛利底线 ${Number(plan?.cm3_floor_pct ?? activeBrand.cm3_floor_pct).toFixed(1)}%`}</span>
        </span>
      </div>

      {/* 3 问选择器 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <fieldset className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2.5">
          <legend className="text-xs font-semibold text-on-cream px-1">1. 当前店铺阶段</legend>
          <div className="space-y-1.5">
            {STAGE_OPTIONS.map((opt) => {
              const selected = storeStage === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  data-testid={`stage-opt-${opt.value}`}
                  aria-pressed={selected}
                  onClick={() => {
                    setStoreStage(opt.value);
                    setAppliedResult(null);
                  }}
                  className={[
                    "w-full text-left px-3 py-2 rounded-card border cursor-pointer transition-colors motion-fast",
                    selected
                      ? "bg-store-green text-on-store-green border-gold"
                      : "bg-cream-soft text-on-cream border-hairline-cream hover:border-store-green",
                  ].join(" ")}
                >
                  <div className="text-xs font-semibold">{opt.label}</div>
                  <div
                    className={[
                      "text-[11px] mt-0.5",
                      selected ? "text-neutral-90/85" : "text-on-cream-muted",
                    ].join(" ")}
                  >
                    {opt.hint}
                  </div>
                </button>
              );
            })}
          </div>
        </fieldset>

        <fieldset className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2.5">
          <legend className="text-xs font-semibold text-on-cream px-1">2. 核心经营模式</legend>
          <div className="space-y-1.5">
            {MODEL_OPTIONS.map((opt) => {
              const selected = businessModel === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  data-testid={`model-opt-${opt.value}`}
                  aria-pressed={selected}
                  onClick={() => {
                    setBusinessModel(opt.value);
                    setAppliedResult(null);
                  }}
                  className={[
                    "w-full text-left px-3 py-2 rounded-card border cursor-pointer transition-colors motion-fast",
                    selected
                      ? "bg-store-green text-on-store-green border-gold"
                      : "bg-cream-soft text-on-cream border-hairline-cream hover:border-store-green",
                  ].join(" ")}
                >
                  <div className="text-xs font-semibold">{opt.label}</div>
                  <div
                    className={[
                      "text-[11px] mt-0.5",
                      selected ? "text-neutral-90/85" : "text-on-cream-muted",
                    ].join(" ")}
                  >
                    {opt.hint}
                  </div>
                </button>
              );
            })}
          </div>
        </fieldset>

        <fieldset className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2.5">
          <legend className="text-xs font-semibold text-on-cream px-1">3. 自动化边界偏好</legend>
          <div className="space-y-1.5">
            {AUTONOMY_OPTIONS.map((opt) => {
              const selected = autonomyPreference === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  data-testid={`autonomy-opt-${opt.value}`}
                  aria-pressed={selected}
                  onClick={() => {
                    setAutonomyPreference(opt.value);
                    setAppliedResult(null);
                  }}
                  className={[
                    "w-full text-left px-3 py-2 rounded-card border cursor-pointer transition-colors motion-fast",
                    selected
                      ? "bg-store-green text-on-store-green border-gold"
                      : "bg-cream-soft text-on-cream border-hairline-cream hover:border-store-green",
                  ].join(" ")}
                >
                  <div className="text-xs font-semibold">{opt.label}</div>
                  <div
                    className={[
                      "text-[11px] mt-0.5",
                      selected ? "text-neutral-90/85" : "text-on-cream-muted",
                    ].join(" ")}
                  >
                    {opt.hint}
                  </div>
                </button>
              );
            })}
          </div>
        </fieldset>
      </div>

      {errorText ? (
        <div
          role="alert"
          className="rounded-card bg-error-soft border border-error px-4 py-3 text-xs font-semibold text-error"
        >
          {errorText}
        </div>
      ) : null}

      {/* 实时推荐预览条 */}
      {plan ? (
        <div className="rounded-card bg-store-green text-on-store-green border border-hairline p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="text-sm font-semibold text-on-store-green">
                {plan.headline_plain}
              </div>
              <p className="text-xs text-neutral-90/85 leading-relaxed">
                {plan.summary_plain}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 font-mono text-xs tabular-nums">
              <span className="px-3 py-1 rounded-pill bg-primary-20 text-primary-80 font-semibold whitespace-nowrap">
                开启 {plan.enabled_routine_count} / {plan.total_routine_count} 项
              </span>
              <span className="px-3 py-1 rounded-pill bg-forest-elevated border border-hairline text-secondary-80 font-semibold whitespace-nowrap">
                L3 放行 {plan.allowed_l3_actions.length} 项
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
            {plan.priority_modules.map((mod) => (
              <div
                key={mod.route}
                className="rounded-sm bg-forest-elevated border border-hairline p-3 space-y-1"
              >
                <div className="text-xs font-semibold text-secondary-80">
                  优先 {mod.priority_rank} · {mod.title}
                </div>
                <p className="text-[11px] text-neutral-90/85 leading-relaxed">
                  {mod.reason_plain}
                </p>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-hairline">
            <div className="text-xs text-neutral-90/85">
              {appliedResult ? (
                <span className="inline-flex items-center gap-1.5 text-primary-80 font-semibold">
                  <StitchIcon name="check" size={14} />
                  <span>{appliedResult.message}</span>
                </span>
              ) : loading ? (
                <span>正在刷新推荐方案...</span>
              ) : (
                <span>点击右侧按钮即可将 24 项巡检启停方案生效到当前站点。</span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {appliedResult ? (
                <Link
                  href="/routines"
                  className="inline-flex items-center gap-1.5 min-h-[40px] px-4 py-1.5 rounded-pill bg-forest-elevated border border-primary-80/40 text-xs font-semibold text-on-store-green whitespace-nowrap"
                >
                  <span>查看已生效巡检</span>
                  <StitchIcon name="arrowRight" size={13} />
                </Link>
              ) : null}

              <button
                type="button"
                disabled={applying || loading}
                onClick={() => void handleApply()}
                data-testid="apply-onboarding-plan-button"
                className="inline-flex items-center gap-1.5 min-h-[42px] px-5 py-2 rounded-pill bg-gold text-on-gold text-xs font-semibold cursor-pointer hover:bg-secondary-80 transition-colors motion-fast whitespace-nowrap disabled:opacity-60"
              >
                <StitchIcon name="check" size={14} />
                <span>{applying ? "应用中..." : "应用画像方案"}</span>
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
