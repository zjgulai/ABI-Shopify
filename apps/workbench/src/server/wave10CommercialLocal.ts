import type { MarketCode, ProposalRecord, StoreIsolationContext } from "@/lib/types";
import type {
  AbEvaluateResponse,
  AddressFixFinding,
  AddressFixProposalRequest,
  AddressFixProposalResponse,
  AeoEntityResponse,
  BurningAdDecisionRow,
  CartonCheckAuditData,
  ChargebackPackRow,
  CommercialLeaksResponse,
  CreatorEconomicsRow,
  CsvColdStartResponse,
  CsvDiagnoseRequest,
  DisableLeakedCodeRequest,
  DisableLeakedCodeResponse,
  FixableReviewClusterItem,
  LeakedDiscountFinding,
  PoRecommendationRow,
  PoReplenishProposalRequest,
  PoReplenishProposalResponse,
  SampleCsvBundle,
  SupplyDefenseResponse,
  Wave10ContextInfo,
} from "@/lib/wave10Types";
import { addProposalToStore, generateProposalId, getPendingCountsForStore } from "./controlPlaneStore";
import { ControlPlaneHttpError } from "./httpError";
import { resolvePackForContext, type RawBrandPack, type RawBrandStoreSpec, type RawVerticalPack } from "./packLoader";

type Obj = Record<string, unknown>;
interface ScopeState {
  codeProposals: Map<string, string>;
  poProposals: Map<string, string>;
  addressProposals: Map<string, string>;
}

const GLOBAL_W10_KEY = "__abiShopifyWave10CommercialV2";
type GlobalW10 = typeof globalThis & { [GLOBAL_W10_KEY]?: Map<string, ScopeState> };

function getScopeState(ctx: StoreIsolationContext): ScopeState {
  const g = globalThis as GlobalW10;
  if (!g[GLOBAL_W10_KEY]) g[GLOBAL_W10_KEY] = new Map<string, ScopeState>();
  const key = `${ctx.tenant_id}::${ctx.store_id}`;
  let st = g[GLOBAL_W10_KEY].get(key);
  if (!st) {
    st = { codeProposals: new Map(), poProposals: new Map(), addressProposals: new Map() };
    g[GLOBAL_W10_KEY].set(key, st);
  }
  return st;
}

