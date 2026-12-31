import type {
  AdGroupProfitRow,
  AutoCompletedItem,
  CatalogHealthStatus,
  CatalogProductItem,
  CompetitorGeoItem,
  ConversionDropStep,
  DenominatorLedgerSnapshot,
  DuplicateAttributeRecipe,
  EvidenceGrade,
  GateCode,
  GovernanceMatrixItem,
  ImageComplianceItem,
  MarketCode,
  MetricDictionaryItem,
  ProposalRecord,
  ReviewThemeCluster,
  ScqaRow,
  StoreIsolationContext,
  TodayEventItem,
} from "@/lib/types";
import { getDefaultStoreContext, resolvePackForContext, type RawBrandPack } from "./packLoader";

export const DEFAULT_STORE_CONTEXT: StoreIsolationContext = getDefaultStoreContext();
export const SNAPSHOT_TIMESTAMP = "2026-12-30T14:42:00Z";
export const SNAPSHOT_TIME_SHORT = "14:42";
export const LEDGER_VERSION = "v2.4.1";

type Obj = Record<string, unknown>;

function asObj(v: unknown): Obj {
  return v !== null && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
}

function asArr(v: unknown): unknown[] {
  return Array.isArray(v) ? v : [];
}

function asStr(v: unknown, fb = ""): string {
  return typeof v === "string" ? v : fb;
}

function asNum(v: unknown, fb = 0): number {
  if (typeof v === "number" && Number.isFinite(v)) return v;
  if (typeof v === "string" && v.trim()) {
    const n = Number(v.replace(/[%,$€£CA\s]/g, ""));
    if (Number.isFinite(n)) return n;
  }
  return fb;
}

function toMarket(raw: unknown, fb: Exclude<MarketCode, "ALL"> = "US"): Exclude<MarketCode, "ALL"> {
  const s = asStr(raw).trim().toUpperCase();
  if (
    s === "US" || s === "EU" || s === "UK" || s === "CA" ||
    s === "DE" || s === "FR" || s === "IT" || s === "ES" || s === "SE"
  ) {
    return s;
  }
  return fb;
}

