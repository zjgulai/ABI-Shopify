import type {
  AbnormalOrderItem,
  AdGroupProfitRow,
  CatalogHealthStatus,
  CatalogOverviewPayload,
  CatalogProductItem,
  CatalogStrategyMediaPayload,
  CheckoutCheckStep,
  CockpitOverviewPayload,
  CompetitorGeoItem,
  ConversionDropStep,
  DataSourceFreshnessItem,
  DenominatorLedgerSnapshot,
  DiscrepancyOrderItem,
  DuplicateAttributeRecipe,
  EvidenceGrade,
  FinancePeriod,
  FinanceReconciliationPayload,
  FulfillmentOverviewPayload,
  GateCode,
  GovernanceMatrixItem,
  GovernanceOverviewPayload,
  GrowthOverviewPayload,
  ImageComplianceItem,
  LaunchpadChecklistItem,
  LaunchpadE2EResult,
  LaunchpadMode,
  LaunchpadStatePayload,
  LedgerListResponse,
  LedgerMutationRecord,
  LedgerVerifyStatus,
  MarketCode,
  MetricDictionaryItem,
  PaymentChannelRow,
  PostLaunchTrackItem,
  PriorityIssueRow,
  ProfitWaterfallRow,
  PromoStackingCheckItem,
  ProposalRecord,
  ProposalsListResponse,
  ProposalStatus,
  RetentionCohortItem,
  RetentionFlowItem,
  RetentionOverviewPayload,
  ReturnLoopBucket,
  ReviewThemeCluster,
  RoutineItem,
  RoutinesOverviewPayload,
  RoutineTier,
  ScqaRow,
  SkuPricingRole,
  StoreIsolationContext,
  StoresListResponse,
  StoreSummary,
  StrategyMediaImageSlot,
  StrategyMediaPackageDraftResponse,
  StrategyMediaPriceBand,
  StrategyMediaPricingRow,
  StrategyMediaShortVideo,
  StrategyMediaVideoSegment,
  TodayEventItem,
  WhitelistExceptionItem,
} from "@/lib/types";
import {
  LEDGER_VERSION,
  SNAPSHOT_TIMESTAMP,
  buildAutoCompletedForPack,
  buildG1G11MatrixForPack,
  buildMetricsDictionaryForPack,
} from "./seedData";
import {
  createSeedComplianceRulesForPack,
  createSeedLaunchpadChecklistForPack,
  createSeedLaunchpadSafetyForPack,
  createSeedSopLibraryForPack,
  formatMoney,
  getEuLocalizationItemsForPack,
  toStoreContext,
} from "./wave4SeedData";
import {
  findBrandByTenant,
  resolvePackForContext,
  toStoreSummary,
} from "./packLoader";
import {
  getBrandStrategyFixture,
  roundHalfUpNumber,
} from "./strategyMediaCalc";

type Obj = Record<string, unknown>;

function asObj(value: unknown): Obj {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Obj)
    : {};
}

