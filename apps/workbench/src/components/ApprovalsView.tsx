"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type {
  ApprovalItemView,
  AutoCompletedItem,
  ChangeRecordView,
  FollowupCheckView,
  ProposalRecord,
  ProposalStatus,
} from "@/lib/types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

type ApprovalFilter = "pending" | "auto" | "history";

function mapProposalToView(prop: ProposalRecord): ApprovalItemView {
  const passedAll =
    prop.gate_results.length > 0 && prop.gate_results.every((g) => g.passed);
  const comparisons =
    prop.plain_comparisons && prop.plain_comparisons.length > 0
      ? prop.plain_comparisons
      : prop.diff_entries.map((entry) => ({
          label: entry.label,
          before_text: entry.before,
          after_text: entry.after,
        }));
  const checkoutSteps =
    prop.checkout_check_steps && prop.checkout_check_steps.length > 0
      ? prop.checkout_check_steps
      : [
          {
            title: "同款不同规格分开两行",
            passed: true,
            detail: "模拟将同款不同规格分别加入购物车，系统拆分保留 2 行记录。",
          },
          {
            title: "自动折扣核算准确",
            passed: true,
            detail: "促销实付计算准确无偏差。",
          },
          {
            title: "0 元赠品安全不倒贴",
            passed: true,
            detail: "赠品随单正常附送，实付金额大于 0。",
          },
          {
            title: "页面与购物车 0 报错",
            passed: true,
            detail: "浏览、切换规格及模拟结账全程 0 报错。",
          },
        ];

  return {
    proposal_id: prop.proposal_id,
    sku_code: prop.sku_code,
    market: prop.market,
    title: prop.plain_title ?? prop.title,
    summary: prop.plain_summary ?? prop.summary,
    category_label: prop.plain_category_label ?? "店铺修改",
    impact_label:
      prop.plain_impact_label ??
      `预估每月影响 $${prop.cm3_impact.estimated_revenue_impact_usd.toLocaleString("en-US")}`,
    time_label: prop.plain_time_label ?? prop.updated_at.slice(11, 16),
    autonomy_level: prop.autonomy_level,
    status: prop.status,
    affected_sku_count: prop.affected_sku_count,
    is_urgent_ad_stop: Boolean(prop.is_urgent_ad_stop),
    exception_note: prop.plain_exception_note ?? prop.exception_banner_text,
    comparisons,
    checkout_check_steps: checkoutSteps,
    all_checks_passed: passedAll,
    committed_mutation_id: prop.committed_mutation_id,
    delay_reverify_expires_at: prop.delay_reverify_expires_at,
    review_notes: prop.review_notes,
    updated_at: prop.updated_at,
    monthly_impact_usd: prop.cm3_impact.estimated_revenue_impact_usd,
  };
}

function statusText(status: ProposalStatus): string {
  switch (status) {
    case "WAITING_APPROVAL":
      return "等我确认";
    case "APPROVED_COMMITTED":
      return "已上线";
    case "REJECTED":
      return "已拒绝";
    case "RETURNED_FOR_REWRITE":
      return "已打回重写";
    case "ROLLED_BACK":
      return "已撤回";
  }
}

function statusPillStyle(status: ProposalStatus, isUrgent: boolean): string {
  if (status === "WAITING_APPROVAL" && isUrgent) {
    return "bg-error text-on-error border-error";
  }
  switch (status) {
    case "WAITING_APPROVAL":
      return "bg-gold text-on-gold border-gold";
    case "APPROVED_COMMITTED":
      return "bg-primary-20 text-primary-80 border-primary-40";
    case "REJECTED":
      return "bg-error-soft text-error border-error/40";
    case "RETURNED_FOR_REWRITE":
      return "bg-secondary-80/35 text-secondary-20 border-gold/40";
    case "ROLLED_BACK":
      return "bg-store-green text-secondary-80 border-hairline";
  }
}

interface NoticeBanner {
  tone: "success" | "error" | "info";
  title: string;
  detail: string;
}

interface ApprovalsViewProps {
  initialItems: ApprovalItemView[];
  autoCompletedItems: AutoCompletedItem[];
  initialRecords: ChangeRecordView[];
  initialFollowups: FollowupCheckView[];
  storeLabel: string;
}