function toGrade(raw: unknown): EvidenceGrade {
  const s = asStr(raw).toUpperCase();
  return s === "R" || s === "M" ? s : "E";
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

function getStoreFixture(mapObj: Obj, storeId: string, defaultStoreId: string): Obj {
  const exact = asObj(mapObj[storeId]);
  if (Object.keys(exact).length > 0) return exact;
  return asObj(mapObj[defaultStoreId]);
}

export function buildMetricsDictionaryForPack(ctx: StoreIsolationContext): MetricDictionaryItem[] {
  const { brand } = resolvePackForContext(ctx);
  const cockpit = asObj(brand.demo_fixtures.cockpit);
  return asArr(cockpit.metrics_dictionary).map((entry, idx) => {
    const m = asObj(entry);
    const st = asStr(m.status, "OK").toUpperCase();
    return {
      code: asStr(m.code, `M${String(idx + 1).padStart(2, "0")}`),
      name: asStr(m.label ?? m.name, ""),
      plain_name: asStr(m.plain_name ?? m.label ?? m.name, ""),
      category: asStr(m.category ?? m.domain, "经营指标"),
      formula: asStr(m.formula, ""),
      current_value: asStr(m.current_value, "-"),
      target_value: asStr(m.target_value ?? m.guardrail, "-"),
      evidence_grade: toGrade(m.evidence_grade),
      owner_operator: asStr(m.owner_operator, "系统巡检"),
      status: st === "ALERT" ? "ALERT" : st === "WATCH" ? "WATCH" : "OK",
    };
  });
}

export function buildG1G11MatrixForPack(ctx: StoreIsolationContext): GovernanceMatrixItem[] {
  const { brand } = resolvePackForContext(ctx);
  const cockpit = asObj(brand.demo_fixtures.cockpit);
  return asArr(cockpit.g1_g11_matrix).map((entry, idx) => {
    const g = asObj(entry);
    const lvl = asStr(g.autonomy_level, "L2").toUpperCase();
    const st = asStr(g.status, "ACTIVE").toUpperCase();
    return {
      gate_id: asStr(g.code ?? g.gate_id, `G${idx + 1}`),
      name: asStr(g.plain_name ?? g.name, `护栏 G${idx + 1}`),
      domain: asStr(g.domain, "安全治理"),
      owner_operator: asStr(g.owner_operator ?? g.owner, "安全中心"),
      autonomy_level: (lvl === "L0" || lvl === "L1" || lvl === "L3" ? lvl : "L2"),
      evidence_grade: toGrade(g.evidence_grade),
      coverage_pct: asNum(g.coverage_pct, 100),
      enforce_mode: asStr(g.enforce_mode, "强制开启"),
      status: st === "ENFORCED" ? "ENFORCED" : st === "READY" ? "READY" : "ACTIVE",
    };
  });
}

export function buildCompetitorGeoForPack(ctx: StoreIsolationContext): CompetitorGeoItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  const cockpit = asObj(brand.demo_fixtures.cockpit);
  const byStore = asObj(cockpit.by_store);
  const storeFix = getStoreFixture(byStore, store.store_id, brand.default_store_id);
  const rawStoreComp = asArr(storeFix.competitor_geo);

  if (store.store_id === brand.default_store_id && brand.competitors.length > 0) {
    return brand.competitors.map((c) => ({
      rank: c.rank,
      brand: c.brand,
      is_self: c.is_self,
      geo_citation_share_pct: c.geo_citation_share_pct,
      ai_answer_presence_pct: c.ai_answer_presence_pct,
      schema_readiness: c.schema_readiness,
      webmcp_status: c.webmcp_status,
      avg_mention_position: c.avg_mention_position,
      delta_vs_self_pp: c.delta_vs_self_pp,
    }));
  }

  if (rawStoreComp.length > 0) {
    return rawStoreComp.map((entry, idx) => {
      const c = asObj(entry);
      const share = asNum(c.geo_citation_share_pct ?? c.geo_share_pct, 0);
      return {
        rank: asNum(c.rank, idx + 1),
        brand: asStr(c.brand, `Brand ${idx + 1}`),
        is_self: Boolean(c.is_self),
        geo_citation_share_pct: share,
        ai_answer_presence_pct: asNum(c.ai_answer_presence_pct ?? c.schema_score, share),
        schema_readiness: asStr(c.schema_readiness, asNum(c.schema_score, 0) >= 80 ? "完整" : "良好"),
        webmcp_status: asStr(c.webmcp_status, c.webmcp_ready ? "就绪" : "未接入"),
        avg_mention_position: asNum(c.avg_mention_position, idx + 1),
        delta_vs_self_pp: asNum(c.delta_vs_self_pp, 0),
      };
    });
  }

  return brand.competitors.map((c) => ({
    rank: c.rank,
    brand: c.brand,
    is_self: c.is_self,
    geo_citation_share_pct: c.geo_citation_share_pct,
    ai_answer_presence_pct: c.ai_answer_presence_pct,
    schema_readiness: c.schema_readiness,
    webmcp_status: c.webmcp_status,
    avg_mention_position: c.avg_mention_position,
    delta_vs_self_pp: c.delta_vs_self_pp,
  }));
}