function asArr(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function asStr(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function asNum(value: unknown, fallback = 0): number {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim()) {
    const cleaned = value.replace(/[%,$€£CA\s]/g, "");
    const parsed = Number(cleaned);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }
  return fallback;
}

function asBool(value: unknown, fallback = false): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function toMarket(raw: unknown, fallback: Exclude<MarketCode, "ALL"> = "US"): Exclude<MarketCode, "ALL"> {
  const s = asStr(raw).trim().toUpperCase();
  if (s === "US" || s === "EU" || s === "UK" || s === "CA" || s === "DE" || s === "FR" || s === "IT" || s === "ES" || s === "SE") {
    return s;
  }
  return fallback;
}

function toStoreContextFromRaw(raw: unknown, fallbackCtx: StoreIsolationContext): StoreIsolationContext {
  const obj = asObj(raw);
  const storeId = asStr(obj.store_id, fallbackCtx.store_id);
  return toStoreContext(storeId, {
    tenant_id: asStr(obj.tenant_id, fallbackCtx.tenant_id),
    brand_id: asStr(obj.brand_id, fallbackCtx.brand_id),
    myshopify_domain: asStr(obj.myshopify_domain, fallbackCtx.myshopify_domain) || undefined,
  });
}

function toProposalStatus(raw: unknown): ProposalStatus {
  const s = asStr(raw).toUpperCase();
  if (
    s === "APPROVED_COMMITTED" ||
    s === "REJECTED" ||
    s === "RETURNED_FOR_REWRITE" ||
    s === "ROLLED_BACK"
  ) {
    return s;
  }
  return "WAITING_APPROVAL";
}

function toLedgerStatus(raw: unknown): LedgerVerifyStatus {
  const s = asStr(raw).toUpperCase();
  if (
    s === "PENDING" ||
    s === "PRE_COMMIT" ||
    s === "READBACK_PASSED" ||
    s === "VERIFIED" ||
    s === "FAILED" ||
    s === "ROLLED_BACK"
  ) {
    return s;
  }
  return "READBACK_PASSED";
}

function toAutonomy(raw: unknown): "L0" | "L1" | "L2" | "L3" {
  const s = asStr(raw).toUpperCase();
  if (s === "L0" || s === "L1" || s === "L3") {
    return s;
  }
  return "L2";
}

function toGrade(raw: unknown): EvidenceGrade {
  const s = asStr(raw).toUpperCase();
  if (s === "R" || s === "M") {
    return s;
  }
  return "E";
}

function toGateCode(raw: unknown): GateCode {
  const s = asStr(raw).toUpperCase();
  if (
    s === "INTAKE_COMPLIANCE" ||
    s === "FINANCE_BOUNDARY" ||
    s === "SANDBOX_DIFF" ||
    s === "E2E_READBACK"
  ) {
    return s;
  }
  return "INTAKE_COMPLIANCE";
}

export function normalizeStoresList(raw: unknown, ctx: StoreIsolationContext): StoresListResponse {
  const obj = asObj(raw);
  const hasExplicitStores = Array.isArray(obj.stores);
  const rawStores = asArr(obj.stores);
  if (rawStores.length === 0) {
    if (hasExplicitStores) {
      return {
        active_store_id: asStr(obj.active_store_id ?? obj.current_store_id, ctx.store_id),
        stores: [],
      };
    }
    const brand = findBrandByTenant(ctx.tenant_id);
    return {
      active_store_id: asStr(obj.active_store_id ?? obj.current_store_id, ctx.store_id),
      stores: brand ? brand.stores.map((st) => toStoreSummary(brand, st)) : [],
    };
  }
  const stores: StoreSummary[] = rawStores.map((item) => {
    const s = asObj(item);
    const statusRaw = asStr(s.status_code ?? s.store_status, "ACTIVE").toUpperCase();
    const statusCode: StoreSummary["status_code"] =
      statusRaw === "PROVISIONING"
        ? "PROVISIONING"
        : statusRaw === "READ_ONLY" || statusRaw === "READY"
          ? "READY"
          : "ACTIVE";
    const prodCount = asNum(s.product_count, 0);
    const curCode = asStr(s.currency_code, "USD");
    const curSym = asStr(s.currency_symbol, "$");
    return {
      store_id: asStr(s.store_id, ctx.store_id),
      slug: asStr(s.slug, asStr(s.store_id)),
      tenant_id: asStr(s.tenant_id, ctx.tenant_id),
      brand_id: asStr(s.brand_id, ctx.brand_id),
      myshopify_domain: asStr(s.myshopify_domain, ctx.myshopify_domain),
      display_name: asStr(s.display_name, asStr(s.store_id)),
      currency_code: curCode,
      currency_symbol: curSym,
      status_label: asStr(s.status_label ?? s.badge, statusCode === "ACTIVE" ? "运行中" : "准备就绪"),
      status_code: statusCode,
      sku_count_label: asStr(
        s.sku_count_label,
        prodCount > 0 ? `${prodCount.toLocaleString("en-US")} 个在售` : "筹备中",
      ),
      tax_note: asStr(s.tax_note ?? s.tax_regime, "标准税率口径"),
      market_label: asStr(s.market_label, `${curCode} ${curSym}`),
      isolation_note: asStr(s.isolation_note ?? s.summary_note, "租户与店铺双键数据隔离"),
    };
  });
  return {
    active_store_id: asStr(obj.active_store_id ?? obj.current_store_id, ctx.store_id),
    stores,
  };
}

function buildPriorityFromRows(rows: ScqaRow[]): PriorityIssueRow[] {
  return rows.map((row) => ({
    priority: row.priority,
    title: row.plain_title ?? row.title,
    action_label: row.plain_action_label ?? "查看方案",
    action_href:
      row.action_href ?? `/approvals?proposal=${encodeURIComponent(row.linked_proposal_id)}`,
    market: row.market,
    summary: row.situation_summary,
    monthly_loss_usd: row.expected_value_usd,
    monthly_loss_display: row.expected_value_display,
    priority_label: row.status_label,
    affected_skus: row.affected_skus,
    linked_proposal_id: row.linked_proposal_id,
    status_label: row.status_label,
  }));
}

export function normalizeCockpitOverview(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): CockpitOverviewPayload {
  const obj = asObj(raw);
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const { store, cm3FloorPct } = resolvePackForContext(ctx);
  const symbol = ctx.currency_symbol ?? store.currency_symbol ?? "$";
  const isEu = store.market_code.toUpperCase() === "EU";

  const rawRows = asArr(obj.scqa_rows).length > 0 ? asArr(obj.scqa_rows) : asArr(obj.scqa_overview);
  const rows: ScqaRow[] = rawRows.map((entry, idx) => {
    const r = asObj(entry);
    const valUsd = asNum(r.expected_value_usd ?? r.impact_usd, 0);
    const propId = asStr(r.linked_proposal_id ?? r.proposal_id, `PROP-2026-08${42 + idx}`);
    return {
      priority: asStr(r.priority, `P${idx + 1}`),
      title: asStr(r.title ?? r.plain_title, `重点问题 ${idx + 1}`),
      plain_title: asStr(r.plain_title ?? r.title, `重点问题 ${idx + 1}`),
      plain_action_label: asStr(r.plain_action_label ?? r.action_label, "查看方案"),
      action_href: asStr(r.action_href, `/approvals?proposal=${encodeURIComponent(propId)}`),
      domain: asStr(r.domain, "compliance_ops"),
      market: toMarket(r.market, isEu ? "EU" : "US"),
      situation_summary: asStr(r.situation_summary ?? r.summary ?? r.complication, "点击查看详情与建议方案"),
      expected_value_usd: valUsd,
      expected_value_display: asStr(
        r.expected_value_display ?? r.impact_label,
        formatMoney(valUsd, symbol),
      ),
      evidence_grade: toGrade(r.evidence_grade),
      horizon: (asStr(r.horizon) === "Next"
        ? "Next"
        : asStr(r.horizon) === "Later"
          ? "Later"
          : "Now"),
      affected_skus: asNum(r.affected_skus, 1),
      linked_proposal_id: propId,
      status_label: asStr(r.status_label, "待我确认"),
    };
  });

  const kObj = asObj(obj.kpis);
  const isNestedKpi = Object.keys(asObj(kObj.net_revenue)).length > 0;
  const revObj = asObj(kObj.net_revenue);
  const marObj = asObj(kObj.margins);
  const audObj = asObj(kObj.audit_360);
  const rewObj = asObj(kObj.rework_and_queue);

  const rawDenom = asObj(
    Object.keys(asObj(obj.denominator_ledger)).length > 0
      ? obj.denominator_ledger
      : obj.denominator_audit,
  );
  const baseline = asNum(rawDenom.baseline_count, 0);
  const excluded = asNum(rawDenom.scope_excluded_count, 0);
  const remediated = asNum(rawDenom.true_remediated_count, 0);
  const newly = asNum(rawDenom.newly_introduced_count, 0);
  const openCount = asNum(rawDenom.current_open_count, baseline - excluded - remediated + newly);
  const ledger: DenominatorLedgerSnapshot = {
    tenant_id: asStr(rawDenom.tenant_id, ctx.tenant_id),
    store_id: asStr(rawDenom.store_id, ctx.store_id),
    audit_scope: asStr(rawDenom.audit_scope, "catalog_governance"),
    baseline_count: baseline,
    scope_excluded_count: excluded,
    true_remediated_count: remediated,
    newly_introduced_count: newly,
    current_open_count: openCount,
    is_balanced: baseline - excluded - remediated + newly === openCount,
  };

  const competitors: CompetitorGeoItem[] = asArr(obj.competitor_geo).map((entry, idx) => {
    const c = asObj(entry);
    const share = asNum(c.geo_citation_share_pct ?? c.geo_share_pct, 0);
    return {
      rank: asNum(c.rank, idx + 1),
      brand: asStr(c.brand, `Brand ${idx + 1}`),
      is_self: asBool(c.is_self, false),
      geo_citation_share_pct: share,
      ai_answer_presence_pct: asNum(c.ai_answer_presence_pct ?? c.schema_score, share),
      schema_readiness: asStr(c.schema_readiness, asNum(c.schema_score, 0) >= 80 ? "完整" : "良好"),
      webmcp_status: asStr(c.webmcp_status, asBool(c.webmcp_ready, false) ? "就绪" : "未接入"),
      avg_mention_position: asNum(c.avg_mention_position, idx + 1),
      delta_vs_self_pp: asNum(c.delta_vs_self_pp ?? c.delta_vs_momcozy_pp, 0),
    };
  });

  const events: TodayEventItem[] = asArr(obj.today_events).map((entry, idx) => {
    const e = asObj(entry);
    const sevRaw = asStr(e.severity, "ROUTINE").toUpperCase();
    const severity: TodayEventItem["severity"] =
      sevRaw === "P0" ? "P0" : sevRaw === "HEAL" ? "HEAL" : "ROUTINE";
    return {
      event_id: asStr(e.event_id, `EVT-${idx}`),
      severity,
      timestamp: asStr(e.timestamp, "14:00"),
      title: asStr(e.title ?? e.plain_title, "系统提醒"),
      plain_title: asStr(e.plain_title ?? e.title, "系统提醒"),
      detail: asStr(e.detail, ""),
      actor: asStr(e.actor, "system"),
      linked_proposal_id: asStr(e.linked_proposal_id) || undefined,
    };
  });

  const tabsObj = asObj(obj.tabs);
  const rawMetrics = asArr(tabsObj.metrics_dictionary).length > 0
    ? asArr(tabsObj.metrics_dictionary)
    : asArr(obj.metrics_dictionary);
  const metricsDictionary: MetricDictionaryItem[] =
    rawMetrics.length > 0
      ? rawMetrics.map((m, idx) => {
          const mo = asObj(m);
          const statusRaw = asStr(mo.status, "OK").toUpperCase();
          return {
            code: asStr(mo.code, `M${String(idx + 1).padStart(2, "0")}`),
            name: asStr(mo.name, ""),
            plain_name: asStr(mo.plain_name ?? mo.name, ""),
            category: asStr(mo.category, "经营指标"),
            formula: asStr(mo.formula, ""),
            current_value: asStr(mo.current_value, "-"),
            target_value: asStr(mo.target_value, "-"),
            evidence_grade: toGrade(mo.evidence_grade),
            owner_operator: asStr(mo.owner_operator, "系统巡检"),
            status: statusRaw === "ALERT" ? "ALERT" : statusRaw === "WATCH" ? "WATCH" : "OK",
          };
        })
      : buildMetricsDictionaryForPack(ctx);

  const rawMatrix = asArr(tabsObj.g1_g11_matrix).length > 0
    ? asArr(tabsObj.g1_g11_matrix)
    : asArr(obj.g1_g11_matrix);
  const matrix: GovernanceMatrixItem[] =
    rawMatrix.length > 0
      ? (rawMatrix as GovernanceMatrixItem[])
      : buildG1G11MatrixForPack(ctx);

  const priorityIssues =
    asArr(obj.priority_issues).length > 0
      ? (obj.priority_issues as PriorityIssueRow[])
      : buildPriorityFromRows(rows);

  const geoAvg =
    asNum(obj.geo_market_avg_pct, 0) ||
    asNum(asObj(obj.competitor_geo_summary).industry_avg_pct, 0) ||
    (competitors.length > 0
      ? Number(
          (
            competitors.reduce((sum, item) => sum + item.geo_citation_share_pct, 0) /
            competitors.length
          ).toFixed(1),
        )
      : 0);

  return {
    context: ctx,
    snapshot_at: asStr(obj.snapshot_at ?? obj.snapshot_timestamp, SNAPSHOT_TIMESTAMP),
    ledger_version: asStr(obj.ledger_version ?? obj.snapshot_version, LEDGER_VERSION),
    api_rate_remaining_pct: asNum(obj.api_rate_remaining_pct, 86),
    egress_whitelist_ok: asBool(obj.egress_whitelist_ok, true),
    kpis: isNestedKpi
      ? {
          net_revenue_usd: asNum(revObj.amount, 0),
          net_revenue_display: asStr(revObj.value, `${symbol}0`),
          net_revenue_delta_pct: `较昨日 ${asStr(revObj.delta_pct, "0.0%")}`,
          gmv_usd: asNum(revObj.gmv_amount, 0),
          gmv_display: asStr(revObj.gmv, `${symbol}0`),
          cm1_pct: asNum(marObj.cm1_pct, 0),
          cm2_pct: asNum(marObj.cm2_pct, 0),
          cm3_pct: asNum(marObj.cm3_pct, 0),
          cm3_guardrail_pct: asNum(marObj.cm3_floor_pct, cm3FloorPct),
          tech_cro_score: asNum(audObj.tech_cro_score, 0),
          seo_aeo_geo_score: asNum(audObj.seo_aeo_geo_score, 0),
          webmcp_ready: asBool(audObj.webmcp_ready, false),
          rework_rate_pct: asNum(rewObj.rework_rate_pct, 0),
          rework_target_label: asStr(rewObj.rework_sla_label, "<1.0%"),
          pending_total_count: asNum(rewObj.pending_count, 0),
          pending_l2_count: asNum(rewObj.pending_l2_count, 0),
          pending_l3_count: 0,
          urgent_ad_stop_count: 0,
        }
      : {
          net_revenue_usd: asNum(kObj.net_revenue_usd, 0),
          net_revenue_display: asStr(kObj.net_revenue_display, `${symbol}0`),
          net_revenue_delta_pct: asStr(kObj.net_revenue_delta_pct, "较昨日 0.0%"),
          gmv_usd: asNum(kObj.gmv_usd, 0),
          gmv_display: asStr(kObj.gmv_display, `${symbol}0`),
          cm1_pct: asNum(kObj.cm1_pct, 0),
          cm2_pct: asNum(kObj.cm2_pct, 0),
          cm3_pct: asNum(kObj.cm3_pct, 0),
          cm3_guardrail_pct: asNum(kObj.cm3_guardrail_pct, cm3FloorPct),
          tech_cro_score: asNum(kObj.tech_cro_score, 0),
          seo_aeo_geo_score: asNum(kObj.seo_aeo_geo_score, 0),
          webmcp_ready: asBool(kObj.webmcp_ready, false),
          rework_rate_pct: asNum(kObj.rework_rate_pct, 0),
          rework_target_label: asStr(kObj.rework_target_label, "<1.0%"),
          pending_total_count: asNum(kObj.pending_total_count, 0),
          pending_l2_count: asNum(kObj.pending_l2_count, 0),
          pending_l3_count: asNum(kObj.pending_l3_count, 0),
          urgent_ad_stop_count: asNum(kObj.urgent_ad_stop_count, 0),
        },
    denominator_ledger: ledger,
    scqa_rows: rows,
    priority_issues: priorityIssues,
    scqa_total_usd: asNum(
      obj.scqa_total_usd,
      rows.reduce((sum, item) => sum + item.expected_value_usd, 0),
    ),
    competitor_geo: competitors,
    geo_market_avg_pct: geoAvg,
    today_events: events,
    localization_items: isEu
      ? (asArr(obj.localization_items).length > 0
          ? (obj.localization_items as CockpitOverviewPayload["localization_items"])
          : getEuLocalizationItemsForPack(ctx))
      : undefined,
    eu_compliance_rate_pct: isEu ? asNum(obj.eu_compliance_rate_pct, 94.8) : undefined,
    eu_missing_count: isEu ? asNum(obj.eu_missing_count, 14) : undefined,
    vat_status_label: isEu ? asStr(obj.vat_status_label, "已对齐") : undefined,
    tabs: {
      scqa_overview: rows,
      metrics_dictionary: metricsDictionary,
      competitor_geo: competitors,
      g1_g11_matrix: matrix,
    },
  };
}

export function normalizeProposalRecord(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): ProposalRecord {
  const p = asObj(raw);
  const dryRunObj = asObj(
    Object.keys(asObj(p.dry_run_diff)).length > 0 ? p.dry_run_diff : p.dry_run_diff_json,
  );
  const dryRunDiff: ProposalRecord["dry_run_diff"] = {};
  const diffEntries: ProposalRecord["diff_entries"] = [];
  for (const [k, v] of Object.entries(dryRunObj)) {
    const entry = asObj(v);
    const before = asStr(entry.before, String(entry.before ?? ""));
    const after = asStr(entry.after, String(entry.after ?? ""));
    dryRunDiff[k] = { before, after, rule_ref: asStr(entry.rule_ref) || undefined };
    diffEntries.push({
      field: k,
      label: k,
      before,
      after,
      rule_ref: asStr(entry.rule_ref) || undefined,
    });
  }

  const rawGates = asArr(p.gate_results).length > 0 ? asArr(p.gate_results) : asArr(p.gate_results_json);
  const gateResults = rawGates.map((g) => {
    const go = asObj(g);
    return {
      gate_code: toGateCode(go.gate_code),
      label: asStr(go.label) || undefined,
      passed: asBool(go.passed, true),
      detail: asStr(go.detail, ""),
    };
  });

  const rawEv = asArr(p.evidences).length > 0 ? asArr(p.evidences) : asArr(p.evidences_json);
  const evidences = rawEv.map((ev, idx) => {
    const eo = asObj(ev);
    return {
      evidence_id: asStr(eo.evidence_id, `EV-${idx}`),
      grade: toGrade(eo.grade),
      source: asStr(eo.source, "系统核验"),
      summary: asStr(eo.summary, ""),
    };
  });

  const beforeItems = asArr(p.plain_before_items).map((x) => String(x));
  const afterItems = asArr(p.plain_after_items).map((x) => String(x));
  const plainComparisons =
    asArr(p.plain_comparisons).length > 0
      ? (p.plain_comparisons as ProposalRecord["plain_comparisons"])
      : beforeItems.length > 0 || afterItems.length > 0
        ? [
            {
              label: "修改前后对比",
              before_text: beforeItems.join("；") || "维持现状",
              after_text: afterItems.join("；") || "按方案更新",
            },
          ]
        : diffEntries.map((d) => ({ label: d.label, before_text: d.before, after_text: d.after }));

  const replayObj = asObj(p.e2e_replay_summary);
  const replayChecks = asArr(replayObj.checks).map((x) => String(x));
  const checkoutSteps: CheckoutCheckStep[] =
    asArr(p.checkout_check_steps).length > 0
      ? (p.checkout_check_steps as CheckoutCheckStep[])
      : replayChecks.map((line) => ({
          title: line.slice(0, 18),
          passed: asBool(replayObj.passed, true),
          detail: line,
        }));

  const cm3Obj = asObj(
    Object.keys(asObj(p.cm3_impact)).length > 0 ? p.cm3_impact : p.cm3_impact_json,
  );
  const createdAt = asStr(p.created_at, SNAPSHOT_TIMESTAMP);
  const updatedAt = asStr(p.updated_at, createdAt);
  const titleText = asStr(p.title, asStr(p.proposal_id, "待确认修改"));
  const plainTitle = asStr(p.plain_title, titleText);

  const rawNotes = asArr(p.review_notes).map((n, idx) => {
    const no = asObj(n);
    const act = asStr(no.action, "REJECT").toUpperCase();
    return {
      note_id: asStr(no.note_id, `NOTE-${idx}`),
      proposal_id: asStr(no.proposal_id, asStr(p.proposal_id)),
      action: (act === "APPROVE" || act === "RETURN_FOR_REWRITE" ? act : "REJECT") as
        | "APPROVE"
        | "REJECT"
        | "RETURN_FOR_REWRITE",
      actor_id: asStr(no.actor_id, "ops_lead"),
      comment: asStr(no.comment, ""),
      created_at: asStr(no.created_at, updatedAt),
    };
  });

  const beforeSnap = asObj(
    Object.keys(asObj(p.before_snapshot)).length > 0 ? p.before_snapshot : p.before_snapshot_json,
  ) as ProposalRecord["before_snapshot"];
  const afterSnap = asObj(
    Object.keys(asObj(p.after_snapshot)).length > 0 ? p.after_snapshot : p.after_snapshot_json,
  ) as ProposalRecord["after_snapshot"];

  const { store, cm3FloorPct } = resolvePackForContext(fallbackCtx);
  const defaultMkt = toMarket(store.market_code, "US");
  const rawBefore = asNum(cm3Obj.before_cm3_pct ?? cm3Obj.cm3_before, cm3FloorPct);
  const rawAfter = asNum(cm3Obj.after_cm3_pct ?? cm3Obj.cm3_after, cm3FloorPct);
  const rawFloor = asNum(cm3Obj.guardrail_floor_pct ?? cm3Obj.floor, cm3FloorPct);
  const beforePct = rawBefore > 0 && rawBefore <= 1 ? roundHalfUpNumber(rawBefore * 100, 1) : rawBefore;
  const afterPct = rawAfter > 0 && rawAfter <= 1 ? roundHalfUpNumber(rawAfter * 100, 1) : rawAfter;
  const floorPct = rawFloor > 0 && rawFloor <= 1 ? roundHalfUpNumber(rawFloor * 100, 1) : rawFloor;

  return {
    proposal_id: asStr(p.proposal_id, "PROP-UNKNOWN"),
    tenant_id: asStr(p.tenant_id, fallbackCtx.tenant_id),
    store_id: asStr(p.store_id, fallbackCtx.store_id),
    entity_gid: asStr(p.entity_gid, "gid://shopify/Product/0"),
    sku_code: asStr(p.sku_code, asStr(p.proposal_id, "SKU")),
    market: toMarket(p.market, defaultMkt),
    title: titleText,
    plain_title: plainTitle,
    summary: asStr(p.summary, plainTitle),
    plain_summary: asStr(p.plain_summary, asStr(p.summary, plainTitle)),
    plain_category_label: asStr(p.plain_category_label, "店铺修改"),
    plain_impact_label: asStr(p.plain_impact_label ?? p.plain_gain_label, "预估正向收益"),
    plain_time_label: asStr(p.plain_time_label, updatedAt.slice(11, 16) || "14:00"),
    is_urgent_ad_stop: asBool(p.is_urgent_ad_stop, titleText.includes("紧急") || titleText.includes("止损")),
    plain_exception_note: asStr(p.plain_exception_note) || null,
    plain_comparisons: plainComparisons,
    checkout_check_steps: checkoutSteps,
    operator_family: asStr(p.operator_family, "compliance_ops"),
    autonomy_level: toAutonomy(p.autonomy_level),
    status: toProposalStatus(p.status),
    affected_sku_count: asNum(p.affected_sku_count, 1),
    waitpoint_timeout_label: asStr(p.waitpoint_timeout_label ?? p.plain_remaining_label, "24h"),
    waitpoint_expires_at: asStr(p.waitpoint_expires_at, updatedAt),
    exception_rule_ref: asStr(p.exception_rule_ref) || null,
    exception_banner_text: asStr(p.exception_banner_text) || null,
    dry_run_diff: dryRunDiff,
    diff_entries: asArr(p.diff_entries).length > 0 ? (p.diff_entries as ProposalRecord["diff_entries"]) : diffEntries,
    gate_results: gateResults,
    evidences,
    cm3_impact: {
      before_cm3_pct: beforePct,
      after_cm3_pct: afterPct,
      guardrail_floor_pct: floorPct,
      delta_pp: asNum(cm3Obj.delta_pp, roundHalfUpNumber(afterPct - beforePct, 1)),
      estimated_revenue_impact_usd: asNum(
        cm3Obj.estimated_revenue_impact_usd ?? cm3Obj.delta_usd,
        0,
      ),
      note: asStr(cm3Obj.note, ""),
    },
    before_snapshot: beforeSnap,
    after_snapshot: afterSnap,
    committed_mutation_id: asStr(p.committed_mutation_id) || null,
    pre_commit_mutation_id: asStr(p.pre_commit_mutation_id) || null,
    before_state_hash: asStr(p.before_state_hash) || null,
    after_state_hash: asStr(p.after_state_hash) || null,
    delay_reverify_waitpoint_id: asStr(p.delay_reverify_waitpoint_id) || null,
    delay_reverify_expires_at: asStr(p.delay_reverify_expires_at) || null,
    review_notes: rawNotes,
    created_at: createdAt,
    updated_at: updatedAt,
  };
}

export function normalizeProposalsList(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): ProposalsListResponse {
  const obj = asObj(raw);
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const items = asArr(obj.items).map((item) => normalizeProposalRecord(item, ctx));
  const waiting = items.filter((i) => i.status === "WAITING_APPROVAL");
  return {
    context: ctx,
    items,
    auto_completed_items:
      asArr(obj.auto_completed_items).length > 0
        ? (obj.auto_completed_items as ProposalsListResponse["auto_completed_items"])
        : buildAutoCompletedForPack(ctx),
    pending_count: asNum(obj.pending_count, waiting.length),
    pending_l2_count: asNum(
      obj.pending_l2_count,
      waiting.filter((i) => i.autonomy_level === "L2").length,
    ),
    pending_l3_count: asNum(
      obj.pending_l3_count,
      waiting.filter((i) => i.autonomy_level === "L3").length,
    ),
    urgent_ad_stop_count: asNum(
      obj.urgent_ad_stop_count,
      waiting.filter((i) => i.is_urgent_ad_stop).length,
    ),
  };
}

export function normalizeLedgerList(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): LedgerListResponse {
  const obj = asObj(raw);
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const items: LedgerMutationRecord[] = asArr(obj.items).map((entry, idx) => {
    const m = asObj(entry);
    const actorTypeRaw = asStr(m.actor_type, "HUMAN").toUpperCase();
    return {
      mutation_id: asStr(m.mutation_id, `MUT-${idx}`),
      parent_mutation_id: asStr(m.parent_mutation_id) || null,
      tenant_id: asStr(m.tenant_id, ctx.tenant_id),
      store_id: asStr(m.store_id, ctx.store_id),
      proposal_id: asStr(m.proposal_id) || null,
      actor_type: (actorTypeRaw === "AGENT" || actorTypeRaw === "ROUTINE" ? actorTypeRaw : "HUMAN"),
      actor_id: asStr(m.actor_id, "ops_lead"),
      autonomy_level: toAutonomy(m.autonomy_level),
      idempotency_key: asStr(m.idempotency_key, ""),
      entity_gid: asStr(m.entity_gid, ""),
      before_snapshot_json: asObj(m.before_snapshot_json) as LedgerMutationRecord["before_snapshot_json"],
      after_snapshot_json: asObj(m.after_snapshot_json) as LedgerMutationRecord["after_snapshot_json"],
      diff_patch_json: asObj(m.diff_patch_json) as LedgerMutationRecord["diff_patch_json"],
      before_state_hash: asStr(m.before_state_hash, ""),
      after_state_hash: asStr(m.after_state_hash, ""),
      e2e_evidence_ref: asStr(m.e2e_evidence_ref) || null,
      verify_status: toLedgerStatus(m.verify_status),
      created_at: asStr(m.created_at, SNAPSHOT_TIMESTAMP),
    };
  });
  const rawWps = asArr(obj.waitpoints) as LedgerListResponse["waitpoints"];
  return {
    context: ctx,
    items,
    waitpoints: rawWps,
    followups: asArr(obj.followups).length > 0
      ? (obj.followups as LedgerListResponse["followups"])
      : rawWps.map((row) => ({
          check_id: row.waitpoint_id,
          proposal_id: row.proposal_id,
          record_id: row.mutation_id,
          status: row.status,
          expires_at: row.expires_at,
        })),
  };
}

function toCatalogStatus(raw: unknown): CatalogHealthStatus {
  const s = asStr(raw).toUpperCase();
  if (s === "BLOCKED" || s === "BLOCKED_MISSING_SPEC") {
    return "BLOCKED_MISSING_SPEC";
  }
  if (s === "EXEMPT_NORMAL" || s === "GIFT_EXEMPT") {
    return "GIFT_EXEMPT";
  }
  if (s === "DRAFT_SENT") {
    return "DRAFT_SENT";
  }
  if (s === "READY_TO_DRAFT" || s === "READY_FOR_DRAFT" || s === "WARNING") {
    return "READY_FOR_DRAFT";
  }
  return "NORMAL";
}

export function normalizeCatalogOverview(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): CatalogOverviewPayload {
  const obj = asObj(raw);
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);

  const cards = asArr(obj.summary_cards).map((c) => asObj(c));
  const totalCard = cards.find((c) => asStr(c.key) === "total_products");
  const blockedCard = cards.find((c) => asStr(c.key) === "blocked_or_warn");
  const dupCard = cards.find((c) => asStr(c.key) === "duplicate_groups");

  const products: CatalogProductItem[] =
    asArr(obj.products).length > 0
      ? (obj.products as CatalogProductItem[])
      : asArr(obj.sku_audits).map((entry) => {
          const s = asObj(entry);
          const blocking = asArr(s.blocking_findings).map((f) => {
            const fo = asObj(f);
            return asStr(fo.message ?? fo.detail ?? f, "");
          }).filter(Boolean);
          return {
            sku: asStr(s.sku, "SKU"),
            title: asStr(s.product_name ?? s.title, asStr(s.sku)),
            market: toMarket(asArr(s.market_tags)[0], toMarket(resolvePackForContext(ctx).store.market_code, "US")),
            product_type: asStr(s.product_type, "商品"),
            price_display: asStr(s.price_label ?? s.price_display, `${ctx.currency_symbol ?? "$"}0.00`),
            health_status: toCatalogStatus(s.catalog_status ?? s.health_status),
            status_label: asStr(s.status_label, "体检通过"),
            issue_note: asStr(s.display_note ?? s.issue_note, ""),
            detail_summary: asStr(s.suggested_action ?? s.detail_summary ?? s.display_note, ""),
            missing_fields: blocking,
            linked_proposal_id: asStr(s.linked_proposal_id) || null,
          };
        });

  const recipes: DuplicateAttributeRecipe[] =
    asArr(obj.recipes).length > 0
      ? (obj.recipes as DuplicateAttributeRecipe[])
      : asArr(obj.duplicate_clusters).map((entry, idx) => {
          const c = asObj(entry);
          return {
            recipe_id: asStr(c.cluster_id, `RCP-${idx + 1}`),
            attribute_name: asStr(c.canonical_label, "重复属性"),
            raw_values: asArr(c.variants).map((v) => String(v)),
            merged_value: asStr(c.canonical_label, ""),
            affected_skus: asNum(c.affected_products, 0),
            status: asBool(c.merged, false) ? "MERGED" : "PENDING",
          };
        });

  const images: ImageComplianceItem[] =
    asArr(obj.images).length > 0
      ? (obj.images as ImageComplianceItem[])
      : asArr(obj.image_audits).map((entry) => {
          const img = asObj(entry);
          const passed = asBool(img.passed, true);
          return {
            sku: asStr(img.sku, "SKU"),
            product_name: asStr(img.label ?? img.product_name, asStr(img.sku)),
            resolution: asStr(img.resolution, "1000x1000"),
            background_check: `边缘纯色占比 ${asNum(img.border_white_pct, 100)}%`,
            text_overlay_check: passed ? "无遮挡异常" : "建议补高清方图",
            status: passed ? "PASS" : "NEEDS_FIX",
            status_label: asStr(img.status_label, passed ? "合格" : "待优化"),
            note: asStr(img.note, passed ? "符合规范" : "请替换高清图"),
          };
        });

  const activeRecipeObj = asObj(obj.active_recipe);
  const pendingCount = asNum(obj.pending_count, 0);

  return {
    context: ctx,
    total_products_count: asNum(obj.total_products_count, asNum(totalCard?.count, products.length)),
    pending_attention_count: asNum(obj.pending_attention_count, asNum(blockedCard?.count, 0)),
    duplicate_group_count: asNum(obj.duplicate_group_count, asNum(dupCard?.count, recipes.length)),
    merge_applied: asBool(obj.merge_applied, Object.keys(activeRecipeObj).length > 0),
    last_merge_proposal_id:
      asStr(obj.last_merge_proposal_id) || asStr(activeRecipeObj.proposal_id) || null,
    products,
    recipes,
    images,
    pending_count: pendingCount,
    pending_l2_count: asNum(obj.pending_l2_count, pendingCount),
  };
}