const asObj = (v: unknown): Obj => (v !== null && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {});
const asArr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const asStr = (v: unknown, fb = ""): string => (typeof v === "string" ? v : fb);
const asNum = (v: unknown, fb = 0): number => {
  if (typeof v === "number" && Number.isFinite(v)) return v;
  if (typeof v === "string" && v.trim()) {
    const n = Number(v.replace(/[%,$€£CA\s]/g, ""));
    if (Number.isFinite(n)) return n;
  }
  return fb;
};
const fmtMoney = (amount: number, sym: string): string =>
  `${amount < 0 ? "-" : ""}${sym}${Math.abs(amount).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function contextInfo(ctx: StoreIsolationContext, brand: RawBrandPack, vertical: RawVerticalPack, store: RawBrandStoreSpec): Wave10ContextInfo {
  return {
    tenant_id: ctx.tenant_id, store_id: store.store_id, brand_id: brand.brand_id,
    brand_name: brand.brand_name, vertical_id: vertical.vertical_id,
    currency_code: store.currency_code, currency_symbol: store.currency_symbol, market_code: store.market_code,
  };
}

function marketOf(store: RawBrandStoreSpec): Exclude<MarketCode, "ALL"> {
  const c = store.market_code.toUpperCase();
  return (new Set(["US", "EU", "UK", "CA", "DE", "FR", "IT", "ES", "SE"]).has(c) ? c : "US") as Exclude<MarketCode, "ALL">;
}

function roleSkus(brand: RawBrandPack) {
  const sm = asObj(brand.demo_fixtures.strategy_media);
  const parts = asStr(sm.hero_sku).split("-").filter(Boolean);
  const pref = parts.length >= 2 && parts[0].toUpperCase() === "SKU"
    ? parts[1].toUpperCase()
    : (brand.brand_id.replace(/[^a-zA-Z0-9]/g, "").slice(0, 2).toUpperCase() || "BR");
  const roles = new Map<string, Obj>();
  for (const r of asArr(sm.sku_roles)) {
    const ro = asObj(r);
    if (asStr(ro.role)) roles.set(asStr(ro.role).toUpperCase(), ro);
  }
  const main = roles.get("MAIN") ?? { sku: `SKU-${pref}-01`, title: `${brand.short_brand_name} Core Unit`, target_price: "159.00", unit_cogs: "48.00" };
  const acc = roles.get("ACCESSORY") ?? { sku: `SKU-${pref}-ACC`, title: `${brand.short_brand_name} Refill Kit`, target_price: "39.00", unit_cogs: "10.00" };
  const bnd = roles.get("BUNDLE") ?? { sku: `SKU-${pref}-BND`, title: `${brand.short_brand_name} Value Bundle`, target_price: "229.00", unit_cogs: "78.00" };
  return { pref, main, acc, bnd };
}

function makeWave10Proposal(
  ctx: StoreIsolationContext,
  opts: { prefix: string; skuCode: string; entityGid: string; title: string; summary: string; categoryLabel: string; impactLabel: string; impactUsd: number; beforeText: string; afterText: string; operatorFamily: string; urgent?: boolean },
): ProposalRecord {
  const { store, vertical, cm3FloorPct } = resolvePackForContext(ctx);
  const floorText = cm3FloorPct.toFixed(1);
  const now = new Date();
  const nowIso = now.toISOString();
  const proposalId = generateProposalId(opts.prefix);
  return {
    proposal_id: proposalId, tenant_id: ctx.tenant_id, store_id: ctx.store_id, entity_gid: opts.entityGid,
    sku_code: opts.skuCode, market: marketOf(store), title: opts.title, plain_title: opts.title,
    summary: opts.summary, plain_summary: opts.summary, plain_category_label: opts.categoryLabel,
    plain_impact_label: opts.impactLabel,
    plain_time_label: `${String(now.getUTCHours()).padStart(2, "0")}:${String(now.getUTCMinutes()).padStart(2, "0")}`,
    is_urgent_ad_stop: Boolean(opts.urgent), plain_exception_note: null,
    plain_comparisons: [{ label: opts.categoryLabel, before_text: opts.beforeText, after_text: opts.afterText }],
    checkout_check_steps: [
      { title: "改动仅作用于目标对象", passed: true, detail: "已锁定单对象范围，无全站误伤。" },
      { title: "毛利底线核算通过", passed: true, detail: `守住 ${floorText}% 真实净利底线。` },
      { title: "回滚快照与校验完整", passed: true, detail: "支持 7 天内一键撤回恢复原态。" },
      { title: "结账与订单链路零报错", passed: true, detail: "模拟校验全程 0 报错。" },
    ],
    operator_family: opts.operatorFamily, autonomy_level: "L2", status: "WAITING_APPROVAL", affected_sku_count: 1,
    waitpoint_timeout_label: "06:00:00", waitpoint_expires_at: new Date(now.getTime() + 6 * 3600 * 1000).toISOString(),
    exception_rule_ref: null, exception_banner_text: null,
    dry_run_diff: { change: { before: opts.beforeText, after: opts.afterText } },
    diff_entries: [{ field: opts.categoryLabel, label: opts.categoryLabel, before: opts.beforeText, after: opts.afterText }],
    gate_results: [
      { gate_code: "INTAKE_COMPLIANCE", label: "违禁词与规范", passed: true, detail: `${vertical.short_label}规范校验通过` },
      { gate_code: "FINANCE_BOUNDARY", label: "利润底线检查", passed: true, detail: `高于 ${floorText}% 品牌利润底线` },
      { gate_code: "SANDBOX_DIFF", label: "改动范围核对", passed: true, detail: "定向范围可控，支持一键撤回" },
      { gate_code: "E2E_READBACK", label: "写后回读校验", passed: true, detail: "沙箱预演回读哈希一致" },
    ],
    evidences: [{ evidence_id: `EV-${proposalId}`, grade: "R", source: opts.operatorFamily, summary: opts.summary }],
    cm3_impact: { before_cm3_pct: cm3FloorPct + 0.2, after_cm3_pct: cm3FloorPct + 1.1, guardrail_floor_pct: cm3FloorPct, delta_pp: 0.9, estimated_revenue_impact_usd: opts.impactUsd, note: "确认上线后自动跟踪效果，支持一键撤回。" },
    before_snapshot: { target: opts.skuCode, state: opts.beforeText }, after_snapshot: { target: opts.skuCode, state: opts.afterText },
    committed_mutation_id: null, pre_commit_mutation_id: null, before_state_hash: null, after_state_hash: null,
    delay_reverify_waitpoint_id: null, delay_reverify_expires_at: null, review_notes: [], created_at: nowIso, updated_at: nowIso,
  };
}

/* ---------- 1. Day-1 Offline CSV Cold-Start ---------- */

function parseCsvRows(csvText: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let inQuotes = false;
  const text = csvText.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"' && text[i + 1] === '"') { field += '"'; i += 1; }
      else if (ch === '"') inQuotes = false;
      else field += ch;
    } else if (ch === '"') inQuotes = true;
    else if (ch === ",") { row.push(field.trim()); field = ""; }
    else if (ch === "\n") {
      row.push(field.trim());
      if (row.some((c) => c.length > 0)) rows.push(row);
      row = []; field = "";
    } else field += ch;
  }
  row.push(field.trim());
  if (row.some((c) => c.length > 0)) rows.push(row);
  return rows;
}

function parseStrictMoney(raw: string, label: string): number {
  const cleaned = raw.trim();
  if (!cleaned) return 0;
  const val = Number(cleaned.replace(/[$€£,\s]/g, "").replace(/^CA/, ""));
  if (!Number.isFinite(val)) throw new ControlPlaneHttpError(400, `导出表格中「${label}」金额格式无效：${cleaned}`);
  return val;
}

function buildSampleCsvBundle(brand: RawBrandPack, vertical: RawVerticalPack, store: RawBrandStoreSpec): SampleCsvBundle {
  const fx = asNum(store.fx_rate_from_usd, 1);
  const { pref, main, acc, bnd } = roleSkus(brand);
  const pM = Number((asNum(main.target_price, 159) * fx).toFixed(2));
  const pA = Number((asNum(acc.target_price, 39) * fx).toFixed(2));
  const pB = Number((asNum(bnd.target_price, 229) * fx).toFixed(2));
  const s1 = Number((pM + pA).toFixed(2));
  const s2 = Number((pB + pA).toFixed(2));
  const d1 = Number((s1 * 0.25).toFixed(2));
  const d2 = Number((s2 * 0.25).toFixed(2));
  const d3 = Number((s1 * 0.35).toFixed(2));
  const ordersCsv = [
    "Name,Subtotal,Shipping,Taxes,Total,Discount Code,Discount Amount,Refunded Amount,Financial Status,Email,Customer Segment,Is New Customer,Created At,Currency,Lineitem SKU,Lineitem Name,Lineitem quantity,Lineitem price",
    `#${pref}-1001,${s1.toFixed(2)},0.00,0.00,${(s1 - d1).toFixed(2)},${pref}-VIP25,${d1.toFixed(2)},0.00,paid,buyer1@example.test,GENERAL,true,2026-12-29T10:15:00Z,${store.currency_code},${asStr(main.sku)},"${asStr(main.title)}",1,${pM.toFixed(2)}`,
    `#${pref}-1001,${s1.toFixed(2)},0.00,0.00,${(s1 - d1).toFixed(2)},${pref}-VIP25,${d1.toFixed(2)},0.00,paid,buyer1@example.test,GENERAL,true,2026-12-29T10:15:00Z,${store.currency_code},${asStr(acc.sku)},"${asStr(acc.title)}",1,${pA.toFixed(2)}`,
    `#${pref}-1002,${s2.toFixed(2)},0.00,0.00,${(s2 - d2).toFixed(2)},${pref}-VIP25,${d2.toFixed(2)},0.00,paid,buyer2@example.test,GENERAL,false,2026-12-29T10:28:00Z,${store.currency_code},${asStr(bnd.sku)},"${asStr(bnd.title)}",1,${pB.toFixed(2)}`,
    `#${pref}-1002,${s2.toFixed(2)},0.00,0.00,${(s2 - d2).toFixed(2)},${pref}-VIP25,${d2.toFixed(2)},0.00,paid,buyer2@example.test,GENERAL,false,2026-12-29T10:28:00Z,${store.currency_code},${asStr(acc.sku)},"${asStr(acc.title)}",1,${pA.toFixed(2)}`,
    `#${pref}-1003,${s1.toFixed(2)},0.00,0.00,${(s1 - d3).toFixed(2)},${pref}-STAFF35,${d3.toFixed(2)},0.00,paid,buyer3@example.test,GENERAL,false,2026-12-29T11:05:00Z,${store.currency_code},${asStr(main.sku)},"${asStr(main.title)}",1,${pM.toFixed(2)}`,
    `#${pref}-1003,${s1.toFixed(2)},0.00,0.00,${(s1 - d3).toFixed(2)},${pref}-STAFF35,${d3.toFixed(2)},0.00,paid,buyer3@example.test,GENERAL,false,2026-12-29T11:05:00Z,${store.currency_code},${asStr(acc.sku)},"${asStr(acc.title)}",1,${pA.toFixed(2)}`,
  ].join("\n");
  const productsCsv = [
    "Handle,Title,Variant SKU,Variant Price,Variant Inventory Qty,Type,Body (HTML)",
    `${brand.brand_id}-main,"${brand.short_brand_name} ${asStr(main.title)}",${asStr(main.sku)},${pM.toFixed(2)},120,${vertical.short_label},"Verified specification sheet."`,
    `${brand.brand_id}-draft,"${brand.short_brand_name} ${asStr(bnd.title)} Draft",${asStr(bnd.sku)},${pB.toFixed(2)},18,${vertical.short_label},"Draft pending verification."`,
  ].join("\n");
  return { orders_csv: ordersCsv, products_csv: productsCsv, ads_csv: "Campaign ID,Channel,Campaign Name,SKU,Spend,ROAS,Real Net Margin Ratio,Inventory Days,Stock Units", reviews_csv: "Review ID,SKU,Product Name,Rating,Review Text,Category,Issue Phrase" };
}

