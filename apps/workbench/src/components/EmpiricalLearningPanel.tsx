"use client";

import { useCallback, useEffect, useState } from "react";
import type { DraftCopyPreviewResponse, SmartLearningOverview } from "@/lib/wave11Types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

export function EmpiricalLearningPanel() {
  const { activeStoreId, storeHeaders, activeBrand } = useWorkbenchState();
  const [overview, setOverview] = useState<SmartLearningOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [runningDraft, setRunningDraft] = useState(false);
  const [draftPreview, setDraftPreview] = useState<DraftCopyPreviewResponse | null>(null);
  const [draftError, setDraftError] = useState<string | null>(null);

  const loadOverview = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      setLoadError(null);
      try {
        const res = await fetch("/api/v2/intelligence/overview", { cache: "no-store", headers: storeHeaders });
        const body = (await res.json()) as SmartLearningOverview & { detail?: string };
        if (!res.ok) throw new Error(body.detail || `加载智能起草质量数据失败 (${res.status})`);
        setOverview(body);
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : "加载本店实测经验失败，请重试");
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [storeHeaders],
  );

  useEffect(() => {
    let cancelled = false;
    setDraftPreview(null);
    setDraftError(null);
    setLoading(true);
    setLoadError(null);
    void (async () => {
      try {
        const res = await fetch("/api/v2/intelligence/overview", { cache: "no-store", headers: storeHeaders });
        const body = (await res.json()) as SmartLearningOverview & { detail?: string };
        if (cancelled) return;
        if (!res.ok) throw new Error(body.detail || `加载智能起草质量数据失败 (${res.status})`);
        setOverview(body);
      } catch (err) {
        if (!cancelled) setLoadError(err instanceof Error ? err.message : "加载本店实测经验失败，请重试");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [activeStoreId, storeHeaders]);

  async function handleRunDraftPreview() {
    setRunningDraft(true);
    setDraftError(null);
    try {
      const res = await fetch("/api/v2/intelligence/draft-copy", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ use_store_verified_defaults: true, module_id: "m03", locale: "en-US" }),
      });
      const body = (await res.json()) as DraftCopyPreviewResponse & { detail?: string };
      if (!res.ok && res.status !== 422 && res.status !== 429) {
        throw new Error(body.detail || `试跑改稿请求失败 (${res.status})`);
      }
      setDraftPreview(body);
      await loadOverview(true);
    } catch (err) {
      setDraftError(err instanceof Error ? err.message : "试跑改稿失败，请稍后重试");
    } finally {
      setRunningDraft(false);
    }
  }

  const provenCount = overview?.proven_lessons.length ?? 0;
  const boundaryCount = overview?.remembered_boundaries.length ?? 0;

  return (
    <section
      aria-label="智能起草质量与本店实测经验"
      className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-display text-xl font-semibold text-on-cream">智能起草质量与本店实测学习</h2>
            <span className="px-2.5 py-0.5 rounded-pill bg-primary-20 text-primary-80 text-[11px] font-semibold whitespace-nowrap">
              {activeBrand.short_brand_name} 独立记忆隔离
            </span>
          </div>
          <p className="text-xs text-on-cream-muted mt-0.5">
            仅依据本店已核验商品事实与对照复核经验起草建议；人工打回的意见会自动记成规矩，避免重复踩坑。
          </p>
        </div>
        <button
          type="button"
          disabled={loading}
          onClick={() => void loadOverview(false)}
          className="inline-flex items-center gap-1.5 min-h-[36px] px-3.5 py-1.5 rounded-pill bg-cream border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer hover:border-primary whitespace-nowrap"
        >
          <StitchIcon name="sync" size={14} />
          <span>{loading ? "加载中..." : "刷新实测状态"}</span>
        </button>
      </div>

      {loadError ? (
        <div role="alert" className="rounded-card bg-error-soft border border-error p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs text-error font-semibold">
          <span className="inline-flex items-center gap-1.5">
            <StitchIcon name="alert" size={15} />
            <span>{loadError}</span>
          </span>
          <button type="button" onClick={() => void loadOverview(false)} className="px-3 py-1 rounded-pill bg-cream border border-error text-error text-xs font-semibold cursor-pointer whitespace-nowrap">
            重试加载
          </button>
        </div>
      ) : null}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <article className="rounded-card bg-cream border border-hairline-cream p-4 flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-on-cream-muted">建议一次采纳率</span>
            <StitchIcon name="check" size={16} className="text-primary" />
          </div>
          <div className="font-mono tabular-nums text-2xl font-bold text-on-cream">
            {overview ? `${overview.acceptance_rate_pct.toFixed(1)}%` : "—"}
          </div>
          <p className="text-xs text-on-cream-muted leading-relaxed">
            依据不足已暂停 {overview?.blocked_missing_evidence_count ?? 0} 次 · 生硬表达拦截 {overview?.blocked_native_quality_count ?? 0} 次
          </p>
        </article>

        <article className="rounded-card bg-cream border border-hairline-cream p-4 flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-on-cream-muted">本月智能分析费用</span>
            <StitchIcon name="pulse" size={16} className="text-primary" />
          </div>
          <div className="font-mono tabular-nums text-2xl font-bold text-on-cream">
            {overview ? `$${overview.month_spent_usd.toFixed(2)} / $${overview.monthly_budget_usd.toFixed(0)} 预算` : "—"}
          </div>
          <p className="text-xs text-on-cream-muted leading-relaxed">
            {overview
              ? `今日已用 $${overview.today_spent_usd.toFixed(2)} · 每日上限 $${overview.daily_budget_usd.toFixed(0)}${overview.blocked_budget_cap_count > 0 ? ` · 已拦截超额 ${overview.blocked_budget_cap_count} 次` : ""}`
              : "正在核对今日与本月预算消耗"}
          </p>
        </article>

        <article className="rounded-card bg-cream border border-hairline-cream p-4 flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-on-cream-muted">已沉淀本店实测经验</span>
            <StitchIcon name="book" size={16} className="text-primary" />
          </div>
          <div className="font-mono tabular-nums text-2xl font-bold text-on-cream">
            {overview ? `${overview.total_learned_count} 条` : "—"}
          </div>
          <p className="text-xs text-on-cream-muted leading-relaxed">
            实测有效经验 {provenCount} 条 · 人工打回规矩 {boundaryCount} 条
          </p>
        </article>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-card bg-cream border border-hairline-cream p-4 flex flex-col gap-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <StitchIcon name="book" size={16} className="text-primary" />
              <h3 className="text-sm font-semibold text-on-cream">本店实测有效经验</h3>
              <span className="px-2 py-0.5 rounded-pill bg-cream-soft border border-hairline-cream text-[11px] font-mono tabular-nums text-on-cream-muted">
                {provenCount}
              </span>
            </div>
            <button
              type="button"
              disabled={runningDraft || loading}
              onClick={() => void handleRunDraftPreview()}
              className="inline-flex items-center gap-1.5 min-h-[34px] px-3.5 py-1 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer whitespace-nowrap"
            >
              <StitchIcon name="fileDiff" size={13} />
              <span>{runningDraft ? "试跑中..." : "按本店经验试跑改稿"}</span>
            </button>
          </div>

          {overview && overview.proven_lessons.length > 0 ? (
            <div className="space-y-2.5">
              {overview.proven_lessons.map((lesson) => (
                <article key={lesson.lesson_id} className="rounded-card bg-cream-soft border border-hairline-cream p-3.5 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-on-cream">{lesson.title_zh}</span>
                    <span className="px-2 py-0.5 rounded-pill bg-primary-20 text-primary-80 text-[11px] font-semibold whitespace-nowrap">
                      {lesson.lift_label_zh}
                    </span>
                  </div>
                  <p className="text-xs text-on-cream-muted leading-relaxed">{lesson.actionable_rule}</p>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-on-cream-muted">
                    <span className="font-mono">{lesson.lesson_id}</span>
                    <span>·</span>
                    <span>{lesson.module_label_zh}</span>
                    <span>·</span>
                    <span>{lesson.source_label_zh}</span>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="rounded-card bg-cream-soft border border-hairline-cream p-4 text-xs text-on-cream-muted">
              {loading ? "正在读取本店实测经验..." : "当前站点暂无已沉淀的实测有效经验。"}
            </div>
          )}

          {draftError ? (
            <div role="alert" className="rounded-card bg-error-soft border border-error p-3 text-xs text-error font-semibold">
              {draftError}
            </div>
          ) : null}

          {draftPreview ? (
            <div aria-live="polite" className="rounded-card bg-cream-soft border border-hairline-cream p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className={["px-2.5 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap", draftPreview.ok ? "bg-primary-20 text-primary-80" : "bg-error-soft text-error border border-error"].join(" ")}>
                  {draftPreview.verdict_label_zh}
                </span>
                <span className="font-mono tabular-nums text-[11px] text-on-cream-muted">本次费用 {draftPreview.cost_display_usd}</span>
              </div>
              <p className="text-xs text-on-cream leading-relaxed">{draftPreview.message_plain}</p>
              {draftPreview.draft_copy ? (
                <div className="rounded-card bg-cream border border-hairline-cream p-3 text-xs text-on-cream leading-relaxed font-medium">{draftPreview.draft_copy}</div>
              ) : null}
              {draftPreview.referenced_lesson_ids.length > 0 ? (
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  <span className="text-[11px] text-on-cream-muted">已引用实测经验：</span>
                  {draftPreview.referenced_lesson_ids.map((id) => (
                    <span key={id} className="px-2 py-0.5 rounded-pill bg-gold text-on-gold font-mono text-[11px] font-semibold">{id}</span>
                  ))}
                </div>
              ) : null}
              {draftPreview.native_quality_issues.length > 0 ? (
                <ul className="space-y-1 text-xs text-error">
                  {draftPreview.native_quality_issues.map((issue, idx) => (
                    <li key={`${issue.code}-${idx}`}>
                      · {issue.matched_text ? `命中「${issue.matched_text}」：` : ""}{issue.suggestion_plain}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
        </div>

        <div className="rounded-card bg-cream border border-hairline-cream p-4 flex flex-col gap-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <StitchIcon name="shield" size={16} className="text-primary" />
              <h3 className="text-sm font-semibold text-on-cream">人工打回已记住的规矩</h3>
              <span className="px-2 py-0.5 rounded-pill bg-gold text-on-gold text-[11px] font-mono tabular-nums font-semibold">
                {boundaryCount}
              </span>
            </div>
            <span className="text-[11px] text-on-cream-muted">审批打回后自动生效</span>
          </div>

          {overview && overview.remembered_boundaries.length > 0 ? (
            <div className="space-y-2.5">
              {overview.remembered_boundaries.map((rule) => (
                <article key={rule.rule_id} className="rounded-card bg-cream-soft border border-hairline-cream p-3.5 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-on-cream">{rule.title_zh}</span>
                    <span className="px-2 py-0.5 rounded-pill bg-error-soft text-error text-[11px] font-semibold whitespace-nowrap">
                      {rule.source_label_zh}
                    </span>
                  </div>
                  <p className="text-xs text-on-cream-muted leading-relaxed">{rule.boundary_rule_zh}</p>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-on-cream-muted">
                    <span className="font-mono">{rule.rule_id}</span>
                    <span>·</span>
                    <span>{rule.origin_label_zh}</span>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="rounded-card bg-cream-soft border border-hairline-cream p-4 text-xs text-on-cream-muted">
              {loading ? "正在读取人工打回规矩..." : "暂无人工打回记录；在审批页点击「打回重写」或「驳回」后会自动沉淀到这里。"}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