export function normalizeGrowthOverview(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): GrowthOverviewPayload {
  const obj = asObj(raw);
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const symbol = ctx.currency_symbol ?? "$";

  const kpiObj = asObj(obj.kpis);
  const kpiArr = asArr(obj.kpis).map((x) => asObj(x));
  const findKpi = (key: string, fallback: string): string => {
    const row = kpiArr.find((item) => asStr(item.key) === key);
    return asStr(row?.value, fallback);
  };

  const adGroups: AdGroupProfitRow[] =
    asArr(obj.ad_groups).length > 0
      ? (obj.ad_groups as AdGroupProfitRow[])
      : asArr(obj.ad_campaigns).map((entry, idx) => {
          const d = asObj(entry);
          const actionCode = asStr(d.action_code, "PAUSE").toUpperCase();
          const recAction: AdGroupProfitRow["recommended_action"] =
            actionCode === "SCALE_UP" ? "scale" : actionCode === "CUT_30" ? "reduce" : "pause";
          const tone: AdGroupProfitRow["verdict_tone"] =
            recAction === "scale" ? "PROFIT" : recAction === "reduce" ? "WATCH" : "LOSS";
          const spend = asNum(d.spend_7d_usd, 0);
          return {
            ad_group_id: asStr(d.campaign_id, `ADG-${idx}`),
            name: asStr(d.campaign_name ?? d.name, `广告组 ${idx + 1}`),
            channel: asStr(d.channel, "广告渠道"),
            market: toMarket(d.market, toMarket(resolvePackForContext(ctx).store.market_code, "US")),
            spend_7d_usd: spend,
            spend_7d_display: asStr(d.spend_7d_label, formatMoney(spend, symbol)),
            real_roas: asNum(d.platform_roas ?? d.real_roas, 0),
            profit_verdict: asStr(d.plain_verdict ?? d.action_label, "待复核"),
            verdict_tone: tone,
            recommended_action: recAction,
            recommended_label: asStr(d.action_label, recAction === "pause" ? "建议暂停" : recAction === "reduce" ? "建议降额" : "建议放量"),
            action_button_label: recAction === "pause" ? "申请暂停" : recAction === "reduce" ? "申请降额" : "申请放量",
            monthly_impact_usd: asNum(d.estimated_monthly_impact_usd, Math.round(spend * 0.4)),
            pending_proposal_id: asStr(d.pending_proposal_id) || null,
          };
        });

  const funnelObj = asObj(obj.funnel_localization);
  const conversionSteps: ConversionDropStep[] =
    asArr(obj.conversion_steps).length > 0
      ? (obj.conversion_steps as ConversionDropStep[])
      : asArr(funnelObj.steps).map((entry, idx) => {
          const st = asObj(entry);
          const delta = asNum(st.delta_pct, 0);
          return {
            step_key: `step-${idx + 1}`,
            step_label: `${asNum(st.step_order, idx + 1)}. ${asStr(st.label, "环节")}`,
            rate_pct: Math.min(100, Math.max(8, Math.round(Math.abs(delta) || 60))),
            delta_label: asStr(st.metric_value_label, `${delta}%`),
            note: asStr(st.note_plain, ""),
            is_bottleneck: asBool(st.is_bottleneck, delta <= -10),
          };
        });

  const reviewClusters: ReviewThemeCluster[] =
    asArr(obj.review_clusters).length > 0
      ? (obj.review_clusters as ReviewThemeCluster[])
      : asArr(obj.voc_cards).map((entry, idx) => {
          const c = asObj(entry);
          return {
            cluster_id: asStr(c.cluster_id, `VOC-${idx}`),
            sku: asStr(c.sku, "SKU-HERO"),
            title: asStr(c.title ?? c.topic_label, `差评主题 ${idx + 1}`),
            mention_count: asNum(c.mention_count ?? c.count, 0),
            window_label: asStr(c.window_label, `近 14 天 · ${asNum(c.mention_count ?? c.count, 0)} 条反馈`),
            sample_quote: asStr(c.sample_quote ?? c.sample_review, "买家反馈说明不够直观。"),
            rewrite_suggestion: asStr(c.rewrite_suggestion ?? c.fix_summary, "补充核心参数与使用提示。"),
            before_copy: asStr(c.before_copy, "原有说明"),
            after_copy: asStr(c.after_copy, "建议改写说明"),
            estimated_gain_usd: asNum(c.estimated_gain_usd, 2400),
            pending_proposal_id: asStr(c.pending_proposal_id) || null,
          };
        });

  const pendingCount = asNum(obj.pending_count, 0);
  return {
    context: ctx,
    kpis: kpiArr.length > 0
      ? {
          blended_roas_display: findKpi("platform_roas", "3.42x"),
          weak_group_roas_display: findKpi("real_mer", "2.18x"),
          monthly_savings_display: findKpi("avoidable_spend_7d", `${symbol}4,820`),
          pending_reviews_display: findKpi("fixable_voc", "86 条"),
        }
      : {
          blended_roas_display: asStr(kpiObj.blended_roas_display, "3.42x"),
          weak_group_roas_display: asStr(kpiObj.weak_group_roas_display, "2.18x"),
          monthly_savings_display: asStr(kpiObj.monthly_savings_display, `${symbol}4,820`),
          pending_reviews_display: asStr(kpiObj.pending_reviews_display, "86 条"),
        },
    ad_groups: adGroups,
    conversion_steps: conversionSteps,
    review_clusters: reviewClusters,
    pending_count: pendingCount,
    pending_l2_count: asNum(obj.pending_l2_count, pendingCount),
  };
}