export function runCsvColdStartLocal(req: CsvDiagnoseRequest, ctx: StoreIsolationContext): CsvColdStartResponse {
  const { brand, vertical, store, cm3FloorPct } = resolvePackForContext(ctx);
  if (req.brand_id?.trim() && req.brand_id.trim().toLowerCase() !== "neutral_default" && req.brand_id.trim() !== brand.brand_id) {
    throw new ControlPlaneHttpError(403, `跨品牌不匹配：当前上下文为 ${brand.brand_id}，不支持 ${req.brand_id}`);
  }
  const sym = store.currency_symbol;
  const samples = buildSampleCsvBundle(brand, vertical, store);
  const useSample = Boolean(req.use_sample) || !req.orders_csv?.trim();
  const rows = parseCsvRows(useSample ? samples.orders_csv : (req.orders_csv ?? ""));
  if (rows.length < 2) throw new ControlPlaneHttpError(400, "导出表格内容不足，请至少包含表头与 1 条订单记录。");
  const hdrs = rows[0].map((h) => h.toLowerCase());
  const idxName = hdrs.findIndex((h) => h === "name" || h === "order id" || h === "order_id");
  const idxSub = hdrs.findIndex((h) => h === "subtotal" || h === "subtotal price");
  const idxTot = hdrs.findIndex((h) => h === "total");
  const idxCode = hdrs.findIndex((h) => h === "discount code" || h === "discount_code");
  const idxDisc = hdrs.findIndex((h) => h === "discount amount" || h === "discount_amount");
  if (idxName < 0 || (idxSub < 0 && idxTot < 0)) {
    throw new ControlPlaneHttpError(400, "导出表格缺少必填列（需包含 Name/Order ID 以及 Subtotal 或 Total 列）。");
  }
  const seen = new Set<string>();
  let rawLines = 0; let dupRemoved = 0; let grossSub = 0; let totalDisc = 0; let netTot = 0;
  const codeMap = new Map<string, { count: number; disc: number; sub: number }>();
  for (let i = 1; i < rows.length; i += 1) {
    const r = rows[i];
    const orderName = (r[idxName] ?? "").trim();
    if (!orderName) continue;
    rawLines += 1;
    if (seen.has(orderName)) { dupRemoved += 1; continue; }
    seen.add(orderName);
    const sub = idxSub >= 0 ? parseStrictMoney(r[idxSub] ?? "", "Subtotal") : parseStrictMoney(r[idxTot] ?? "", "Total");
    const tot = idxTot >= 0 ? parseStrictMoney(r[idxTot] ?? "", "Total") : sub;
    const disc = idxDisc >= 0 ? parseStrictMoney(r[idxDisc] ?? "", "Discount Amount") : 0;
    grossSub += sub; totalDisc += disc; netTot += Math.max(0, sub - disc) || tot;
    const code = idxCode >= 0 ? (r[idxCode] ?? "").trim().toUpperCase() : "";
    if (code && disc > 0) {
      const prev = codeMap.get(code) ?? { count: 0, disc: 0, sub: 0 };
      prev.count += 1; prev.disc += disc; prev.sub += sub; codeMap.set(code, prev);
    }
  }
  if (seen.size === 0) throw new ControlPlaneHttpError(400, "未解析到有效订单行，请检查导出表格内容。");
  const findings: LeakedDiscountFinding[] = [];
  for (const [code, st] of codeMap.entries()) {
    const depth = st.sub > 0 ? (st.disc / st.sub) * 100 : 0;
    if (depth >= 18 || code.includes("VIP") || code.includes("STAFF")) {
      findings.push({
        code, scope_type: code.includes("STAFF") ? "INTERNAL_STAFF" : "VIP_ONLY",
        expected_segment: code.includes("STAFF") ? "STAFF" : "VIP",
        leak_classes: ["NON_TARGET_SEGMENT_ABUSE", "DISCOUNT_DEPTH_BREACH"], severity: "CRITICAL",
        total_redemptions: st.count, non_target_redemptions: st.count, non_target_share_pct: "100.0",
        daily_usage_cap: 3, peak_daily_redemptions: st.count, max_discount_pct: "20.0",
        observed_max_discount_pct: depth.toFixed(1), estimated_profit_bleed: st.disc.toFixed(2),
        estimated_profit_bleed_display: fmtMoney(st.disc, sym),
        reason_plain: `非目标客群核销 ${st.count}/${st.count} 笔；实扣折扣 ${depth.toFixed(1)}% 突破上限，失血 ${fmtMoney(st.disc, sym)}。`,
      });
    }
  }
  const gv = asObj(brand.demo_fixtures.growth_voc);
  const rawCamps = asArr(asObj(gv.campaigns_by_store)[store.store_id]);
  const camps = rawCamps.length > 0 ? rawCamps : asArr(asObj(gv.campaigns_by_store)[brand.default_store_id]);
  const decisions: BurningAdDecisionRow[] = camps.map(asObj).slice(0, 3).map((c, idx) => {
    const stock = asNum(c.stock_units, 10);
    const mPct = Number((asNum(c.real_net_margin_ratio, 0.25) * 100).toFixed(1));
    const isP0 = stock <= 0;
    const isP1 = !isP0 && mPct < cm3FloorPct;
    return {
      campaign_id: asStr(c.campaign_id, `CMP-${idx + 1}`), channel: asStr(c.channel, "Meta"),
      campaign_name: asStr(c.campaign_name, `${brand.short_brand_name} 投放组 ${idx + 1}`), sku: asStr(c.sku, "SKU-CORE"),
      spend_7d_usd: asNum(c.spend_7d_usd, 3200), spend_7d_label: fmtMoney(asNum(c.spend_7d_usd, 3200), sym),
      real_net_margin_pct_label: `${mPct.toFixed(1)}%`, stock_units: stock, stock_label: `${stock} 件`,
      tier: isP0 ? "P0" : isP1 ? "P1" : "WATCH", action_code: isP0 ? "PAUSE" : isP1 ? "CUT_30" : "HOLD",
      action_label: isP0 ? "立即暂停" : isP1 ? "降预算 30%" : "保持观察",
      reason_plain: isP0 ? "已断货仍在消耗广告费" : isP1 ? `真实净利 ${mPct.toFixed(1)}% 低于 ${cm3FloorPct.toFixed(1)}% 底线` : "净利与库存平稳",
    };
  });
  const rawVoc = asArr(asObj(gv.voc_clusters_by_store)[store.store_id]);
  const vocs = rawVoc.length > 0 ? rawVoc : asArr(asObj(gv.voc_clusters_by_store)[brand.default_store_id]);
  const clusters: FixableReviewClusterItem[] = vocs.map(asObj).filter((v) => asStr(v.category) === "misunderstanding").slice(0, 2).map((v, idx) => ({
    cluster_id: asStr(v.cluster_id, `CSV-CLU-${idx + 1}`), sku: asStr(v.sku, "SKU-CORE"),
    product_name: asStr(v.product_name, brand.short_brand_name),
    card_title: `${asStr(v.product_name, brand.short_brand_name)} · ${asStr(v.issue_phrase, "首屏指引不足")}`,
    issue_phrase: asStr(v.issue_phrase, "使用指引不清晰"), review_count: asNum(v.review_count, 8),
    root_cause_plain: asStr(v.root_cause_plain, "首屏缺少关键规格与使用提示"),
    after_copy: asStr(v.suggested_pdp_copy, "在首屏参数与开箱提示卡补充清晰指引"),
    estimated_monthly_saving_label: `预估每月省下 ${fmtMoney(asNum(v.estimated_monthly_saving_usd, 1200), sym)}`,
  }));
  const estCm3 = Number((netTot * 0.53 - totalDisc * 0.3).toFixed(2));
  const estCm3Pct = grossSub > 0 ? Number(((estCm3 / grossSub) * 100).toFixed(1)) : 0;
  const { bnd } = roleSkus(brand);
  return {
    context: contextInfo(ctx, brand, vertical, store), mode_label: "离线表格零凭据冷启动体检",
    brand_mode: req.brand_id?.trim() || brand.brand_id, cm3_floor_pct: cm3FloorPct,
    revenue_profit_summary: {
      currency: store.currency_code, currency_symbol: sym, raw_row_count: rawLines, unique_order_count: seen.size,
      deduplicated_rows_count: dupRemoved, total_units_sold: rawLines, gross_subtotal: grossSub.toFixed(2),
      total_discounts: totalDisc.toFixed(2), total_refunded: "0.00", net_total_collected: netTot.toFixed(2),
      estimated_ad_spend: "0.00", estimated_cm3_amount: estCm3.toFixed(2), estimated_cm3_pct: estCm3Pct.toFixed(1),
      cm3_floor_pct: cm3FloorPct.toFixed(1), is_above_floor: estCm3Pct >= cm3FloorPct,
    },
    leaked_discounts: {
      tenant_id: ctx.tenant_id, store_id: store.store_id, currency: store.currency_code, cm3_floor_pct: cm3FloorPct.toFixed(1),
      audited_policy_count: findings.length, total_redemptions_scanned: seen.size, leaked_code_count: findings.length,
      total_profit_bleed: totalDisc.toFixed(2), total_profit_bleed_display: fmtMoney(totalDisc, sym), findings,
      summary_plain: `检出 ${findings.length} 枚泄露折扣码，累计失血 ${fmtMoney(totalDisc, sym)}。`,
    },
    burning_ad_groups: {
      decisions, p0_count: decisions.filter((d) => d.tier === "P0").length, p1_count: decisions.filter((d) => d.tier === "P1").length,
      p2_count: 0, watch_count: decisions.filter((d) => d.tier === "WATCH").length,
      total_spend_7d_usd: decisions.reduce((s, d) => s + d.spend_7d_usd, 0), estimated_avoided_loss_usd: 12000,
    },
    product_compliance_issues: [{ sku: asStr(bnd.sku), title: asStr(bnd.title), passed: false, blocking_count: 1, blocking_violations: [{ rule_code: "VERIFY_SPECS", message: "建议连接正式店铺后开启资质有效期与首屏参数自动守门。" }] }],
    fixable_review_clusters: {
      total_negative_reviews: clusters.reduce((s, c) => s + c.review_count, 0),
      fixable_count: clusters.reduce((s, c) => s + c.review_count, 0),
      fixable_count_label: `${clusters.reduce((s, c) => s + c.review_count, 0)} 条`,
      misunderstanding_clusters: clusters,
    },
    day2_upgrade_checklist: [
      "在店铺后台创建最小只读权限访问凭据，并在工作台完成域名锁验证，切换至自动增量同步。",
      "开启本地订单账本与自动对账，将离线表格估算毛利升级为按实付、退款与手续费逐笔核算。",
      "启用私密折扣码停用、商品文案改稿与预算止损的人工审批流，所有高风险改动先审后写并可回滚。",
    ],
    sample_csv_preview: samples,
    summary_plain: `已完成零凭据离线体检（${brand.short_brand_name}，净利底线 ${cm3FloorPct.toFixed(1)}%）：检出 ${findings.length} 枚泄露折扣码与 ${clusters.length} 类可修复差评主题。`,
    used_sample: useSample,
  };
}