export function buildCockpitSeedForPack(ctx: StoreIsolationContext): {
  netRevenue: number;
  netRevenueDisplay: string;
  netRevenueDelta: string;
  gmv: number;
  gmvDisplay: string;
  cm1Pct: number;
  cm2Pct: number;
  cm3Pct: number;
  cm3FloorPct: number;
  techCroScore: number;
  seoAeoGeoScore: number;
  webmcpReady: boolean;
  reworkRatePct: number;
  ledger: DenominatorLedgerSnapshot;
  scqaRows: ScqaRow[];
  todayEvents: TodayEventItem[];
  competitors: CompetitorGeoItem[];
  metricsDictionary: MetricDictionaryItem[];
  g1G11Matrix: GovernanceMatrixItem[];
} {
  const { brand, store, cm3FloorPct } = resolvePackForContext(ctx);
  const cockpit = asObj(brand.demo_fixtures.cockpit);
  const byStore = asObj(cockpit.by_store);
  const sf = getStoreFixture(byStore, store.store_id, brand.default_store_id);
  const marketCode = toMarket(store.market_code, "US");
  const denom = asObj(sf.denominator);
  const baseline = asNum(denom.baseline_count, 100);
  const excluded = asNum(denom.scope_excluded_count, 40);
  const remediated = asNum(denom.true_remediated_count, 40);
  const newly = asNum(denom.newly_introduced_count, 5);
  const openCount = asNum(denom.current_open_count, baseline - excluded - remediated + newly);

  const ledger: DenominatorLedgerSnapshot = {
    tenant_id: brand.tenant_id,
    store_id: store.store_id,
    audit_scope: "catalog_governance",
    baseline_count: baseline,
    scope_excluded_count: excluded,
    true_remediated_count: remediated,
    newly_introduced_count: newly,
    current_open_count: openCount,
    is_balanced: baseline - excluded - remediated + newly === openCount,
  };

  const proposals = buildProposalsForPack(ctx);
  const fallbackPropId = proposals[0]?.proposal_id ?? "PROP-001";
  const scqaRows: ScqaRow[] = asArr(sf.scqa_overview).map((entry, idx) => {
    const r = asObj(entry);
    const propId = asStr(r.linked_proposal_id, fallbackPropId);
    const impactUsd = asNum(r.impact_usd ?? r.expected_value_usd, 0);
    const title = asStr(r.title, `重点问题 ${idx + 1}`);
    const isUrgent = title.includes("紧急") || title.includes("止损") || title.includes("红线");
    return {
      priority: asStr(r.id ?? r.priority, `P${idx + 1}`),
      title,
      plain_title: asStr(r.plain_title, title),
      plain_action_label: asStr(r.plain_action_label, isUrgent ? "紧急止损" : "查看方案"),
      action_href: asStr(r.action_href, `/approvals?proposal=${encodeURIComponent(propId)}`),
      domain: asStr(r.domain, "compliance_ops"),
      market: toMarket(r.market, marketCode),
      situation_summary: asStr(r.answer ?? r.complication ?? r.situation, "查看优化与修复方案"),
      expected_value_usd: impactUsd,
      expected_value_display: asStr(
        r.impact_label ?? r.expected_value_display,
        `${store.currency_symbol}${Math.round(impactUsd).toLocaleString("en-US")}`,
      ),
      evidence_grade: toGrade(r.evidence_grade),
      horizon: asStr(r.horizon) === "Next" ? "Next" : asStr(r.horizon) === "Later" ? "Later" : "Now",
      affected_skus: asNum(r.affected_skus, 4),
      linked_proposal_id: propId,
      status_label: asStr(r.status_label, isUrgent ? "紧急止损" : "待我确认"),
    };
  });

  const rawWbEvents = asArr(sf.workbench_today_events);
  const rawEvents = rawWbEvents.length > 0 ? rawWbEvents : asArr(sf.today_events);
  const todayEvents: TodayEventItem[] = rawEvents.map((entry, idx) => {
    const e = asObj(entry);
    const sev = asStr(e.severity, "ROUTINE").toUpperCase();
    const rawTs = asStr(e.timestamp, "14:00");
    const shortTs = rawTs.includes("T") ? rawTs.slice(11, 16) : rawTs;
    return {
      event_id: asStr(e.event_id, `EVT-${store.store_id}-${idx + 1}`),
      severity: sev === "P0" ? "P0" : sev === "HEAL" ? "HEAL" : "ROUTINE",
      timestamp: shortTs,
      title: asStr(e.title, "系统提醒"),
      plain_title: asStr(e.plain_title ?? e.title, "系统提醒"),
      detail: asStr(e.detail, ""),
      actor: asStr(e.actor ?? e.category, "routine_watch"),
      linked_proposal_id: asStr(e.linked_proposal_id) || undefined,
    };
  });

  const deltaRaw = asStr(sf.delta_pct, "+0.0%");
  const deltaLabel =
    deltaRaw === "0.0%" && store.store_status.toUpperCase() === "PROVISIONING"
      ? "筹备测试中"
      : deltaRaw.startsWith("较昨日")
        ? deltaRaw
        : `较昨日 ${deltaRaw}`;

  return {
    netRevenue: asNum(sf.net_revenue_amount, 0),
    netRevenueDisplay: asStr(sf.net_revenue_display, `${store.currency_symbol}0`),
    netRevenueDelta: deltaLabel,
    gmv: asNum(sf.gmv_amount, 0),
    gmvDisplay: asStr(sf.gmv_display, `${store.currency_symbol}0`),
    cm1Pct: asNum(sf.cm1_num ?? sf.cm1_pct, 0),
    cm2Pct: asNum(sf.cm2_num ?? sf.cm2_pct, 0),
    cm3Pct: asNum(sf.cm3_num ?? sf.cm3_pct, 0),
    cm3FloorPct,
    techCroScore: asNum(sf.tech_cro_score, 85),
    seoAeoGeoScore: asNum(sf.seo_aeo_geo_score, 76),
    webmcpReady: Boolean(sf.webmcp_ready ?? true),
    reworkRatePct: asNum(sf.rework_rate_num ?? sf.rework_rate_pct, 0.5),
    ledger,
    scqaRows,
    todayEvents,
    competitors: buildCompetitorGeoForPack(ctx),
    metricsDictionary: buildMetricsDictionaryForPack(ctx),
    g1G11Matrix: buildG1G11MatrixForPack(ctx),
  };
}

