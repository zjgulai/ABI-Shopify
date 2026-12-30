"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type {
  ApproveProposalResponse,
  LedgerMutationRecord,
  ProposalRecord,
  ProposalStatus,
  RollbackMutationResponse,
  WaitpointRecord,
} from "@/lib/types";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

type ApprovalFilterTab = "all" | "l2" | "l3" | "ledger";

const FILTER_TABS: { id: ApprovalFilterTab; label: string }[] = [
  { id: "all", label: "全部待审" },
  { id: "l2", label: "L2 人工审批" },
  { id: "l3", label: "L3 护栏自愈日志" },
  { id: "ledger", label: "已执行与回滚账本" },
];

const GATE_LABELS: Record<string, string> = {
  INTAKE_COMPLIANCE: "准入合规",
  FINANCE_BOUNDARY: "财务边界",
  SANDBOX_DIFF: "沙箱 Diff",
  E2E_READBACK: "E2E 读回",
};

function statusLabel(status: ProposalStatus): string {
  switch (status) {
    case "WAITING_APPROVAL":
      return "待审批";
    case "APPROVED_COMMITTED":
      return "已提交落账";
    case "REJECTED":
      return "已驳回";
    case "RETURNED_FOR_REWRITE":
      return "已退回重写";
    case "ROLLED_BACK":
      return "已补偿回滚";
  }
}

function statusPillClass(status: ProposalStatus): string {
  switch (status) {
    case "WAITING_APPROVAL":
      return "bg-gold text-on-gold border-gold";
    case "APPROVED_COMMITTED":
      return "bg-primary-20 text-primary-80 border-primary-40";
    case "REJECTED":
      return "bg-error text-on-error border-error";
    case "RETURNED_FOR_REWRITE":
      return "bg-secondary-20 text-secondary-80 border-gold/40";
    case "ROLLED_BACK":
      return "bg-store-green text-secondary-80 border-hairline";
  }
}

interface ActionBanner {
  tone: "success" | "error" | "info";
  title: string;
  detail: string;
  hashProof?: string;
}

interface ApprovalsViewProps {
  initialProposals: ProposalRecord[];
  initialLedger: LedgerMutationRecord[];
  initialWaitpoints: WaitpointRecord[];
  storeDomain: string;
}

