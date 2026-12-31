import type {
  AbnormalOrderItem,
  ComplianceRuleItem,
  DataSourceFreshnessItem,
  DiscrepancyOrderItem,
  FinancePeriod,
  LaunchpadChecklistItem,
  LaunchpadSafetyItem,
  LocalizationCheckItem,
  PaymentChannelRow,
  PostLaunchTrackItem,
  ProfitWaterfallRow,
  PromoStackingCheckItem,
  RetentionCohortItem,
  RetentionFlowItem,
  ReturnLoopBucket,
  RoutineItem,
  SopLibraryItem,
  StoreIsolationContext,
  StoreSummary,
  WhitelistExceptionItem,
} from "@/lib/types";
import {
  findStoreOwner,
  getDefaultBrandPack,
  normalizeStoreSlugForTenant,
  resolvePackForContext,
  toStoreContextFromPack,
  toStoreSummary,
} from "./packLoader";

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

export function normalizeStoreId(raw?: string | null, tenantId?: string | null): string {
  const cleaned = (raw ?? "").trim();
  if (!cleaned) {
    return getDefaultBrandPack().default_store_id;
  }
  if (tenantId?.trim()) {
    return normalizeStoreSlugForTenant(tenantId.trim(), cleaned);
  }
  const owner = findStoreOwner(cleaned);
  return owner ? owner.store.store_id : cleaned;
}

export function findStoreSummary(storeId: string): StoreSummary | undefined {
  const owner = findStoreOwner(storeId);
  return owner ? toStoreSummary(owner.brand, owner.store) : undefined;
}

export function toStoreContext(
  rawStoreId?: string | null,
  overrides?: Partial<StoreIsolationContext>,
): StoreIsolationContext {
  const owner = findStoreOwner(rawStoreId);
  if (owner) {
    return toStoreContextFromPack(owner.brand, owner.store, overrides);
  }
  const fallbackId = (rawStoreId ?? "").trim() || getDefaultBrandPack().default_store_id;
  const fallbackDomain = overrides?.myshopify_domain?.trim() || `${fallbackId}.myshopify.com`;
  return {
    tenant_id: overrides?.tenant_id?.trim() || getDefaultBrandPack().tenant_id,
    brand_id: overrides?.brand_id?.trim() || getDefaultBrandPack().brand_id,
    store_id: fallbackId,
    myshopify_domain: fallbackDomain,
    display_name: `${fallbackId} (${fallbackDomain})`,
    currency_code: "USD",
    currency_symbol: "$",
    tax_label: "标准税率口径",
  };
}

export function getEuLocalizationItemsForPack(ctx: StoreIsolationContext): LocalizationCheckItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  if (store.market_code.toUpperCase() !== "EU") {
    return [];
  }
  const cat = asObj(brand.demo_fixtures.catalog);
  return asArr(cat.eu_localization_items).map((entry) => {
    const item = asObj(entry);
    const statusRaw = asStr(item.compliance_status, "READY").toUpperCase();
    const targetRaw = asStr(item.target_market, "EU").toUpperCase();
    return {
      sku: asStr(item.sku, "SKU"),
      product_name: asStr(item.product_name, "商品"),
      price_display: asStr(item.price_display, `${store.currency_symbol}0.00`),
      target_market: (
        targetRaw === "DE" || targetRaw === "FR" || targetRaw === "IT" ||
        targetRaw === "ES" || targetRaw === "SE"
          ? targetRaw
          : "EU"
      ),
      market_label: asStr(item.market_label, "欧洲站"),
      compliance_status:
        statusRaw === "BLOCKED" ? "BLOCKED" : statusRaw === "NEEDS_INFO" ? "NEEDS_INFO" : "READY",
      status_label: asStr(item.status_label, "可上架"),
      issue_note: asStr(item.issue_note, ""),
      action_label: asStr(item.action_label, "查看详情"),
    };
  });
}

export function formatMoney(amount: number, symbol: string): string {
  const rounded = Math.round(amount);
  const abs = Math.abs(rounded).toLocaleString("en-US");
  return rounded < 0 ? `-${symbol}${abs}` : `${symbol}${abs}`;
}

