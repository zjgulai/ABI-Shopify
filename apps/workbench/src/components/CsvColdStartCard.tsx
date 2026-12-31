"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatPlainActionError } from "@/lib/plainError";
import type { CsvColdStartResponse, NumLike, SampleCsvBundle } from "@/lib/wave10Types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

interface CsvColdStartCardProps {
  onStatusNotice?: (notice: { tone: "success" | "error" | "info"; text: string }) => void;
}

function fmtAmount(val: NumLike | undefined, symbol: string): string {
  const n = Number(val ?? 0);
  if (!Number.isFinite(n)) return `${symbol}0.00`;
  return `${n < 0 ? "-" : ""}${symbol}${Math.abs(n).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function CsvColdStartCard({ onStatusNotice }: CsvColdStartCardProps) {
  const { activeBrand, activeStore, activeStoreId, storeHeaders } = useWorkbenchState();
  const [expanded, setExpanded] = useState(false);
  const [ordersTableText, setOrdersTableText] = useState("");
  const [sampleBundle, setSampleBundle] = useState<SampleCsvBundle | null>(null);
  const [report, setReport] = useState<CsvColdStartResponse | null>(null);
  const [busyMode, setBusyMode] = useState<"sample" | "diagnose" | null>(null);
  const [errorText, setErrorText] = useState<string | null>(null);

  useEffect(() => {
    setOrdersTableText("");
    setSampleBundle(null);
    setReport(null);
    setErrorText(null);
  }, [activeStoreId]);

  const handleLoadSample = async () => {
    setBusyMode("sample");
    setErrorText(null);
    try {
      const res = await fetch("/api/v2/launchpad/csv-diagnose", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ use_sample: true, brand_id: activeBrand.brand_id }),
      });
      const payload = (await res.json()) as CsvColdStartResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "示例表格载入失败，请稍后重试。");
        setErrorText(plain.detail);
        return;
      }
      setSampleBundle(payload.sample_csv_preview ?? null);
      setOrdersTableText(payload.sample_csv_preview?.orders_csv ?? "");
      setReport(payload);
      onStatusNotice?.({
        tone: "info",
        text: `已载入 ${activeStore.display_name} 示例导出表格，可直接查看或点击「立即离线体检」复算。`,
      });
    } catch {
      setErrorText("网络异常，暂时无法载入示例导出表格。");
    } finally {
      setBusyMode(null);
    }
  };

  const handleDiagnose = async () => {
    setBusyMode("diagnose");
    setErrorText(null);
    const trimmed = ordersTableText.trim();
    const reqBody = trimmed
      ? {
          use_sample: false,
          orders_csv: trimmed,
          products_csv: sampleBundle?.products_csv ?? undefined,
          ads_csv: sampleBundle?.ads_csv ?? undefined,
          reviews_csv: sampleBundle?.reviews_csv ?? undefined,
          brand_id: activeBrand.brand_id,
        }
      : { use_sample: true, brand_id: activeBrand.brand_id };
    try {
      const res = await fetch("/api/v2/launchpad/csv-diagnose", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify(reqBody),
      });
      const payload = (await res.json()) as CsvColdStartResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "离线体检未能完成，请稍后重试。");
        setErrorText(plain.detail);
        return;
      }
      if (!trimmed && payload.sample_csv_preview?.orders_csv) {
        setSampleBundle(payload.sample_csv_preview);
        setOrdersTableText(payload.sample_csv_preview.orders_csv);
      }
      setReport(payload);
      onStatusNotice?.({
        tone: "success",
        text: payload.summary_plain || `离线体检完成：共核验 ${payload.revenue_profit_summary.unique_order_count} 笔去重订单。`,
      });
    } catch {
      setErrorText("网络异常，离线体检请求未完成。");
    } finally {
      setBusyMode(null);
    }
  };

  const sym = report?.revenue_profit_summary?.currency_symbol || activeStore.currency_symbol;
  const floorDisplay = Number(report?.cm3_floor_pct ?? activeBrand.cm3_floor_pct).toFixed(1);
  const leakedFindings = report?.leaked_discounts?.findings ?? [];
  const adDecisions = (report?.burning_ad_groups?.decisions ?? []).filter((d) => d.tier !== "WATCH");
  const reviewClusters = report?.fixable_review_clusters?.misunderstanding_clusters ?? [];
  const stepRoutes = ["/launchpad", "/growth", "/approvals", "/governance"];

  return (
    <section
      aria-label="离线导出表格快速体检"
      data-testid="csv-cold-start-card"
      className="rounded-lg bg-cream-soft border border-hairline-cream overflow-hidden"
    >
      <button
        type="button"
        aria-expanded={expanded}
        data-testid="csv-cold-start-toggle"
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full px-6 py-4 flex flex-wrap items-center justify-between gap-3 text-left cursor-pointer hover:bg-cream/60 transition-colors motion-fast"
      >
        <div className="space-y-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-pill bg-gold text-on-gold text-xs font-semibold whitespace-nowrap">
              零授权先体验
            </span>
            <span className="font-mono text-xs text-on-cream-muted tabular-nums">
              {activeStore.display_name} · 毛利底线 {floorDisplay}%
            </span>
          </div>
          <h2 className="font-display text-xl font-semibold text-on-cream">
            暂未连接店铺？先导入导出的表格，5 分钟生成体检报告
          </h2>
        </div>
        <span className="inline-flex items-center gap-1.5 min-h-[40px] px-4 py-1.5 rounded-pill bg-cream border border-hairline-cream text-xs font-semibold text-on-cream whitespace-nowrap">
          <span>{expanded ? "收起离线体检" : "展开离线体检"}</span>
          <StitchIcon name="chevronDown" size={14} className={expanded ? "rotate-180 transition-transform" : "transition-transform"} />
        </span>
      </button>

      {expanded ? (
        <div className="px-6 pb-6 pt-3 border-t border-hairline-cream space-y-5">
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="offline-orders-table-input" className="text-xs font-semibold text-on-cream">
                粘贴店铺后台导出的订单或商品表格内容（自动合并多行拆单、零外发授权）
              </label>
              <button
                type="button"
                disabled={busyMode !== null}
                onClick={() => void handleLoadSample()}
                data-testid="load-sample-csv-button"
                className="inline-flex items-center gap-1.5 min-h-[40px] px-4 py-1.5 rounded-pill bg-cream border border-store-green text-xs font-semibold text-on-cream cursor-pointer hover:bg-store-green hover:text-on-store-green transition-colors motion-fast whitespace-nowrap disabled:opacity-60"
              >
                <StitchIcon name="download" size={13} />
                <span>{busyMode === "sample" ? "载入中..." : "载入示例表格"}</span>
              </button>
            </div>

            <textarea
              id="offline-orders-table-input"
              rows={5}
              value={ordersTableText}
              onChange={(e) => setOrdersTableText(e.target.value)}
              placeholder="点击右上角「载入示例表格」，或直接粘贴 Shopify 导出的订单表格（支持多行商品拆单自动去重）..."
              className="w-full rounded-card bg-cream border border-hairline-cream p-3.5 font-mono text-xs text-on-cream focus:outline-none focus:border-store-green"
            />

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-on-cream-muted">全程纯本地离线核算，不会触碰任何线上店铺数据或修改价格库存。</p>
              <button
                type="button"
                disabled={busyMode !== null}
                onClick={() => void handleDiagnose()}
                data-testid="run-offline-diagnose-button"
                className="inline-flex items-center gap-2 h-[50px] px-6 rounded-pill bg-primary text-on-primary text-sm font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
              >
                <StitchIcon name="pulse" size={15} />
                <span>{busyMode === "diagnose" ? "正在体检..." : "立即离线体检"}</span>
              </button>
            </div>
          </div>

          {errorText ? (
            <div role="alert" className="rounded-card bg-error-soft border border-error px-4 py-3 text-xs font-semibold text-error">
              {errorText}
            </div>
          ) : null}

          {report ? (
            <div className="space-y-4" data-testid="csv-cold-start-report">
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3.5">
                <article className="rounded-card bg-cream border border-hairline-cream p-4 space-y-1.5">
                  <div className="text-xs font-medium text-on-cream-muted">去重实收与毛利估算</div>
                  <div className="font-mono text-2xl font-semibold text-on-cream tabular-nums">
                    {fmtAmount(report.revenue_profit_summary.net_total_collected, sym)}
                  </div>
                  <div className="text-xs text-on-cream-muted font-mono tabular-nums">
                    {report.revenue_profit_summary.unique_order_count} 单（去重 {report.revenue_profit_summary.deduplicated_rows_count} 条拆单）
                  </div>
                  <div className={["text-xs font-semibold font-mono tabular-nums", report.revenue_profit_summary.is_above_floor ? "text-primary" : "text-error"].join(" ")}>
                    估算净利 {Number(report.revenue_profit_summary.estimated_cm3_pct).toFixed(1)}% · 底线 {floorDisplay}%
                  </div>
                </article>

                <article className="rounded-card bg-cream border border-hairline-cream p-4 space-y-1.5">
                  <div className="text-xs font-medium text-on-cream-muted">私密折扣码泄露失血</div>
                  <div className="font-mono text-2xl font-semibold text-error tabular-nums">{leakedFindings.length} 个异常码</div>
                  <div className="text-xs text-on-cream-muted">
                    {leakedFindings[0]
                      ? `${leakedFindings[0].code} · 失血 ${fmtAmount(leakedFindings[0].estimated_profit_bleed, sym)}`
                      : "未发现异常泄露折扣码"}
                  </div>
                </article>

                <article className="rounded-card bg-cream border border-hairline-cream p-4 space-y-1.5">
                  <div className="text-xs font-medium text-on-cream-muted">断货/低毛利广告组</div>
                  <div className="font-mono text-2xl font-semibold text-on-cream tabular-nums">{adDecisions.length} 组待处理</div>
                  <div className="text-xs text-on-cream-muted">
                    {adDecisions[0] ? `${adDecisions[0].campaign_name} · ${adDecisions[0].action_label}` : "未检出断货或低毛利广告组"}
                  </div>
                </article>

                <article className="rounded-card bg-cream border border-hairline-cream p-4 space-y-1.5">
                  <div className="text-xs font-medium text-on-cream-muted">可修复差评主题</div>
                  <div className="font-mono text-2xl font-semibold text-primary tabular-nums">{reviewClusters.length} 类高频误解</div>
                  <div className="text-xs text-on-cream-muted">
                    {reviewClusters[0] ? `${reviewClusters[0].issue_phrase}（${reviewClusters[0].estimated_monthly_saving_label}）` : "暂无高频可修复差评"}
                  </div>
                </article>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2.5">
                  <h3 className="text-sm font-semibold text-on-cream">优先止血清单（折扣码与广告组）</h3>
                  <ul className="space-y-2 list-none p-0 m-0 text-xs">
                    {leakedFindings.map((item) => (
                      <li key={item.code} className="rounded-sm bg-cream-soft border border-hairline-cream px-3 py-2 flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-on-cream">折扣码 {item.code} · {item.reason_plain}</span>
                        <span className="font-mono font-semibold text-error tabular-nums whitespace-nowrap">失血 {fmtAmount(item.estimated_profit_bleed, sym)}</span>
                      </li>
                    ))}
                    {adDecisions.map((ad) => (
                      <li key={ad.campaign_id} className="rounded-sm bg-cream-soft border border-hairline-cream px-3 py-2 flex flex-wrap items-center justify-between gap-2">
                        <span className="text-on-cream">{ad.campaign_name}（{ad.reason_plain}）</span>
                        <span className="font-mono text-secondary-20 font-semibold whitespace-nowrap">{ad.action_label}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2.5">
                  <h3 className="text-sm font-semibold text-on-cream">可修复差评主题与商品体检</h3>
                  <ul className="space-y-2 list-none p-0 m-0 text-xs">
                    {reviewClusters.length === 0 ? (
                      <li className="rounded-sm bg-cream-soft border border-hairline-cream px-3 py-2 text-on-cream-muted">
                        未上传买家评价导出表格，载入示例表格后可查看高频误解改稿建议。
                      </li>
                    ) : (
                      reviewClusters.map((rev) => (
                        <li key={rev.cluster_id} className="rounded-sm bg-cream-soft border border-hairline-cream px-3 py-2 space-y-0.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-on-cream">{rev.card_title}</span>
                            <span className="font-mono text-primary font-semibold tabular-nums whitespace-nowrap">{rev.estimated_monthly_saving_label}</span>
                          </div>
                          <p className="text-on-cream-muted">{rev.after_copy}</p>
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              </div>

              <div className="rounded-card bg-store-green text-on-store-green border border-hairline p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-display text-lg font-semibold">下一步：一键升级正式连接店铺</h3>
                  <span className="px-3 py-0.5 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">{report.mode_label}</span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
                  {report.day2_upgrade_checklist.map((stepText, idx) => (
                    <div key={idx} className="rounded-sm bg-forest-elevated border border-hairline p-3.5 flex flex-col justify-between gap-2">
                      <div className="space-y-1">
                        <div className="text-xs font-semibold text-secondary-80">步骤 {idx + 1}</div>
                        <p className="text-[11px] text-neutral-90/85 leading-relaxed">{stepText}</p>
                      </div>
                      <Link href={stepRoutes[idx % stepRoutes.length]} className="inline-flex items-center gap-1 text-xs font-semibold text-primary-80 hover:underline whitespace-nowrap">
                        <span>前往配置</span>
                        <StitchIcon name="arrowRight" size={12} />
                      </Link>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
