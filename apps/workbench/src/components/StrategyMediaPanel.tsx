"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import type {
  CatalogStrategyMediaPayload,
  StrategyMediaPackageDraftResponse,
} from "@/lib/types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

interface StrategyMediaNotice {
  tone: "success" | "error";
  title: string;
  detail: string;
  proposalId?: string;
}

interface StrategyMediaPanelProps {
  mode: "strategy" | "media";
}

export function StrategyMediaPanel({ mode }: StrategyMediaPanelProps) {
  const { activeStoreId, storeHeaders, setPendingCounts, activeBrand } = useWorkbenchState();
  const [payload, setPayload] = useState<CatalogStrategyMediaPayload | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [notice, setNotice] = useState<StrategyMediaNotice | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await fetch("/api/v2/catalog/strategy-media", {
        cache: "no-store",
        headers: storeHeaders,
      });
      if (!res.ok) {
        let detail = `加载选品策略失败（${res.status}）`;
        try {
          const errJson = (await res.json()) as { detail?: string };
          if (errJson.detail) {
            detail = errJson.detail;
          }
        } catch {
          // 忽略非 JSON 错误体
        }
        setLoadError(detail);
        return;
      }
      const json = (await res.json()) as CatalogStrategyMediaPayload;
      setPayload(json);
      setPendingCounts(json.pending_count, json.pending_l2_count);
    } catch {
      setLoadError("网络异常，暂时无法加载选品策略与素材工厂数据。");
    } finally {
      setLoading(false);
    }
  }, [storeHeaders, setPendingCounts]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError(null);
    fetch("/api/v2/catalog/strategy-media", {
      cache: "no-store",
      headers: storeHeaders,
    })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return (await res.json()) as CatalogStrategyMediaPayload;
      })
      .then((json) => {
        if (!active) {
          return;
        }
        setPayload(json);
        setPendingCounts(json.pending_count, json.pending_l2_count);
      })
      .catch(() => {
        if (!active) {
          return;
        }
        setLoadError("暂时无法读取选品策略与素材数据，请点击重试。");
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [activeStoreId, storeHeaders, setPendingCounts]);

  const handlePackageDraft = async () => {
    if (!payload) {
      return;
    }
    setSubmitting(true);
    setNotice(null);
    try {
      const res = await fetch("/api/v2/catalog/strategy-media/package-draft", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({
          sku: payload.hero_product.sku,
          core_selling_point: payload.hero_product.core_selling_point,
          actor_id: activeBrand.operator_handle,
        }),
      });
      const json = (await res.json()) as Partial<StrategyMediaPackageDraftResponse> & {
        detail?: string;
      };
      if (!res.ok) {
        setNotice({
          tone: "error",
          title: `草稿打包被拦截（HTTP ${res.status}）`,
          detail: json.detail ?? "请检查卖点、利润底线与短视频时长后重试。",
        });
        return;
      }
      if (json.strategy_media) {
        setPayload(json.strategy_media);
      }
      if (
        typeof json.pending_count === "number" &&
        typeof json.pending_l2_count === "number"
      ) {
        setPendingCounts(json.pending_count, json.pending_l2_count);
      }
      setNotice({
        tone: "success",
        title: `已生成草稿申请（${json.proposal_id ?? "已送审"}）`,
        detail:
          json.message ??
          "已打包 9 张主图与 3 条 15s 竖版短视频分镜，仅写入草稿态，不会直接开售。",
        proposalId: json.proposal_id,
      });
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法提交打包草稿请求，请稍后重试。",
      });
    } finally {
      setSubmitting(false);
    }
  };

  if (loading && !payload) {
    return (
      <section className="rounded-lg bg-cream-soft border border-hairline-cream p-6 text-sm text-on-cream-muted">
        正在加载选品定价与素材工厂方案...
      </section>
    );
  }

  if (loadError && !payload) {
    return (
      <section className="rounded-lg bg-error-soft border border-error p-6 space-y-3">
        <div className="text-sm font-semibold text-error flex items-center gap-2">
          <StitchIcon name="alert" size={16} />
          <span>{loadError}</span>
        </div>
        <button
          type="button"
          onClick={() => void loadData()}
          className="px-4 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer"
        >
          重新加载
        </button>
      </section>
    );
  }

  if (!payload) {
    return null;
  }

  const maxBandCount = Math.max(
    1,
    ...payload.valley_analysis.bands.map((band) => band.competitor_count),
  );

  const mediaFactoryCard = (
    <article className="rounded-lg bg-store-green text-on-store-green border border-hairline p-5 space-y-5 min-w-0">
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-pill bg-forest-elevated border border-hairline text-xs font-semibold text-primary-80 whitespace-nowrap">
            <StitchIcon name="image" size={13} />
            <span>素材工厂 · 草稿态</span>
          </span>
          <span className="font-mono text-xs text-neutral-70 tabular-nums whitespace-nowrap">
            {payload.hero_product.sku}
          </span>
        </div>
        <h2 className="font-display text-xl sm:text-2xl font-semibold text-on-store-green leading-snug">
          1 张实拍图 → 9 张主图 + 3 条 15s 短视频分镜
        </h2>
        <p className="text-xs text-neutral-90/85 leading-relaxed">
          全部主图已完成 1600×1600 方图与纯底边距检查，3 条竖版 9:16 分镜单条均控制在 15 秒以内。
        </p>
      </div>

      {/* 9 张主图槽位 */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-secondary-80">9 张主图检查槽位</h3>
          <span className="text-xs text-primary-80 font-mono tabular-nums">
            {payload.main_images.filter((img) => img.passed).length}/{payload.main_images.length} 合格
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          {payload.main_images.map((img) => (
            <div
              key={img.slot}
              className="rounded-card bg-forest-elevated border border-hairline p-3 space-y-1.5 min-w-0"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold text-gold tabular-nums">
                  {String(img.slot).padStart(2, "0")}
                </span>
                <span
                  className={[
                    "inline-flex items-center gap-1 px-2 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap",
                    img.passed
                      ? "bg-primary-20 text-primary-80"
                      : "bg-error text-on-error",
                  ].join(" ")}
                >
                  <StitchIcon name={img.passed ? "check" : "alert"} size={11} />
                  <span>{img.status_label}</span>
                </span>
              </div>
              <div className="text-xs font-semibold text-on-store-green truncate">
                {img.title}
              </div>
              <div className="text-[11px] text-neutral-70 leading-snug">
                {img.scene_label}
              </div>
              <div className="flex items-center justify-between gap-1 pt-1 border-t border-hairline text-[11px] font-mono text-neutral-90/80 tabular-nums">
                <span>{img.resolution}</span>
                <span className="truncate">{img.border_purity_label}</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 3 条 15s 竖版短视频分镜 */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-secondary-80">
            3 条 15s 竖版短视频分镜（9:16）
          </h3>
          <span className="text-xs text-primary-80 font-mono tabular-nums">
            上限 15.0s
          </span>
        </div>
        <div
          className={
            mode === "media"
              ? "grid grid-cols-1 lg:grid-cols-3 gap-3"
              : "space-y-3"
          }
        >
          {payload.short_videos.map((video) => (
            <div
              key={video.video_id}
              className="rounded-card bg-forest-elevated border border-hairline p-3.5 space-y-2.5 min-w-0"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-xs font-semibold text-on-store-green truncate">
                    {video.title}
                  </span>
                  <span className="px-2 py-0.5 rounded-pill bg-store-green border border-hairline font-mono text-[11px] text-neutral-90 tabular-nums whitespace-nowrap">
                    {video.aspect_ratio} · {video.duration_label}
                  </span>
                </div>
                <span
                  className={[
                    "inline-flex items-center gap-1 px-2 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap",
                    video.compliance_passed
                      ? "bg-primary-20 text-primary-80"
                      : "bg-error text-on-error",
                  ].join(" ")}
                >
                  <StitchIcon name={video.compliance_passed ? "check" : "alert"} size={11} />
                  <span>{video.status_label}</span>
                </span>
              </div>

              <div
                className={
                  mode === "media"
                    ? "space-y-2"
                    : "grid grid-cols-1 sm:grid-cols-3 gap-2"
                }
              >
                {video.segments.map((seg, idx) => (
                  <div
                    key={`${video.video_id}-${idx}`}
                    className="rounded-sm bg-store-green border border-hairline p-2.5 space-y-1 min-w-0"
                  >
                    <div className="flex items-center justify-between gap-1 text-[11px]">
                      <span className="font-mono font-semibold text-gold tabular-nums whitespace-nowrap">
                        {seg.window_label}
                      </span>
                      <span className="text-primary-80 font-medium whitespace-nowrap">
                        {seg.stage_label}
                      </span>
                    </div>
                    <p className="text-[11px] text-neutral-90/90 leading-relaxed">
                      {seg.script}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 50px 单行圆角主操作按钮 */}
      <div className="space-y-2.5 pt-1">
        <button
          type="button"
          disabled={submitting}
          onClick={() => void handlePackageDraft()}
          className="w-full h-[50px] px-6 rounded-pill bg-gold text-on-gold text-sm font-semibold whitespace-nowrap inline-flex items-center justify-center gap-2 cursor-pointer hover:bg-secondary-80 transition-colors motion-fast disabled:bg-forest-elevated disabled:text-neutral-70 disabled:cursor-not-allowed"
        >
          <StitchIcon name="check" size={16} />
          <span>{submitting ? "打包生成草稿中..." : "打包图文视频并生成上架草稿"}</span>
        </button>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-neutral-70">
          <span>默认仅写入草稿态，确认前不会对外售卖。</span>
          {notice?.proposalId ? (
            <Link
              href={`/approvals?proposal=${encodeURIComponent(notice.proposalId)}`}
              className="inline-flex items-center gap-1 text-secondary-80 font-semibold hover:underline whitespace-nowrap"
            >
              <span>前往待我确认（{notice.proposalId}）</span>
              <StitchIcon name="arrowRight" size={12} />
            </Link>
          ) : null}
        </div>
      </div>
    </article>
  );

  const strategyPricingColumn = (
    <div className="space-y-4 min-w-0">
      {/* 主推单品单一主卖点深绿徽章卡 */}
      <article className="rounded-lg bg-store-green text-on-store-green border border-hairline p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-0.5 min-w-0">
            <div className="text-xs text-neutral-70 font-mono tabular-nums">
              {payload.hero_product.sku} · {payload.context.display_name}
            </div>
            <h2 className="font-display text-2xl font-semibold text-on-store-green">
              {payload.hero_product.product_name}
            </h2>
          </div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-forest-elevated border border-hairline text-xs font-semibold text-secondary-80 whitespace-nowrap">
            <StitchIcon name="shield" size={13} />
            <span>目标状态：草稿态</span>
          </span>
        </div>

        <div className="rounded-card bg-forest-elevated border border-hairline p-3.5 space-y-1">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-primary-80">
              单一核心卖点
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-pill bg-primary-20 text-primary-80 text-[11px] font-semibold whitespace-nowrap">
              <StitchIcon name="check" size={11} />
              <span>{payload.hero_product.selling_point_converged ? "已收敛单一表达" : "待收敛"}</span>
            </span>
          </div>
          <p className="text-sm font-semibold text-on-store-green leading-snug">
            {payload.hero_product.core_selling_point}
          </p>
        </div>
      </article>

      {/* 4 列 SKU 定价与券后净利率矩阵 */}
      <article className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-3.5 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-on-cream">
            四角色定价与券后净利率矩阵
          </h3>
          <span className="text-xs text-on-cream-muted font-mono tabular-nums">
            {`底线 ≥ ${payload.decision_cards.cm3_floor_pct.toFixed(1)}%`}
          </span>
        </div>

        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[520px]">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-2.5 px-4 font-semibold">角色与商品</th>
                <th className="py-2.5 px-3 font-semibold whitespace-nowrap">保本 / 目标价</th>
                <th className="py-2.5 px-3 font-semibold whitespace-nowrap">用券与实付</th>
                <th className="py-2.5 px-4 font-semibold text-right whitespace-nowrap">
                  券后净利率
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream text-xs">
              {payload.pricing_matrix.map((row) => (
                <tr
                  key={row.sku}
                  className={
                    row.below_floor
                      ? "bg-error-soft text-error"
                      : "hover:bg-cream-soft/50 transition-colors motion-fast"
                  }
                >
                  <td className="py-3.5 px-4">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={[
                          "inline-flex px-2 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap",
                          row.below_floor
                            ? "bg-error text-on-error"
                            : row.role === "GIFT"
                              ? "bg-cream-soft text-primary border border-primary/40"
                              : "bg-store-green text-on-store-green",
                        ].join(" ")}
                      >
                        {row.role_label}
                      </span>
                      <span className={row.below_floor ? "font-semibold text-error" : "font-semibold text-on-cream"}>
                        {row.title}
                      </span>
                    </div>
                    <div className="font-mono text-[11px] text-on-cream-muted tabular-nums mt-1">
                      {row.sku} · 成本与履约 {row.cost_and_fulfillment_display}
                    </div>
                  </td>
                  <td className="py-3.5 px-3 font-mono tabular-nums whitespace-nowrap">
                    <span className="text-on-cream-muted">{row.breakeven_display}</span>
                    <span className="text-on-cream-muted mx-1">/</span>
                    <span className={row.below_floor ? "font-semibold text-error" : "font-semibold text-on-cream"}>
                      {row.target_price_display}
                    </span>
                  </td>
                  <td className="py-3.5 px-3 whitespace-nowrap">
                    <div className={row.below_floor ? "text-error" : "text-on-cream-muted"}>
                      {row.coupon_label}
                    </div>
                    <div className="font-mono font-semibold tabular-nums mt-0.5">
                      实付 {row.after_coupon_price_display}
                    </div>
                  </td>
                  <td className="py-3.5 px-4 text-right whitespace-nowrap">
                    <div
                      className={[
                        "font-mono text-sm font-semibold tabular-nums",
                        row.below_floor
                          ? "text-error"
                          : row.role === "GIFT"
                            ? "text-on-cream-muted"
                            : "text-primary",
                      ].join(" ")}
                    >
                      {row.net_margin_display}
                    </div>
                    <span
                      className={[
                        "inline-flex mt-1 px-2 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap",
                        row.below_floor
                          ? "bg-error text-on-error"
                          : row.role === "GIFT"
                            ? "bg-cream-soft text-primary border border-primary/30"
                            : "bg-primary-20 text-primary-80",
                      ].join(" ")}
                    >
                      {row.status_label}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </article>

      {/* 竞品价格带波谷分布 */}
      <article className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-on-cream flex items-center gap-1.5">
            <StitchIcon name="growth" size={15} className="text-primary" />
            <span>竞品价格带密度分布</span>
          </h3>
          <span className="text-xs font-mono text-on-cream-muted tabular-nums">
            样本 {payload.valley_analysis.sample_count} 款
          </span>
        </div>

        <div className="space-y-2">
          {payload.valley_analysis.bands.map((band) => {
            const widthPct = Math.max(8, Math.round((band.competitor_count / maxBandCount) * 100));
            return (
              <div key={band.band_label} className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className={band.is_valley ? "font-semibold text-primary" : "text-on-cream"}>
                    {band.band_label}
                    {band.is_valley ? " · 机会价格带" : ""}
                  </span>
                  <span className="font-mono text-on-cream-muted tabular-nums whitespace-nowrap">
                    {band.competitor_count} 款（{band.share_pct}%）
                  </span>
                </div>
                <div className="h-2.5 w-full rounded-pill bg-cream border border-hairline-cream overflow-hidden">
                  <div
                    className={[
                      "h-full rounded-pill",
                      band.is_valley ? "bg-primary" : "bg-store-green/45",
                    ].join(" ")}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>

        {payload.valley_analysis.summary ? (
          <p className="text-xs text-on-cream-muted leading-relaxed pt-1 border-t border-hairline-cream">
            {payload.valley_analysis.summary}
          </p>
        ) : null}
      </article>
    </div>
  );

  return (
    <div className="space-y-5">
      {/* 3 等高决策摘要卡 */}
      <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">机会价格带</div>
          <div className="font-mono text-2xl sm:text-3xl font-semibold text-primary tabular-nums self-center">
            {payload.decision_cards.opportunity_band_display}
          </div>
          <div className="text-xs text-on-cream-muted">
            {payload.decision_cards.opportunity_band_note}
          </div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">保本与目标价</div>
          <div className="font-mono text-2xl sm:text-3xl font-semibold text-on-cream tabular-nums self-center">
            {payload.decision_cards.breakeven_and_target_display}
          </div>
          <div className="text-xs text-on-cream-muted">
            {`净利安全底线 ${payload.decision_cards.cm3_floor_pct.toFixed(1)}% · 跌破自动拦截`}
          </div>
        </article>

        <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
          <div className="text-xs font-medium text-on-cream-muted">首波素材</div>
          <div className="font-mono text-xl sm:text-2xl font-semibold text-on-cream tabular-nums self-center">
            {payload.decision_cards.media_pack_display}
          </div>
          <div className="text-xs text-on-cream-muted">
            {payload.decision_cards.media_pack_note}
          </div>
        </article>
      </section>

      {/* 结果通知条 */}
      {notice ? (
        <div
          role="status"
          className={[
            "rounded-card px-5 py-3.5 border flex flex-wrap items-center justify-between gap-3",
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
          <div className="flex items-center gap-2 shrink-0">
            {notice.proposalId ? (
              <Link
                href={`/approvals?proposal=${encodeURIComponent(notice.proposalId)}`}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-pill bg-gold text-on-gold text-xs font-semibold hover:bg-secondary-80 whitespace-nowrap"
              >
                <span>去确认</span>
                <StitchIcon name="arrowRight" size={12} />
              </Link>
            ) : null}
            <button
              type="button"
              onClick={() => setNotice(null)}
              aria-label="关闭通知"
              className="p-1.5 rounded-pill border border-current/25 cursor-pointer"
            >
              <StitchIcon name="close" size={14} />
            </button>
          </div>
        </div>
      ) : null}

      {/* 主体布局 */}
      {mode === "media" ? (
        mediaFactoryCard
      ) : (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <div className="lg:col-span-6 min-w-0">{strategyPricingColumn}</div>
          <div className="lg:col-span-6 min-w-0">{mediaFactoryCard}</div>
        </section>
      )}
    </div>
  );
}