export function buildFinanceWaterfallForPack(
  period: FinancePeriod,
  ctx: StoreIsolationContext,
): {
  periodLabel: string;
  aboveFloor: boolean;
  floorBadge: string;
  rows: ProfitWaterfallRow[];
  channels: PaymentChannelRow[];
  discrepancies: DiscrepancyOrderItem[];
  summaryText: string;
  promoChecks: PromoStackingCheckItem[];
} {
  const { brand, store, cm3FloorPct } = resolvePackForContext(ctx);
  const sym = store.currency_symbol;
  const finRoot = asObj(brand.demo_fixtures.finance);
  const byStore = asObj(finRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.default_store_id]);

  const mult = period === "today" ? 1 : period === "7d" ? 6.8 : 28.4;
  const periodLabel = period === "today" ? "今日" : period === "7d" ? "近 7 天" : "本月";
  const baseRev = asNum(sf.base_rev, 160000);
  const baseCogs = asNum(sf.base_cogs, baseRev * 0.34);
  const baseFulfill = asNum(sf.base_fulfill, baseRev * 0.15);
  const baseFee = asNum(sf.base_fee, baseRev * 0.029);
  const adsObj = asObj(sf.base_ads);
  const baseAds = Object.values(adsObj).reduce<number>((sum, val) => sum + asNum(val, 0), 0);

  const rev = Math.round(baseRev * mult);
  const cm1 = Math.round((baseRev - baseCogs) * mult);
  const cm2 = Math.round((baseRev - baseCogs - baseFulfill - baseFee) * mult);
  const cm3 = Math.round((baseRev - baseCogs - baseFulfill - baseFee - baseAds) * mult);
  const cm1Ratio = rev > 0 ? Number(((cm1 / rev) * 100).toFixed(1)) : 0;
  const cm2Ratio = rev > 0 ? Number(((cm2 / rev) * 100).toFixed(1)) : 0;
  const cm3Ratio = rev > 0 ? Number(((cm3 / rev) * 100).toFixed(1)) : 0;
  const aboveFloor = cm3Ratio >= cm3FloorPct;
  const floorText = cm3FloorPct.toFixed(1);

  const spCap = Math.round(asNum(sf.sp_cap, baseRev * 0.78) * mult);
  const ppCap = Math.round(asNum(sf.pp_cap, baseRev * 0.2) * mult);
  const ppTransit = Math.round(asNum(sf.pp_transit, 0) * (period === "today" ? 1 : period === "7d" ? 2 : 4));
  const ppSettled = Math.max(0, ppCap - ppTransit);
  const bnpl = Math.max(0, rev - spCap - ppCap);

  const discrepancies: DiscrepancyOrderItem[] = asArr(sf.discrepancy_orders).map((entry, idx) => {
    const d = asObj(entry);
    const amt = asNum(d.amount, 0);
    return {
      order_id: asStr(d.order_id, `#ORD-${idx + 1}`),
      channel_name: "PayPal 通道",
      refund_amount_display: `${amt < 0 ? "-" : ""}${sym}${Math.abs(amt).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
      reason: asStr(d.reason, "在途退款清算中"),
      expected_settle_label: "预计 1–2 个工作日入账",
    };
  });

  const rawPromos = asArr(sf.promo_checks);
  const promoChecks: PromoStackingCheckItem[] =
    rawPromos.length > 0
      ? rawPromos.map((entry, idx) => {
          const p = asObj(entry);
          const blocked = asStr(p.status, "SAFE").toUpperCase() === "BLOCKED";
          return {
            rule_id: asStr(p.rule_id, `PRM-${idx + 1}`),
            name: asStr(p.name, `促销校验 ${idx + 1}`),
            combined_discount_label: asStr(p.combined_discount_label, "常规促销"),
            estimated_profit_pct: asStr(p.estimated_profit_pct, `${cm3Ratio.toFixed(1)}%`),
            status: blocked ? "BLOCKED" : "SAFE",
            status_label: asStr(p.status_label, blocked ? "已拦截叠券" : "安全放行"),
            note: asStr(p.note, `守住 ${floorText}% 利润红线`),
          };
        })
      : [
          {
            rule_id: "PRM-SAFE-01",
            name: `${store.display_name}常规促销组合`,
            combined_discount_label: "单层封顶优惠",
            estimated_profit_pct: `${cm3Ratio.toFixed(1)}%`,
            status: "SAFE",
            status_label: "安全放行",
            note: `实付金额为正，扣除成本后净利守住 ${floorText}% 底线`,
          },
        ];

  return {
    periodLabel,
    aboveFloor,
    floorBadge: aboveFloor ? `高于 ${floorText}% 红线` : `低于 ${floorText}% 红线`,
    rows: [
      {
        step_key: "rev",
        label: `1. ${periodLabel}净销售额`,
        amount_display: formatMoney(rev, sym),
        ratio_label: "(100%)",
        note: "已扣除订单折扣、退货与税费调整",
      },
      {
        step_key: "cm1",
        label: "2. 减去商品成本 → 货品毛利",
        amount_display: formatMoney(cm1, sym),
        ratio_label: `(${cm1Ratio.toFixed(1)}%)`,
        note: "扣除货品采购成本与赠品实耗",
      },
      {
        step_key: "cm2",
        label: "3. 减去物流、包装与支付手续费 → 履约后毛利",
        amount_display: formatMoney(cm2, sym),
        ratio_label: `(${cm2Ratio.toFixed(1)}%)`,
        note: "含头程、尾程快递、耗材包材与通道费率",
      },
      {
        step_key: "cm3",
        label: "4. 减去 Meta / Google / TikTok 广告实耗 → 广告后真实净利",
        amount_display: formatMoney(cm3, sym),
        ratio_label: `(${cm3Ratio.toFixed(1)}%)`,
        note: `扣除全渠道广告投放与促销活动分摊（底线 ${floorText}%）`,
        is_floor_row: true,
      },
    ],
    channels: [
      {
        channel_id: "ch_shopify_payments",
        channel_name: "Shopify Payments",
        sub_label: "主通道 · 自动 T+2 结算",
        orders_captured_display: formatMoney(spCap, sym),
        bank_settled_display: formatMoney(spCap, sym),
        variance_display: `${sym}0`,
        status: "MATCHED",
        status_label: "完全一致",
      },
      {
        channel_id: "ch_paypal",
        channel_name: "PayPal 通道",
        sub_label:
          discrepancies.length > 0
            ? `${discrepancies.length} 笔退款在途延迟`
            : "自动结算一致",
        orders_captured_display: formatMoney(ppCap, sym),
        bank_settled_display: formatMoney(ppSettled, sym),
        variance_display: ppTransit > 0 ? `-${sym}${ppTransit.toLocaleString("en-US")}` : `${sym}0`,
        status: ppTransit > 0 ? "TIMING_DIFF" : "MATCHED",
        status_label:
          ppTransit > 0 ? `差额 -${sym}${ppTransit.toLocaleString("en-US")}` : "完全一致",
      },
      {
        channel_id: "ch_local_bnpl",
        channel_name: "分期与本地支付",
        sub_label: "Klarna / Shop Pay 分期",
        orders_captured_display: formatMoney(bnpl, sym),
        bank_settled_display: formatMoney(bnpl, sym),
        variance_display: `${sym}0`,
        status: "MATCHED",
        status_label: "完全一致",
      },
    ],
    discrepancies,
    summaryText: `共 3 个收款通道，存在 ${discrepancies.length} 笔在途退款时间差`,
    promoChecks,
  };
}

export function createSeedRoutinesForPack(ctx: StoreIsolationContext): RoutineItem[] {
  const { brand, vertical, store, cm3FloorPct } = resolvePackForContext(ctx);
  const floorText = cm3FloorPct.toFixed(1);
  const gov = asObj(brand.demo_fixtures.governance);
  const overrides = asObj(gov.routines_overrides);
  const wk01Result = asStr(asObj(overrides["WK-01"]).last_result_label, `${brand.short_brand_name} 第 2 名`);
  const wk05Result = asStr(asObj(overrides["WK-05"]).last_result_label, "周期复购分群已更新");
  const certLabel = vertical.compliance_profile.compliance_gate_label;

  return [
    { routine_id: "RT-01", tier: "REALTIME", tier_label: "实时预警", title: "毛利跌破底线预警", trigger_desc: "商品改价时实时检查", action_desc: `低于 ${floorText}% 自动拦截`, enabled: true, last_run_label: "2 分钟前", last_result_label: "已拦截 1 笔叠券" },
    { routine_id: "RT-02", tier: "REALTIME", tier_label: "实时预警", title: "异常大单与欺诈订单识别", trigger_desc: "新订单生成时", action_desc: "高风险单自动打标挂起", enabled: true, last_run_label: "5 分钟前", last_result_label: "高危单已挂起复核" },
    { routine_id: "RT-03", tier: "REALTIME", tier_label: "实时预警", title: "爆款断货广告止损", trigger_desc: "库存低于 3 天销量时", action_desc: "自动起草暂停广告申请", enabled: true, last_run_label: "11 分钟前", last_result_label: "正常" },
    { routine_id: "RT-04", tier: "REALTIME", tier_label: "实时预警", title: "线上店铺主题异常变动", trigger_desc: "主题代码被修改时", action_desc: "立即发飞书告警", enabled: true, last_run_label: "实时监听", last_result_label: "零异常变动" },

    { routine_id: "DL-01", tier: "DAILY", tier_label: "每日巡检", title: "双支付通道回款与差额对账", trigger_desc: "每日 09:30 自动运行", action_desc: "比对实收与银行结算差额", enabled: true, last_run_label: "今天 09:30", last_result_label: "通道核对完成" },
    { routine_id: "DL-02", tier: "DAILY", tier_label: "每日巡检", title: "广告真实净利与预算分级巡检", trigger_desc: "每日 09:00 自动运行", action_desc: "识别亏损词组并草拟暂停", enabled: true, last_run_label: "今天 09:00", last_result_label: "发现低效组待审" },
    { routine_id: "DL-03", tier: "DAILY", tier_label: "每日巡检", title: "5 步转化漏斗异常下滑定位", trigger_desc: "每日 09:15 自动运行", action_desc: "对比漏斗波动定位瓶颈", enabled: true, last_run_label: "今天 09:15", last_result_label: "已定位主因环节" },
    { routine_id: "DL-04", tier: "DAILY", tier_label: "每日巡检", title: "海外仓 48 小时未揽收催办", trigger_desc: "每 2 小时滚动扫描", action_desc: "汇总超时包裹并生成催办", enabled: true, last_run_label: "今天 14:00", last_result_label: "超时单已汇总" },
    { routine_id: "DL-05", tier: "DAILY", tier_label: "每日巡检", title: "在售商品合规词与资质体检", trigger_desc: "每日 08:30 自动运行", action_desc: certLabel, enabled: true, last_run_label: "今天 08:30", last_result_label: `${store.product_count.toLocaleString("en-US")} 个商品已巡检` },
    { routine_id: "DL-06", tier: "DAILY", tier_label: "每日巡检", title: "核心爆款可售天数补货预警", trigger_desc: "每日 10:30 自动运行", action_desc: "核对海外仓可售天数与断货线", enabled: true, last_run_label: "今天 10:30", last_result_label: "库存水位正常" },
    { routine_id: "DL-07", tier: "DAILY", tier_label: "每日巡检", title: "昨日新建商品草稿与字段校验", trigger_desc: "每日 11:00 自动运行", action_desc: "校验必填参数与扩展体积上限", enabled: true, last_run_label: "今天 11:00", last_result_label: "草稿字段已核验" },
    { routine_id: "DL-08", tier: "DAILY", tier_label: "每日巡检", title: "促销叠券零元穿透防亏损巡检", trigger_desc: "每日 14:00 自动运行", action_desc: `阻断实付跌破零元或击穿 ${floorText}% 红线`, enabled: true, last_run_label: "今天 14:00", last_result_label: `守住 ${floorText}% 底线` },
    { routine_id: "DL-09", tier: "DAILY", tier_label: "每日巡检", title: "上线后到期效果复查提醒", trigger_desc: "每日 16:00 自动运行", action_desc: "推进达标结案或生成补偿撤回", enabled: true, last_run_label: "今天 16:00", last_result_label: "待复查项已归档" },

    { routine_id: "WK-01", tier: "WEEKLY", tier_label: "每周复盘", title: "近 14 日差评归因与详情页改稿", trigger_desc: "每周一 09:00", action_desc: "聚拢高频抱怨点生成详情页改稿草案", enabled: true, last_run_label: "本周一 09:00", last_result_label: wk01Result },
    { routine_id: "WK-02", tier: "WEEKLY", tier_label: "每周复盘", title: "商品属性写法重复与类目归一化", trigger_desc: "每周二 10:00", action_desc: "识别可归并属性并预览", enabled: true, last_run_label: "本周二 10:00", last_result_label: "待合并组已识别" },
    { routine_id: "WK-03", tier: "WEEKLY", tier_label: "每周复盘", title: "主图清晰度与边缘白底视觉巡检", trigger_desc: "每周二 14:00", action_desc: "检查首屏速度与图片清晰度", enabled: true, last_run_label: "本周二 14:00", last_result_label: "1 项主图待补拍" },
    { routine_id: "WK-04", tier: "WEEKLY", tier_label: "每周复盘", title: "退货原因三分闭环周度派单", trigger_desc: "每周三 09:30", action_desc: "分流改稿、质检与风控", enabled: true, last_run_label: "上周三 09:30", last_result_label: "退货归因已分流" },
    { routine_id: "WK-05", tier: "WEEKLY", tier_label: "每周复盘", title: "周期耗材复购与订阅流失挽留分群", trigger_desc: "每周三 15:00", action_desc: "按行业耗材周期圈选复购人群并过滤退订", enabled: true, last_run_label: "上周三 15:00", last_result_label: wk05Result },
    { routine_id: "WK-06", tier: "WEEKLY", tier_label: "每周复盘", title: "10 竞品定价与搜索曝光周报", trigger_desc: "每周四 09:00", action_desc: "对比价格带与搜索问答覆盖度", enabled: true, last_run_label: "上周四 09:00", last_result_label: `${brand.short_brand_name} 保持前列` },
    { routine_id: "WK-07", tier: "WEEKLY", tier_label: "每周复盘", title: "弃购挽回与加购配件增销健康度", trigger_desc: "每周五 10:00", action_desc: "复盘邮件短信流与加购增销率", enabled: true, last_run_label: "上周五 10:00", last_result_label: "可优化配件推荐" },

    { routine_id: "MQ-01", tier: "MONTHLY", tier_label: "月度核对", title: "滞销库龄超 90 天保本清仓核算", trigger_desc: "每月 1 日 09:00", action_desc: "按保本底价测算清仓方案", enabled: true, last_run_label: "本月 1 日", last_result_label: "滞销清仓已测算" },
    { routine_id: "MQ-02", tier: "MONTHLY", tier_label: "月度核对", title: "全站 30 项经营指标与红线校准", trigger_desc: "每月 3 日 10:00", action_desc: `对账利润分层与 ${floorText}% 红线`, enabled: true, last_run_label: "本月 3 日", last_result_label: "核对无误" },
    { routine_id: "MQ-03", tier: "MONTHLY", tier_label: "月度核对", title: "多站点白名单到期与权限复核", trigger_desc: "每月 5 日 10:00", action_desc: "清理过期白名单并核查跨站隔离", enabled: true, last_run_label: "本月 5 日", last_result_label: "全站隔离正常" },
    { routine_id: "MQ-04", tier: "MONTHLY", tier_label: "月度核对", title: "季度大促前模拟下单与 301 审计", trigger_desc: "每季度首周", action_desc: "验证结账折扣、赠品与结构化数据", enabled: true, last_run_label: "本季首周", last_result_label: "全链路通过" },
  ];
}

export function createSeedPostLaunchItemsForPack(ctx: StoreIsolationContext): PostLaunchTrackItem[] {
  const { brand } = resolvePackForContext(ctx);
  const gov = asObj(brand.demo_fixtures.governance);
  return asArr(gov.post_launch_tracks).map((entry, idx) => {
    const t = asObj(entry);
    const st = asStr(t.status, "WAITING_REVIEW").toUpperCase();
    return {
      track_id: asStr(t.track_id, `TRK-${idx + 1}`),
      title: asStr(t.title, `上线跟踪项 ${idx + 1}`),
      sku_code: asStr(t.sku_code, ""),
      day_label: asStr(t.day_label, "观察中"),
      metric_summary: asStr(t.metric_summary, "持续监控"),
      status:
        st === "TARGET_MET" || st === "VERIFIED_DONE" || st === "ROLLBACK_SUGGESTED"
          ? st
          : "WAITING_REVIEW",
      status_label: asStr(t.status_label, "等待复查"),
      due_now: Boolean(t.due_now),
    };
  });
}

export function createSeedFulfillmentItemsForPack(ctx: StoreIsolationContext): AbnormalOrderItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  const sym = store.currency_symbol;
  const fRoot = asObj(brand.demo_fixtures.fulfillment_returns);
  const byStore = asObj(fRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.default_store_id]);

  const items: AbnormalOrderItem[] = [];
  for (const entry of asArr(sf.fraud_orders)) {
    const o = asObj(entry);
    const orderId = asStr(o.order_id, "#ORD-001");
    const high = Boolean(o.billing_avs_mismatch) || asNum(o.device_attempt_count, 1) >= 3;
    if (!high) continue;
    items.push({
      object_id: orderId,
      object_kind: "ORDER",
      title: `订单 ${orderId} (${sym}${asNum(o.order_amount, 0).toLocaleString("en-US")})`,
      subtitle: "高危拦截待复核",
      risk_type_label: "高危欺诈",
      risk_tone: "HIGH",
      situation_summary: `发卡地(${asStr(o.card_issuer_country, "异常")})与收货地(${asStr(o.shipping_country, "US")})不符 · 同设备 ${asNum(o.device_attempt_count, 3)} 次尝试`,
      suggestion: "挂起人工核实",
      action_label: "核验并放行",
      handled_status: null,
    });
  }
  for (const entry of asArr(sf.shipments)) {
    const s = asObj(entry);
    const age = asNum(s.age_hours, 0);
    const sla = asNum(s.sla_hours, 48);
    if (age <= sla) continue;
    const wh = asStr(s.warehouse, "3PL-Warehouse");
    const ord = asStr(s.order_id, wh);
    items.push({
      object_id: ord,
      object_kind: "WAREHOUSE_SLA",
      title: `${wh} · ${ord}`,
      subtitle: `超过 ${sla} 小时未揽收`,
      risk_type_label: "履约超时",
      risk_tone: "WARN",
      situation_summary: `已打单 ${age} 小时未见承运商揽收扫描`,
      suggestion: "发送催办工单",
      action_label: "一键催办",
      handled_status: null,
    });
  }
  for (const entry of asArr(sf.clearance_items)) {
    const c = asObj(entry);
    const sku = asStr(c.sku, "SKU-CLR");
    items.push({
      object_id: sku,
      object_kind: "CLEARANCE_SKU",
      title: `${asStr(c.title, sku)} (${sku})`,
      subtitle: `库存 ${asNum(c.on_hand_qty, 0)} 件 · 库龄 ${asNum(c.inventory_age_days, 90)} 天`,
      risk_type_label: "滞销清仓",
      risk_tone: "INFO",
      situation_summary: "动销偏慢，资金占用高于安全水位",
      suggestion: "按保本底价捆绑清仓（无亏损）",
      action_label: "送审清仓",
      handled_status: null,
      sku,
    });
  }
  return items;
}

export function createSeedReturnBucketsForPack(ctx: StoreIsolationContext): ReturnLoopBucket[] {
  const { brand, store } = resolvePackForContext(ctx);
  const fRoot = asObj(brand.demo_fixtures.fulfillment_returns);
  const byStore = asObj(fRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.default_store_id]);
  return asArr(sf.workbench_return_buckets).map((entry) => {
    const b = asObj(entry);
    const keyRaw = asStr(b.category_key, "buyer_expectation");
    const catKey: ReturnLoopBucket["category_key"] =
      keyRaw === "quality_defect" || keyRaw === "suspected_abuse" ? keyRaw : "buyer_expectation";
    return {
      category_key: catKey,
      title: asStr(b.title, "退货归因"),
      share_label: asStr(b.share_label, "0%"),
      order_count: asNum(b.order_count, 0),
      sample_reason: asStr(b.sample_reason, ""),
      action_label: asStr(b.action_label, "处理"),
      routed_status: null,
    };
  });
}

export function createSeedRetentionCohortsForPack(ctx: StoreIsolationContext): RetentionCohortItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  const sym = store.currency_symbol;
  const rRoot = asObj(brand.demo_fixtures.retention);
  const byStore = asObj(rRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.default_store_id]);
  return asArr(sf.workbench_cohorts).map((entry, idx) => {
    const c = asObj(entry);
    const est = asNum(c.estimated_revenue_usd, 0);
    const actRaw = asStr(c.action_type, "consumable_recall");
    const actType: RetentionCohortItem["action_type"] =
      actRaw === "postpartum_bundle" || actRaw === "seasonal_bundle" || actRaw === "skip_winback"
        ? actRaw
        : "consumable_recall";
    return {
      cohort_id: asStr(c.cohort_id, `COH-${idx + 1}`),
      title: asStr(c.title, `复购人群 ${idx + 1}`),
      size_label: asStr(c.size_label, "0 人"),
      stage_label: asStr(c.stage_label, "耗材换新期"),
      opportunity_summary: `预估可增收 ${formatMoney(est, sym)}`,
      action_label: asStr(c.action_label, "发起提醒"),
      action_type: actType,
      estimated_revenue_usd: est,
      pending_proposal_id: null,
    };
  });
}

export function createSeedRetentionFlowsForPack(ctx: StoreIsolationContext): RetentionFlowItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  const sym = store.currency_symbol;
  const rRoot = asObj(brand.demo_fixtures.retention);
  const byStore = asObj(rRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.default_store_id]);
  return asArr(sf.workbench_flows).map((entry, idx) => {
    const f = asObj(entry);
    const tone = asStr(f.status_tone, "GOOD").toUpperCase() === "OPTIMIZE" ? "OPTIMIZE" : "GOOD";
    return {
      flow_id: asStr(f.flow_id, `FLW-${idx + 1}`),
      title: asStr(f.title, `自动化流 ${idx + 1}`),
      status_label: asStr(f.status_label, tone === "GOOD" ? "运行良好" : "可优化"),
      status_tone: tone,
      metrics_summary: asStr(f.metrics_summary, "").replaceAll("$", sym),
      hint_text: asStr(f.hint_text, ""),
      action_label: asStr(f.action_label) || undefined,
      pending_proposal_id: null,
    };
  });
}

export function createSeedExceptionsForPack(ctx: StoreIsolationContext): WhitelistExceptionItem[] {
  const { brand } = resolvePackForContext(ctx);
  const gov = asObj(brand.demo_fixtures.governance);
  return asArr(gov.workbench_exceptions).map((entry, idx) => {
    const e = asObj(entry);
    return {
      exception_id: asStr(e.exception_id, `EXC-${idx + 1}`),
      scope_label: asStr(e.scope_label, "定向范围"),
      field_rule: asStr(e.field_rule, "限定字段"),
      expires_at: asStr(e.expires_at, "2027-02-28"),
      expires_display: asStr(e.expires_display, "2027-02-28"),
      is_expiring_soon: Boolean(e.is_expiring_soon),
      note: asStr(e.note, ""),
    };
  });
}

export function createSeedFreshnessSources(): DataSourceFreshnessItem[] {
  return [
    { source_id: "shopify_orders_products", name: "Shopify 订单与商品", synced_label: "2 分钟前同步 · 正常", status_label: "正常", is_stale: false },
    { source_id: "ads_meta_google", name: "Meta / Google 广告", synced_label: "15 分钟前同步 · 正常", status_label: "正常", is_stale: false },
    { source_id: "ga4_funnel", name: "GA4 转化漏斗", synced_label: "28 分钟前同步 · 正常", status_label: "正常", is_stale: false },
    { source_id: "warehouse_3pl", name: "3PL 海外仓库存", synced_label: "1 小时前同步 · 正常", status_label: "正常", is_stale: false },
    { source_id: "competitor_360_crawler", name: "10 竞品与站内采集", synced_label: "第 7 次采集完成 · 正常", status_label: "正常", is_stale: false },
  ];
}

export function createSeedSopLibraryForPack(ctx: StoreIsolationContext): SopLibraryItem[] {
  const { brand, vertical, cm3FloorPct } = resolvePackForContext(ctx);
  const floorText = cm3FloorPct.toFixed(1);
  const gateLabel = vertical.compliance_profile.compliance_gate_label;
  const vShort = vertical.short_label;
  const storeCount = brand.stores.length;
  return [
    { sop_id: "SOP-00", code: "00", group_key: "setup", group_label: "建站与上架 (00–04)", title: "00 · 品牌定位与选品利润底线 SOP", bound_summary: `绑定开站向导第 1 步 · 净利底线 ${floorText}%`, action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-01", code: "01", group_key: "setup", group_label: "建站与上架 (00–04)", title: "01 · 新品多市场合规建档 SOP", bound_summary: `已绑定 ${gateLabel}`, action_label: "启动流程", kind: "NODE" },
    { sop_id: "SOP-02", code: "02", group_key: "setup", group_label: "建站与上架 (00–04)", title: "02 · 主题速度、插件与安全页配置 SOP", bound_summary: "绑定开站向导第 2 步 · 插件上限 6 个", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-03", code: "03", group_key: "setup", group_label: "建站与上架 (00–04)", title: "03 · 支付通道、运费与多国税率对齐 SOP", bound_summary: "已绑定每日 09:30 回款对账", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-04", code: "04", group_key: "setup", group_label: "建站与上架 (00–04)", title: "04 · 重复属性合并与标准类目映射 SOP", bound_summary: "支持一键预览与撤销", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-05", code: "05", group_key: "growth", group_label: "转化与广告 (05–08)", title: "05 · 详情页结构与首屏转换优化 SOP", bound_summary: "已绑定手机端 LCP 巡检", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-06", code: "06", group_key: "growth", group_label: "转化与广告 (05–08)", title: "06 · 广告真实毛利止损与放量 SOP", bound_summary: `已绑定每日 09:00 自动巡检（底线 ${floorText}%）`, action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-07", code: "07", group_key: "growth", group_label: "转化与广告 (05–08)", title: "07 · 搜索露出与竞品问答对比 SOP", bound_summary: "每周一自动刷新 10 家行业竞品对比", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-08", code: "08", group_key: "growth", group_label: "转化与广告 (05–08)", title: `08 · ${vShort}耗材周期订阅与邮件挽留 SOP`, bound_summary: "覆盖 3 组高价值复购人群", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-09", code: "09", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "09 · 订单风控、海外仓催办与清仓 SOP", bound_summary: "每 30 分钟自动扫描异常单", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-10", code: "10", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "10 · 差评回流改详情页闭环 SOP", bound_summary: "已绑定 7 天上线后自动复查", action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-90", code: "90", group_key: "emergency", group_label: "应急与安全 (90–92)", title: "90 · 多店铺隔离与权限最小化 SOP", bound_summary: `强制开启 · ${storeCount} 站点数据互不串店`, action_label: "查看规则", kind: "NODE" },
    { sop_id: "SOP-91", code: "91", group_key: "emergency", group_label: "应急与安全 (90–92)", title: "91 · 大促前全链路结账压测与回滚 SOP", bound_summary: "上线前强制运行 · 保障大促零故障", action_label: "试跑一次", kind: "NODE" },
    { sop_id: "SOP-92", code: "92", group_key: "emergency", group_label: "应急与安全 (90–92)", title: "92 · 高危欺诈单与异常改价熔断 SOP", bound_summary: `实时预警已启用 · 联动 ${gateLabel}`, action_label: "查看规则", kind: "NODE" },
    { sop_id: "LOOP-A", code: "A", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "A · 知识库问答实测验收流程", bound_summary: "验证真实问答来源与准确度", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-B", code: "B", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "B · 多源经营材料合规入库流程", bound_summary: "去除重复与敏感凭据后归档", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-C", code: "C", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "C · 测试店先只读后草稿写入流程", bound_summary: "强制先验再写并读回核对", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-D", code: "D", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "D · 商品目录只读发现与同步流程", bound_summary: "依赖测试店只读授权通过", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-E", code: "E", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "E · 运营自动巡检与动作审批流程", bound_summary: "高影响修改统一进入待我确认", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-F", code: "F", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "F · 闭环总控状态盘点流程", bound_summary: "汇总各阶段进展与卡点", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-G", code: "G", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "G · 负责人资源投入路线图流程", bound_summary: "按预计收益排定优先级", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-H", code: "H", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "H · 阶段复盘与拍板会议流程", bound_summary: "输出业务可拍板摘要", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-I", code: "I", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "I · 跨团队资料补齐请求流程", bound_summary: "明确缺失资质与责任人", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-J", code: "J", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "J · 外部回复接收与脱敏分流流程", bound_summary: "拦截违规材料并安全路由", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-K", code: "K", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "K · 分流规则示例自检流程", bound_summary: "定期验证路由规则准确无误", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-L", code: "L", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "L · 专项交接包检查流程", bound_summary: "确保材料到位后立即衔接", action_label: "查看规则", kind: "LOOP" },
    { sop_id: "LOOP-M", code: "M", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "M · 外部输入等待台账跟踪流程", bound_summary: "记录等待项与下一步验收条件", action_label: "查看规则", kind: "LOOP" },
  ];
}

export function createSeedComplianceRulesForPack(ctx: StoreIsolationContext): ComplianceRuleItem[] {
  const { brand, vertical } = resolvePackForContext(ctx);
  const gov = asObj(brand.demo_fixtures.governance);
  const raw = asArr(gov.workbench_compliance_rules);
  if (raw.length > 0) {
    return raw.map((entry, idx) => {
      const r = asObj(entry);
      const grp = asStr(r.group_key, "setup");
      return {
        rule_id: asStr(r.rule_id, `CMP-${idx + 1}`),
        source_type: asStr(r.source_type, "PLATFORM").toUpperCase() === "EMPIRICAL" ? "EMPIRICAL" : "PLATFORM",
        source_label: asStr(r.source_label, "平台法规"),
        badge_label: asStr(r.badge_label, "强制拦截"),
        title: asStr(r.title, `合规规则 ${idx + 1}`),
        summary: asStr(r.summary, ""),
        group_key:
          grp === "growth" || grp === "review" || grp === "emergency" ? grp : "setup",
      };
    });
  }
  return vertical.evidence_basis_cards.map((card) => ({
    rule_id: card.card_id,
    source_type: card.category === "STORE_EMPIRICAL" ? "EMPIRICAL" : "PLATFORM",
    source_label: card.category_label,
    badge_label: card.category === "PLATFORM_REGULATION" ? "强制拦截" : "已验证有效",
    title: card.title,
    summary: card.summary,
    group_key: card.category === "STORE_EMPIRICAL" ? "growth" : "setup",
  }));
}

export function createSeedLaunchpadChecklistForPack(
  ctx: StoreIsolationContext,
): LaunchpadChecklistItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  const lpRoot = asObj(brand.demo_fixtures.launchpad);
  const byStore = asObj(lpRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.launchpad_default_store_id]);
  return asArr(sf.checklist).map((entry, idx) => {
    const c = asObj(entry);
    const pass = asStr(c.status, "PASS").toUpperCase() === "PASS";
    return {
      item_id: asStr(c.item_id, `LP-${idx + 1}`),
      title: asStr(c.title, `开站核验项 ${idx + 1}`),
      detail: asStr(c.detail, ""),
      status: pass ? "PASS" : "ATTENTION",
      status_label: asStr(c.status_label, pass ? "已通过" : "待补齐"),
      action_label: asStr(c.action_label) || undefined,
    };
  });
}

export function createSeedLaunchpadSafetyForPack(
  ctx: StoreIsolationContext,
): LaunchpadSafetyItem[] {
  const { brand, store } = resolvePackForContext(ctx);
  const lpRoot = asObj(brand.demo_fixtures.launchpad);
  const byStore = asObj(lpRoot.by_store);
  const sf = Object.keys(asObj(byStore[store.store_id])).length > 0
    ? asObj(byStore[store.store_id])
    : asObj(byStore[brand.launchpad_default_store_id]);
  const raw = asArr(sf.safety_items);
  if (raw.length > 0) {
    return raw.map((entry, idx) => {
      const s = asObj(entry);
      return {
        item_id: asStr(s.item_id, `SF-${idx + 1}`),
        title: asStr(s.title, `安全项 ${idx + 1}`),
        status_label: asStr(s.status_label, "已通过"),
        detail: asStr(s.detail, ""),
      };
    });
  }
  return [
    { item_id: "SF-01", title: "1. 主题速度与代码安全", status_label: "已通过", detail: "首屏 1.5 秒 · 精选必要插件" },
    { item_id: "SF-02", title: "2. 政策与合规页面", status_label: "已通过", detail: "隐私/退换货/质保页已按当地法规生成" },
    { item_id: "SF-03", title: "3. 收款、物流与税率", status_label: "已通过", detail: `${store.currency_code} 含税口径已连通` },
  ];
}