export function normalizeFinanceReconciliation(
  raw: unknown,
  period: FinancePeriod,
  fallbackCtx: StoreIsolationContext,
): FinanceReconciliationPayload {
  const obj = asObj(raw);
  if (asArr(obj.waterfall_rows).length > 0) {
    return obj as unknown as FinanceReconciliationPayload;
  }
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const { cm3FloorPct } = resolvePackForContext(ctx);
  const symbol = asStr(obj.currency_symbol, ctx.currency_symbol ?? "$");
  const wf = asObj(obj.waterfall);
  const pr = asObj(obj.payment_reconciliation);
  const ps = asObj(obj.promo_stacking);
  const periodLabel = period === "today" ? "今日" : period === "7d" ? "近 7 天" : "本月";
  const floorPctVal = asNum(wf.cm3_floor_pct ?? obj.cm3_floor_pct, cm3FloorPct);
  const floorText = floorPctVal.toFixed(1);

  const wfRows: ProfitWaterfallRow[] = asArr(wf.rows).map((entry, idx) => {
    const r = asObj(entry);
    const amt = asNum(r.amount, 0);
    return {
      step_key: asStr(r.step_key ?? r.tier, `step-${idx}`),
      label: asStr(r.plain_label ?? r.label, `利润层级 ${idx + 1}`),
      amount_display: formatMoney(amt, symbol),
      ratio_label: `(${asNum(r.margin_pct ?? r.ratio_pct, 0).toFixed(1)}%)`,
      note: asStr(r.note, "已按真实账单扣减"),
      is_floor_row: idx === 3,
    };
  });

  if (wfRows.length === 0) {
    const rev = asNum(wf.net_revenue, 0);
    wfRows.push(
      { step_key: "rev", label: `1. ${periodLabel}净销售额`, amount_display: formatMoney(rev, symbol), ratio_label: "(100%)", note: "扣除折扣与退货" },
      { step_key: "cm1", label: "2. 减去商品成本 → 货品毛利", amount_display: formatMoney(asNum(wf.cm1_amount, 0), symbol), ratio_label: `(${asNum(wf.cm1_pct, 0).toFixed(1)}%)`, note: "含采购成本" },
      { step_key: "cm2", label: "3. 减去物流与手续费 → 履约后毛利", amount_display: formatMoney(asNum(wf.cm2_amount, 0), symbol), ratio_label: `(${asNum(wf.cm2_pct, 0).toFixed(1)}%)`, note: "含履约与通道费" },
      { step_key: "cm3", label: "4. 减去广告实耗 → 广告后真实净利", amount_display: formatMoney(asNum(wf.cm3_amount, 0), symbol), ratio_label: `(${asNum(wf.cm3_pct, 0).toFixed(1)}%)`, note: "全渠道广告扣减", is_floor_row: true },
    );
  }

  const discrepancies: DiscrepancyOrderItem[] = [];
  const channels: PaymentChannelRow[] = asArr(pr.channels).map((entry, idx) => {
    const ch = asObj(entry);
    const diff = asNum(ch.variance, 0);
    const name = asStr(ch.channel_name, `通道 ${idx + 1}`);
    const orders = asArr(ch.discrepancy_orders);
    orders.forEach((o) => {
      const oo = asObj(o);
      discrepancies.push({
        order_id: asStr(oo.order_id, "#ORD-0000"),
        channel_name: name,
        refund_amount_display: `${asStr(oo.amount, "0")}`,
        reason: asStr(oo.reason, "在途退款时间差"),
        expected_settle_label: "预计 1–2 个工作日入账",
      });
    });
    const matched = Math.abs(diff) < 0.01;
    return {
      channel_id: `ch-${idx}`,
      channel_name: name,
      sub_label: matched ? "自动结算一致" : `${orders.length} 笔退款在途延迟`,
      orders_captured_display: formatMoney(asNum(ch.orders_captured, 0), symbol),
      bank_settled_display: formatMoney(asNum(ch.bank_settled, 0), symbol),
      variance_display: formatMoney(diff, symbol),
      status: matched ? "MATCHED" : "TIMING_DIFF",
      status_label: matched ? "完全一致" : `差额 ${formatMoney(diff, symbol)}`,
    };
  });

  const aboveFloor = asBool(wf.is_above_floor, asNum(wf.cm3_pct, floorPctVal) >= floorPctVal);
  const blocked = asArr(ps.blocked_combinations);
  const promoChecks: PromoStackingCheckItem[] = blocked.slice(0, 2).map((b, idx) => {
    const bo = asObj(b);
    return {
      rule_id: `PRM-${idx + 1}`,
      name: asStr(bo.combination_label ?? bo.label, `叠加组合 ${idx + 1}`),
      combined_discount_label: asStr(bo.reason_code, "已触发风控"),
      estimated_profit_pct: `${asNum(bo.cm3_pct, 0).toFixed(1)}%`,
      status: "BLOCKED",
      status_label: "已拦截叠券",
      note: asStr(bo.detail, "触发利润底线保护"),
    };
  });

  return {
    context: ctx,
    period,
    period_label: periodLabel,
    synced_at_label: "09:30 自动核对",
    currency_symbol: symbol,
    above_floor: aboveFloor,
    floor_badge_label: aboveFloor ? `高于 ${floorText}% 红线` : `低于 ${floorText}% 红线`,
    waterfall_rows: wfRows,
    payment_channels: channels,
    discrepancy_orders: discrepancies,
    reconcile_summary_text: `共 ${channels.length} 个收款通道，存在 ${discrepancies.length} 笔在途退款差异`,
    promo_checks:
      promoChecks.length > 0
        ? promoChecks
        : [
            {
              rule_id: "PRM-OK",
              name: "常规活动与赠品组合",
              combined_discount_label: "未见亏本叠券",
              estimated_profit_pct: `${asNum(wf.cm3_pct, 28.4).toFixed(1)}%`,
              status: "SAFE",
              status_label: "安全放行",
              note: "所有促销组合实付为正且守住利润底线",
            },
          ],
  };
}