export function buildAutoCompletedForPack(ctx: StoreIsolationContext): AutoCompletedItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  const cockpit = asObj(brand.demo_fixtures.cockpit);
  const byStore = asObj(cockpit.by_store);
  const exact = asObj(byStore[store.store_id]);
  const fallback = asObj(byStore[brand.default_store_id]);
  const raw = asArr(exact.auto_completed_items).length > 0
    ? asArr(exact.auto_completed_items)
    : asArr(fallback.auto_completed_items);
  return raw.map((entry, idx) => {
    const a = asObj(entry);
    return {
      item_id: asStr(a.item_id, `AUTO-${idx + 1}`),
      completed_at: asStr(a.completed_at, "12:00"),
      title: asStr(a.title, "自动体检项"),
      result_summary: asStr(a.result_summary, "已完成"),
      category_label: asStr(a.category_label, "自动巡检"),
    };
  });
}

function mapRawProposal(
  raw: Obj,
  brand: RawBrandPack,
  storeId: string,
  currencySymbol: string,
  defaultMarket: Exclude<MarketCode, "ALL">,
  cm3FloorPct: number,
  idx: number,
  localizePrefix?: string,
): ProposalRecord {
  const baseId = asStr(raw.proposal_id, `PROP-${idx + 1}`);
  const proposalId = localizePrefix ? `${baseId}-${localizePrefix}` : baseId;
  const dryRunRaw = asObj(raw.dry_run_diff_json ?? raw.dry_run_diff);
  const dryRunDiff: ProposalRecord["dry_run_diff"] = {};
  const diffEntries: ProposalRecord["diff_entries"] = [];
  for (const [k, v] of Object.entries(dryRunRaw)) {
    const vo = asObj(v);
    const b = typeof vo.before === "string" ? vo.before : JSON.stringify(vo.before ?? "");
    const a = typeof vo.after === "string" ? vo.after : JSON.stringify(vo.after ?? "");
    dryRunDiff[k] = { before: b, after: a };
    diffEntries.push({ field: k, label: k, before: b, after: a });
  }

  const beforeItems = asArr(raw.plain_before_items).map(String);
  const afterItems = asArr(raw.plain_after_items).map(String);
  const plainComparisons =
    beforeItems.length > 0 || afterItems.length > 0
      ? [
          {
            label: "修改前后对比",
            before_text: beforeItems.join("；") || "维持现状",
            after_text: afterItems.join("；") || "按方案更新",
          },
        ]
      : diffEntries.map((d) => ({ label: d.label, before_text: d.before, after_text: d.after }));

  const replayObj = asObj(raw.e2e_replay_summary);
  const checkoutSteps = asArr(replayObj.checks).map((line) => {
    const txt = String(line);
    return { title: txt.slice(0, 18), passed: Boolean(replayObj.passed ?? true), detail: txt };
  });

  const cm3Raw = asObj(raw.cm3_impact_json ?? raw.cm3_impact);
  const rawBefore = asNum(cm3Raw.cm3_before ?? cm3Raw.before_cm3_pct, cm3FloorPct / 100);
  const rawAfter = asNum(cm3Raw.cm3_after ?? cm3Raw.after_cm3_pct, cm3FloorPct / 100);
  const rawFloor = asNum(cm3Raw.floor ?? cm3Raw.guardrail_floor_pct, cm3FloorPct / 100);
  const beforePct = rawBefore <= 1 ? Number((rawBefore * 100).toFixed(1)) : rawBefore;
  const afterPct = rawAfter <= 1 ? Number((rawAfter * 100).toFixed(1)) : rawAfter;
  const floorPct = rawFloor <= 1 ? Number((rawFloor * 100).toFixed(1)) : rawFloor;

  const title = asStr(raw.title, proposalId);
  const plainTitle = asStr(raw.plain_title, title);
  const gainRaw = asStr(raw.plain_gain_label ?? raw.plain_impact_label, "预估正向收益");
  const gainDisplay = currencySymbol === "$" ? gainRaw : gainRaw.replaceAll("$", currencySymbol);
  const excRef = asStr(raw.exception_rule_ref) || null;
  const matchingExc = excRef
    ? brand.default_exceptions.find((e) => e.rule_ref === excRef)
    : undefined;
  const autonomyRaw = asStr(raw.autonomy_level, "L2").toUpperCase();
  const isUrgent = Boolean(raw.is_urgent_ad_stop) || title.includes("紧急") || title.includes("止损");

  return {
    proposal_id: proposalId,
    tenant_id: brand.tenant_id,
    store_id: storeId,
    entity_gid: asStr(raw.entity_gid, `gid://shopify/Product/${idx + 1}`),
    sku_code: asStr(raw.sku_code, `SKU-${idx + 1}`),
    market: localizePrefix ? defaultMarket : toMarket(raw.market, defaultMarket),
    title,
    plain_title: plainTitle,
    summary: asStr(raw.summary, plainTitle),
    plain_summary: asStr(raw.plain_summary, plainTitle),
    plain_category_label: isUrgent ? "紧急广告止损" : excRef ? "白名单与合规" : "商品与页面优化",
    plain_impact_label: gainDisplay,
    plain_time_label: "14:40",
    is_urgent_ad_stop: isUrgent,
    plain_comparisons: plainComparisons,
    checkout_check_steps: checkoutSteps,
    plain_exception_note: matchingExc?.plain_summary ?? null,
    operator_family: "compliance_ops",
    autonomy_level: autonomyRaw === "L0" || autonomyRaw === "L1" || autonomyRaw === "L3" ? autonomyRaw : "L2",
    status: "WAITING_APPROVAL",
    affected_sku_count: asNum(raw.affected_sku_count, 1),
    waitpoint_timeout_label: asStr(raw.waitpoint_timeout_label, "24h"),
    waitpoint_expires_at: "2026-12-31T14:40:00Z",
    exception_rule_ref: excRef,
    exception_banner_text: matchingExc?.plain_summary ?? null,
    dry_run_diff: dryRunDiff,
    diff_entries: diffEntries,
    gate_results: asArr(raw.gate_results_json ?? raw.gate_results).map((g) => {
      const go = asObj(g);
      return {
        gate_code: toGateCode(go.gate_code),
        label: asStr(go.label) || undefined,
        passed: Boolean(go.passed ?? true),
        detail: asStr(go.detail, ""),
      };
    }),
    evidences: asArr(raw.evidences_json ?? raw.evidences).map((ev, eIdx) => {
      const eo = asObj(ev);
      return {
        evidence_id: asStr(eo.evidence_id, `EV-${proposalId}-${eIdx}`),
        grade: toGrade(eo.grade),
        source: asStr(eo.source, "系统核验"),
        summary: asStr(eo.summary, ""),
      };
    }),
    cm3_impact: {
      before_cm3_pct: beforePct,
      after_cm3_pct: afterPct,
      guardrail_floor_pct: floorPct,
      delta_pp: Number((afterPct - beforePct).toFixed(1)),
      estimated_revenue_impact_usd: asNum(cm3Raw.delta_usd, 0),
      note: `确认上线后自动跟踪 7 天效果，守住 ${floorPct.toFixed(1)}% 底线。`,
    },
    before_snapshot: asObj(raw.before_snapshot_json) as ProposalRecord["before_snapshot"],
    after_snapshot: asObj(raw.after_snapshot_json) as ProposalRecord["after_snapshot"],
    committed_mutation_id: null,
    pre_commit_mutation_id: null,
    before_state_hash: null,
    after_state_hash: null,
    delay_reverify_waitpoint_id: null,
    delay_reverify_expires_at: null,
    review_notes: [],
    created_at: SNAPSHOT_TIMESTAMP,
    updated_at: SNAPSHOT_TIMESTAMP,
  };
}