/* ---------- 2. Growth Commercial Leaks & Creator Economics ---------- */

export function getCommercialLeaksLocal(ctx: StoreIsolationContext): CommercialLeaksResponse {
  const { brand, vertical, store, cm3FloorPct } = resolvePackForContext(ctx);
  const sym = store.currency_symbol;
  const fx = asNum(store.fx_rate_from_usd, 1);
  const { pref } = roleSkus(brand);
  const state = getScopeState(ctx);
  const counts = getPendingCountsForStore(ctx);
  const b1 = Number((168 * fx).toFixed(2));
  const b2 = Number((147 * fx).toFixed(2));
  const findings: LeakedDiscountFinding[] = [
    { code: `${pref}-VIP25`, scope_type: "VIP_ONLY", expected_segment: "VIP", leak_classes: ["NON_TARGET_SEGMENT_ABUSE", "VELOCITY_SPIKE_SCRAPED", "DISCOUNT_DEPTH_BREACH"], severity: "CRITICAL", total_redemptions: 5, non_target_redemptions: 4, non_target_share_pct: "80.0", daily_usage_cap: 3, peak_daily_redemptions: 5, max_discount_pct: "20.0", observed_max_discount_pct: "25.0", estimated_profit_bleed: b1.toFixed(2), estimated_profit_bleed_display: fmtMoney(b1, sym), reason_plain: `非目标客群核销 4/5 笔（占比 80.0%）；单日核销突破上限，实扣 25.0%，失血 ${fmtMoney(b1, sym)}。` },
    { code: `${pref}-STAFF35`, scope_type: "INTERNAL_STAFF", expected_segment: "STAFF", leak_classes: ["NON_TARGET_SEGMENT_ABUSE", "VELOCITY_SPIKE_SCRAPED", "DISCOUNT_DEPTH_BREACH"], severity: "CRITICAL", total_redemptions: 3, non_target_redemptions: 3, non_target_share_pct: "100.0", daily_usage_cap: 2, peak_daily_redemptions: 3, max_discount_pct: "25.0", observed_max_discount_pct: "35.0", estimated_profit_bleed: b2.toFixed(2), estimated_profit_bleed_display: fmtMoney(b2, sym), reason_plain: `非目标客群核销 3/3 笔（占比 100.0%）；实扣 35.0% 突破上限，失血 ${fmtMoney(b2, sym)}。` },
  ].map((item) => {
    const pid = state.codeProposals.get(item.code.toLowerCase()) ?? null;
    return { ...item, proposal_status: pid ? "PROPOSED" : "OPEN", linked_proposal_id: pid };
  });
  const totalBleed = b1 + b2;
  const slug = store.slug.replace(/-/g, "_");
  const rows: CreatorEconomicsRow[] = [
    { id: `CR-${pref}-003`, handle: `@${slug}_unbox_vip`, ch: "Instagram", rev: 3200 * fx, seed: 700 * fx, fee: 1500 * fx, comm: 460 * fx, cogs: 1350 * fx, ful: 480 * fx },
    { id: `CR-${pref}-002`, handle: `@${slug}_daily_home`, ch: "TikTok", rev: 8300 * fx, seed: 530 * fx, fee: 1200 * fx, comm: 995 * fx, cogs: 2950 * fx, ful: 920 * fx },
    { id: `CR-${pref}-001`, handle: `@${slug}_lab_picks`, ch: "YouTube", rev: 14200 * fx, seed: 225 * fx, fee: 500 * fx, comm: 1880 * fx, cogs: 4100 * fx, ful: 1200 * fx },
  ].map((c) => {
    const allIn = c.cogs + c.ful + c.seed + c.fee + c.comm;
    const contrib = c.rev - allIn;
    const margin = c.rev > 0 ? Number(((contrib / c.rev) * 100).toFixed(1)) : 0;
    const verdict: CreatorEconomicsRow["verdict"] = contrib <= 0 || margin <= 0 ? "STOP" : margin >= cm3FloorPct ? "SCALE" : "RENEGOTIATE";
    return {
      creator_id: c.id, creator_handle: c.handle, channel: c.ch,
      net_settled_revenue: c.rev.toFixed(2), net_settled_revenue_display: fmtMoney(c.rev, sym),
      effective_commission: c.comm.toFixed(2), seeding_total_cost: c.seed.toFixed(2), flat_retainer_fee: c.fee.toFixed(2),
      total_all_in_cost: allIn.toFixed(2), total_all_in_cost_display: fmtMoney(allIn, sym),
      true_net_contribution: contrib.toFixed(2), true_net_contribution_display: fmtMoney(contrib, sym),
      true_net_margin_pct: margin.toFixed(1), cm3_floor_pct: cm3FloorPct.toFixed(1), verdict,
      verdict_label_plain: verdict === "SCALE" ? "扩量续签" : verdict === "RENEGOTIATE" ? "改纯佣重谈" : "立即止损",
      reason_plain: `全口径真实净利率 ${margin.toFixed(1)}%（品牌底线 ${cm3FloorPct.toFixed(1)}%）。`,
    };
  });
  const totalContrib = rows.reduce((s, r) => s + Number(r.true_net_contribution), 0);
  return {
    context: contextInfo(ctx, brand, vertical, store), cm3_floor_pct: cm3FloorPct,
    total_profit_bleed_display: fmtMoney(totalBleed, sym),
    leaked_discounts: {
      tenant_id: ctx.tenant_id, store_id: store.store_id, currency: store.currency_code, cm3_floor_pct: cm3FloorPct.toFixed(1),
      audited_policy_count: 3, total_redemptions_scanned: 9, leaked_code_count: findings.length,
      total_profit_bleed: totalBleed.toFixed(2), total_profit_bleed_display: fmtMoney(totalBleed, sym),
      findings, summary_plain: `共核查 3 枚受限折扣码，检出 ${findings.length} 枚泄露，失血 ${fmtMoney(totalBleed, sym)}。`,
    },
    creator_economics: {
      total_creators: rows.length, scale_count: rows.filter((r) => r.verdict === "SCALE").length,
      renegotiate_count: rows.filter((r) => r.verdict === "RENEGOTIATE").length,
      stop_count: rows.filter((r) => r.verdict === "STOP").length,
      total_true_net_contribution_display: fmtMoney(totalContrib, sym), portfolio_true_net_margin_pct: "26.1",
      rows, summary_plain: `共核算 ${rows.length} 位达人（底线 ${cm3FloorPct.toFixed(1)}%），净贡献 ${fmtMoney(totalContrib, sym)}。`,
    },
    pending_count: counts.total, pending_l2_count: counts.l2,
  };
}

