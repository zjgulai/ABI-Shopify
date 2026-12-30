const BENCHMARK_CONTEXT = {
  tenantId: "tnt_momcozy",
  brandId: "brd_momcozy",
  storeId: "str_momcozy_us",
  displayName: "Momcozy US 基准店铺",
} as const;

const APPROVAL_SKELETON_ITEMS = [
  {
    id: "PRP-2026-0001",
    title: "标题与卖点结构合规修订（DRAFT 预览差异）",
    entityGid: "gid://shopify/Product/0000000001",
    badge: "L2 待审批",
    badgeClass: "os-badge os-badge-l2",
    evidenceTag: "R 级硬规则",
    evidenceClass: "os-badge os-badge-rule",
    gateTag: "E2E 验收通过",
    gateClass: "os-badge os-badge-e2e",
    canApprove: true,
  },
  {
    id: "PRP-2026-0002",
    title: "促销价低于 CM3 毛利底线拦截记录",
    entityGid: "gid://shopify/Product/0000000002",
    badge: "P0 熔断阻断",
    badgeClass: "os-badge os-badge-p0",
    evidenceTag: "R 级硬规则",
    evidenceClass: "os-badge os-badge-rule",
    gateTag: "L2 待审批",
    gateClass: "os-badge os-badge-l2",
    canApprove: false,
  },
] as const;

export default function WorkbenchHomePage() {
  return (
    <div className="os-shell">
      <header className="os-topbar">
        <div className="os-topbar-inner">
          <div className="os-brand">
            <h1 className="os-brand-title">ABI-Shopify OS</h1>
            <span className="os-brand-subtitle">{BENCHMARK_CONTEXT.displayName}</span>
          </div>
          <div className="os-context-bar" aria-label="租户与店铺隔离上下文">
            <span className="os-context-chip">
              <span className="os-context-label">tenant_id:</span>
              {BENCHMARK_CONTEXT.tenantId}
            </span>
            <span className="os-context-chip">
              <span className="os-context-label">brand_id:</span>
              {BENCHMARK_CONTEXT.brandId}
            </span>
            <span className="os-context-chip">
              <span className="os-context-label">store_id:</span>
              {BENCHMARK_CONTEXT.storeId}
            </span>
          </div>
        </div>
      </header>

      <main className="os-main">
        <section className="os-section-dark" aria-labelledby="screen-01-title">
          <div className="os-section-header">
            <h2 id="screen-01-title" className="os-section-title">
              01 经营驾驶舱与 360 总览
            </h2>
            <span className="os-section-meta">
              指标注册表 metrics_v1.yaml · 隔离键 tenant_id + store_id
            </span>
          </div>

          <div className="os-grid-2">
            <article className="os-kpi-card">
              <span className="os-kpi-label">CM3 净贡献毛利率（对比护栏底线）</span>
              <span className="os-kpi-value tabular-nums">28.4%</span>
              <span className="os-kpi-compare tabular-nums">
                28.4% vs 28.0% 护栏底线（+0.4 pp）
              </span>
            </article>

            <article className="os-kpi-card">
              <span className="os-kpi-label">治理分母守恒账本（基线 - 排除 - 修复 + 新增 = 当前未结）</span>
              <span className="os-equation tabular-nums">468 - 284 - 142 + 16 = 58</span>
              <span className="os-equation-caption">
                audit_denominator_ledger 强约束核验占位 · 当前未结 58 项
              </span>
            </article>
          </div>
        </section>

        <section className="os-section" aria-labelledby="screen-02-title">
          <div className="os-section-header">
            <h2 id="screen-02-title" className="os-section-title">
              02 审批与变更中心
            </h2>
            <span className="os-section-meta">
              双轨门禁骨架 · 仅允许经由幂等账本与 E2E 读回后落盘
            </span>
          </div>

          <div className="os-approval-list">
            {APPROVAL_SKELETON_ITEMS.map((item) => (
              <article key={item.id} className="os-approval-row">
                <div className="os-approval-info">
                  <h3 className="os-approval-title">
                    <span className="tabular-nums">{item.id}</span> · {item.title}
                  </h3>
                  <div className="os-badge-row">
                    <span className={item.badgeClass}>{item.badge}</span>
                    <span className={item.evidenceClass}>{item.evidenceTag}</span>
                    <span className={item.gateClass}>{item.gateTag}</span>
                  </div>
                </div>

                <div className="os-actions">
                  <button type="button" className="os-btn os-btn-secondary">
                    查看 Diff
                  </button>
                  <button
                    type="button"
                    className="os-btn os-btn-primary"
                    disabled={!item.canApprove}
                  >
                    批准并幂等写入
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      </main>

      <footer className="os-footer">
        骨架说明：当前页面为 Wave 1 静态界面契约，待后续波次接入 `packages/control-plane` 受控 API。视觉基调禁用纯白与渐变。
      </footer>
    </div>
  );
}