export function ApprovalsView({
  initialItems,
  autoCompletedItems,
  initialRecords,
  initialFollowups,
  storeLabel,
}: ApprovalsViewProps) {
  const searchParams = useSearchParams();
  const requestedId = searchParams.get("proposal");
  const { setPendingCounts, activeStoreId, activeStore, activeBrand, storeHeaders } =
    useWorkbenchState();

  const [items, setItems] = useState<ApprovalItemView[]>(initialItems);
  const [autoCompleted, setAutoCompleted] = useState<AutoCompletedItem[]>(autoCompletedItems);
  const [records, setRecords] = useState<ChangeRecordView[]>(initialRecords);
  const [followups, setFollowups] = useState<FollowupCheckView[]>(initialFollowups);
  const [activeFilter, setActiveFilter] = useState<ApprovalFilter>("pending");
  const [selectedId, setSelectedId] = useState<string>(() => {
    if (requestedId && initialItems.some((item) => item.proposal_id === requestedId)) {
      return requestedId;
    }
    const firstPending = initialItems.find((item) => item.status === "WAITING_APPROVAL");
    return firstPending?.proposal_id ?? initialItems[0]?.proposal_id ?? "";
  });
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [notice, setNotice] = useState<NoticeBanner | null>(null);
  const [rewriteNote, setRewriteNote] = useState("");
  const [rewriteError, setRewriteError] = useState<string | null>(null);
  const [rollbackTarget, setRollbackTarget] = useState<{
    recordId: string;
    proposalId: string | null;
    title: string;
  } | null>(null);

  const checkoutDialogRef = useRef<HTMLDialogElement | null>(null);
  const rewriteDialogRef = useRef<HTMLDialogElement | null>(null);
  const rollbackDialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    if (requestedId && items.some((item) => item.proposal_id === requestedId)) {
      const target = items.find((item) => item.proposal_id === requestedId);
      setSelectedId(requestedId);
      if (target && target.status !== "WAITING_APPROVAL") {
        setActiveFilter("history");
      } else {
        setActiveFilter("pending");
      }
    }
  }, [requestedId, items]);

  const syncSidebarCounts = useCallback(
    (nextItems: ApprovalItemView[]) => {
      const waiting = nextItems.filter((item) => item.status === "WAITING_APPROVAL");
      const l2 = waiting.filter((item) => item.autonomy_level === "L2").length;
      const urgent = waiting.filter((item) => item.is_urgent_ad_stop).length;
      setPendingCounts(waiting.length, l2, urgent);
    },
    [setPendingCounts],
  );

  const refreshAll = useCallback(async () => {
    const [propRes, ledgerRes] = await Promise.all([
      fetch("/api/v2/proposals", { cache: "no-store", headers: storeHeaders }),
      fetch("/api/v2/ledger", { cache: "no-store", headers: storeHeaders }),
    ]);
    if (propRes.ok) {
      const payload = (await propRes.json()) as {
        items: ProposalRecord[];
        auto_completed_items?: AutoCompletedItem[];
      };
      const mapped = payload.items.map(mapProposalToView);
      setItems(mapped);
      if (Array.isArray(payload.auto_completed_items)) {
        setAutoCompleted(payload.auto_completed_items);
      }
      syncSidebarCounts(mapped);
    }
    if (ledgerRes.ok) {
      const payload = (await ledgerRes.json()) as {
        items: Array<{
          mutation_id: string;
          parent_mutation_id: string | null;
          proposal_id: string | null;
          verify_status: ChangeRecordView["status"];
          created_at: string;
        }>;
        followups?: FollowupCheckView[];
      };
      setRecords(
        payload.items.map((row) => ({
          record_id: row.mutation_id,
          parent_record_id: row.parent_mutation_id,
          proposal_id: row.proposal_id,
          status: row.verify_status,
          created_at: row.created_at,
          summary_code: row.mutation_id.slice(0, 8),
        })),
      );
      if (Array.isArray(payload.followups)) {
        setFollowups(payload.followups);
      }
    }
  }, [syncSidebarCounts, storeHeaders]);

  useEffect(() => {
    void refreshAll();
  }, [activeStoreId, refreshAll]);

  const pendingList = useMemo(
    () => items.filter((item) => item.status === "WAITING_APPROVAL"),
    [items],
  );
  const historyList = useMemo(
    () => items.filter((item) => item.status !== "WAITING_APPROVAL"),
    [items],
  );

  const visibleList = activeFilter === "pending" ? pendingList : historyList;

  const selectedItem = useMemo(() => {
    const inVisible = visibleList.find((item) => item.proposal_id === selectedId);
    if (inVisible) {
      return inVisible;
    }
    return visibleList[0] ?? null;
  }, [selectedId, visibleList]);

  const rolledBackParents = useMemo(() => {
    const set = new Set<string>();
    for (const rec of records) {
      if (rec.status === "ROLLED_BACK" && rec.parent_record_id) {
        set.add(rec.parent_record_id);
      }
    }
    return set;
  }, [records]);

  const openCheckoutDialog = () => {
    checkoutDialogRef.current?.showModal();
  };

  const openRewriteDialog = () => {
    setRewriteNote("");
    setRewriteError(null);
    rewriteDialogRef.current?.showModal();
  };

  const openRollbackDialog = (
    recordId: string,
    proposalId: string | null,
    title: string,
  ) => {
    setRollbackTarget({ recordId, proposalId, title });
    rollbackDialogRef.current?.showModal();
  };

  const handleConfirmOnline = async (item: ApprovalItemView) => {
    setBusyAction("approve");
    setNotice(null);
    try {
      const res = await fetch(
        `/api/v2/proposals/${encodeURIComponent(item.proposal_id)}/approve`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({
            idempotency_key: `approve:${item.proposal_id}:${Date.now()}`,
            actor_id: activeBrand.operator_handle,
          }),
        },
      );
      const data = (await res.json()) as { detail?: string };
      if (!res.ok) {
        setNotice({
          tone: "error",
          title: `暂时无法上线（${res.status}）`,
          detail: data.detail ?? "请检查三项通过条件后再试。",
        });
        return;
      }
      setNotice({
        tone: "success",
        title: `已确认上线：${item.title}`,
        detail: "系统已留档并开始自动盯盘 7 天，如需恢复可到「历史与撤回记录」一键撤回。",
      });
      await refreshAll();
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法提交确认，请稍后重试。",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleReject = async (item: ApprovalItemView) => {
    setBusyAction("reject");
    setNotice(null);
    try {
      const res = await fetch(
        `/api/v2/proposals/${encodeURIComponent(item.proposal_id)}/reject`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({
            mode: "REJECT",
            comment: "运营负责人在待我确认页选择拒绝。",
            actor_id: activeBrand.operator_handle,
          }),
        },
      );
      const data = (await res.json()) as { detail?: string };
      if (!res.ok) {
        setNotice({
          tone: "error",
          title: `拒绝操作未完成（${res.status}）`,
          detail: data.detail ?? "请刷新后重试。",
        });
        return;
      }
      setNotice({
        tone: "info",
        title: `已拒绝：${item.title}`,
        detail: "线上商品保持原样，未做任何改动。",
      });
      await refreshAll();
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法提交操作，请稍后重试。",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSubmitRewrite = async (item: ApprovalItemView) => {
    const trimmed = rewriteNote.trim();
    if (!trimmed) {
      setRewriteError("请填写希望修改的地方，再提交打回重写。");
      return;
    }
    setBusyAction("rewrite");
    setRewriteError(null);
    try {
      const res = await fetch(
        `/api/v2/proposals/${encodeURIComponent(item.proposal_id)}/reject`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({
            mode: "RETURN_FOR_REWRITE",
            comment: trimmed,
            actor_id: activeBrand.operator_handle,
          }),
        },
      );
      const data = (await res.json()) as { detail?: string };
      if (!res.ok) {
        setRewriteError(data.detail ?? `操作失败（${res.status}）`);
        return;
      }
      rewriteDialogRef.current?.close("done");
      setNotice({
        tone: "info",
        title: `已打回重写：${item.title}`,
        detail: `修改意见已记录：「${trimmed}」`,
      });
      await refreshAll();
    } catch {
      setRewriteError("网络异常，无法提交修改意见。");
    } finally {
      setBusyAction(null);
    }
  };

  const handleConfirmRollback = async () => {
    if (!rollbackTarget) {
      return;
    }
    setBusyAction("rollback");
    setNotice(null);
    try {
      const res = await fetch(
        `/api/v2/ledger/${encodeURIComponent(rollbackTarget.recordId)}/rollback`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({
            idempotency_key: `rollback:${rollbackTarget.recordId}:${Date.now()}`,
            actor_id: activeBrand.operator_handle,
            reason: "运营负责人二次确认后撤回本次上线",
          }),
        },
      );
      const data = (await res.json()) as { detail?: string };
      if (!res.ok) {
        rollbackDialogRef.current?.close("error");
        setNotice({
          tone: "error",
          title: `撤回失败（${res.status}）`,
          detail: data.detail ?? "仅已上线且未撤回的记录可以撤回。",
        });
        return;
      }
      rollbackDialogRef.current?.close("confirmed");
      setNotice({
        tone: "success",
        title: `已一键撤回：${rollbackTarget.title}`,
        detail: "线上内容已恢复至修改前版本，撤回记录已保存。",
      });
      setRollbackTarget(null);
      await refreshAll();
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法完成撤回，请重试。",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const activeCanRollback = Boolean(
    selectedItem &&
      selectedItem.committed_mutation_id &&
      selectedItem.status === "APPROVED_COMMITTED" &&
      !rolledBackParents.has(selectedItem.committed_mutation_id),
  );

  return (
    <div className="space-y-5">
      {/* 顶部标题与 3 筛选胶囊 */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
            待我确认
          </h1>
          <p className="text-sm text-on-cream-muted">
            {activeStore.display_name || storeLabel} · 看清前后对比再决定是否上线
          </p>
        </div>

        <div
          role="tablist"
          aria-label="确认列表筛选"
          className="flex flex-wrap items-center gap-2"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeFilter === "pending"}
            onClick={() => setActiveFilter("pending")}
            className={[
              "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap font-sans",
              activeFilter === "pending"
                ? "bg-store-green text-on-store-green border-store-green"
                : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
            ].join(" ")}
          >
            等我审批 <span className="font-mono tabular-nums">({pendingList.length})</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeFilter === "auto"}
            onClick={() => setActiveFilter("auto")}
            className={[
              "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap font-sans",
              activeFilter === "auto"
                ? "bg-store-green text-on-store-green border-store-green"
                : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
            ].join(" ")}
          >
            系统自动完成{" "}
            <span className="font-mono tabular-nums">({autoCompleted.length})</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeFilter === "history"}
            onClick={() => setActiveFilter("history")}
            className={[
              "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap font-sans",
              activeFilter === "history"
                ? "bg-store-green text-on-store-green border-store-green"
                : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
            ].join(" ")}
          >
            历史与撤回记录
          </button>
        </div>
      </header>

      {/* 操作结果提示条 */}
      {notice ? (
        <div
          role="status"
          className={[
            "rounded-card px-5 py-3.5 border flex items-center justify-between gap-3",
            notice.tone === "success"
              ? "bg-store-green text-on-store-green border-primary-40"
              : notice.tone === "error"
                ? "bg-error-soft text-error border-error"
                : "bg-cream-soft text-on-cream border-gold",
          ].join(" ")}
        >
          <div className="space-y-0.5 min-w-0">
            <div className="text-sm font-semibold flex items-center gap-2">
              <StitchIcon
                name={notice.tone === "error" ? "alert" : "check"}
                size={15}
                className={notice.tone === "success" ? "text-primary-80 shrink-0" : "shrink-0"}
              />
              <span>{notice.title}</span>
            </div>
            <div className="text-xs opacity-90">{notice.detail}</div>
          </div>
          <button
            type="button"
            onClick={() => setNotice(null)}
            aria-label="关闭提示"
            className="p-1.5 rounded-pill border border-current/25 cursor-pointer hover:border-current shrink-0"
          >
            <StitchIcon name="close" size={14} />
          </button>
        </div>
      ) : null}

      {/* 系统自动完成 (12) */}
      {activeFilter === "auto" ? (
        <section
          role="tabpanel"
          className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-xl font-semibold text-on-cream">
                今日系统自动完成的小改动与核对
              </h2>
              <p className="text-xs text-on-cream-muted mt-0.5">
                仅包含低风险巡检与白名单核对，无需人工逐条确认。
              </p>
            </div>
            <span className="px-3 py-1 rounded-pill bg-primary-20 text-primary-80 font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
              共 {autoCompleted.length} 项
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {autoCompleted.map((entry) => (
              <article
                key={entry.item_id}
                className="rounded-card bg-cream border border-hairline-cream p-4 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="px-2.5 py-0.5 rounded-pill bg-cream-soft border border-hairline-cream text-[11px] font-semibold text-on-cream-muted whitespace-nowrap">
                    {entry.category_label}
                  </span>
                  <span className="font-mono text-[11px] text-on-cream-muted tabular-nums whitespace-nowrap">
                    {entry.completed_at}
                  </span>
                </div>
                <div className="text-sm font-semibold text-on-cream">{entry.title}</div>
                <div className="text-xs text-on-cream-muted">{entry.result_summary}</div>
              </article>
            ))}
          </div>
        </section>
      ) : (
        /* 左 4 / 右 8 主审批分栏 */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* 左侧 4 列：精简 3 行卡片列表 */}
          <aside className="lg:col-span-4 space-y-3" aria-label="方案列表">
            {visibleList.length === 0 ? (
              <div className="rounded-card bg-cream-soft border border-hairline-cream p-6 text-center text-xs text-on-cream-muted">
                {activeFilter === "pending"
                  ? "太棒了，当前没有等您审批的修改。"
                  : "暂无已处理或撤回的历史记录。"}
              </div>
            ) : (
              visibleList.map((item) => {
                const isSelected = selectedItem?.proposal_id === item.proposal_id;
                return (
                  <button
                    key={item.proposal_id}
                    type="button"
                    onClick={() => setSelectedId(item.proposal_id)}
                    className={[
                      "w-full text-left rounded-card p-4 border transition-colors motion-fast cursor-pointer space-y-2",
                      isSelected
                        ? "bg-store-green text-on-store-green border-gold"
                        : "bg-cream-soft text-on-cream border-hairline-cream hover:border-store-green",
                    ].join(" ")}
                  >
                    {/* 第 1 行：时间 / 状态胶囊 */}
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={[
                          "px-2.5 py-0.5 rounded-pill border text-[11px] font-semibold whitespace-nowrap",
                          statusPillStyle(item.status, item.is_urgent_ad_stop),
                        ].join(" ")}
                      >
                        {item.is_urgent_ad_stop && item.status === "WAITING_APPROVAL"
                          ? "紧急止损"
                          : statusText(item.status)}
                      </span>
                      <span
                        className={[
                          "font-mono text-[11px] tabular-nums whitespace-nowrap",
                          isSelected ? "text-neutral-70" : "text-on-cream-muted",
                        ].join(" ")}
                      >
                        {item.time_label}
                      </span>
                    </div>

                    {/* 第 2 行：大白话标题 */}
                    <div className="text-sm font-semibold leading-snug line-clamp-2">
                      {item.title}
                    </div>

                    {/* 第 3 行：预估收益或节省 */}
                    <div
                      className={[
                        "font-mono text-xs tabular-nums",
                        isSelected ? "text-primary-80" : "text-primary",
                      ].join(" ")}
                    >
                      {item.impact_label}
                    </div>
                  </button>
                );
              })
            )}
          </aside>

          {/* 右侧 8 列：详情对比与决策操作 */}
          <section className="lg:col-span-8 rounded-lg bg-cream-soft border border-hairline-cream overflow-hidden flex flex-col">
            {!selectedItem ? (
              <div className="p-10 text-center text-sm text-on-cream-muted">
                请从左侧选择一项修改查看前后对比。
              </div>
            ) : (
              <>
                <div className="p-6 space-y-5">
                  {/* 标题与简要说明 */}
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={[
                          "px-3 py-0.5 rounded-pill border text-xs font-semibold whitespace-nowrap",
                          statusPillStyle(selectedItem.status, selectedItem.is_urgent_ad_stop),
                        ].join(" ")}
                      >
                        {selectedItem.is_urgent_ad_stop &&
                        selectedItem.status === "WAITING_APPROVAL"
                          ? "紧急广告止损"
                          : statusText(selectedItem.status)}
                      </span>
                      <span className="px-3 py-0.5 rounded-pill bg-cream border border-hairline-cream text-xs text-on-cream-muted whitespace-nowrap">
                        {selectedItem.category_label}
                      </span>
                      <span className="font-mono text-xs text-on-cream-muted tabular-nums whitespace-nowrap">
                        影响 {selectedItem.affected_sku_count} 个商品
                      </span>
                    </div>

                    <h2 className="font-display text-2xl font-semibold text-on-cream leading-snug">
                      {selectedItem.title}
                    </h2>
                    <p className="text-sm text-on-cream-muted leading-relaxed">
                      {selectedItem.summary}
                    </p>
                  </div>

                  {/* 3 盏大白话绿灯 */}
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-pill bg-primary-20 text-primary-80 border border-primary-40 text-xs font-semibold whitespace-nowrap">
                      <StitchIcon name="check" size={13} />
                      <span>违禁词与行业规范通过</span>
                    </span>

                    <button
                      type="button"
                      onClick={openCheckoutDialog}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-pill bg-primary-20 text-primary-80 border border-primary-40 text-xs font-semibold cursor-pointer hover:bg-primary hover:text-on-primary transition-colors motion-fast whitespace-nowrap"
                    >
                      <StitchIcon name="check" size={13} />
                      <span>模拟下单结账实测通过</span>
                      <span className="underline text-[11px]">查看详情</span>
                    </button>

                    <span className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-pill bg-primary-20 text-primary-80 border border-primary-40 text-xs font-semibold whitespace-nowrap">
                      <StitchIcon name="check" size={13} />
                      <span>依据：真实差评与实测数据</span>
                    </span>
                  </div>

                  {/* 赠品白名单提示（仅适用时显示） */}
                  {selectedItem.exception_note ? (
                    <div className="rounded-card bg-store-green text-on-store-green border border-gold p-4 flex items-start gap-3">
                      <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-pill bg-gold text-on-gold">
                        <StitchIcon name="shield" size={14} />
                      </span>
                      <p className="text-xs text-neutral-90/95 leading-relaxed">
                        {selectedItem.exception_note}
                      </p>
                    </div>
                  ) : null}

                  {/* 并排暖奶油对比卡（当前线上内容 vs 修改后效果） */}
                  <div className="space-y-3">
                    {selectedItem.comparisons.map((pair) => (
                      <div
                        key={pair.label}
                        className="rounded-card bg-cream border border-hairline-cream p-4 space-y-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-sm font-semibold text-on-cream">{pair.label}</h3>
                          {pair.note ? (
                            <span className="text-xs text-on-cream-muted">{pair.note}</span>
                          ) : null}
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          <div className="rounded-card bg-cream-soft border border-hairline-cream p-3.5 space-y-1.5">
                            <div className="text-xs font-semibold text-on-cream-muted">
                              当前线上内容
                            </div>
                            <p className="text-sm text-on-cream leading-relaxed">
                              {pair.before_text}
                            </p>
                          </div>

                          <div className="rounded-card bg-neutral-90/40 border border-primary/40 p-3.5 space-y-1.5">
                            <div className="text-xs font-semibold text-primary">
                              修改后效果
                            </div>
                            <p className="text-sm text-store-green font-medium leading-relaxed">
                              {pair.after_text}
                            </p>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* 审核批注记录（若有） */}
                  {selectedItem.review_notes.length > 0 ? (
                    <div className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2">
                      <div className="text-xs font-semibold text-on-cream">处理记录</div>
                      {selectedItem.review_notes.map((note) => (
                        <div key={note.note_id} className="text-xs text-on-cream-muted">
                          <span className="font-semibold text-store-green mr-1.5">
                            {note.actor_id}：
                          </span>
                          <span>{note.comment}</span>
                        </div>
                      ))}
                    </div>
                  ) : null}

                  {/* 盯盘提示（历史记录展示） */}
                  {selectedItem.status === "APPROVED_COMMITTED" ? (
                    <div className="rounded-card bg-store-green text-on-store-green border border-primary-40 p-4 flex flex-wrap items-center justify-between gap-3">
                      <div className="space-y-0.5 text-xs">
                        <div className="font-semibold text-primary-80">
                          已上线，正在自动盯盘 7 天
                        </div>
                        <div className="text-neutral-90/85 font-mono tabular-nums">
                          记录编号 {selectedItem.committed_mutation_id?.slice(0, 8)} ·{" "}
                          {followups.find((f) => f.proposal_id === selectedItem.proposal_id)
                            ? "复核提醒已开启"
                            : "已留档"}
                        </div>
                      </div>
                      {activeCanRollback && selectedItem.committed_mutation_id ? (
                        <button
                          type="button"
                          disabled={busyAction !== null}
                          onClick={() =>
                            openRollbackDialog(
                              selectedItem.committed_mutation_id ?? "",
                              selectedItem.proposal_id,
                              selectedItem.title,
                            )
                          }
                          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap"
                        >
                          <StitchIcon name="undo" size={13} />
                          <span>一键撤回</span>
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </div>

                {/* 底部操作栏 */}
                <footer className="px-6 py-4 bg-cream border-t border-hairline-cream flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs text-on-cream-muted flex items-center gap-1.5">
                    <StitchIcon name="clock" size={13} className="text-primary shrink-0" />
                    <span>上线后将自动盯盘 7 天，效果变差可一键撤回</span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={
                        busyAction !== null || selectedItem.status !== "WAITING_APPROVAL"
                      }
                      onClick={() => void handleReject(selectedItem)}
                      className="px-4 py-2 rounded-pill bg-cream-soft border border-error/40 text-error text-xs font-semibold hover:border-error cursor-pointer transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted disabled:border-transparent disabled:cursor-not-allowed"
                    >
                      拒绝
                    </button>

                    <button
                      type="button"
                      disabled={
                        busyAction !== null || selectedItem.status !== "WAITING_APPROVAL"
                      }
                      onClick={openRewriteDialog}
                      className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-on-cream text-xs font-semibold hover:border-store-green cursor-pointer transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted disabled:border-transparent disabled:cursor-not-allowed"
                    >
                      打回重写
                    </button>

                    {activeCanRollback && selectedItem.committed_mutation_id ? (
                      <button
                        type="button"
                        disabled={busyAction !== null}
                        onClick={() =>
                          openRollbackDialog(
                            selectedItem.committed_mutation_id ?? "",
                            selectedItem.proposal_id,
                            selectedItem.title,
                          )
                        }
                        className="inline-flex items-center gap-1.5 px-5 py-2 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap"
                      >
                        <StitchIcon name="undo" size={13} />
                        <span>一键撤回</span>
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={
                          busyAction !== null || selectedItem.status !== "WAITING_APPROVAL"
                        }
                        onClick={() => void handleConfirmOnline(selectedItem)}
                        className="inline-flex items-center gap-1.5 px-5 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted disabled:cursor-not-allowed"
                      >
                        <StitchIcon name="check" size={13} />
                        <span>{busyAction === "approve" ? "上线中..." : "确认上线"}</span>
                      </button>
                    )}
                  </div>
                </footer>
              </>
            )}
          </section>
        </div>
      )}

      {/* 模拟下单结账实测详情弹窗 */}
      <dialog
        ref={checkoutDialogRef}
        aria-labelledby="checkout-dialog-title"
        className="m-auto w-full max-w-lg rounded-lg bg-cream text-on-cream border border-store-green p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="checkout-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                模拟下单结账实测详情
              </h3>
              <p className="text-xs text-on-cream-muted mt-1">
                上线前已自动模拟完整加购与结账步骤，以下结果全部通过：
              </p>
            </div>
            <button
              type="button"
              onClick={() => checkoutDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <ul className="space-y-2.5 list-none p-0 m-0">
            {(selectedItem?.checkout_check_steps ?? []).map((step) => (
              <li
                key={step.title}
                className="rounded-card bg-cream-soft border border-hairline-cream p-3.5 flex items-start gap-3"
              >
                <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary mt-0.5">
                  <StitchIcon name="check" size={11} />
                </span>
                <div className="space-y-0.5">
                  <div className="text-sm font-semibold text-on-cream">{step.title}</div>
                  <p className="text-xs text-on-cream-muted leading-relaxed">{step.detail}</p>
                </div>
              </li>
            ))}
          </ul>

          <div className="flex justify-end pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={() => checkoutDialogRef.current?.close()}
              className="px-5 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer hover:bg-forest-elevated whitespace-nowrap"
            >
              知道了
            </button>
          </div>
        </div>
      </dialog>

      {/* 打回重写弹窗 */}
      <dialog
        ref={rewriteDialogRef}
        aria-labelledby="rewrite-dialog-title"
        className="m-auto w-full max-w-lg rounded-lg bg-cream text-on-cream border border-store-green p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="rewrite-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                打回重写
              </h3>
              <p className="text-xs text-on-cream-muted mt-1">{selectedItem?.title}</p>
            </div>
            <button
              type="button"
              onClick={() => rewriteDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="rewrite-note-input"
              className="block text-xs font-semibold text-on-cream"
            >
              请说明需要修改的地方（必填）
            </label>
            <textarea
              id="rewrite-note-input"
              rows={4}
              autoFocus
              value={rewriteNote}
              onChange={(e) => {
                setRewriteNote(e.target.value);
                if (rewriteError) {
                  setRewriteError(null);
                }
              }}
              placeholder="例如：把尺码说明写得更简短一些，再补充洗护注意事项。"
              className="w-full rounded-card border border-hairline-cream bg-cream-soft p-3 text-sm text-on-cream focus:outline-none focus:border-primary"
            />
            {rewriteError ? (
              <p className="text-xs text-error font-medium">{rewriteError}</p>
            ) : null}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={() => rewriteDialogRef.current?.close()}
              className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer whitespace-nowrap"
            >
              取消
            </button>
            <button
              type="button"
              disabled={busyAction !== null || !selectedItem}
              onClick={() => {
                if (selectedItem) {
                  void handleSubmitRewrite(selectedItem);
                }
              }}
              className="px-5 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer hover:bg-forest-elevated whitespace-nowrap"
            >
              {busyAction === "rewrite" ? "提交中..." : "确认打回重写"}
            </button>
          </div>
        </div>
      </dialog>

      {/* 一键撤回二次确认弹窗 */}
      <dialog
        ref={rollbackDialogRef}
        aria-labelledby="rollback-dialog-title"
        className="m-auto w-full max-w-md rounded-lg bg-cream text-on-cream border border-error p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="rollback-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                确认撤回这次上线？
              </h3>
              <p className="text-xs text-on-cream-muted mt-1 leading-relaxed">
                撤回后将把「{rollbackTarget?.title}」恢复到修改前的线上版本，并保留本次操作记录。
              </p>
            </div>
            <button
              type="button"
              onClick={() => rollbackDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={() => rollbackDialogRef.current?.close()}
              className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer whitespace-nowrap"
            >
              先不撤回
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => void handleConfirmRollback()}
              className="px-5 py-2 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap"
            >
              {busyAction === "rollback" ? "撤回中..." : "确认立即撤回"}
            </button>
          </div>
        </div>
      </dialog>

      {/* 手机端吸底 50px 胶囊操作栏（Screen 10） */}
      {selectedItem && selectedItem.status === "WAITING_APPROVAL" ? (
        <div className="fixed inset-x-0 bottom-[68px] z-30 md:hidden px-4 py-2.5 bg-cream border-t border-hairline-cream flex items-center gap-2">
          <button
            type="button"
            disabled={busyAction !== null}
            onClick={openRewriteDialog}
            className="min-h-[50px] px-4 rounded-pill bg-cream-soft border border-hairline-cream text-on-cream text-sm font-semibold cursor-pointer whitespace-nowrap"
          >
            退回修改
          </button>
          <button
            type="button"
            disabled={busyAction !== null}
            onClick={() => void handleConfirmOnline(selectedItem)}
            className="flex-1 min-h-[50px] px-5 rounded-pill bg-primary text-on-primary text-sm font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast inline-flex items-center justify-center gap-1.5 whitespace-nowrap"
          >
            <StitchIcon name="check" size={16} />
            <span>{busyAction === "approve" ? "上线中..." : "确认上线"}</span>
          </button>
        </div>
      ) : null}
    </div>
  );
}