export function ApprovalsView({
  initialProposals,
  initialLedger,
  initialWaitpoints,
  storeDomain,
}: ApprovalsViewProps) {
  const searchParams = useSearchParams();
  const queryProposalId = searchParams.get("proposal");
  const { setPendingCounts } = useWorkbenchState();

  const [proposals, setProposals] = useState<ProposalRecord[]>(initialProposals);
  const [ledger, setLedger] = useState<LedgerMutationRecord[]>(initialLedger);
  const [waitpoints, setWaitpoints] = useState<WaitpointRecord[]>(initialWaitpoints);
  const [activeTab, setActiveTab] = useState<ApprovalFilterTab>("all");
  const [selectedId, setSelectedId] = useState<string>(() => {
    if (queryProposalId && initialProposals.some((p) => p.proposal_id === queryProposalId)) {
      return queryProposalId;
    }
    return initialProposals[0]?.proposal_id ?? "";
  });
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [banner, setBanner] = useState<ActionBanner | null>(null);
  const [rewriteComment, setRewriteComment] = useState("");
  const [rewriteError, setRewriteError] = useState<string | null>(null);
  const [lastHashProofByProposal, setLastHashProofByProposal] = useState<
    Record<string, { label: string; beforeHash: string; afterHash: string; matched: boolean }>
  >({});

  const rewriteDialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    if (queryProposalId && proposals.some((p) => p.proposal_id === queryProposalId)) {
      setSelectedId(queryProposalId);
      setActiveTab("all");
    }
  }, [queryProposalId, proposals]);

  const syncCounts = useCallback(
    (nextProposals: ProposalRecord[]) => {
      const pending = nextProposals.filter((p) => p.status === "WAITING_APPROVAL");
      const l2 = pending.filter((p) => p.autonomy_level === "L2").length;
      setPendingCounts(pending.length, l2);
    },
    [setPendingCounts],
  );

  const refreshAll = useCallback(async () => {
    const [propRes, ledgerRes] = await Promise.all([
      fetch("/api/v2/proposals", { cache: "no-store" }),
      fetch("/api/v2/ledger", { cache: "no-store" }),
    ]);
    if (propRes.ok) {
      const data = (await propRes.json()) as { items: ProposalRecord[] };
      setProposals(data.items);
      syncCounts(data.items);
    }
    if (ledgerRes.ok) {
      const data = (await ledgerRes.json()) as {
        items: LedgerMutationRecord[];
        waitpoints: WaitpointRecord[];
      };
      setLedger(data.items);
      setWaitpoints(data.waitpoints);
    }
  }, [syncCounts]);

  const visibleQueue = useMemo(() => {
    switch (activeTab) {
      case "l2":
        return proposals.filter((p) => p.autonomy_level === "L2");
      case "l3":
        return proposals.filter((p) => p.autonomy_level === "L3");
      case "ledger":
        return proposals.filter(
          (p) => p.status === "APPROVED_COMMITTED" || p.status === "ROLLED_BACK",
        );
      case "all":
      default:
        return proposals;
    }
  }, [activeTab, proposals]);

  const selectedProposal = useMemo(() => {
    const foundInAll = proposals.find((p) => p.proposal_id === selectedId);
    if (foundInAll) {
      return foundInAll;
    }
    return visibleQueue[0] ?? proposals[0] ?? null;
  }, [proposals, selectedId, visibleQueue]);

  const rolledBackTargetIds = useMemo(() => {
    const set = new Set<string>();
    for (const row of ledger) {
      if (row.verify_status === "ROLLED_BACK" && row.parent_mutation_id) {
        set.add(row.parent_mutation_id);
      }
    }
    return set;
  }, [ledger]);

  const handleApprove = async (proposal: ProposalRecord) => {
    setBusyAction("approve");
    setBanner(null);
    const idempotencyKey = `ui-approve:${proposal.proposal_id}:${Date.now()}`;
    try {
      const res = await fetch(
        `/api/v2/proposals/${encodeURIComponent(proposal.proposal_id)}/approve`,
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            idempotency_key: idempotencyKey,
            actor_id: "l.chen@momcozy.ops",
          }),
        },
      );
      const data = (await res.json()) as ApproveProposalResponse & { detail?: string };
      if (!res.ok) {
        setBanner({
          tone: "error",
          title: `审批提交失败（HTTP ${res.status}）`,
          detail: data.detail ?? "请检查四门禁状态或重试。",
        });
        return;
      }

      setLastHashProofByProposal((prev) => ({
        ...prev,
        [proposal.proposal_id]: {
          label: "READBACK_PASSED · 48h DELAY_REVERIFY",
          beforeHash: data.hash_proof.before_state_hash,
          afterHash: data.hash_proof.after_state_hash,
          matched: data.hash_proof.matched,
        },
      }));
      setBanner({
        tone: "success",
        title: `已幂等落账：${proposal.proposal_id}`,
        detail: `PRE_COMMIT (${data.pre_commit_mutation.mutation_id.slice(0, 8)}) → READBACK_PASSED (${data.committed_mutation.mutation_id.slice(0, 8)}) · 已挂载 48h 延迟复核 (${data.delay_reverify_waitpoint.expires_at.slice(0, 16)}Z)`,
        hashProof: `SHA-256 ${data.hash_proof.after_state_hash}`,
      });
      await refreshAll();
    } catch {
      setBanner({
        tone: "error",
        title: "网络异常",
        detail: "无法连接工作台 BFF 接口。",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRejectDirect = async (proposal: ProposalRecord) => {
    setBusyAction("reject");
    setBanner(null);
    try {
      const res = await fetch(
        `/api/v2/proposals/${encodeURIComponent(proposal.proposal_id)}/reject`,
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            mode: "REJECT",
            comment: "运营官在审批台直接驳回该提案。",
            actor_id: "l.chen@momcozy.ops",
          }),
        },
      );
      const data = (await res.json()) as { detail?: string };
      if (!res.ok) {
        setBanner({
          tone: "error",
          title: `驳回失败（HTTP ${res.status}）`,
          detail: data.detail ?? "请确认提案处于待审批状态。",
        });
        return;
      }
      setBanner({
        tone: "info",
        title: `已驳回提案：${proposal.proposal_id}`,
        detail: "审批节点已标记为 REJECTED，不可变账本保持零写入。",
      });
      await refreshAll();
    } catch {
      setBanner({
        tone: "error",
        title: "网络异常",
        detail: "无法连接工作台 BFF 接口。",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const openRewriteDialog = () => {
    setRewriteComment("");
    setRewriteError(null);
    rewriteDialogRef.current?.showModal();
  };

  const closeRewriteDialog = () => {
    rewriteDialogRef.current?.close("cancel");
  };

  const handleRewriteSubmit = async (proposal: ProposalRecord) => {
    const trimmed = rewriteComment.trim();
    if (!trimmed) {
      setRewriteError("退回重写必须填写具体批注说明。");
      return;
    }
    setBusyAction("rewrite");
    setRewriteError(null);
    try {
      const res = await fetch(
        `/api/v2/proposals/${encodeURIComponent(proposal.proposal_id)}/reject`,
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            mode: "RETURN_FOR_REWRITE",
            comment: trimmed,
            actor_id: "l.chen@momcozy.ops",
          }),
        },
      );
      const data = (await res.json()) as { detail?: string };
      if (!res.ok) {
        setRewriteError(data.detail ?? `请求失败（HTTP ${res.status}）`);
        return;
      }
      rewriteDialogRef.current?.close("submitted");
      setBanner({
        tone: "info",
        title: `已带批注退回重写：${proposal.proposal_id}`,
        detail: `批注已追加至 proposal_review_notes：「${trimmed}」`,
      });
      await refreshAll();
    } catch {
      setRewriteError("无法连接工作台 BFF 接口。");
    } finally {
      setBusyAction(null);
    }
  };

  const handleRollback = async (mutationId: string, proposalId: string | null) => {
    setBusyAction("rollback");
    setBanner(null);
    const idempotencyKey = `ui-rollback:${mutationId}:${Date.now()}`;
    try {
      const res = await fetch(
        `/api/v2/ledger/${encodeURIComponent(mutationId)}/rollback`,
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            idempotency_key: idempotencyKey,
            actor_id: "l.chen@momcozy.ops",
            reason: "审批中心触发秒级补偿回滚",
          }),
        },
      );
      const data = (await res.json()) as RollbackMutationResponse & { detail?: string };
      if (!res.ok) {
        setBanner({
          tone: "error",
          title: `回滚失败（HTTP ${res.status}）`,
          detail: data.detail ?? "仅允许对未回滚的已提交记录执行补偿回滚。",
        });
        return;
      }

      if (proposalId) {
        setLastHashProofByProposal((prev) => ({
          ...prev,
          [proposalId]: {
            label: "ROLLED_BACK · 补偿账本哈希对账一致",
            beforeHash: data.hash_proof.target_before_state_hash,
            afterHash: data.hash_proof.rollback_after_state_hash,
            matched: data.hash_proof.matched,
          },
        }));
      }
      setBanner({
        tone: "success",
        title: `一键秒级回滚完成（追加补偿记录）`,
        detail: `目标 ${data.target_mutation_id.slice(0, 8)} → 补偿 ${data.compensating_mutation.mutation_id.slice(0, 8)} · 原记录零 UPDATE/DELETE`,
        hashProof: `rollback_after_hash ${data.hash_proof.rollback_after_state_hash} === before_state_hash ${data.hash_proof.target_before_state_hash.slice(0, 12)}... (${data.hash_proof.matched ? "MATCH" : "MISMATCH"})`,
      });
      await refreshAll();
    } catch {
      setBanner({
        tone: "error",
        title: "网络异常",
        detail: "无法连接工作台 BFF 接口。",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const pendingCount = proposals.filter((p) => p.status === "WAITING_APPROVAL").length;
  const activeProof = selectedProposal
    ? lastHashProofByProposal[selectedProposal.proposal_id] ?? null
    : null;
  const selectedCanRollback =
    selectedProposal &&
    selectedProposal.committed_mutation_id &&
    selectedProposal.status === "APPROVED_COMMITTED" &&
    !rolledBackTargetIds.has(selectedProposal.committed_mutation_id);

  return (
    <div className="space-y-5">
      {/* Header Row */}
      <header className="flex flex-wrap items-end justify-between gap-4 pb-3 border-b border-hairline-cream">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-3 py-0.5 rounded-pill bg-store-green text-on-store-green font-mono text-[11px] font-semibold">
              SCREEN 02
            </span>
            <span className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-pill bg-store-green text-secondary-80 border border-hairline font-mono text-[11px] font-semibold">
              <StitchIcon name="lock" size={11} />
              <span>Store Lock: {storeDomain}</span>
            </span>
          </div>
          <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
            审批与变更中心
          </h1>
          <p className="text-sm text-on-cream-muted">
            浏览器零 Shopify Token 暴露 · BFF 双阶段追加账本（PRE_COMMIT → READBACK_PASSED → 48h 延迟复核）
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="px-3.5 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream font-mono text-xs tabular-nums">
            待审 <strong className="text-primary">{pendingCount}</strong> 项
          </span>
          <span className="px-3.5 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream font-mono text-xs tabular-nums">
            账本 <strong className="text-on-cream">{ledger.length}</strong> 条
          </span>
        </div>
      </header>

      {/* Filter Pill Tabs */}
      <div
        role="tablist"
        aria-label="审批视图筛选"
        className="flex items-center gap-2 overflow-x-auto pb-1 workbench-scroll"
      >
        {FILTER_TABS.map((tab) => {
          const selected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              id={`approvals-tab-${tab.id}`}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => setActiveTab(tab.id)}
              className={[
                "shrink-0 px-4 py-2 rounded-pill text-xs font-semibold border transition-colors motion-fast cursor-pointer relative",
                selected
                  ? "bg-store-green text-on-store-green border-store-green after:content-[''] after:absolute after:inset-x-4 after:bottom-1 after:border-b-2 after:border-gold"
                  : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
              ].join(" ")}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Live Action Status Banner */}
      {banner ? (
        <div
          role="status"
          className={[
            "rounded-card p-4 border flex flex-wrap items-start justify-between gap-3",
            banner.tone === "success"
              ? "bg-store-green text-on-store-green border-primary-40"
              : banner.tone === "error"
                ? "bg-error-soft text-error border-error"
                : "bg-cream-soft text-on-cream border-gold",
          ].join(" ")}
        >
          <div className="space-y-1 min-w-0">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <StitchIcon
                name={banner.tone === "error" ? "alert" : "check"}
                size={16}
                className={banner.tone === "success" ? "text-primary-80" : undefined}
              />
              <span>{banner.title}</span>
            </div>
            <div className="text-xs opacity-90">{banner.detail}</div>
            {banner.hashProof ? (
              <div className="font-mono text-[11px] tabular-nums break-all text-secondary-80 pt-1">
                {banner.hashProof}
              </div>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => setBanner(null)}
            className="px-2.5 py-1 rounded-pill border border-current/25 text-xs cursor-pointer hover:border-current"
            aria-label="关闭通知"
          >
            <StitchIcon name="close" size={14} />
          </button>
        </div>
      ) : null}

      {/* Ledger Timeline View when ledger tab selected */}
      {activeTab === "ledger" ? (
        <section
          role="tabpanel"
          aria-labelledby="approvals-tab-ledger"
          className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-xl font-semibold text-on-cream">
                不可变写账本与延迟复核队列
              </h2>
              <p className="text-xs text-on-cream-muted">
                Append-Only 事务记录 · 任何回滚仅追加反向补偿记录并核验 SHA-256
              </p>
            </div>
            <span className="font-mono text-xs text-on-cream-muted tabular-nums">
              waitpoints: {waitpoints.length}
            </span>
          </div>

          {ledger.length === 0 ? (
            <div className="rounded-card bg-cream border border-hairline-cream p-8 text-center text-sm text-on-cream-muted">
              当前暂无已落账记录。请先在「全部待审」中批准一项提案以生成 PRE_COMMIT + READBACK_PASSED 双阶段快照。
            </div>
          ) : (
            <div className="space-y-3">
              {ledger.map((item) => {
                const canRollback =
                  item.verify_status === "READBACK_PASSED" &&
                  !rolledBackTargetIds.has(item.mutation_id);
                return (
                  <article
                    key={item.mutation_id}
                    className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={[
                            "px-2.5 py-0.5 rounded-pill font-mono text-[11px] font-semibold",
                            item.verify_status === "READBACK_PASSED"
                              ? "bg-primary-20 text-primary-80"
                              : item.verify_status === "ROLLED_BACK"
                                ? "bg-store-green text-secondary-80"
                                : "bg-cream-soft border border-hairline-cream text-on-cream",
                          ].join(" ")}
                        >
                          {item.verify_status}
                        </span>
                        <span className="font-mono text-xs font-semibold text-on-cream tabular-nums">
                          {item.proposal_id ?? "N/A"}
                        </span>
                        <span className="font-mono text-[11px] text-on-cream-muted">
                          id={item.mutation_id.slice(0, 12)}
                        </span>
                      </div>

                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] text-on-cream-muted tabular-nums">
                          {item.created_at.slice(0, 19)}Z
                        </span>
                        {canRollback ? (
                          <button
                            type="button"
                            disabled={busyAction !== null}
                            onClick={() => handleRollback(item.mutation_id, item.proposal_id)}
                            className="inline-flex items-center gap-1 px-3 py-1 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 disabled:bg-hairline-cream disabled:text-on-cream-muted"
                          >
                            <StitchIcon name="undo" size={12} />
                            <span>一键秒级回滚</span>
                          </button>
                        ) : null}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2 font-mono text-[11px] tabular-nums bg-cream-soft rounded-card p-3 border border-hairline-cream">
                      <div className="truncate">
                        <span className="text-on-cream-muted">before_hash: </span>
                        <span className="text-on-cream">{item.before_state_hash}</span>
                      </div>
                      <div className="truncate">
                        <span className="text-on-cream-muted">after_hash: </span>
                        <span className="text-primary">{item.after_state_hash}</span>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      ) : (
        /* 34% / 66% Split Workbench */
        <div
          role="tabpanel"
          aria-labelledby={`approvals-tab-${activeTab}`}
          className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start"
        >
          {/* Left 34% (4 cols): Proposal Queue */}
          <aside className="lg:col-span-4 space-y-3" aria-label="提案队列">
            {visibleQueue.map((prop) => {
              const isSelected = selectedProposal?.proposal_id === prop.proposal_id;
              return (
                <button
                  key={prop.proposal_id}
                  type="button"
                  onClick={() => setSelectedId(prop.proposal_id)}
                  className={[
                    "w-full text-left rounded-card p-4 border transition-colors motion-fast cursor-pointer space-y-2.5",
                    isSelected
                      ? "bg-store-green text-on-store-green border-gold"
                      : "bg-cream-soft text-on-cream border-hairline-cream hover:border-store-green",
                  ].join(" ")}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={[
                          "px-2.5 py-0.5 rounded-pill font-mono text-[11px] font-semibold",
                          prop.autonomy_level === "L3"
                            ? "bg-primary-20 text-primary-80"
                            : "bg-gold text-on-gold",
                        ].join(" ")}
                      >
                        {prop.autonomy_level}
                      </span>
                      <span className={`px-2 py-0.5 rounded-pill border text-[11px] font-semibold ${statusPillClass(prop.status)}`}>
                        {statusLabel(prop.status)}
                      </span>
                    </div>
                    <span
                      className={[
                        "inline-flex items-center gap-1 font-mono text-[11px] tabular-nums",
                        isSelected ? "text-secondary-80" : "text-on-cream-muted",
                      ].join(" ")}
                    >
                      <StitchIcon name="clock" size={11} />
                      <span>{prop.waitpoint_timeout_label}</span>
                    </span>
                  </div>

                  <div>
                    <div className={`font-mono text-[11px] tabular-nums ${isSelected ? "text-neutral-70" : "text-on-cream-muted"}`}>
                      {prop.proposal_id} · {prop.sku_code}
                    </div>
                    <div className="text-sm font-semibold leading-snug mt-0.5">
                      {prop.title}
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {prop.gate_results.slice(0, 3).map((g) => (
                      <span
                        key={g.gate_code}
                        className={[
                          "inline-flex items-center gap-1 px-2 py-0.5 rounded-pill font-mono text-[10px] font-semibold border",
                          isSelected
                            ? g.passed
                              ? "bg-forest-elevated text-primary-80 border-hairline"
                              : "bg-error text-on-error border-error"
                            : g.passed
                              ? "bg-cream text-primary border-hairline-cream"
                              : "bg-error-soft text-error border-error",
                        ].join(" ")}
                      >
                        <StitchIcon name={g.passed ? "check" : "alert"} size={10} />
                        <span>{g.label ?? GATE_LABELS[g.gate_code]}</span>
                      </span>
                    ))}
                  </div>
                </button>
              );
            })}
          </aside>

          {/* Right 66% (8 cols): Deep Review Panel */}
          {selectedProposal ? (
            <section className="lg:col-span-8 rounded-lg bg-cream-soft border border-hairline-cream overflow-hidden flex flex-col">
              <div className="p-6 space-y-5">
                {/* Panel Title & Meta */}
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-primary tabular-nums">
                        {selectedProposal.proposal_id}
                      </span>
                      <span className="px-2.5 py-0.5 rounded-pill bg-store-green text-on-store-green font-mono text-[11px] font-semibold">
                        {selectedProposal.operator_family}
                      </span>
                      <span className={`px-2.5 py-0.5 rounded-pill border text-[11px] font-semibold ${statusPillClass(selectedProposal.status)}`}>
                        {statusLabel(selectedProposal.status)}
                      </span>
                      {selectedProposal.evidences.map((ev) => (
                        <span
                          key={ev.evidence_id}
                          className="px-2.5 py-0.5 rounded-pill bg-cream border border-hairline-cream font-mono text-[11px] font-semibold text-on-cream"
                        >
                          {ev.grade} 级
                        </span>
                      ))}
                    </div>
                    <span className="font-mono text-xs text-on-cream-muted tabular-nums">
                      影响 {selectedProposal.affected_sku_count} SKU · {selectedProposal.market}
                    </span>
                  </div>

                  <h2 className="font-display text-2xl font-semibold text-on-cream leading-snug">
                    {selectedProposal.title}
                  </h2>
                  <p className="text-xs text-on-cream-muted leading-relaxed">
                    {selectedProposal.summary}
                  </p>
                  <div className="font-mono text-[11px] text-on-cream-muted tabular-nums">
                    entity_gid: <span className="text-on-cream">{selectedProposal.entity_gid}</span>
                  </div>
                </div>

                {/* 4 Hard Gates Row */}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
                  {selectedProposal.gate_results.map((gate) => (
                    <div
                      key={gate.gate_code}
                      className={[
                        "rounded-card p-3 border space-y-1",
                        gate.passed
                          ? "bg-cream border-hairline-cream"
                          : "bg-error-soft border-error",
                      ].join(" ")}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-xs font-semibold text-on-cream">
                          {gate.label ?? GATE_LABELS[gate.gate_code]}
                        </span>
                        <span
                          className={[
                            "inline-flex items-center justify-center h-5 w-5 rounded-pill",
                            gate.passed ? "bg-primary text-on-primary" : "bg-error text-on-error",
                          ].join(" ")}
                        >
                          <StitchIcon name={gate.passed ? "check" : "alert"} size={11} />
                        </span>
                      </div>
                      <p className="text-[11px] text-on-cream-muted leading-snug">{gate.detail}</p>
                    </div>
                  ))}
                </div>

                {/* #R-042 Dark Banner (when exception rule applies) */}
                {selectedProposal.exception_rule_ref && selectedProposal.exception_banner_text ? (
                  <div className="rounded-card bg-store-green text-on-store-green border border-gold p-4 flex items-start gap-3">
                    <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-pill bg-gold text-on-gold font-mono text-xs font-bold">
                      {selectedProposal.exception_rule_ref}
                    </span>
                    <div className="space-y-1 text-xs">
                      <div className="font-semibold text-secondary-80">
                        四维字段级例外规则激活（仅豁免指定字段）
                      </div>
                      <p className="text-neutral-90/90 leading-relaxed">
                        {selectedProposal.exception_banner_text}
                      </p>
                    </div>
                  </div>
                ) : null}

                {/* Field-level Before / After Dry-Run Diff Card */}
                <div className="rounded-card bg-cream border border-hairline-cream overflow-hidden">
                  <div className="px-4 py-3 bg-store-green text-on-store-green flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-semibold">
                      <StitchIcon name="fileDiff" size={14} className="text-primary-80" />
                      <span>字段级 Dry-Run Diff 预览</span>
                    </div>
                    <span className="font-mono text-[11px] text-secondary-80 tabular-nums">
                      CM3 {selectedProposal.cm3_impact.before_cm3_pct.toFixed(1)}% →{" "}
                      {selectedProposal.cm3_impact.after_cm3_pct.toFixed(1)}% (
                      {selectedProposal.cm3_impact.delta_pp >= 0 ? "+" : ""}
                      {selectedProposal.cm3_impact.delta_pp.toFixed(1)} pp)
                    </span>
                  </div>

                  <div className="divide-y divide-hairline-cream">
                    {selectedProposal.diff_entries.map((entry) => (
                      <div key={entry.field} className="p-4 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-semibold text-on-cream">{entry.label}</span>
                            <code className="font-mono text-[11px] px-2 py-0.5 rounded-pill bg-cream-soft border border-hairline-cream text-on-cream-muted">
                              {entry.field}
                            </code>
                          </div>
                          {entry.rule_ref ? (
                            <span className="px-2.5 py-0.5 rounded-pill bg-gold text-on-gold font-mono text-[11px] font-semibold">
                              {entry.rule_ref}
                            </span>
                          ) : null}
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 font-mono text-xs tabular-nums">
                          <div className="rounded-sm bg-error-soft/70 border border-error/25 p-2.5 text-error break-words">
                            <div className="text-[10px] uppercase tracking-wider mb-1 font-semibold">
                              Before
                            </div>
                            <div>{entry.before}</div>
                          </div>
                          <div className="rounded-sm bg-neutral-90/40 border border-primary/30 p-2.5 text-store-green break-words">
                            <div className="text-[10px] uppercase tracking-wider mb-1 font-semibold text-primary">
                              After
                            </div>
                            <div>{entry.after}</div>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* CM3 Impact Summary + Evidence Refs */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2">
                    <div className="text-xs font-semibold text-on-cream">CM3 财务护栏影响测算</div>
                    <div className="flex items-baseline gap-3 font-mono tabular-nums">
                      <span className="text-2xl font-semibold text-primary">
                        {selectedProposal.cm3_impact.after_cm3_pct.toFixed(1)}%
                      </span>
                      <span className="text-xs text-on-cream-muted">
                        底线 {selectedProposal.cm3_impact.guardrail_floor_pct.toFixed(1)}% · 预估{" "}
                        ${selectedProposal.cm3_impact.estimated_revenue_impact_usd.toLocaleString("en-US")}
                      </span>
                    </div>
                    <p className="text-[11px] text-on-cream-muted leading-relaxed">
                      {selectedProposal.cm3_impact.note}
                    </p>
                  </div>

                  <div className="rounded-card bg-cream border border-hairline-cream p-4 space-y-2">
                    <div className="text-xs font-semibold text-on-cream">证据溯源与批注记录</div>
                    <div className="space-y-1.5">
                      {selectedProposal.evidences.map((ev) => (
                        <div key={ev.evidence_id} className="text-[11px] text-on-cream-muted">
                          <span className="font-mono font-semibold text-primary mr-1.5">
                            [{ev.grade}] {ev.source}:
                          </span>
                          <span>{ev.summary}</span>
                        </div>
                      ))}
                      {selectedProposal.review_notes.map((note) => (
                        <div
                          key={note.note_id}
                          className="text-[11px] rounded-sm bg-cream-soft border border-hairline-cream p-2 mt-1.5"
                        >
                          <span className="font-mono font-semibold text-store-green mr-1.5">
                            {note.action} · {note.actor_id}:
                          </span>
                          <span>{note.comment}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* SHA-256 Hash Verification Proof Box (post-commit or post-rollback) */}
                {activeProof || selectedProposal.after_state_hash ? (
                  <div className="rounded-card bg-store-green text-on-store-green border border-primary-40 p-4 space-y-1.5 font-mono text-[11px] tabular-nums">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-primary-80 flex items-center gap-1.5">
                        <StitchIcon name="shield" size={14} />
                        <span>{activeProof?.label ?? "账本 SHA-256 状态哈希证明"}</span>
                      </span>
                      <span className="px-2.5 py-0.5 rounded-pill bg-primary-20 text-primary-80 font-semibold">
                        {(activeProof?.matched ?? true) ? "HASH MATCHED" : "MISMATCH"}
                      </span>
                    </div>
                    <div className="break-all text-neutral-90/90">
                      before_state_hash: {activeProof?.beforeHash ?? selectedProposal.before_state_hash}
                    </div>
                    <div className="break-all text-secondary-80">
                      after_state_hash: {activeProof?.afterHash ?? selectedProposal.after_state_hash}
                    </div>
                    {selectedProposal.delay_reverify_expires_at ? (
                      <div className="text-neutral-70">
                        DELAY_REVERIFY Waitpoint (48h): {selectedProposal.delay_reverify_expires_at}
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>

              {/* Sticky Footer Actions */}
              <footer className="sticky bottom-0 z-10 px-6 py-4 bg-cream border-t border-hairline-cream flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={
                      busyAction !== null || selectedProposal.status !== "WAITING_APPROVAL"
                    }
                    onClick={() => handleRejectDirect(selectedProposal)}
                    className="px-4 py-2 rounded-pill bg-cream-soft border border-error/40 text-error text-xs font-semibold hover:border-error cursor-pointer transition-colors motion-fast disabled:bg-hairline-cream disabled:text-on-cream-muted disabled:border-transparent disabled:cursor-not-allowed"
                  >
                    驳回提案
                  </button>
                  <button
                    type="button"
                    disabled={
                      busyAction !== null || selectedProposal.status !== "WAITING_APPROVAL"
                    }
                    onClick={openRewriteDialog}
                    className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-on-cream text-xs font-semibold hover:border-store-green cursor-pointer transition-colors motion-fast disabled:bg-hairline-cream disabled:text-on-cream-muted disabled:border-transparent disabled:cursor-not-allowed"
                  >
                    带批注退回重写
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {selectedCanRollback && selectedProposal.committed_mutation_id ? (
                    <button
                      type="button"
                      disabled={busyAction !== null}
                      onClick={() =>
                        handleRollback(
                          selectedProposal.committed_mutation_id ?? "",
                          selectedProposal.proposal_id,
                        )
                      }
                      className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 transition-colors motion-fast disabled:bg-hairline-cream disabled:text-on-cream-muted"
                    >
                      <StitchIcon name="undo" size={14} />
                      <span>
                        {busyAction === "rollback" ? "回滚执行中..." : "一键秒级回滚"}
                      </span>
                    </button>
                  ) : null}

                  <button
                    type="button"
                    disabled={
                      busyAction !== null || selectedProposal.status !== "WAITING_APPROVAL"
                    }
                    onClick={() => handleApprove(selectedProposal)}
                    className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast disabled:bg-hairline-cream disabled:text-on-cream-muted disabled:cursor-not-allowed"
                  >
                    <StitchIcon name="check" size={14} />
                    <span>
                      {busyAction === "approve"
                        ? "幂等写入中..."
                        : "批准并幂等写入（生成账本快照）"}
                    </span>
                  </button>
                </div>
              </footer>
            </section>
          ) : null}
        </div>
      )}

      {/* Native Accessible Modal Dialog for Return for Rewrite */}
      <dialog
        ref={rewriteDialogRef}
        aria-labelledby="rewrite-dialog-title"
        onClose={(e) => {
          e.currentTarget.returnValue = "";
        }}
        className="m-auto w-full max-w-lg rounded-lg bg-cream text-on-cream border border-store-green p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h1 id="rewrite-dialog-title" className="font-display text-2xl font-semibold text-on-cream">
                带批注退回重写
              </h1>
              <p className="text-xs text-on-cream-muted mt-1 font-mono tabular-nums">
                {selectedProposal?.proposal_id} · 追加写入 proposal_review_notes
              </p>
            </div>
            <button
              type="button"
              onClick={closeRewriteDialog}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="rewrite-comment-input" className="block text-xs font-semibold text-on-cream">
              退回修改批注（必填）
            </label>
            <textarea
              id="rewrite-comment-input"
              rows={4}
              autoFocus
              value={rewriteComment}
              onChange={(e) => {
                setRewriteComment(e.target.value);
                if (rewriteError) {
                  setRewriteError(null);
                }
              }}
              placeholder="例如：请补充 #R-042 到期时间核验截图，并将 SEO 描述控制在 155 字符内。"
              className="w-full rounded-card border border-hairline-cream bg-cream-soft p-3 text-xs text-on-cream focus:outline-none focus:border-primary"
            />
            {rewriteError ? (
              <p className="text-xs text-error font-medium">{rewriteError}</p>
            ) : null}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={closeRewriteDialog}
              className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer hover:border-store-green"
            >
              取消
            </button>
            <button
              type="button"
              disabled={busyAction !== null || !selectedProposal}
              onClick={() => {
                if (selectedProposal) {
                  void handleRewriteSubmit(selectedProposal);
                }
              }}
              className="px-5 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer hover:bg-forest-elevated disabled:bg-hairline-cream disabled:text-on-cream-muted"
            >
              {busyAction === "rewrite" ? "提交中..." : "确认退回重写"}
            </button>
          </div>
        </div>
      </dialog>
    </div>
  );
}