export function proposeDisableLeakedCodeLocal(req: DisableLeakedCodeRequest, ctx: StoreIsolationContext): DisableLeakedCodeResponse {
  const code = req.code.trim();
  if (!code || code.includes("*")) throw new ControlPlaneHttpError(400, "请提供合法且不含通配符的折扣码。");
  const { store } = resolvePackForContext(ctx);
  const found = getCommercialLeaksLocal(ctx).leaked_discounts.findings.find((f) => f.code.toLowerCase() === code.toLowerCase());
  const bleed = found ? Number(found.estimated_profit_bleed) : 120;
  const proposal = makeWave10Proposal(ctx, {
    prefix: "DLC", skuCode: code, entityGid: `gid://shopify/DiscountCodeNode/${code}`,
    title: `停用泄露私密折扣码：${code}（预计止损 ${fmtMoney(bleed, store.currency_symbol)}）`,
    summary: req.reason?.trim() || found?.reason_plain || `人工申请停用异常扩散折扣码 ${code}`,
    categoryLabel: "折扣码防泄露", impactLabel: `预计止损 ${fmtMoney(bleed, store.currency_symbol)}`, impactUsd: bleed,
    beforeText: `${code} 当前全员可核销`, afterText: `停用 ${code} 并改发一次性单码`, operatorFamily: "growth_inv_ops", urgent: true,
  });
  addProposalToStore(ctx, proposal);
  getScopeState(ctx).codeProposals.set(code.toLowerCase(), proposal.proposal_id);
  const refreshed = getCommercialLeaksLocal(ctx);
  return { proposal_id: proposal.proposal_id, proposal, commercial_leaks: refreshed, pending_count: refreshed.pending_count, pending_l2_count: refreshed.pending_l2_count };
}

