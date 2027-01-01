"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import type {
  AddressFixFinding,
  AddressFixProposalResponse,
  PoRecommendationRow,
  PoReplenishProposalResponse,
  SupplyDefenseResponse,
} from "@/lib/wave10Types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

interface SupplyNotice {
  tone: "success" | "error" | "info";
  title: string;
  detail: string;
  proposalId?: string | null;
}

interface SupplyDefensePanelProps {
  onNotice?: (notice: SupplyNotice) => void;
}

const DISPUTE_LABELS: Record<string, string> = {
  fraudulent: "疑似未授权交易争议",
  product_not_received: "买家声称未收到货",
  product_unacceptable: "商品不符或质量争议",
  subscription_canceled: "订阅取消争议",
};

const PROOF_LABELS: Record<string, string> = {
  carrier_tracking_number: "承运商物流单号",
  carrier_delivered_timestamp: "承运商妥投时间",
  checkout_policy_accepted_at: "结账条款确认记录",
  delivery_photo_or_weight_proof_ref: "签收照片或重量凭证",
};

export function SupplyDefensePanel({ onNotice }: SupplyDefensePanelProps) {
  const { activeStoreId, storeHeaders, setPendingCounts, activeBrand } = useWorkbenchState();
  const [data, setData] = useState<SupplyDefenseResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  const loadSupplyDefense = useCallback(async () => {
    setLoading(true);
    setLocalError(null);
    try {
      const res = await fetch("/api/v2/fulfillment/supply-defense", { cache: "no-store", headers: storeHeaders });
      if (!res.ok) {
        setLocalError(`暂时无法加载供应链与抗辩体检（${res.status}）`);
        return;
      }
      setData((await res.json()) as SupplyDefenseResponse);
    } catch {
      setLocalError("网络异常，暂时无法读取补货与发货前地址核对数据。");
    } finally {
      setLoading(false);
    }
  }, [storeHeaders]);

  useEffect(() => {
    void loadSupplyDefense();
  }, [activeStoreId, loadSupplyDefense]);

  const handlePoReplenish = async (row: PoRecommendationRow) => {
    setBusyKey(`po:${row.sku}`);
    const qty = row.recommended_po_qty > 0 ? row.recommended_po_qty : row.moq;
    try {
      const res = await fetch("/api/v2/fulfillment/proposals/po-replenish", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ sku: row.sku, po_qty: qty, actor_id: activeBrand.operator_handle }),
      });
      const payload = (await res.json()) as PoReplenishProposalResponse & { detail?: string };
      if (!res.ok) { onNotice?.({ tone: "error", title: "补货申请未提交", detail: payload.detail ?? `操作失败（${res.status}）` }); return; }
      setData(payload.supply_defense);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      onNotice?.({ tone: "success", title: `已生成 ${row.sku} 补货建议申请（${qty} 件）`, detail: "已送入「待我确认」，确认后执行并支持留痕追踪。", proposalId: payload.proposal_id });
    } catch { onNotice?.({ tone: "error", title: "网络异常", detail: "补货申请未能提交，请重试。" }); }
    finally { setBusyKey(null); }
  };

  const handleAddressFix = async (row: AddressFixFinding) => {
    setBusyKey(`addr:${row.order_id}`);
    try {
      const res = await fetch("/api/v2/fulfillment/proposals/address-fix", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ order_id: row.order_id, suggested_address: row.suggested_fix, actor_id: activeBrand.operator_handle }),
      });
      const payload = (await res.json()) as AddressFixProposalResponse & { detail?: string };
      if (!res.ok) { onNotice?.({ tone: "error", title: "地址修正未提交", detail: payload.detail ?? `操作失败（${res.status}）` }); return; }
      setData(payload.supply_defense);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      onNotice?.({ tone: "success", title: `已提交订单 ${row.order_id} 发货前地址纠错申请`, detail: "已推送至「待我确认」，避免错发退回与二次运费损失。", proposalId: payload.proposal_id });
    } catch { onNotice?.({ tone: "error", title: "网络异常", detail: "地址修正未能提交，请重试。" }); }
    finally { setBusyKey(null); }
  };

  if (loading && !data) {
    return (
      <div className="rounded-lg bg-cream-soft border border-hairline-cream p-6 text-center text-xs text-on-cream-muted">
        正在加载补货采购建议、发货前地址纠错与拒付抗辩证据包数据…
      </div>
    );
  }

  if (localError && !data) {
    return (
      <div className="rounded-lg bg-error-soft border border-error p-5 flex flex-wrap items-center justify-between gap-3 text-xs text-error">
        <span>{localError}</span>
        <button
          type="button"
          onClick={() => void loadSupplyDefense()}
          className="min-h-[36px] px-4 py-1.5 rounded-pill bg-cream border border-error text-error font-semibold cursor-pointer whitespace-nowrap"
        >
          重新加载
        </button>
      </div>
    );
  }

  if (!data) return null;

  const poRows = data.po_recommendations?.rows ?? [];
  const cartonSummary = data.carton_check_summary;
  const blockedCartons = cartonSummary?.blocked_shipments ?? 0;
  const cartonFindings = cartonSummary?.findings ?? [];
  const addressRows = data.address_fixes?.findings ?? [];
  const chargebacks = data.chargeback_packs ?? [];

  return (
    <div className="space-y-5" data-testid="supply-defense-panel">
      {/* 1. 补货采购建议（含交期与起订量）+ 多箱核对 */}
      <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-xl font-semibold text-on-cream">补货采购建议（含交期与起订量）</h2>
            <p className="text-xs text-on-cream-muted mt-0.5">综合到岸成本、运输方式与起订量测算补货建议，并联动多箱核对状态防漏发</p>
          </div>
          <span
            className={[
              "inline-flex items-center gap-1.5 px-3 py-1 rounded-pill text-xs font-semibold whitespace-nowrap",
              blockedCartons > 0 ? "bg-gold text-on-gold" : "bg-primary-20 text-primary-80",
            ].join(" ")}
          >
            <StitchIcon name={blockedCartons > 0 ? "alert" : "check"} size={13} />
            <span>{blockedCartons > 0 ? `多箱核对拦截：${blockedCartons} 票缺箱` : "多箱核对全部齐套"}</span>
          </span>
        </div>

        {cartonFindings.length > 0 ? (
          <div className="px-5 py-2.5 bg-error-soft border-b border-error/30 text-xs text-error font-medium">
            多箱核对提醒：{cartonFindings[0].reason_plain}
          </div>
        ) : null}

        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[700px] text-sm">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-3 px-5 font-semibold">商品与到岸成本</th>
                <th className="py-3 px-4 font-semibold whitespace-nowrap">运输与起订量</th>
                <th className="py-3 px-4 font-semibold whitespace-nowrap">可用库存与补货建议</th>
                <th className="py-3 px-4 font-semibold whitespace-nowrap">多箱核对</th>
                <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream">
              {poRows.map((row) => {
                const hasCartonBlock = cartonFindings.some((f) => f.bundle_sku === row.sku || f.expected_sku === row.sku);
                return (
                  <tr key={row.sku} className="hover:bg-cream-soft/50">
                    <td className="py-4 px-5">
                      <div className="font-semibold text-on-cream">{row.title}</div>
                      <div className="font-mono text-xs text-on-cream-muted tabular-nums mt-0.5">
                        {row.sku} · 到岸 {row.landed_cost_display}/件（{Number(row.cost_delta_pct) >= 0 ? "+" : ""}{Number(row.cost_delta_pct).toFixed(1)}%）
                      </div>
                    </td>
                    <td className="py-4 px-4 font-mono text-xs text-on-cream tabular-nums whitespace-nowrap">
                      <div>{row.freight_mode === "AIR" ? "空运加急" : "海运常规"}</div>
                      <div className="text-on-cream-muted mt-0.5">起订 {row.moq} 件</div>
                    </td>
                    <td className="py-4 px-4 text-xs whitespace-nowrap">
                      <div className="font-mono font-semibold text-on-cream tabular-nums">
                        可用 {row.available_qty} 件 · 约 {Number(row.days_until_stockout).toFixed(1)} 天
                      </div>
                      <div className={row.needs_replenishment ? "text-primary font-semibold mt-0.5 font-mono tabular-nums" : "text-on-cream-muted mt-0.5 font-mono tabular-nums"}>
                        {row.needs_replenishment ? `补货建议 ${row.recommended_po_qty} 件 · ${row.estimated_po_capital_display}` : "库存高于补货点"}
                      </div>
                    </td>
                    <td className="py-4 px-4 whitespace-nowrap">
                      <span
                        className={[
                          "inline-flex px-3 py-0.5 rounded-pill text-xs font-semibold border whitespace-nowrap",
                          hasCartonBlock ? "bg-error-soft text-error border-error/40" : "bg-primary-20 text-primary-80 border-primary-40",
                        ].join(" ")}
                      >
                        {hasCartonBlock ? "多箱核对缺箱" : "多箱核对齐套"}
                      </span>
                    </td>
                    <td className="py-4 px-5 text-right whitespace-nowrap">
                      {row.linked_proposal_id ? (
                        <Link
                          href={`/approvals?proposal=${encodeURIComponent(row.linked_proposal_id)}`}
                          className="inline-flex items-center gap-1 min-h-[40px] px-4 py-1.5 rounded-pill bg-store-green text-on-store-green text-xs font-semibold whitespace-nowrap"
                        >
                          <span>已送审</span>
                          <StitchIcon name="arrowRight" size={12} />
                        </Link>
                      ) : (
                        <button
                          type="button"
                          disabled={busyKey === `po:${row.sku}`}
                          onClick={() => void handlePoReplenish(row)}
                          className="min-h-[40px] px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                        >
                          {busyKey === `po:${row.sku}` ? "提交中..." : "生成补货申请"}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* 2. 发货前地址纠错 */}
      <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-xl font-semibold text-on-cream">发货前地址纠错</h2>
            <p className="text-xs text-on-cream-muted mt-0.5">出库前自动拦截缺门牌室号、邮政信箱大件或邮编不匹配的订单，减少退件附加费</p>
          </div>
          <span className="font-mono text-xs text-on-cream-muted tabular-nums whitespace-nowrap">待处理 {addressRows.length} 单</span>
        </div>

        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[700px] text-sm">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-3 px-5 font-semibold whitespace-nowrap">订单与收件人</th>
                <th className="py-3 px-4 font-semibold whitespace-nowrap">风险等级</th>
                <th className="py-3 px-4 font-semibold">原填地址</th>
                <th className="py-3 px-4 font-semibold">建议修正方案</th>
                <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream">
              {addressRows.map((row) => (
                <tr key={row.order_id} className="hover:bg-cream-soft/50">
                  <td className="py-4 px-5 whitespace-nowrap">
                    <div className="font-mono font-semibold text-on-cream">{row.order_id}</div>
                    <div className="text-xs text-on-cream-muted mt-0.5">{row.recipient_name}</div>
                  </td>
                  <td className="py-4 px-4 whitespace-nowrap">
                    <span
                      className={[
                        "inline-flex px-3 py-0.5 rounded-pill text-xs font-semibold border whitespace-nowrap",
                        row.severity === "BLOCKING" ? "bg-error-soft text-error border-error/40" : "bg-secondary-80/35 text-secondary-20 border-gold/50",
                      ].join(" ")}
                    >
                      {row.severity === "BLOCKING" ? "硬拦截待修正" : "建议补齐门牌"}
                    </span>
                  </td>
                  <td className="py-4 px-4 text-xs text-on-cream-muted max-w-[200px]">{row.original_address}</td>
                  <td className="py-4 px-4 text-xs text-on-cream font-medium max-w-[240px]">{row.suggested_fix}</td>
                  <td className="py-4 px-5 text-right whitespace-nowrap">
                    {row.linked_proposal_id ? (
                      <Link
                        href={`/approvals?proposal=${encodeURIComponent(row.linked_proposal_id)}`}
                        className="inline-flex items-center gap-1 min-h-[40px] px-4 py-1.5 rounded-pill bg-store-green text-on-store-green text-xs font-semibold whitespace-nowrap"
                      >
                        <span>已送审</span>
                        <StitchIcon name="arrowRight" size={12} />
                      </Link>
                    ) : (
                      <button
                        type="button"
                        disabled={busyKey === `addr:${row.order_id}`}
                        onClick={() => void handleAddressFix(row)}
                        className="min-h-[40px] px-4 py-1.5 rounded-pill bg-gold text-on-gold text-xs font-semibold cursor-pointer hover:bg-secondary-80 whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                      >
                        {busyKey === `addr:${row.order_id}` ? "提交中..." : "申请修正地址"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 3. 拒付抗辩证据包就绪度 */}
      <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-xl font-semibold text-on-cream">拒付抗辩证据包就绪度</h2>
            <p className="text-xs text-on-cream-muted mt-0.5">核验地址与签收证明完整度，关键凭证缺失时硬拦截并提示待补齐证明，绝不杜撰材料</p>
          </div>
          <span className="font-mono text-xs text-on-cream-muted tabular-nums whitespace-nowrap">共 {chargebacks.length} 笔争议</span>
        </div>

        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[700px] text-sm">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-3 px-5 font-semibold whitespace-nowrap">争议订单与金额</th>
                <th className="py-3 px-4 font-semibold whitespace-nowrap">争议原因</th>
                <th className="py-3 px-4 font-semibold">地址与签收证明</th>
                <th className="py-3 px-4 font-semibold whitespace-nowrap">抗辩就绪分</th>
                <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">提交状态</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream">
              {chargebacks.map((pack) => {
                const missingLabels = (pack.missing_evidence_items ?? []).map((m) => PROOF_LABELS[m] ?? m);
                return (
                  <tr key={pack.order_id} className="hover:bg-cream-soft/50">
                    <td className="py-4 px-5 whitespace-nowrap">
                      <div className="font-mono font-semibold text-on-cream">{pack.order_id}</div>
                      <div className="font-mono text-xs text-error font-semibold tabular-nums mt-0.5">{pack.dispute_amount_display}</div>
                    </td>
                    <td className="py-4 px-4 text-xs text-on-cream whitespace-nowrap">
                      {DISPUTE_LABELS[pack.dispute_reason] ?? pack.dispute_reason}
                    </td>
                    <td className="py-4 px-4 text-xs text-on-cream-muted max-w-[270px]">
                      <div className="text-on-cream font-medium">{pack.rebuttal_sections?.[0] ?? pack.summary_plain}</div>
                      {missingLabels.length > 0 ? (
                        <div className="mt-1 text-error font-semibold">待补齐证明：{missingLabels.join("、")}</div>
                      ) : null}
                    </td>
                    <td className="py-4 px-4 font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
                      {pack.win_readiness_score} / 100
                    </td>
                    <td className="py-4 px-5 text-right whitespace-nowrap">
                      <span
                        className={[
                          "inline-flex px-3 py-1 rounded-pill text-xs font-semibold border whitespace-nowrap",
                          pack.status === "READY_TO_SUBMIT" ? "bg-primary-20 text-primary-80 border-primary-40" : "bg-error-soft text-error border-error/40",
                        ].join(" ")}
                      >
                        {pack.status === "READY_TO_SUBMIT" ? pack.status_label_plain : "待补齐证明"}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