export function normalizeLaunchpadState(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): LaunchpadStatePayload {
  const obj = asObj(raw);
  const ctx = toStoreContextFromRaw(
    Object.keys(asObj(obj.context)).length > 0 ? obj.context : obj,
    fallbackCtx,
  );
  const mode: LaunchpadMode = asStr(obj.mode) === "migration" ? "migration" : "new_store";
  const dbStatus = asStr(obj.store_status ?? obj.db_store_status, "PROVISIONING").toUpperCase();
  const isActive = dbStatus === "ACTIVE";
  const rawReport = asObj(obj.step5_e2e_report ?? obj.step5_e2e_result);
  const reportPassed = asBool(rawReport.passed, false);
  const hasReport = Object.keys(rawReport).length > 0;
  const unlocked = asBool(obj.step6_unlocked ?? obj.handoff_unlocked, reportPassed);

  const step5Result: LaunchpadE2EResult | null = hasReport
    ? {
        passed: reportPassed,
        ran_at: asStr(rawReport.ran_at ?? rawReport.executed_at, "刚刚").slice(0, 16),
        summary: asStr(
          rawReport.summary ?? rawReport.headline,
          reportPassed ? "模拟下单压测全部通过，已解锁正式开站移交。" : "压测尚未通过。",
        ),
        steps: asArr(rawReport.steps).map((s) => {
          const so = asObj(s);
          return {
            title: asStr(so.title ?? so.name, "检查项"),
            passed: asBool(so.passed, reportPassed),
            detail: asStr(so.detail ?? so.message, ""),
          };
        }),
      }
    : null;

  const rawSteps = asArr(obj.steps);
  const steps: LaunchpadStatePayload["steps"] =
    rawSteps.length === 6
      ? rawSteps.map((s, idx) => {
          const so = asObj(s);
          const hardPassed = asBool(so.hard_gate_passed, false) || asStr(so.status).toUpperCase() === "DONE";
          const st: LaunchpadStatePayload["steps"][number]["status"] = hardPassed
            ? "DONE"
            : idx === 5 && !unlocked
              ? "LOCKED"
              : "ACTIVE";
          return {
            step_number: asNum(so.step_number, idx + 1),
            title: asStr(so.title ?? so.plain_title, `第 ${idx + 1} 步`),
            status: st,
            status_label: asStr(so.status_label, st === "DONE" ? "已通过" : st === "LOCKED" ? "未解锁" : "进行中"),
          };
        })
      : [
          { step_number: 1, title: "选品与定位", status: "DONE", status_label: "已通过" },
          { step_number: 2, title: "主题与合规页", status: "DONE", status_label: "已通过" },
          { step_number: 3, title: "支付与税费", status: "DONE", status_label: "已通过" },
          { step_number: 4, title: "首批商品上架", status: unlocked ? "DONE" : "ACTIVE", status_label: unlocked ? "已通过" : "进行中" },
          { step_number: 5, title: "模拟下单压测", status: unlocked ? "DONE" : "ACTIVE", status_label: unlocked ? "压测通过" : "待压测" },
          { step_number: 6, title: "正式开站移交", status: isActive && unlocked ? "DONE" : unlocked ? "ACTIVE" : "LOCKED", status_label: isActive && unlocked ? "已移交" : unlocked ? "可移交" : "未解锁" },
        ];

  const checklist: LaunchpadChecklistItem[] =
    asArr(obj.step4_checklist).length > 0
      ? (obj.step4_checklist as LaunchpadChecklistItem[])
      : createSeedLaunchpadChecklistForPack(ctx);

  const completed = asNum(
    obj.completed_steps,
    steps.filter((s) => s.status === "DONE").length,
  );

  return {
    context: ctx,
    mode,
    store_status: isActive ? "ACTIVE" : "PROVISIONING",
    store_status_label: asStr(obj.store_status_label ?? obj.badge, isActive ? "正式营业" : "筹备中"),
    completed_steps: completed,
    total_steps: asNum(obj.total_steps, 6),
    steps,
    step4_checklist: checklist,
    redirect_rule_count: asNum(obj.redirect_rule_count, mode === "migration" ? 142 : 0),
    redirect_check_summary: asStr(
      obj.redirect_check_summary,
      mode === "migration"
        ? "老站迁移模式校验：已导入 142 条旧链接 301 重定向规则，防止老客搜索流量流失"
        : "新开独立站无需旧链接跳转校验",
    ),
    redirect_all_valid: asBool(obj.redirect_all_valid, true),
    safety_checks:
      asArr(obj.safety_checks).length > 0
        ? (obj.safety_checks as LaunchpadStatePayload["safety_checks"])
        : createSeedLaunchpadSafetyForPack(ctx),
    step5_e2e_result: step5Result,
    step6_unlocked: unlocked,
  };
}