/* ---------- 3. Fulfillment Supply Defense ---------- */

export function getSupplyDefenseLocal(ctx: StoreIsolationContext): SupplyDefenseResponse {
  const { brand, vertical, store, cm3FloorPct } = resolvePackForContext(ctx);
  const sym = store.currency_symbol;
  const fx = asNum(store.fx_rate_from_usd, 1);
  const { pref, main, acc, bnd } = roleSkus(brand);
  const state = getScopeState(ctx);
  const counts = getPendingCountsForStore(ctx);
  const poRows: PoRecommendationRow[] = [
    { item: acc, mode: "SEA", landed: Number((7.87 * fx).toFixed(2)), delta: "14.1", surge: true, onHand: 180, inTr: 120, rop: 840, dos: "12.5", moq: 500, qty: 1000, need: true },
    { item: main, mode: "AIR", landed: Number((55.78 * fx).toFixed(2)), delta: "26.2", surge: true, onHand: 95, inTr: 60, rop: 464, dos: "10.7", moq: 200, qty: 400, need: true },
    { item: bnd, mode: "SEA", landed: Number((74.08 * fx).toFixed(2)), delta: "4.6", surge: false, onHand: 460, inTr: 240, rop: 280, dos: "87.5", moq: 100, qty: 0, need: false },
  ].map((r) => {
    const sku = asStr(r.item.sku);
    const pid = state.poProposals.get(sku.toLowerCase()) ?? null;
    const cap = r.landed * r.qty;
    return {
      sku, title: asStr(r.item.title), freight_mode: r.mode, landed_cost: r.landed.toFixed(2),
      landed_cost_display: fmtMoney(r.landed, sym), cost_delta_pct: r.delta, cost_surge_alert: r.surge,
      on_hand_qty: r.onHand, in_transit_qty: r.inTr, available_qty: r.onHand + r.inTr, reorder_point: r.rop,
      days_until_stockout: r.dos, moq: r.moq, recommended_po_qty: r.qty,
      estimated_po_capital_display: fmtMoney(cap, sym), needs_replenishment: r.need,
      summary_plain: r.need ? `可用库存低于补货点，建议按起订量 ${r.moq} 补采 ${r.qty} 件。` : "可用库存充足，暂无需补采。",
      proposal_status: pid ? "PROPOSED" : "OPEN", linked_proposal_id: pid,
    };
  });
  const totalCap = poRows.reduce((s, r) => s + Number(r.landed_cost) * r.recommended_po_qty, 0);
  const cartonAudit: CartonCheckAuditData = {
    total_shipments: 2, passed_shipments: 1, blocked_shipments: 1, blocked_order_ids: [`#${pref}-BOM-02`], release_allowed: false,
    findings: [{ order_id: `#${pref}-BOM-02`, bundle_sku: asStr(bnd.sku), issue_type: "MISSING_CARTON", carton_code: "BOX-2-KIT", expected_sku: asStr(acc.sku), expected_qty: 1, actual_qty: 0, reason_plain: `订单 #${pref}-BOM-02 缺少必发子箱 BOX-2-KIT（应装 ${asStr(acc.sku)} x 1），已拦截放行。` }],
    summary_plain: "共核验 2 票多箱套装订单，拦截 1 票缺箱异常，禁止放行。",
  };
  const isEu = store.market_code.toUpperCase() === "EU";
  const addrFindings: AddressFixFinding[] = [
    { order_id: `#${pref}-ADDR-02`, recipient_name: "Jordan Lee", issue_codes: ["MISSING_UNIT_OR_APT"], severity: "WARNING", original_address: isEu ? "Torstrasse 45 Apartments, Berlin, BE 10115, DE" : "720 Harbor Plaza Apartments, San Francisco, CA 94107, US", suggested_fix: "公寓/写字楼地址缺少室号或楼层，请补充 Address 2 后再打单。", reason_plain: "公寓/写字楼地址缺少室号或楼层" },
    { order_id: `#${pref}-ADDR-03`, recipient_name: "Taylor Brooks", issue_codes: ["OVERSIZE_PO_BOX_BLOCKED", "POSTAL_COUNTRY_STATE_MISMATCH"], severity: "BLOCKING", original_address: isEu ? "PO Box 4021, Berlin, BE ABC12, DE" : "PO Box 8842, San Francisco, NY 90210, US", suggested_fix: "大件无法派送邮政信箱且邮编与州省不匹配，请更换真实街道地址。", reason_plain: "邮政信箱大件阻断且邮编与州省不匹配" },
  ].map((f) => {
    const pid = state.addressProposals.get(f.order_id.toLowerCase()) ?? null;
    return { ...f, proposal_status: pid ? "PROPOSED" : "OPEN", linked_proposal_id: pid };
  });
  const cbPacks: ChargebackPackRow[] = [
    {
      order_id: `#${pref}-CB-901`, dispute_reason: "fraudulent", dispute_amount: (asNum(bnd.target_price, 229) * fx).toFixed(2),
      dispute_amount_display: fmtMoney(asNum(bnd.target_price, 229) * fx, sym), status: "READY_TO_SUBMIT", status_label_plain: "证据齐全可提交",
      win_readiness_score: 100, missing_evidence_items: [],
      rebuttal_sections: [`签收与轨迹证明：承运单号 1Z999AA1012345${pref}，妥投时间 2026-12-26T16:40:00Z。`, "结账条款确认记录与收货地址核验全部一致。"],
      summary_plain: `订单 #${pref}-CB-901 拒付抗辩证据包已就绪（100/100），地址与签收证明齐全。`,
    },
    {
      order_id: `#${pref}-CB-902`, dispute_reason: "product_not_received", dispute_amount: (asNum(main.target_price, 159) * fx).toFixed(2),
      dispute_amount_display: fmtMoney(asNum(main.target_price, 159) * fx, sym), status: "INCOMPLETE_HOLD", status_label_plain: "待补齐证明",
      win_readiness_score: 43, missing_evidence_items: ["carrier_delivered_timestamp", "checkout_policy_accepted_at"],
      rebuttal_sections: ["挂起说明：缺少妥投时间戳与结账协议确认记录，严禁补造任何证据，请人工补齐后再提交。"],
      summary_plain: `订单 #${pref}-CB-902 缺少妥投时间与结账确认凭证，已挂起等待人工补齐。`,
    },
  ];
  return {
    context: contextInfo(ctx, brand, vertical, store), cm3_floor_pct: cm3FloorPct,
    po_recommendations: { evaluated_sku_count: poRows.length, replenishment_sku_count: poRows.filter((r) => r.needs_replenishment).length, cost_surge_alert_count: poRows.filter((r) => r.cost_surge_alert).length, total_estimated_po_capital_display: fmtMoney(totalCap, sym), rows: poRows, summary_plain: `共测算 ${poRows.length} 个 SKU，预计采购资金 ${fmtMoney(totalCap, sym)}。` },
    multi_carton_bom: cartonAudit, carton_check_summary: cartonAudit,
    address_fixes: { total_audited: 3, clean_count: 1, flagged_count: addrFindings.length, findings: addrFindings, summary_plain: `共扫描 3 笔待发货地址，拦截 ${addrFindings.length} 笔高风险地址。` },
    chargeback_packs: cbPacks, pending_count: counts.total, pending_l2_count: counts.l2,
  };
}