export function buildProposalsForPack(ctx: StoreIsolationContext): ProposalRecord[] {
  const { brand, store, cm3FloorPct } = resolvePackForContext(ctx);
  const propRoot = asObj(brand.demo_fixtures.proposals);
  const byStore = asObj(propRoot.control_plane_by_store);
  const exact = asArr(byStore[store.store_id]);
  const market = toMarket(store.market_code, "US");
  if (exact.length > 0) {
    return exact.map((entry, idx) =>
      mapRawProposal(asObj(entry), brand, store.store_id, store.currency_symbol, market, cm3FloorPct, idx),
    );
  }
  const base = asArr(byStore[brand.default_store_id]).slice(0, 3);
  return base.map((entry, idx) =>
    mapRawProposal(
      asObj(entry),
      brand,
      store.store_id,
      store.currency_symbol,
      market,
      cm3FloorPct,
      idx,
      market,
    ),
  );
}

export function buildCatalogSeedForPack(ctx: StoreIsolationContext): {
  totalProductsCount: number;
  basePendingAttentionCount: number;
  baseDuplicateGroupCount: number;
  products: CatalogProductItem[];
  recipes: DuplicateAttributeRecipe[];
  images: ImageComplianceItem[];
} {
  const { brand, vertical, store } = resolvePackForContext(ctx);
  const catRoot = asObj(brand.demo_fixtures.catalog);
  const skusByStore = asObj(catRoot.skus_by_store);
  const rawSkus = asArr(skusByStore[store.store_id]).length > 0
    ? asArr(skusByStore[store.store_id])
    : asArr(skusByStore[brand.default_store_id]);
  const marketDefault = toMarket(store.market_code, "US");
  const reqCertsByMarket = vertical.compliance_profile.market_required_certs;

  const products: CatalogProductItem[] = rawSkus.map((entry) => {
    const s = asObj(entry);
    const sku = asStr(s.sku, "SKU");
    const price = asStr(s.price, "0");
    const excs = asArr(s.exceptions);
    const isGift =
      Number(price) <= 0 &&
      excs.some((e) => asStr(asObj(e).rule_code) === "PRICE_NON_POSITIVE");

    const specsObj = asObj(s.specs);
    const reqSpecs = asArr(s.required_specs).map(String);
    const missingSpecs = reqSpecs.filter((k) => specsObj[k] === undefined || specsObj[k] === "");
    const targetMarkets = asArr(s.target_markets).map(String);
    const certs = asArr(s.certifications).map((c) => asStr(asObj(c).cert_type).toUpperCase());
    const missingCerts: string[] = [];
    for (const mkt of targetMarkets) {
      for (const req of reqCertsByMarket[mkt] ?? []) {
        if (!certs.includes(req.toUpperCase())) {
          missingCerts.push(`${mkt} ${req} 资质`);
        }
      }
    }
    const missingFields = [...missingCerts, ...missingSpecs];
    const suggested = asStr(s.suggested_action, "");
    const forceStatus = asStr(s.force_status, "").toUpperCase();

    let healthStatus: CatalogHealthStatus = "NORMAL";
    let statusLabel = "体检通过";
    if (isGift) {
      healthStatus = "GIFT_EXEMPT";
      statusLabel = "0 元赠品免检";
    } else if (missingFields.length > 0) {
      healthStatus = "BLOCKED_MISSING_SPEC";
      statusLabel = "禁止上架";
    } else if (forceStatus === "WARNING" || suggested.includes("草稿") || suggested.includes("补")) {
      healthStatus = "READY_FOR_DRAFT";
      statusLabel = asStr(s.force_status_label, "可上架");
    }

    const firstTag = asArr(s.market_tags)[0];
    return {
      sku,
      title: asStr(s.product_name ?? s.title, sku),
      market: toMarket(firstTag ?? targetMarkets[0], marketDefault),
      product_type: asStr(s.product_type, "商品"),
      price_display: `${store.currency_symbol}${Number(price).toFixed(2)}`,
      health_status: healthStatus,
      status_label: statusLabel,
      issue_note: asStr(s.display_note, "体检正常"),
      detail_summary: asStr(s.display_note, suggested || "商品参数与资质均已核验。"),
      missing_fields: missingFields,
      linked_proposal_id: null,
    };
  });

  const recipes: DuplicateAttributeRecipe[] = asArr(catRoot.duplicate_recipes).map((entry, idx) => {
    const r = asObj(entry);
    return {
      recipe_id: asStr(r.recipe_id, `RCP-${idx + 1}`),
      attribute_name: asStr(r.attribute_name, "重复属性"),
      raw_values: asArr(r.raw_values).map(String),
      merged_value: asStr(r.merged_value, ""),
      affected_skus: asNum(r.affected_skus, 1),
      status: asStr(r.status).toUpperCase() === "MERGED" ? "MERGED" : "PENDING",
    };
  });

  const images: ImageComplianceItem[] = asArr(catRoot.image_compliance).map((entry, idx) => {
    const img = asObj(entry);
    const pass = asStr(img.status, "PASS").toUpperCase() === "PASS";
    return {
      sku: asStr(img.sku, `IMG-${idx + 1}`),
      product_name: asStr(img.product_name, `商品 ${idx + 1}`),
      resolution: asStr(img.resolution, "1600×1600"),
      background_check: asStr(img.background_check, "干净无杂物"),
      text_overlay_check: asStr(img.text_overlay_check, "无夸大标语"),
      status: pass ? "PASS" : "NEEDS_FIX",
      status_label: asStr(img.status_label, pass ? "合格" : "待补拍"),
      note: asStr(img.note, ""),
    };
  });

  const blockedCount = products.filter((p) => p.health_status === "BLOCKED_MISSING_SPEC").length;
  return {
    totalProductsCount: store.product_count,
    basePendingAttentionCount: Math.max(blockedCount, store.product_count > 100 ? blockedCount + 6 : blockedCount),
    baseDuplicateGroupCount: recipes.length,
    products,
    recipes,
    images,
  };
}