export function normalizeRoutinesOverview(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): RoutinesOverviewPayload {
  const obj = asObj(raw);
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const countsObj = asObj(obj.counts_by_tier);
  const routines: RoutineItem[] = asArr(obj.routines).map((entry, idx) => {
    const r = asObj(entry);
    const tierRaw = asStr(r.tier, "DAILY").toUpperCase();
    const tier: RoutineTier =
      tierRaw === "REALTIME"
        ? "REALTIME"
        : tierRaw === "WEEKLY"
          ? "WEEKLY"
          : tierRaw === "MONTHLY_QUARTERLY" || tierRaw === "MONTHLY"
            ? "MONTHLY"
            : "DAILY";
    const tierLabel =
      tier === "REALTIME" ? "实时预警" : tier === "WEEKLY" ? "每周复盘" : tier === "MONTHLY" ? "月度核对" : "每日巡检";
    return {
      routine_id: asStr(r.routine_id, `RT-${idx + 1}`),
      tier,
      tier_label: asStr(r.tier_label, tierLabel),
      title: asStr(r.plain_title ?? r.title, `巡检项 ${idx + 1}`),
      trigger_desc: asStr(r.trigger_plain_desc ?? r.trigger_desc, "按计划自动运行"),
      action_desc: asStr(r.action_plain_desc ?? r.action_desc, "发现异常推送待我确认"),
      enabled: asBool(r.enabled, true),
      last_run_label: asStr(r.last_run_label, "已就绪"),
      last_result_label: asStr(r.last_result_label ?? r.last_status, "正常"),
    };
  });

  const rawTrack = asArr(obj.post_launch_items).length > 0
    ? asArr(obj.post_launch_items)
    : asArr(obj.reverify_waitpoints);
  const postLaunchItems: PostLaunchTrackItem[] = rawTrack.map((entry, idx) => {
    const w = asObj(entry);
    const state = asStr(w.state ?? w.status, "WAITING").toUpperCase();
    const verdict = asStr(w.verdict, "").toUpperCase();
    const mappedStatus: PostLaunchTrackItem["status"] =
      state === "RESUMED" || state === "VERIFIED_DONE"
        ? verdict.includes("ROLLBACK")
          ? "ROLLBACK_SUGGESTED"
          : "VERIFIED_DONE"
        : state === "TARGET_MET"
          ? "TARGET_MET"
          : "WAITING_REVIEW";
    return {
      track_id: asStr(w.track_id ?? w.waitpoint_id, `TRK-${idx + 1}`),
      title: asStr(w.title ?? w.proposal_title, `上线后跟踪项 ${idx + 1}`),
      sku_code: asStr(w.sku_code ?? w.entity_gid, ""),
      day_label: asStr(w.day_label ?? w.window, "复核窗口"),
      metric_summary: asStr(w.metric_summary ?? w.summary, "持续盯盘监控中"),
      status: mappedStatus,
      status_label: asStr(
        w.status_label,
        mappedStatus === "VERIFIED_DONE" ? "已完成复查" : mappedStatus === "ROLLBACK_SUGGESTED" ? "建议撤回" : mappedStatus === "TARGET_MET" ? "已达标" : "等待复查",
      ),
      due_now: asBool(w.due_now, state === "WAITING"),
    };
  });

  return {
    context: ctx,
    total_count: asNum(obj.total_count ?? obj.total, routines.length),
    enabled_count: asNum(obj.enabled_count, routines.filter((r) => r.enabled).length),
    realtime_count: asNum(obj.realtime_count ?? countsObj.REALTIME, routines.filter((r) => r.tier === "REALTIME").length),
    daily_count: asNum(obj.daily_count ?? countsObj.DAILY, routines.filter((r) => r.tier === "DAILY").length),
    weekly_count: asNum(obj.weekly_count ?? countsObj.WEEKLY, routines.filter((r) => r.tier === "WEEKLY").length),
    monthly_count: asNum(obj.monthly_count ?? countsObj.MONTHLY_QUARTERLY, routines.filter((r) => r.tier === "MONTHLY").length),
    intercepted_today_count: asNum(obj.intercepted_today_count, 2),
    post_launch_count: asNum(obj.post_launch_count, postLaunchItems.length),
    routines,
    post_launch_items: postLaunchItems,
    pending_count: asNum(obj.pending_count, 0),
    pending_l2_count: asNum(obj.pending_l2_count, 0),
  };
}

export function normalizeFulfillmentOverview(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): FulfillmentOverviewPayload {
  const obj = asObj(raw);
  if (asArr(obj.items).length > 0 && asArr(obj.return_buckets).length > 0) {
    return obj as unknown as FulfillmentOverviewPayload;
  }
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const symbol = ctx.currency_symbol ?? "$";
  const fraudObj = asObj(obj.fraud);
  const slaObj = asObj(obj.sla_breaches);
  const clrObj = asObj(obj.clearance);
  const retObj = asObj(obj.returns);
  const actionsMap = asObj(obj.order_actions);

  const items: AbnormalOrderItem[] = [];
  asArr(fraudObj.scores).forEach((entry) => {
    const s = asObj(entry);
    const id = asStr(s.order_id, "");
    const actObj = asObj(actionsMap[id]);
    items.push({
      object_id: id,
      object_kind: "ORDER",
      title: `订单 ${id}`,
      subtitle: asBool(s.auto_hold, false) ? "高危拦截待复核" : "低风险观察",
      risk_type_label: asStr(s.risk_level, "高危欺诈"),
      risk_tone: asBool(s.auto_hold, false) ? "HIGH" : "INFO",
      situation_summary: asArr(s.triggered_rules).map(String).join(" · ") || "风控评分达标",
      suggestion: asStr(s.recommendation, "挂起人工核实"),
      action_label: "核验并放行",
      handled_status: asStr(actObj.action) || null,
    });
  });

  asArr(slaObj.breaches).forEach((entry) => {
    const b = asObj(entry);
    const id = asStr(b.order_id, "");
    const actObj = asObj(actionsMap[id]);
    items.push({
      object_id: id,
      object_kind: "WAREHOUSE_SLA",
      title: `${asStr(b.warehouse_id, "海外仓")} · ${id}`,
      subtitle: `超期 ${asNum(b.hours_waiting, 48)} 小时`,
      risk_type_label: "履约超时",
      risk_tone: "WARN",
      situation_summary: "已打单超 48 小时未见承运商揽收扫描",
      suggestion: "发送催办工单",
      action_label: "一键催办",
      handled_status: asStr(actObj.action) || null,
    });
  });

  asArr(clrObj.proposals).forEach((entry) => {
    const p = asObj(entry);
    const sku = asStr(p.sku, "");
    items.push({
      object_id: sku,
      object_kind: "CLEARANCE_SKU",
      title: `${asStr(p.title, sku)} (${sku})`,
      subtitle: `库存 ${asNum(p.on_hand_qty, 0)} 件 · 库龄 ${asNum(p.inventory_age_days, 0)} 天`,
      risk_type_label: "滞销清仓",
      risk_tone: "INFO",
      situation_summary: `保本底价 ${symbol}${asStr(p.breakeven_floor, "0")}`,
      suggestion: `建议清仓价 ${symbol}${asStr(p.suggested_price, "0")}`,
      action_label: "送审清仓",
      handled_status: null,
      sku,
    });
  });

  const bucketMap: Record<string, ReturnLoopBucket["category_key"]> = {
    BUYER_MISUNDERSTANDING: "buyer_expectation",
    QUALITY_DEFECT: "quality_defect",
    SUSPECTED_RETURN_ABUSE: "suspected_abuse",
  };
  const returnBuckets: ReturnLoopBucket[] = [];
  for (const entry of asArr(retObj.buckets)) {
    const b = asObj(entry);
    const cat = asStr(b.category, "");
    const mapped = bucketMap[cat];
    if (!mapped) {
      continue;
    }
    returnBuckets.push({
      category_key: mapped,
      title:
        cat === "BUYER_MISUNDERSTANDING"
          ? "1. 买家预期误解"
          : cat === "QUALITY_DEFECT"
            ? "2. 产品质量缺陷"
            : "3. 疑似恶意退货",
      share_label: `${asNum(b.share_pct, 0)}% · ${asNum(b.count, 0)} 单`,
      order_count: asNum(b.count, 0),
      sample_reason: asArr(b.sample_reasons).map(String).join("；"),
      action_label:
        cat === "BUYER_MISUNDERSTANDING"
          ? "转详情页改稿"
          : cat === "QUALITY_DEFECT"
            ? "推送供应链核查"
            : "加入风控名单",
      routed_status: null,
    });
  }

  return {
    context: ctx,
    kpis: {
      high_risk_orders_count: asArr(fraudObj.scores).filter((x) => asBool(asObj(x).auto_hold, false)).length,
      high_risk_savings_display: `${symbol}2,640`,
      overdue_3pl_count: asArr(slaObj.breaches).length,
      aged_clearance_sku_count: asArr(clrObj.proposals).length,
      aged_capital_display: `${symbol}${asNum(clrObj.total_recoverable_revenue, 0).toLocaleString("en-US")}`,
      return_rate_display: "4.6%",
      recoverable_share_display: "38%",
    },
    items,
    return_total_count: asNum(retObj.total_returns, 0),
    return_buckets: returnBuckets,
    pending_count: asNum(obj.pending_count, 0),
    pending_l2_count: asNum(obj.pending_l2_count, 0),
  };
}

