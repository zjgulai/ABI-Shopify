"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { formatPlainActionError } from "@/lib/plainError";
import type {
  CommercialLeaksResponse,
  CreatorEconomicsRow,
  DisableLeakedCodeResponse,
  LeakedDiscountFinding,
} from "@/lib/wave10Types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

interface CommercialLeakagePanelProps {
  onNotice?: (notice: { tone: "success" | "error"; title: string; detail: string }) => void;
}

const SCOPE_LABELS: Record<string, string> = {
  VIP_ONLY: "VIP 老客私密回馈码",
  KOL_EXCLUSIVE: "达人专属私密码",
  FIRST_ORDER: "新客首单专属码",
  INTERNAL_STAFF: "内部员工专享码",
};

function creatorBadgeClass(verdict: CreatorEconomicsRow["verdict"]): string {
  switch (verdict) {
    case "SCALE":
      return "bg-primary-20 text-primary-80 border-primary-40";
    case "RENEGOTIATE":
      return "bg-secondary-80/35 text-secondary-20 border-gold/50";
    case "STOP":
      return "bg-error-soft text-error border-error/40";
  }
}

export function CommercialLeakagePanel({ onNotice }: CommercialLeakagePanelProps) {
  const {
    activeStoreId,
    storeHeaders,
    setPendingCounts,
    activeBrand,
    activeStore,
    currentOperator,
    sessionRevision,
  } = useWorkbenchState();
  const [data, setData] = useState<CommercialLeaksResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyCode, setBusyCode] = useState<string | null>(null);
  const [lastProposalId, setLastProposalId] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const loadCommercialLeaks = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await fetch("/api/v2/growth/commercial-leaks", { cache: "no-store", headers: storeHeaders });
      if (!res.ok) {
        setLoadError(`无法加载折扣码防泄露与达人盈亏数据（${res.status}）`);
        return;
      }
      setData((await res.json()) as CommercialLeaksResponse);
    } catch {
      setLoadError("网络异常，暂时无法获取私密折扣码与达人合作盈亏数据。");
    } finally {
      setLoading(false);
    }
  }, [storeHeaders]);

  useEffect(() => {
    setLastProposalId(null);
    void loadCommercialLeaks();
  }, [activeStoreId, sessionRevision, loadCommercialLeaks]);

  const handleDisableCode = async (row: LeakedDiscountFinding) => {
    setBusyCode(row.code);
    try {
      const res = await fetch("/api/v2/growth/proposals/disable-leaked-code", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({
          code: row.code,
          reason: row.reason_plain,
          actor_id: currentOperator.operator_id,
        }),
      });
      const payload = (await res.json()) as DisableLeakedCodeResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "请稍后重试。", "submit");
        onNotice?.({ tone: "error", title: plain.title, detail: plain.detail });
        return;
      }
      setData(payload.commercial_leaks);
      setLastProposalId(payload.proposal_id);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      onNotice?.({
        tone: "success",
        title: `已提交「停用泄露折扣码 ${row.code}」申请`,
        detail: "已加入「待我确认」，审核通过后立即生效并支持一键撤回。",
      });
    } catch {
      onNotice?.({ tone: "error", title: "网络异常", detail: "无法提交折扣码停用申请。" });
    } finally {
      setBusyCode(null);
    }
  };

  if (loading && !data) {
    return (
      <div className="rounded-lg bg-cream-soft border border-hairline-cream p-6 text-center text-xs text-on-cream-muted">
        正在核查私密折扣码泄露与达人合作真实盈亏…
      </div>
    );
  }

  if (loadError && !data) {
    return (
      <div className="rounded-lg bg-error-soft border border-error p-5 flex flex-wrap items-center justify-between gap-3 text-xs text-error">
        <span>{loadError}</span>
        <button
          type="button"
          onClick={() => void loadCommercialLeaks()}
          className="min-h-[36px] px-4 py-1.5 rounded-pill bg-cream border border-error text-error font-semibold cursor-pointer whitespace-nowrap"
        >
          重试加载
        </button>
      </div>
    );
  }

  if (!data) return null;

  const sym = data.context?.currency_symbol || activeStore.currency_symbol;
  const floorText = Number(data.cm3_floor_pct ?? activeBrand.cm3_floor_pct).toFixed(1);
  const findings = data.leaked_discounts?.findings ?? [];
  const creatorRows = data.creator_economics?.rows ?? [];

  return (
    <div className="space-y-5" data-testid="commercial-leakage-panel">
      {lastProposalId ? (
        <div
          role="status"
          className="rounded-card bg-store-green text-on-store-green border border-primary-40 px-5 py-3 flex flex-wrap items-center justify-between gap-3 text-xs font-semibold"
        >
          <span className="inline-flex items-center gap-2">
            <StitchIcon name="check" size={14} />
            <span>已生成折扣码停用审批单（{lastProposalId}），左侧待确认角标已更新。</span>
          </span>
          <Link href={`/approvals?proposal=${encodeURIComponent(lastProposalId)}`} className="inline-flex items-center gap-1 text-secondary-80 underline whitespace-nowrap">
            <span>前往待我确认</span>
            <StitchIcon name="arrowRight" size={12} />
          </Link>
        </div>
      ) : null}

      {/* 卡片 1：私密折扣码泄露拦截（<= 5 列） */}
      <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-xl font-semibold text-on-cream">私密折扣码泄露拦截</h2>
            <p className="text-xs text-on-cream-muted mt-0.5">自动识别被比价插件抓取、非目标客群滥用或折扣超限的内部码与达人专属码</p>
          </div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-error-soft text-error border border-error/40 font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
            <StitchIcon name="alert" size={12} />
            <span>累计失血 {data.total_profit_bleed_display}</span>
          </span>
        </div>

        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[680px] text-sm">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-3 px-5 font-semibold whitespace-nowrap">折扣码与原定范围</th>
                <th className="py-3 px-4 font-semibold">异常原因</th>
                <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">非目标客群占比</th>
                <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">预估利润失血</th>
                <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream">
              {findings.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-xs text-on-cream-muted">当前站点未检测到折扣码外泄异常。</td>
                </tr>
              ) : (
                findings.map((row) => (
                  <tr key={row.code} className="hover:bg-cream-soft/60 transition-colors motion-fast">
                    <td className="py-4 px-5">
                      <div className="font-mono font-semibold text-on-cream">{row.code}</div>
                      <div className="text-xs text-on-cream-muted mt-0.5">
                        {SCOPE_LABELS[row.scope_type] ?? "受限私密码"} · 核销 {row.total_redemptions} 次
                      </div>
                    </td>
                    <td className="py-4 px-4 text-xs text-on-cream max-w-[260px]">{row.reason_plain}</td>
                    <td className="py-4 px-4 text-right font-mono text-xs font-semibold text-error tabular-nums whitespace-nowrap">
                      {Number(row.non_target_share_pct).toFixed(1)}%
                    </td>
                    <td className="py-4 px-4 text-right font-mono font-semibold text-error tabular-nums whitespace-nowrap">
                      {row.estimated_profit_bleed_display ?? `${sym}${Number(row.estimated_profit_bleed).toFixed(2)}`}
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
                          disabled={busyCode === row.code}
                          onClick={() => void handleDisableCode(row)}
                          data-testid={`disable-leaked-code-${row.code}`}
                          className="min-h-[40px] px-4 py-1.5 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                        >
                          {busyCode === row.code ? "提交中..." : "申请停用"}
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

      {/* 卡片 2：达人合作真实盈亏（<= 5 列） */}
      <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
        <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-xl font-semibold text-on-cream">达人合作真实盈亏</h2>
            <p className="text-xs text-on-cream-muted mt-0.5">扣除退货退款、寄样成本、固定坑位费及阶梯净佣金后，对照品牌利润底线核算真实净利</p>
          </div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-primary-20 text-primary-80 font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
            <StitchIcon name="shield" size={12} />
            <span>利润底线 {floorText}%</span>
          </span>
        </div>

        <div className="overflow-x-auto workbench-scroll">
          <table className="w-full text-left border-collapse min-w-[700px] text-sm">
            <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
              <tr>
                <th className="py-3 px-5 font-semibold whitespace-nowrap">达人与渠道</th>
                <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">退货后净实收</th>
                <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">全口径投入成本</th>
                <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">真实净利率（底线 {floorText}%）</th>
                <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">合作结论</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline-cream">
              {creatorRows.map((creator) => (
                <tr key={creator.creator_id} className="hover:bg-cream-soft/60 transition-colors motion-fast">
                  <td className="py-4 px-5">
                    <div className="font-semibold text-on-cream">{creator.creator_handle}</div>
                    <div className="text-xs text-on-cream-muted mt-0.5">{creator.channel}</div>
                  </td>
                  <td className="py-4 px-4 text-right font-mono font-semibold text-on-cream tabular-nums whitespace-nowrap">
                    {creator.net_settled_revenue_display}
                  </td>
                  <td className="py-4 px-4 text-right">
                    <div className="font-mono font-semibold text-on-cream tabular-nums whitespace-nowrap">
                      {creator.total_all_in_cost_display}
                    </div>
                    <div className="text-[11px] text-on-cream-muted font-mono tabular-nums mt-0.5">
                      寄样 {sym}{Number(creator.seeding_total_cost).toFixed(0)} · 坑位 {sym}{Number(creator.flat_retainer_fee).toFixed(0)} · 净佣 {sym}{Number(creator.effective_commission).toFixed(0)}
                    </div>
                  </td>
                  <td className="py-4 px-4 text-right font-mono tabular-nums whitespace-nowrap">
                    <div
                      className={[
                        "font-semibold",
                        creator.verdict === "SCALE" ? "text-primary" : creator.verdict === "STOP" ? "text-error" : "text-secondary-20",
                      ].join(" ")}
                    >
                      {Number(creator.true_net_margin_pct).toFixed(1)}%
                    </div>
                    <div className="text-[11px] text-on-cream-muted mt-0.5">净贡献 {creator.true_net_contribution_display}</div>
                  </td>
                  <td className="py-4 px-5 text-right whitespace-nowrap">
                    <span className={["inline-flex px-3 py-1 rounded-pill border text-xs font-semibold whitespace-nowrap", creatorBadgeClass(creator.verdict)].join(" ")}>
                      {creator.verdict_label_plain}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