export function buildGrowthSeedForPack(ctx: StoreIsolationContext): {
  adGroups: AdGroupProfitRow[];
  conversionSteps: ConversionDropStep[];
  reviewClusters: ReviewThemeCluster[];
} {
  const { brand, store, cm3FloorPct } = resolvePackForContext(ctx);
  const gRoot = asObj(brand.demo_fixtures.growth_voc);
  const floorRatio = brand.cm3_floor;
  const market = toMarket(store.market_code, "US");
  const sym = store.currency_symbol;

  const campsByStore = asObj(gRoot.campaigns_by_store);
  const rawCamps = asArr(campsByStore[store.store_id]).length > 0
    ? asArr(campsByStore[store.store_id])
    : asArr(campsByStore[brand.default_store_id]);
  const adGroups: AdGroupProfitRow[] = rawCamps.map((entry, idx) => {
    const c = asObj(entry);
    const spend = asNum(c.spend_7d_usd, 0);
    const roas = asNum(c.platform_roas, 0);
    const margin = asNum(c.real_net_margin_ratio, floorRatio);
    const invDays = asNum(c.inventory_days, 15);
    let recAction: AdGroupProfitRow["recommended_action"] = "scale";
    let tone: AdGroupProfitRow["verdict_tone"] = "PROFIT";
    let verdict = `净利 ${(margin * 100).toFixed(1)}% · 高于 ${cm3FloorPct.toFixed(1)}% 底线`;
    let recLabel = "建议放量 +20%";
    let btnLabel = "申请放量";
    if (invDays <= 2 || margin < floorRatio - 0.04) {
      recAction = "pause";
      tone = "LOSS";
      verdict =
        invDays <= 2
          ? `库存仅 ${invDays} 天 · 净利 ${(margin * 100).toFixed(1)}%`
          : `净利 ${(margin * 100).toFixed(1)}% · 跌破 ${cm3FloorPct.toFixed(1)}% 红线`;
      recLabel = "紧急建议暂停";
      btnLabel = "申请暂停";
    } else if (margin < floorRatio) {
      recAction = "reduce";
      tone = "WATCH";
      verdict = `净利 ${(margin * 100).toFixed(1)}% · 低于 ${cm3FloorPct.toFixed(1)}% 底线`;
      recLabel = "建议降额 30%";
      btnLabel = "申请降额";
    }
    return {
      ad_group_id: asStr(c.campaign_id, `ADG-${idx + 1}`),
      name: asStr(c.campaign_name, `广告组 ${idx + 1}`),
      channel: asStr(c.channel, "Meta"),
      market,
      spend_7d_usd: spend,
      spend_7d_display: `${sym}${Math.round(spend).toLocaleString("en-US")}`,
      real_roas: roas,
      profit_verdict: verdict,
      verdict_tone: tone,
      recommended_action: recAction,
      recommended_label: recLabel,
      action_button_label: btnLabel,
      monthly_impact_usd: Math.max(800, Math.round(spend * 0.4)),
      pending_proposal_id: null,
    };
  });

  const funnelByStore = asObj(gRoot.funnel_steps_by_store);
  const rawSteps = asArr(funnelByStore[store.store_id]).length > 0
    ? asArr(funnelByStore[store.store_id])
    : asArr(funnelByStore[brand.default_store_id]);
  const conversionSteps: ConversionDropStep[] = rawSteps.map((entry, idx) => {
    const st = asObj(entry);
    const delta = st.delta_pct === null || st.delta_pct === undefined ? 0 : asNum(st.delta_pct, 0);
    const bottleneck = delta <= -10;
    return {
      step_key: `step-${idx + 1}`,
      step_label: `${asNum(st.step_order, idx + 1)}. ${asStr(st.label, "环节")}`,
      rate_pct: bottleneck ? 42 : idx === 0 ? 100 : Math.max(25, 92 - idx * 14),
      delta_label: asStr(st.metric_value_label, `${delta}%`),
      note: asStr(st.note_plain, ""),
      is_bottleneck: bottleneck,
    };
  });

  const vocByStore = asObj(gRoot.voc_clusters_by_store);
  const rawVocs = asArr(vocByStore[store.store_id]).length > 0
    ? asArr(vocByStore[store.store_id])
    : asArr(vocByStore[brand.default_store_id]);
  const actionableVocs = rawVocs.filter((v) => asStr(asObj(v).category) === "misunderstanding");
  const pickedVocs = (actionableVocs.length > 0 ? actionableVocs : rawVocs).slice(0, 2);
  const reviewClusters: ReviewThemeCluster[] = pickedVocs.map((entry, idx) => {
    const v = asObj(entry);
    const cnt = asNum(v.review_count, 10);
    const quotes = asArr(v.sample_quotes).map(String);
    return {
      cluster_id: asStr(v.cluster_id, `VOC-${idx + 1}`),
      sku: asStr(v.sku, "SKU"),
      title: `${asStr(v.product_name, "核心商品")} · ${asStr(v.issue_phrase, "高频反馈")}`,
      mention_count: cnt,
      window_label: `近 14 天 · ${cnt} 条反馈`,
      sample_quote: quotes[0] ?? asStr(v.root_cause_plain, "买家反馈说明可更清晰。"),
      rewrite_suggestion: asStr(v.suggested_pdp_copy, asStr(v.root_cause_plain, "优化首屏使用指引")),
      before_copy: asStr(v.current_pdp_copy, "原有说明"),
      after_copy: asStr(v.suggested_pdp_copy, "建议更新说明"),
      estimated_gain_usd: asNum(v.estimated_monthly_saving_usd, 2400),
      pending_proposal_id: null,
    };
  });

  return { adGroups, conversionSteps, reviewClusters };
}