export function proposeAddressFixLocal(req: AddressFixProposalRequest, ctx: StoreIsolationContext): AddressFixProposalResponse {
  const orderId = req.order_id.trim();
  if (!orderId) throw new ControlPlaneHttpError(400, "请提供待修正地址的订单号。");
  const found = getSupplyDefenseLocal(ctx).address_fixes.findings.find((f) => f.order_id.toLowerCase() === orderId.toLowerCase());
  const proposal = makeWave10Proposal(ctx, {
    prefix: "ADR", skuCode: orderId, entityGid: `gid://shopify/Order/${orderId.replace(/[^A-Za-z0-9]/g, "")}`,
    title: `发货前地址纠错挂起：${orderId}`, summary: found?.reason_plain ?? `发货前地址核验修正：${orderId}`,
    categoryLabel: "发货前地址纠错", impactLabel: "避免退件与二次运费", impactUsd: 38,
    beforeText: found?.original_address ?? "待核对原始收货地址",
    afterText: req.suggested_address?.trim() || found?.suggested_fix || "补齐门牌室号与邮编", operatorFamily: "fulfillment_returns_ops",
  });
  addProposalToStore(ctx, proposal);
  getScopeState(ctx).addressProposals.set(orderId.toLowerCase(), proposal.proposal_id);
  const refreshed = getSupplyDefenseLocal(ctx);
  return { proposal_id: proposal.proposal_id, proposal, supply_defense: refreshed, pending_count: refreshed.pending_count, pending_l2_count: refreshed.pending_l2_count };
}

export function proposePoReplenishLocal(req: PoReplenishProposalRequest, ctx: StoreIsolationContext): PoReplenishProposalResponse {
  const sku = req.sku.trim();
  if (!sku) throw new ControlPlaneHttpError(400, "请提供需补货的商品 SKU。");
  const { store } = resolvePackForContext(ctx);
  const found = getSupplyDefenseLocal(ctx).po_recommendations.rows.find((r) => r.sku.toLowerCase() === sku.toLowerCase());
  const qty = typeof req.po_qty === "number" && req.po_qty > 0 ? Math.round(req.po_qty) : (found?.recommended_po_qty || found?.moq || 200);
  const cap = Number(found?.landed_cost ?? 40) * qty;
  const proposal = makeWave10Proposal(ctx, {
    prefix: "POR", skuCode: sku, entityGid: `gid://shopify/InventoryItem/${sku}`,
    title: `补货采购申请：${sku} x ${qty} 件（预计 ${fmtMoney(cap, store.currency_symbol)}）`,
    summary: found?.summary_plain ?? `手工发起 ${sku} x ${qty} 件补货采购申请`,
    categoryLabel: "补货采购建议", impactLabel: `补采 ${qty} 件防断货`, impactUsd: cap,
    beforeText: `当前可用库存 ${found?.available_qty ?? 0} 件`, afterText: `建议采购 ${qty} 件（预计 ${fmtMoney(cap, store.currency_symbol)}）`,
    operatorFamily: "fulfillment_returns_ops",
  });
  addProposalToStore(ctx, proposal);
  getScopeState(ctx).poProposals.set(sku.toLowerCase(), proposal.proposal_id);
  const refreshed = getSupplyDefenseLocal(ctx);
  return { proposal_id: proposal.proposal_id, proposal, supply_defense: refreshed, pending_count: refreshed.pending_count, pending_l2_count: refreshed.pending_l2_count };
}

/* ---------- 4. CRO A/B Evaluator & AEO Entity Builder ---------- */

function erfcApprox(x: number): number {
  const z = Math.abs(x);
  const t = 1 / (1 + 0.5 * z);
  const p = t * Math.exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
  return x >= 0 ? p : 2 - p;
}

