"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { formatPlainActionError } from "@/lib/plainError";
import type {
  AddExceptionResponse,
  ComplianceRuleItem,
  GovernanceOverviewPayload,
  LedgerListResponse,
  LedgerMutationRecord,
  SopLibraryItem,
  SopSearchResponse,
  SyncSourcesResponse,
} from "@/lib/types";
import { EmpiricalLearningPanel } from "./EmpiricalLearningPanel";
import { RollbackConfirmModal } from "./StateFeedbackCards";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

type GovernanceTab = "permissions" | "whitelist" | "sop" | "history";
type SopGroupFilter = "all" | "setup" | "growth" | "review" | "emergency";

interface GovernanceViewProps {
  initialData: GovernanceOverviewPayload;
  initialLedger: LedgerListResponse;
}

export function GovernanceView({ initialData, initialLedger }: GovernanceViewProps) {
  const {
    activeStoreId,
    setActiveStoreId,
    storeHeaders,
    setPendingCounts,
    currentOperator,
    sessionRevision,
  } = useWorkbenchState();
  const [data, setData] = useState<GovernanceOverviewPayload>(initialData);
  const [ledgerItems, setLedgerItems] = useState<LedgerMutationRecord[]>(initialLedger.items);
  const [activeTab, setActiveTab] = useState<GovernanceTab>("permissions");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<{
    tone: "success" | "error" | "info";
    text: string;
  } | null>(null);

  // 白名单表单
  const [scopeLabel, setScopeLabel] = useState("");
  const [fieldRule, setFieldRule] = useState("");
  const [expiresAt, setExpiresAt] = useState("2027-03-31");
  const [noteText, setNoteText] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  // SOP 与合规搜索
  const [sopQuery, setSopQuery] = useState("");
  const [sopGroup, setSopGroup] = useState<SopGroupFilter>("all");
  const [filteredSop, setFilteredSop] = useState<SopLibraryItem[]>(initialData.sop_items);
  const [filteredRules, setFilteredRules] = useState<ComplianceRuleItem[]>(
    initialData.compliance_rules,
  );

  // 撤回弹窗
  const [rollbackTarget, setRollbackTarget] = useState<LedgerMutationRecord | null>(null);

  const reloadGovernance = useCallback(async () => {
    const [gRes, lRes] = await Promise.all([
      fetch("/api/v2/governance/overview", { cache: "no-store", headers: storeHeaders }),
      fetch("/api/v2/ledger", { cache: "no-store", headers: storeHeaders }),
    ]);
    if (gRes.ok) {
      const gPayload = (await gRes.json()) as GovernanceOverviewPayload;
      setData(gPayload);
      setPendingCounts(gPayload.pending_count, gPayload.pending_l2_count);
    }
    if (lRes.ok) {
      const lPayload = (await lRes.json()) as LedgerListResponse;
      setLedgerItems(lPayload.items);
    }
  }, [storeHeaders, setPendingCounts]);

  useEffect(() => {
    void reloadGovernance();
  }, [activeStoreId, sessionRevision, reloadGovernance]);

  const runSopSearch = useCallback(
    async (query: string, group: SopGroupFilter) => {
      try {
        const qs = new URLSearchParams({
          q: query,
          group: group === "all" ? "" : group,
        });
        const res = await fetch(`/api/v2/governance/sop-search?${qs.toString()}`, {
          cache: "no-store",
          headers: storeHeaders,
        });
        if (!res.ok) {
          return;
        }
        const payload = (await res.json()) as SopSearchResponse;
        setFilteredSop(payload.sop_items);
        setFilteredRules(payload.compliance_rules);
      } catch {
        // 保持当前结果
      }
    },
    [storeHeaders],
  );

  useEffect(() => {
    void runSopSearch(sopQuery, sopGroup);
  }, [sopQuery, sopGroup, runSopSearch]);

  const handleAddException = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setNotice(null);
    setBusyKey("add-exc");
    try {
      const res = await fetch("/api/v2/governance/exceptions", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({
          scope_label: scopeLabel,
          field_rule: fieldRule,
          expires_at: expiresAt,
          note: noteText,
        }),
      });
      const payload = (await res.json()) as AddExceptionResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "新增白名单失败，请稍后重试。", "config");
        setFormError(plain.detail);
        return;
      }
      if (payload.overview) {
        setData(payload.overview);
      } else {
        await reloadGovernance();
      }
      setScopeLabel("");
      setFieldRule("");
      setNoteText("");
      setNotice({
        tone: "success",
        text: `已新增有限期白名单：${payload.exception.scope_label}（到期 ${payload.exception.expires_at}）`,
      });
    } catch {
      setFormError("网络异常，请稍后重试。");
    } finally {
      setBusyKey(null);
    }
  };

  const handleSyncSources = async () => {
    setBusyKey("sync-sources");
    setNotice(null);
    try {
      const res = await fetch("/api/v2/governance/sync-sources", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({}),
      });
      const payload = (await res.json()) as SyncSourcesResponse & { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "同步失败，请稍后重试。", "config");
        setNotice({ tone: "error", text: plain.detail });
        return;
      }
      setData((prev) => ({ ...prev, sources: payload.sources }));
      setNotice({ tone: "success", text: payload.summary });
    } catch {
      setNotice({ tone: "error", text: "网络异常，同步未完成。" });
    } finally {
      setBusyKey(null);
    }
  };

  const handleConfirmRollback = async () => {
    if (!rollbackTarget) {
      return;
    }
    setBusyKey("rollback");
    setNotice(null);
    try {
      const res = await fetch(
        `/api/v2/ledger/${encodeURIComponent(rollbackTarget.mutation_id)}/rollback`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({
            idempotency_key: `gov-rollback:${rollbackTarget.mutation_id}:${Date.now()}`,
            actor_id: currentOperator.operator_id,
            reason: "安全与规则中心二次确认撤回",
          }),
        },
      );
      const payload = (await res.json()) as { detail?: string };
      if (!res.ok) {
        const plain = formatPlainActionError(res.status, payload.detail, "撤回失败，请稍后重试。", "rollback");
        setNotice({ tone: "error", text: plain.detail });
        setRollbackTarget(null);
        return;
      }
      setNotice({ tone: "success", text: "已撤回本次修改并保存完整操作记录。" });
      setRollbackTarget(null);
      await reloadGovernance();
    } catch {
      setNotice({ tone: "error", text: "网络异常，撤回失败。" });
    } finally {
      setBusyKey(null);
    }
  };

  const rolledBackParents = new Set<string>();
  for (const row of ledgerItems) {
    if (row.verify_status === "ROLLED_BACK" && row.parent_mutation_id) {
      rolledBackParents.add(row.parent_mutation_id);
    }
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
            安全与规则
          </h1>
          <p className="text-sm text-on-cream-muted">
            多站点店铺权限隔离、特殊商品白名单、14 节点 SOP 流程与 265 条合规依据库
          </p>
        </div>
        <Link
          href="/launchpad"
          className="inline-flex items-center gap-1.5 min-h-[40px] px-4 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold hover:bg-primary-30 whitespace-nowrap"
        >
          <StitchIcon name="rocket" size={14} />
          <span>新建 / 接入独立站</span>
        </Link>
      </header>

      {/* 4 单行胶囊 Tabs */}
      <div role="tablist" aria-label="安全与规则模块" className="flex flex-wrap items-center gap-2">
        {(
          [
            { id: "permissions", label: "店铺授权与权限" },
            { id: "whitelist", label: `特殊商品白名单 (${data.exceptions.length})` },
            { id: "sop", label: "合规词库与 SOP 流程" },
            { id: "history", label: "操作历史与撤回" },
          ] as Array<{ id: GovernanceTab; label: string }>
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
          <button
            type="button"
            onClick={() => setNotice(null)}
            aria-label="关闭通知"
            className="p-1 rounded-pill border border-current/25 cursor-pointer"
          >
            <StitchIcon name="close" size={14} />
          </button>
        </div>
      ) : null}

      {/* Tab 1: 店铺授权与权限 */}
      {activeTab === "permissions" ? (
        <div className="space-y-5">
          <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {data.security_cards.map((card) => (
              <article
                key={card.card_id}
                className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2"
              >
                <div className="text-xs font-medium text-on-cream-muted">{card.title}</div>
                <div className="font-mono text-2xl font-semibold text-primary tabular-nums self-center">
                  {card.value_display}
                </div>
                <div className="text-xs text-on-cream-muted">{card.detail}</div>
              </article>
            ))}
          </section>

          <section className="space-y-3">
            <h2 className="font-display text-xl font-semibold text-on-cream">多站点店铺权限</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {data.stores.map((store) => {
                const isCurrent = store.store_id === activeStoreId;
                return (
                  <article
                    key={store.store_id}
                    className={[
                      "rounded-card p-5 border flex flex-col justify-between gap-3",
                      isCurrent
                        ? "bg-store-green text-on-store-green border-gold"
                        : "bg-cream-soft text-on-cream border-hairline-cream",
                    ].join(" ")}
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="font-display text-lg font-semibold">
                          {store.display_name}
                        </h3>
                        <span
                          className={[
                            "px-3 py-0.5 rounded-pill text-xs font-semibold whitespace-nowrap",
                            store.status_code === "ACTIVE"
                              ? "bg-primary-20 text-primary-80"
                              : store.status_code === "READY"
                                ? "bg-gold text-on-gold"
                                : "bg-cream text-on-cream-muted border border-hairline-cream",
                          ].join(" ")}
                        >
                          {store.status_label}
                        </span>
                      </div>
                      <div
                        className={[
                          "font-mono text-xs tabular-nums",
                          isCurrent ? "text-secondary-80" : "text-on-cream-muted",
                        ].join(" ")}
                      >
                        {store.market_label} · {store.myshopify_domain}
                      </div>
                      <p
                        className={[
                          "text-xs leading-relaxed",
                          isCurrent ? "text-neutral-90/90" : "text-on-cream-muted",
                        ].join(" ")}
                      >
                        {store.isolation_note}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 pt-2">
                      {store.status_code === "PROVISIONING" ? (
                        <Link
                          href="/launchpad"
                          className="min-h-[38px] inline-flex items-center px-4 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold whitespace-nowrap"
                        >
                          连接店铺
                        </Link>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setActiveStoreId(store.store_id)}
                          className={[
                            "min-h-[38px] px-4 py-1.5 rounded-pill text-xs font-semibold cursor-pointer whitespace-nowrap",
                            isCurrent
                              ? "bg-forest-elevated text-on-store-green border border-hairline"
                              : "bg-primary text-on-primary hover:bg-primary-30",
                          ].join(" ")}
                        >
                          {isCurrent ? "当前查看中" : "切换到该站点"}
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        </div>
      ) : null}

      {/* Tab 2: 特殊商品白名单 */}
      {activeTab === "whitelist" ? (
        <div className="space-y-5">
          <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
            <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream">
              <h2 className="font-display text-xl font-semibold text-on-cream">特殊商品白名单</h2>
              <p className="text-xs text-on-cream-muted mt-0.5">
                白名单仅放行指定字段，到期自动恢复检查，不会跳过其他风险预警。
              </p>
            </div>
            <div className="overflow-x-auto workbench-scroll">
              <table className="w-full text-left border-collapse min-w-[660px] text-sm">
                <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                  <tr>
                    <th className="py-3 px-5 font-semibold">适用商品与站点</th>
                    <th className="py-3 px-4 font-semibold">放行规则</th>
                    <th className="py-3 px-4 font-semibold whitespace-nowrap">到期时间</th>
                    <th className="py-3 px-5 font-semibold">备注说明</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline-cream">
                  {data.exceptions.map((exc) => (
                    <tr key={exc.exception_id}>
                      <td className="py-3.5 px-5 font-semibold text-on-cream">{exc.scope_label}</td>
                      <td className="py-3.5 px-4 text-xs text-primary font-semibold">
                        {exc.field_rule}
                      </td>
                      <td className="py-3.5 px-4 font-mono text-xs tabular-nums whitespace-nowrap">
                        <span
                          className={
                            exc.is_expiring_soon ? "text-error font-semibold" : "text-on-cream"
                          }
                        >
                          {exc.expires_display}
                        </span>
                      </td>
                      <td className="py-3.5 px-5 text-xs text-on-cream-muted">{exc.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4">
            <div>
              <h3 className="font-display text-lg font-semibold text-on-cream">新增有限期白名单</h3>
              <p className="text-xs text-on-cream-muted mt-0.5">
                严禁使用 * 或“全部商品”通配范围，必须填写明确到期日期。
              </p>
            </div>
            <form onSubmit={(e) => void handleAddException(e)} className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div className="space-y-1">
                <label htmlFor="exc-scope" className="block font-semibold text-on-cream">
                  适用商品与站点（必填）
                </label>
                <input
                  id="exc-scope"
                  type="text"
                  value={scopeLabel}
                  onChange={(e) => setScopeLabel(e.target.value)}
                  placeholder="例如：随单赠品配件包 · 美国站"
                  className="w-full px-3.5 py-2 rounded-card bg-cream border border-hairline-cream text-sm text-on-cream focus:outline-none focus:border-primary"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="exc-rule" className="block font-semibold text-on-cream">
                  放行规则（必填）
                </label>
                <input
                  id="exc-rule"
                  type="text"
                  value={fieldRule}
                  onChange={(e) => setFieldRule(e.target.value)}
                  placeholder="例如：允许赠品售价为 $0"
                  className="w-full px-3.5 py-2 rounded-card bg-cream border border-hairline-cream text-sm text-on-cream focus:outline-none focus:border-primary"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="exc-expire" className="block font-semibold text-on-cream">
                  到期时间（必填，YYYY-MM-DD）
                </label>
                <input
                  id="exc-expire"
                  type="date"
                  value={expiresAt}
                  onChange={(e) => setExpiresAt(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-card bg-cream border border-hairline-cream text-sm text-on-cream focus:outline-none focus:border-primary font-mono tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="exc-note" className="block font-semibold text-on-cream">
                  备注说明
                </label>
                <input
                  id="exc-note"
                  type="text"
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  placeholder="仅放行低价预警，违禁词照常拦截"
                  className="w-full px-3.5 py-2 rounded-card bg-cream border border-hairline-cream text-sm text-on-cream focus:outline-none focus:border-primary"
                />
              </div>

              {formError ? (
                <div
                  role="alert"
                  className="md:col-span-2 rounded-card bg-error-soft border border-error p-3 text-error font-semibold"
                >
                  {formError}
                </div>
              ) : null}

              <div className="md:col-span-2 flex justify-end pt-1">
                <button
                  type="submit"
                  disabled={busyKey === "add-exc"}
                  className="min-h-[42px] px-6 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap"
                >
                  {busyKey === "add-exc" ? "提交中..." : "新增白名单"}
                </button>
              </div>
            </form>
          </section>
        </div>
      ) : null}

      {/* Tab 3: 合规词库与 SOP 流程（Screen 17） */}
      {activeTab === "sop" ? (
        <div className="space-y-5">
          {/* 5 源同步新鲜度条 */}
          <section className="rounded-lg bg-store-green text-on-store-green border border-hairline p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-semibold">外部数据源同步状态</h2>
                <p className="text-xs text-neutral-90/85 mt-0.5">
                  确保所有自动调价与止损决策基于最新数据，绝不用过时数据误判
                </p>
              </div>
              <button
                type="button"
                disabled={busyKey === "sync-sources"}
                onClick={() => void handleSyncSources()}
                className="inline-flex items-center gap-1.5 min-h-[38px] px-4 py-1.5 rounded-pill bg-gold text-on-gold text-xs font-semibold cursor-pointer hover:bg-secondary-80 whitespace-nowrap"
              >
                <StitchIcon name="sync" size={14} />
                <span>{busyKey === "sync-sources" ? "同步中..." : "立即全量同步"}</span>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-2.5">
              {data.sources.map((src) => (
                <div
                  key={src.source_id}
                  className="rounded-card bg-forest-elevated border border-hairline px-3.5 py-2.5 space-y-1"
                >
                  <div className="text-xs font-semibold text-on-store-green">{src.name}</div>
                  <div className="text-[11px] font-mono tabular-nums text-primary-80">
                    {src.synced_label}
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* 265 条合规依据库搜索与分组过滤 */}
          <section className="rounded-lg bg-cream-soft border border-hairline-cream p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-xl font-semibold text-on-cream">
                  合规与运营经验依据库（{data.basis_counts.total_count} 条）
                </h2>
                <p className="text-xs text-on-cream-muted mt-0.5">
                  冲突裁决原则：平台法规与行业合规红线（{data.basis_counts.platform_count} 条）优先于本店实测经验（
                  {data.basis_counts.empirical_count} 条）；严禁无依据猜测直接改线上店铺。
                </p>
              </div>
              <div className="relative w-full sm:w-64">
                <StitchIcon
                  name="search"
                  size={14}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 text-on-cream-muted pointer-events-none"
                />
                <input
                  type="search"
                  value={sopQuery}
                  onChange={(e) => setSopQuery(e.target.value)}
                  placeholder="搜索合规规则与复盘经验"
                  aria-label="搜索合规规则与复盘经验"
                  className="w-full pl-9 pr-4 py-1.5 rounded-pill bg-cream border border-hairline-cream text-xs text-on-cream focus:outline-none focus:border-primary"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  { id: "all", label: "全部阶段" },
                  { id: "setup", label: "建站与上架 (00–04)" },
                  { id: "growth", label: "转化与广告 (05–08)" },
                  { id: "review", label: "复盘与闭环 (09–10 · A–M)" },
                  { id: "emergency", label: "应急与安全 (90–92)" },
                ] as Array<{ id: SopGroupFilter; label: string }>
              ).map((grp) => (
                <button
                  key={grp.id}
                  type="button"
                  onClick={() => setSopGroup(grp.id)}
                  className={[
                    "px-3 py-1 rounded-pill text-xs font-semibold border cursor-pointer whitespace-nowrap",
                    sopGroup === grp.id
                      ? "bg-store-green text-on-store-green border-store-green"
                      : "bg-cream text-on-cream-muted border-hairline-cream hover:border-store-green",
                  ].join(" ")}
                >
                  {grp.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {filteredRules.map((rule) => (
                <article
                  key={rule.rule_id}
                  className="rounded-card bg-cream border border-hairline-cream p-4 space-y-1.5"
                >
                  <div className="flex items-center gap-2">
                    <span
                      className={[
                        "px-2.5 py-0.5 rounded-pill text-[11px] font-semibold whitespace-nowrap",
                        rule.source_type === "PLATFORM"
                          ? "bg-error text-on-error"
                          : "bg-primary-20 text-primary-80",
                      ].join(" ")}
                    >
                      {rule.source_label} · {rule.badge_label}
                    </span>
                  </div>
                  <h3 className="text-sm font-semibold text-on-cream leading-snug">{rule.title}</h3>
                  <p className="text-xs text-on-cream-muted leading-relaxed">{rule.summary}</p>
                </article>
              ))}
            </div>
          </section>

          {/* 14 节点 & Loop A–M 可执行 SOP 流程表 */}
          <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
            <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex items-center justify-between gap-2">
              <h2 className="font-display text-xl font-semibold text-on-cream">
                全生命周期 14 节点与闭环 SOP 流程库（{filteredSop.length} 项）
              </h2>
              <span className="px-3 py-0.5 rounded-pill bg-cream border border-hairline-cream text-xs font-semibold text-on-cream-muted whitespace-nowrap">
                可执行模板
              </span>
            </div>
            <div className="divide-y divide-hairline-cream">
              {filteredSop.map((sop) => (
                <div
                  key={sop.sop_id}
                  className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-cream-soft/50"
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-on-cream">{sop.title}</span>
                      <span className="px-2 py-0.5 rounded-pill bg-cream-soft border border-hairline-cream text-[11px] text-on-cream-muted whitespace-nowrap">
                        {sop.kind === "NODE" ? "阶段节点" : "闭环流程"}
                      </span>
                    </div>
                    <div className="text-xs text-on-cream-muted">{sop.bound_summary}</div>
                  </div>
                  <span className="px-3.5 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream whitespace-nowrap">
                    {sop.action_label}
                  </span>
                </div>
              ))}
            </div>
          </section>
          <EmpiricalLearningPanel />
        </div>
      ) : null}

      {/* Tab 4: 操作历史与撤回 */}
      {activeTab === "history" ? (
        <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream">
            <h2 className="font-display text-xl font-semibold text-on-cream">不可篡改操作记录</h2>
            <p className="text-xs text-on-cream-muted mt-0.5">
              每次确认上线均保留前后快照，已上线记录支持二次确认一键撤回
            </p>
          </div>
          {ledgerItems.length === 0 ? (
            <div className="p-8 text-center text-xs text-on-cream-muted">
              当前站点暂无上线操作记录，去「待我确认」审批后将自动归档到这里。
            </div>
          ) : (
            <div className="overflow-x-auto workbench-scroll">
              <table className="w-full text-left border-collapse min-w-[660px] text-sm">
                <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                  <tr>
                    <th className="py-3 px-5 font-semibold">记录编号</th>
                    <th className="py-3 px-4 font-semibold">关联方案</th>
                    <th className="py-3 px-4 font-semibold">操作人</th>
                    <th className="py-3 px-4 font-semibold whitespace-nowrap">状态</th>
                    <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline-cream">
                  {ledgerItems.map((row) => {
                    const canRollback =
                      (row.verify_status === "READBACK_PASSED" ||
                        row.verify_status === "VERIFIED") &&
                      !rolledBackParents.has(row.mutation_id);
                    return (
                      <tr key={row.mutation_id}>
                        <td className="py-3.5 px-5 font-mono text-xs tabular-nums">
                          {row.mutation_id.slice(0, 8)}
                        </td>
                        <td className="py-3.5 px-4 font-mono text-xs tabular-nums">
                          {row.proposal_id ?? "—"}
                        </td>
                        <td className="py-3.5 px-4 text-xs text-on-cream-muted">{row.actor_id}</td>
                        <td className="py-3.5 px-4 whitespace-nowrap">
                          <span
                            className={[
                              "px-2.5 py-0.5 rounded-pill text-xs font-semibold whitespace-nowrap",
                              row.verify_status === "ROLLED_BACK"
                                ? "bg-store-green text-secondary-80"
                                : row.verify_status === "PRE_COMMIT"
                                  ? "bg-cream-soft text-on-cream-muted"
                                  : "bg-primary-20 text-primary-80",
                            ].join(" ")}
                          >
                            {row.verify_status === "ROLLED_BACK"
                              ? "已撤回"
                              : row.verify_status === "PRE_COMMIT"
                                ? "上线前快照"
                                : "已核对上线"}
                          </span>
                        </td>
                        <td className="py-3.5 px-5 text-right whitespace-nowrap">
                          {canRollback ? (
                            <button
                              type="button"
                              onClick={() => setRollbackTarget(row)}
                              className="px-3.5 py-1 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap"
                            >
                              一键撤回
                            </button>
                          ) : (
                            <span className="text-xs text-on-cream-muted">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      <RollbackConfirmModal
        open={rollbackTarget !== null}
        title={rollbackTarget?.proposal_id ?? rollbackTarget?.mutation_id.slice(0, 8) ?? ""}
        busy={busyKey === "rollback"}
        onCancel={() => setRollbackTarget(null)}
        onConfirm={() => void handleConfirmRollback()}
      />
    </div>
  );
}