export function normalizeRetentionOverview(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): RetentionOverviewPayload {
  const obj = asObj(raw);
  if (asArr(obj.cohorts).length > 0 && asArr(obj.flows).length > 0) {
    return obj as unknown as RetentionOverviewPayload;
  }
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const symbol = ctx.currency_symbol ?? "$";
  const cohortsObj = asObj(obj.cohorts);
  const flowsObj = asObj(obj.flows_audit);
  const upsell = asObj(flowsObj.cart_upsell);

  const cohorts: RetentionCohortItem[] = asArr(cohortsObj.cohorts).map((entry, idx) => {
    const c = asObj(entry);
    const key = asStr(c.cohort_key, `COH-${idx}`);
    const actType: RetentionCohortItem["action_type"] = key.includes("SKIP")
      ? "skip_winback"
      : key.includes("VIP") || key.includes("POSTPARTUM")
        ? "postpartum_bundle"
        : "consumable_recall";
    const est = asNum(c.estimated_recall_revenue, 0);
    return {
      cohort_id: key,
      title: asStr(c.label ?? c.plain_title, key),
      size_label: `${asNum(c.customer_count, 0)} 人`,
      stage_label: asStr(c.stage_label ?? c.recommended_action, "耗材复购期"),
      opportunity_summary: `预估可召回 ${formatMoney(est, symbol)}`,
      action_label: actType === "skip_winback" ? "发起挽留流" : actType === "postpartum_bundle" ? "生成专属组合" : "发起换新提醒",
      action_type: actType,
      estimated_revenue_usd: est,
      pending_proposal_id: null,
    };
  });

  const flows: RetentionFlowItem[] = asArr(flowsObj.flow_results).map((entry, idx) => {
    const f = asObj(entry);
    const enabled = asBool(f.enabled, true);
    return {
      flow_id: asStr(f.flow_id, `FLW-${idx}`),
      title: asStr(f.flow_type, `自动化流 ${idx + 1}`),
      status_label: enabled ? "运行良好" : "可优化",
      status_tone: enabled ? "GOOD" : "OPTIMIZE",
      metrics_summary: `转化率 ${asNum(f.conversion_pct, 0)}% · 归因收入 ${formatMoney(asNum(f.revenue_attributed, 0), symbol)}`,
      hint_text: asStr(f.recommendation, enabled ? "保持监控" : "建议开启召回流"),
      action_label: enabled ? undefined : "优化推荐规则",
      pending_proposal_id: null,
    };
  });

  return {
    context: ctx,
    kpis: {
      repeat_share_display: "31.8%",
      repeat_delta_label: "较上月 +3.4%",
      active_subscribers_display: "4,620 人",
      subscriber_revenue_display: `预估召回 ${formatMoney(asNum(cohortsObj.total_cohort_recall_revenue, 0), symbol)}`,
      flow_revenue_display: formatMoney(asNum(flowsObj.total_flow_revenue, 0), symbol),
      flow_share_label: "占近 30 天私域自动化贡献",
      upsell_aov_display: `+${symbol}${asNum(upsell.aov_lift, 0).toFixed(2)}`,
      upsell_attach_label: `加购率 ${asNum(upsell.attach_rate_pct, 0)}%`,
    },
    cohorts,
    flows,
    pending_count: asNum(obj.pending_count, 0),
    pending_l2_count: asNum(obj.pending_l2_count, 0),
  };
}

export function normalizeGovernanceOverview(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): GovernanceOverviewPayload {
  const obj = asObj(raw);
  if (asArr(obj.security_cards).length > 0 && asArr(obj.sop_items).length > 0) {
    return obj as unknown as GovernanceOverviewPayload;
  }
  const ctx = toStoreContextFromRaw(obj.context, fallbackCtx);
  const exceptions: WhitelistExceptionItem[] = asArr(obj.exceptions).map((entry, idx) => {
    const e = asObj(entry);
    const sel = asObj(e.entity_selector);
    const scope =
      asStr(e.scope_label) ||
      Object.entries(sel).map(([k, v]) => `${k}=${String(v)}`).join(", ") ||
      "定向范围";
    const exp = asStr(e.expires_at, "").slice(0, 10);
    return {
      exception_id: asStr(e.exception_id, `EXC-${idx}`),
      scope_label: scope,
      field_rule: asStr(e.field_rule ?? e.target_field, ""),
      expires_at: exp,
      expires_display: exp || "有限期",
      is_expiring_soon: false,
      note: asStr(e.note ?? e.reason_code, "仅放行指定字段"),
    };
  });

  const freshnessObj = asObj(obj.freshness);
  const sources: DataSourceFreshnessItem[] = asArr(freshnessObj.sources).map((entry, idx) => {
    const s = asObj(entry);
    const stale = asBool(s.is_stale, false);
    return {
      source_id: asStr(s.source_id, `src-${idx}`),
      name: asStr(s.plain_name ?? s.source_id, `数据源 ${idx + 1}`),
      synced_label: stale ? "已过期 · 请立即同步" : "状态正常",
      status_label: stale ? "需同步" : "正常",
      is_stale: stale,
    };
  });

  const sopSum = asObj(obj.sop_summary);
  const basisSum = asObj(sopSum.basis_summary);
  const brandForGov = findBrandByTenant(ctx.tenant_id);
  const govStores: StoreSummary[] = brandForGov
    ? brandForGov.stores.map((st) => toStoreSummary(brandForGov, st))
    : [];
  return {
    context: ctx,
    security_cards: [
      { card_id: "SEC-01", title: "已隔离店铺数", value_display: `${govStores.length} 个站点`, detail: "数据完全独立，互不串店" },
      { card_id: "SEC-02", title: "高危操作保护", value_display: "已开启", detail: "禁止 AI 直接删商品、退款或改收款" },
      { card_id: "SEC-03", title: "特殊商品白名单", value_display: `${exceptions.length} 条生效中`, detail: "全部设有限期，到期自动失效" },
    ],
    stores: govStores,
    exceptions,
    sources,
    sop_items: createSeedSopLibraryForPack(ctx),
    compliance_rules: createSeedComplianceRulesForPack(ctx),
    basis_counts: {
      platform_count: asNum(basisSum.platform_regulation_count, 142),
      empirical_count: asNum(basisSum.store_empirical_count, 89),
      guardrail_count: asNum(basisSum.operational_guardrail_count, 34),
      total_count: asNum(basisSum.total_basis_count, 265),
    },
    pending_count: asNum(obj.pending_count, 0),
    pending_l2_count: asNum(obj.pending_l2_count, 0),
  };
}

function toSkuPricingRole(raw: unknown): SkuPricingRole {
  const s = asStr(raw).trim().toUpperCase();
  if (s === "BUNDLE" || s === "GIFT" || s === "ACCESSORY") {
    return s;
  }
  return "MAIN";
}

function mapVideoPhaseLabel(phase: unknown, segIdx: number): string {
  const normalized = asStr(phase).trim().toLowerCase();
  if (normalized === "hook") {
    return "痛点钩子";
  }
  if (normalized === "comparison") {
    return "实测对比";
  }
  if (normalized === "cta") {
    return "行动引导";
  }
  return segIdx === 0 ? "痛点钩子" : segIdx === 1 ? "实测对比" : "行动引导";
}