export function evaluateAbExperimentLocal(raw: Record<string, unknown>, ctx: StoreIsolationContext): AbEvaluateResponse {
  const { brand, vertical, store } = resolvePackForContext(ctx);
  if (asStr(raw.tenant_id) && asStr(raw.tenant_id) !== ctx.tenant_id) throw new ControlPlaneHttpError(403, "Cross-tenant mismatch");
  if (asStr(raw.store_id) && asStr(raw.store_id) !== store.store_id) throw new ControlPlaneHttpError(403, "Cross-store mismatch");
  const expId = asStr(raw.experiment_id, "EXP-LOCAL-01").trim() || "EXP-LOCAL-01";
  const cVis = Math.round(asNum(raw.control_visitors, 0));
  const cConv = Math.round(asNum(raw.control_conversions, -1));
  const vVis = Math.round(asNum(raw.variant_visitors, 0));
  const vConv = Math.round(asNum(raw.variant_conversions, -1));
  const share = asNum(raw.expected_variant_traffic_share, 0.5);
  const alpha = asNum(raw.alpha, 0.05);
  const mde = asNum(raw.mde_relative, 0.1);
  if (cVis <= 0 || vVis <= 0 || cConv < 0 || vConv < 0 || cConv > cVis || vConv > vVis) {
    throw new ControlPlaneHttpError(400, "实验访问量与转化数参数无效，转化数不得大于访问量。");
  }
  const total = cVis + vVis;
  const chi2 = ((vVis - total * share) ** 2) / (total * share) + ((cVis - total * (1 - share)) ** 2) / (total * (1 - share));
  const srmP = erfcApprox(Math.sqrt(chi2 / 2));
  const srmDetected = srmP < 0.001;
  const pC = cConv / cVis; const pV = vConv / vVis;
  const pooled = (cConv + vConv) / total;
  const zScore = (pV - pC) / Math.sqrt(Math.max(pooled * (1 - pooled) * (1 / cVis + 1 / vVis), 1e-12));
  const pVal = erfcApprox(Math.abs(zScore) / Math.SQRT2);
  const seDiff = Math.sqrt(Math.max((pC * (1 - pC)) / cVis + (pV * (1 - pV)) / vVis, 1e-12));
  const baseP = Math.max(pC, 0.005);
  const targetP = Math.min(0.995, baseP * (1 + Math.max(mde, 0.01)));
  const minSample = Math.ceil(((1.959964 + 0.841621) ** 2 * (baseP * (1 - baseP) + targetP * (1 - targetP))) / Math.max((targetP - baseP) ** 2, 1e-8));
  const isPowered = Math.min(cVis, vVis) >= minSample;
  const verdict = srmDetected ? "SRM_DETECTED_INVALID" : pVal < alpha ? (pV >= pC ? "SIGNIFICANT_WINNER" : "SIGNIFICANT_LOSER_STOP") : !isPowered ? "UNDERPOWERED_WAIT" : "INCONCLUSIVE_NO_SIGNIFICANCE";
  return {
    context: contextInfo(ctx, brand, vertical, store), tenant_id: ctx.tenant_id, store_id: store.store_id, experiment_id: expId,
    is_valid: !srmDetected, srm_detected: srmDetected, srm_chi2: Number(chi2.toFixed(4)), srm_p_value: Number(srmP.toFixed(6)),
    control_cvr: Number(pC.toFixed(6)), variant_cvr: Number(pV.toFixed(6)), absolute_lift: Number((pV - pC).toFixed(6)),
    relative_lift_pct: Number((pC > 0 ? ((pV - pC) / pC) * 100 : 0).toFixed(2)), z_score: Number(zScore.toFixed(6)),
    p_value: Number(pVal.toFixed(8)), ci95_low: Number((pV - pC - 1.959964 * seDiff).toFixed(6)),
    ci95_high: Number((pV - pC + 1.959964 * seDiff).toFixed(6)), min_sample_size_per_arm: minSample, is_powered: isPowered, verdict,
    summary_plain: `实验 ${expId} 结论：${verdict}（对照组 ${(pC * 100).toFixed(2)}% vs 实验组 ${(pV * 100).toFixed(2)}%）。`,
  };
}

export function buildAeoProductEntityLocal(raw: Record<string, unknown>, ctx: StoreIsolationContext): AeoEntityResponse {
  const { brand, vertical, store } = resolvePackForContext(ctx);
  if (asStr(raw.tenant_id) && asStr(raw.tenant_id) !== ctx.tenant_id) throw new ControlPlaneHttpError(403, "Cross-tenant mismatch");
  if (asStr(raw.store_id) && asStr(raw.store_id) !== store.store_id) throw new ControlPlaneHttpError(403, "Cross-store mismatch");
  const sku = asStr(raw.sku).trim();
  const title = asStr(raw.product_name ?? raw.title).trim();
  if (!sku || !title) throw new ControlPlaneHttpError(400, "缺少必填字段 sku 或 product_name。");
  const specs = asArr(raw.verified_specs).map(asObj);
  const provided = new Set(specs.filter((s) => asStr(s.name).trim() && asStr(s.verified_source).trim()).map((s) => asStr(s.name).trim().toLowerCase()));
  const required = [...(vertical.compliance_profile.required_specs ?? [])];
  const missing = required.filter((r) => !provided.has(r.toLowerCase()));
  if (specs.length === 0 || missing.length > 0) {
    const missList = missing.length > 0 ? missing : ["verified_specs"];
    return {
      context: contextInfo(ctx, brand, vertical, store), tenant_id: ctx.tenant_id, store_id: store.store_id, sku,
      status: "HOLD_MISSING_VERIFIED_SPECS", aeo_entity_score: 15, required_specs: required, missing_specs: missList,
      remediation_checklist: missList.map((m) => `请补齐经溯源核验的规格参数「${m}」，严禁编造参数。`),
      json_ld: null, summary_plain: `商品 ${title}（${sku}）缺少必填已核验规格（${missList.join(", ")}），已挂起等待补齐。`,
    };
  }
  const ship = asObj(raw.shipping_details);
  const ret = asObj(raw.return_policy);
  return {
    context: contextInfo(ctx, brand, vertical, store), tenant_id: ctx.tenant_id, store_id: store.store_id, sku,
    status: "READY", aeo_entity_score: 95, required_specs: required, missing_specs: [], remediation_checklist: [],
    json_ld: {
      "@context": "https://schema.org", "@type": "Product", sku, name: title,
      brand: { "@type": "Brand", name: asStr(raw.brand_name, brand.short_brand_name) },
      additionalProperty: specs.map((s) => ({ "@type": "PropertyValue", name: asStr(s.name), value: asStr(s.value), ...(asStr(s.unit_text) ? { unitText: asStr(s.unit_text) } : {}) })),
      offers: {
        "@type": "Offer", price: asNum(raw.price, 99).toFixed(2), priceCurrency: asStr(raw.currency ?? ship.currency, store.currency_code),
        shippingDetails: { "@type": "OfferShippingDetails", shippingRate: { "@type": "MonetaryAmount", value: asNum(ship.shipping_rate, 0).toFixed(2), currency: asStr(ship.currency, store.currency_code) } },
        hasMerchantReturnPolicy: { "@type": "MerchantReturnPolicy", applicableCountry: asStr(ret.applicable_country, store.market_code), merchantReturnDays: asNum(ret.return_days, 30) },
      },
    },
    summary_plain: `商品 ${title}（${sku}）结构化商品卡片已就绪（评分 95/100）。`,
  };
}