export function normalizeStrategyMediaPayload(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): CatalogStrategyMediaPayload {
  const obj = asObj(raw);
  const ctxObj = asObj(obj.context);
  const ctx = toStoreContextFromRaw(ctxObj, fallbackCtx);
  const { brand, cm3FloorPct } = resolvePackForContext(ctx);
  const fixture = getBrandStrategyFixture(brand);
  const floorText = cm3FloorPct.toFixed(1);
  const symbol = asStr(ctxObj.currency_symbol, ctx.currency_symbol ?? "$");
  const currencyCode = asStr(ctxObj.currency_code, ctx.currency_code ?? "USD");

  const heroObj = asObj(obj.hero_product);
  const cardsObj = asObj(obj.decision_cards);
  const valleyObj = asObj(obj.valley_analysis);

  const rawBands =
    asArr(valleyObj.bands).length > 0 ? asArr(valleyObj.bands) : asArr(valleyObj.price_bands);
  const bands: StrategyMediaPriceBand[] = rawBands.map((entry) => {
    const b = asObj(entry);
    const minP = roundHalfUpNumber(asNum(b.min_price ?? b.lower_bound ?? b.low, 0), 2);
    const maxP = roundHalfUpNumber(asNum(b.max_price ?? b.upper_bound ?? b.high, minP), 2);
    return {
      band_label: asStr(b.band_label ?? b.label, `${symbol}${minP}–${symbol}${maxP}`),
      min_price: minP,
      max_price: maxP,
      competitor_count: asNum(b.competitor_count ?? b.count, 0),
      share_pct: roundHalfUpNumber(asNum(b.share_pct, 0), 1),
      is_valley: asBool(b.is_valley, false),
      is_profitable: asBool(b.is_profitable, true),
    };
  });

  const pricingMatrix: StrategyMediaPricingRow[] = asArr(obj.pricing_matrix).map((entry) => {
    const r = asObj(entry);
    const role = toSkuPricingRole(r.role);
    const netPct = roundHalfUpNumber(asNum(r.net_margin_pct ?? r.after_coupon_cm3_pct, 0), 1);
    const belowFloor = asBool(r.below_floor ?? r.below_cm3_floor, false);
    const roleLabelFallback =
      role === "BUNDLE"
        ? "组合套装"
        : role === "GIFT"
          ? "随单赠品"
          : role === "ACCESSORY"
            ? "高毛利配件"
            : "主推单品";
    return {
      role,
      role_label: asStr(r.role_label, roleLabelFallback),
      sku: asStr(r.sku, fixture.hero_sku),
      title: asStr(r.title, fixture.product_name),
      cost_and_fulfillment_display: asStr(
        r.cost_and_fulfillment_display,
        `${symbol}${roundHalfUpNumber(asNum(r.cost_and_fulfillment, 0), 2).toFixed(2)}`,
      ),
      breakeven_display: asStr(
        r.breakeven_display,
        `${symbol}${roundHalfUpNumber(asNum(r.breakeven_price, 0), 2).toFixed(2)}`,
      ),
      target_price_display: asStr(
        r.target_price_display,
        `${symbol}${roundHalfUpNumber(asNum(r.target_price, 0), 2).toFixed(2)}`,
      ),
      coupon_label: asStr(
        r.coupon_label,
        role === "GIFT" ? "0%（赠品）" : `${roundHalfUpNumber(asNum(r.coupon_discount_pct, 0), 1).toFixed(1)}% 券`,
      ),
      after_coupon_price_display: asStr(
        r.after_coupon_price_display,
        `${symbol}${roundHalfUpNumber(asNum(r.after_coupon_price, 0), 2).toFixed(2)}`,
      ),
      net_margin_pct: netPct,
      net_margin_display: asStr(
        r.net_margin_display,
        role === "GIFT" ? "赠品免检" : `${netPct.toFixed(1)}%`,
      ),
      below_floor: belowFloor,
      status_label: asStr(
        r.status_label,
        role === "GIFT"
          ? `赠品免检（${fixture.gift_exception_ref}）`
          : belowFloor
            ? `低于 ${floorText}% 底线`
            : "毛利健康",
      ),
    };
  });

  const mainImages: StrategyMediaImageSlot[] = asArr(obj.main_images).map((entry, idx) => {
    const img = asObj(entry);
    const passed = asBool(img.passed, true);
    return {
      slot: asNum(img.slot, idx + 1),
      title: asStr(img.title, `主图 ${String(idx + 1).padStart(2, "0")}`),
      scene_label: asStr(img.scene_label, "商品场景图"),
      resolution: asStr(img.resolution, "1600x1600"),
      border_purity_label: asStr(img.border_purity_label, "边缘纯白 100.0%"),
      passed,
      status_label: asStr(img.status_label, passed ? "实审通过" : "待优化"),
    };
  });

  const shortVideos: StrategyMediaShortVideo[] = asArr(obj.short_videos).map((entry, idx) => {
    const v = asObj(entry);
    const totalSec = asNum(v.total_duration_sec, 15);
    const passed = asBool(v.compliance_passed, true);
    const segments: StrategyMediaVideoSegment[] = asArr(v.segments).map((seg, segIdx) => {
      const s = asObj(seg);
      const startSec = asNum(s.start_sec, segIdx === 0 ? 0 : segIdx === 1 ? 4 : 11);
      const endSec = asNum(s.end_sec, segIdx === 0 ? 3 : segIdx === 1 ? 10 : totalSec);
      const dur = asNum(s.duration_sec, Math.max(0.5, endSec - startSec + (segIdx === 0 ? 0 : 1)));
      const stageLabelRaw = asStr(s.stage_label ?? s.stage ?? s.role, "").trim();
      return {
        window_label: asStr(
          s.window_label ?? s.time_range_label ?? s.time_range,
          `${startSec}–${endSec}s`,
        ),
        stage_label: stageLabelRaw || mapVideoPhaseLabel(s.phase, segIdx),
        script: asStr(
          s.script ?? s.voiceover_script ?? s.voiceover ?? s.narration ?? s.visual_direction,
          "",
        ),
        duration_sec: dur,
      };
    });
    return {
      video_id: asStr(v.video_id, `VID-0${idx + 1}`),
      title: asStr(v.title, `15s 竖版短视频 ${idx + 1}`),
      aspect_ratio: asStr(v.aspect_ratio, "9:16"),
      total_duration_sec: totalSec,
      duration_label: asStr(v.duration_label, `${totalSec.toFixed(1)}s`),
      segments,
      compliance_passed: passed,
      status_label: asStr(v.status_label, passed ? "分镜合规" : "待整改"),
    };
  });

  const pendingCount = asNum(obj.pending_count, 0);
  const breakeven = roundHalfUpNumber(asNum(cardsObj.breakeven_price, Number(fixture.breakeven_est_usd)), 2);
  const mainRole = fixture.sku_roles.find((r) => r.role === "MAIN");
  const targetPrice = roundHalfUpNumber(
    asNum(cardsObj.target_price, Number(mainRole?.target_price ?? "0")),
    2,
  );
  const summaryText = asStr(valleyObj.summary, "").trim() || asStr(valleyObj.rationale, "");

  return {
    context: {
      tenant_id: asStr(ctxObj.tenant_id, ctx.tenant_id),
      store_id: asStr(ctxObj.store_id, ctx.store_id),
      currency_code: currencyCode,
      currency_symbol: symbol,
      display_name: asStr(ctxObj.display_name, ctx.display_name),
    },
    hero_product: {
      sku: asStr(heroObj.sku, fixture.hero_sku),
      product_name: asStr(heroObj.product_name, fixture.product_name),
      entity_gid: asStr(heroObj.entity_gid, fixture.entity_gid),
      target_status: "DRAFT",
      core_selling_point: asStr(heroObj.core_selling_point, fixture.core_selling_point),
      selling_point_converged: asBool(heroObj.selling_point_converged, true),
    },
    decision_cards: {
      opportunity_band_display: asStr(cardsObj.opportunity_band_display, `${symbol}${breakeven}`),
      opportunity_band_note: asStr(cardsObj.opportunity_band_note, "竞品稀疏且高于保本价"),
      breakeven_and_target_display: asStr(
        cardsObj.breakeven_and_target_display,
        `${symbol}${breakeven.toFixed(2)} / ${symbol}${targetPrice.toFixed(2)}`,
      ),
      breakeven_price: breakeven,
      target_price: targetPrice,
      cm3_floor_pct: roundHalfUpNumber(asNum(cardsObj.cm3_floor_pct, cm3FloorPct), 1),
      media_pack_display: asStr(cardsObj.media_pack_display, "9 张主图 + 3 条短视频"),
      media_pack_note: asStr(cardsObj.media_pack_note, "全部 1600×1600 白底像素实审通过 · 9:16 竖版 ≤15s"),
    },
    valley_analysis: {
      sample_count: asNum(valleyObj.sample_count, 20),
      top_band_share_pct: roundHalfUpNumber(asNum(valleyObj.top_band_share_pct, 30.0), 1),
      hhi_index: roundHalfUpNumber(asNum(valleyObj.hhi_index, 2450.0), 1),
      opportunity_band_label: asStr(
        valleyObj.opportunity_band_label ?? cardsObj.opportunity_band_display,
        `${symbol}${breakeven}`,
      ),
      opportunity_band_min: roundHalfUpNumber(
        asNum(valleyObj.opportunity_band_min ?? valleyObj.opportunity_band_low, breakeven),
        2,
      ),
      opportunity_band_max: roundHalfUpNumber(
        asNum(valleyObj.opportunity_band_max ?? valleyObj.opportunity_band_high, targetPrice),
        2,
      ),
      recommended_price: roundHalfUpNumber(asNum(valleyObj.recommended_price, targetPrice), 2),
      bands,
      summary: summaryText,
    },
    pricing_matrix: pricingMatrix,
    main_images: mainImages,
    short_videos: shortVideos,
    pending_count: pendingCount,
    pending_l2_count: asNum(obj.pending_l2_count, pendingCount),
  };
}

export function normalizeStrategyMediaPackageResponse(
  raw: unknown,
  fallbackCtx: StoreIsolationContext,
): StrategyMediaPackageDraftResponse {
  const obj = asObj(raw);
  const proposal = normalizeProposalRecord(obj.proposal, fallbackCtx);
  const strategyMedia = normalizeStrategyMediaPayload(obj.strategy_media, fallbackCtx);
  const pendingCount = asNum(obj.pending_count, strategyMedia.pending_count);
  return {
    status: "DRAFT_PROPOSAL_CREATED",
    proposal_id: asStr(obj.proposal_id, proposal.proposal_id),
    proposal,
    draft_status: "DRAFT",
    message: asStr(
      obj.message,
      `已打包 9 张主图与 3 条短视频分镜并生成草稿（${proposal.proposal_id}）。`,
    ),
    pending_count: pendingCount,
    pending_l2_count: asNum(obj.pending_l2_count, pendingCount),
    strategy_media: strategyMedia,
  };
}
