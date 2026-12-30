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

export const STORE_CATALOG: StoreSummary[] = [
  {
    store_id: "str_momcozy_us",
    slug: "momcozy-us",
    tenant_id: "tnt_momcozy",
    brand_id: "brd_momcozy",
    myshopify_domain: "momcozy-us.myshopify.com",
    display_name: "Momcozy 美国站",
    currency_code: "USD",
    currency_symbol: "$",
    status_label: "运行中",
    status_code: "ACTIVE",
    sku_count_label: "1,284 个在售",
    tax_note: "美国州税口径",
    market_label: "USD $",
    isolation_note: "权限：允许草拟修改，上线需人工确认 · 数据隔离：已开启",
  },
  {
    store_id: "str_momcozy_eu",
    slug: "momcozy-eu",
    tenant_id: "tnt_momcozy",
    brand_id: "brd_momcozy",
    myshopify_domain: "momcozy-eu.myshopify.com",
    display_name: "Momcozy 欧洲站",
    currency_code: "EUR",
    currency_symbol: "€",
    status_label: "运行中",
    status_code: "ACTIVE",
    sku_count_label: "846 个在售",
    tax_note: "含 VAT / IOSS 税率",
    market_label: "EUR €",
    isolation_note: "权限：独立欧元与 VAT 税率口径 · 德/法/意/西 4 语种隔离",
  },
  {
    store_id: "str_momcozy_uk",
    slug: "momcozy-uk",
    tenant_id: "tnt_momcozy",
    brand_id: "brd_momcozy",
    myshopify_domain: "momcozy-uk.myshopify.com",
    display_name: "Momcozy 英国站",
    currency_code: "GBP",
    currency_symbol: "£",
    status_label: "准备就绪",
    status_code: "READY",
    sku_count_label: "612 个在售",
    tax_note: "英标插头独立库",
    market_label: "GBP £",
    isolation_note: "权限：独立英镑结算口径 · 英标插头独立校验",
  },
  {
    store_id: "str_momcozy_ca",
    slug: "momcozy-ca",
    tenant_id: "tnt_momcozy",
    brand_id: "brd_momcozy",
    myshopify_domain: "momcozy-ca.myshopify.com",
    display_name: "Momcozy 加拿大站",
    currency_code: "CAD",
    currency_symbol: "CAD $",
    status_label: "待接入",
    status_code: "PROVISIONING",
    sku_count_label: "筹备中（18 个核心品）",
    tax_note: "英法双语预配置",
    market_label: "CAD $",
    isolation_note: "权限：筹备期仅允许向导测试与草稿建档",
  },
];

export function normalizeStoreId(raw?: string | null): string {
  const cleaned = (raw ?? "").trim().toLowerCase();
  if (!cleaned) {
    return "str_momcozy_us";
  }
  switch (cleaned) {
    case "momcozy-us":
    case "str_momcozy_us":
      return "str_momcozy_us";
    case "momcozy-eu":
    case "str_momcozy_eu":
      return "str_momcozy_eu";
    case "momcozy-uk":
    case "str_momcozy_uk":
      return "str_momcozy_uk";
    case "momcozy-ca":
    case "str_momcozy_ca":
      return "str_momcozy_ca";
    default:
      return raw?.trim() || "str_momcozy_us";
  }
}

export function findStoreSummary(storeId: string): StoreSummary | undefined {
  const normalized = normalizeStoreId(storeId);
  return STORE_CATALOG.find((item) => item.store_id === normalized);
}

export function toStoreContext(rawStoreId?: string | null, overrides?: Partial<StoreIsolationContext>): StoreIsolationContext {
  const normalizedId = normalizeStoreId(rawStoreId);
  const summary = findStoreSummary(normalizedId);
  if (summary) {
    return {
      tenant_id: overrides?.tenant_id?.trim() || summary.tenant_id,
      brand_id: overrides?.brand_id?.trim() || summary.brand_id,
      store_id: summary.store_id,
      myshopify_domain: overrides?.myshopify_domain?.trim() || summary.myshopify_domain,
      display_name: summary.display_name,
      currency_code: summary.currency_code,
      currency_symbol: summary.currency_symbol,
      tax_label: summary.tax_note,
    };
  }
  const fallbackDomain = overrides?.myshopify_domain?.trim() || `${normalizedId}.myshopify.com`;
  return {
    tenant_id: overrides?.tenant_id?.trim() || "tnt_momcozy",
    brand_id: overrides?.brand_id?.trim() || "brd_momcozy",
    store_id: normalizedId,
    myshopify_domain: fallbackDomain,
    display_name: `${normalizedId} (${fallbackDomain})`,
    currency_code: "USD",
    currency_symbol: "$",
    tax_label: "标准税率口径",
  };
}

export const STORE_EU_LOCALIZATION_ITEMS: LocalizationCheckItem[] = [
  {
    sku: "SKU-EU-S12P",
    product_name: "Momcozy S12 Pro",
    price_display: "€139.00",
    target_market: "DE",
    market_label: "德国 · DE",
    compliance_status: "NEEDS_INFO",
    status_label: "需补全",
    issue_note: "详情页缺少德语常见问题与电源欧标插头说明",
    action_label: "生成德语草稿",
  },
  {
    sku: "SKU-EU-WM02",
    product_name: "便携温奶器",
    price_display: "€59.90",
    target_market: "FR",
    market_label: "法国 · FR",
    compliance_status: "BLOCKED",
    status_label: "禁止上架",
    issue_note: "缺少欧盟 CE 电气安全资质编号与 220V 标注",
    action_label: "补充资质",
  },
  {
    sku: "SKU-EU-B12",
    product_name: "产后哺乳礼盒",
    price_display: "€189.00",
    target_market: "EU",
    market_label: "全欧洲",
    compliance_status: "READY",
    status_label: "可上架",
    issue_note: "VAT 含税价、德法双语与尺码单位换算全通过",
    action_label: "查看详情",
  },
  {
    sku: "SKU-EU-M05",
    product_name: "M5 轻音吸奶器",
    price_display: "€169.00",
    target_market: "IT",
    market_label: "意大利 · IT",
    compliance_status: "NEEDS_INFO",
    status_label: "需补全",
    issue_note: "意大利语洗护注意事项待核对欧盟材质编号",
    action_label: "生成意语草稿",
  },
  {
    sku: "SKU-EU-P07",
    product_name: "U 型孕妇护腰枕",
    price_display: "€54.90",
    target_market: "ES",
    market_label: "西班牙 · ES",
    compliance_status: "READY",
    status_label: "可上架",
    issue_note: "西班牙含税价、面料说明与 CE 豁免核对通过",
    action_label: "查看详情",
  },
];

export function formatMoney(amount: number, symbol: string): string {
  const rounded = Math.round(amount);
  const abs = Math.abs(rounded).toLocaleString("en-US");
  return rounded < 0 ? `-${symbol}${abs}` : `${symbol}${abs}`;
}

export function buildFinanceWaterfall(
  period: FinancePeriod,
  symbol: string,
  scaleFactor: number,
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
  const mult = period === "today" ? 1 : period === "7d" ? 6.8 : 28.4;
  const periodLabel = period === "today" ? "今日" : period === "7d" ? "近 7 天" : "本月";

  const rev = Math.round(184920 * mult * scaleFactor);
  const cm1Ratio = period === "today" ? 64.2 : period === "7d" ? 63.8 : 64.5;
  const cm2Ratio = period === "today" ? 45.8 : period === "7d" ? 45.4 : 46.1;
  const cm3Ratio = period === "today" ? 28.4 : period === "7d" ? 28.1 : 28.6;

  const cm1 = Math.round((rev * cm1Ratio) / 100);
  const cm2 = Math.round((rev * cm2Ratio) / 100);
  const cm3 = Math.round((rev * cm3Ratio) / 100);
  const aboveFloor = cm3Ratio >= 28.0;

  const shopifyPay = Math.round(142600 * mult * scaleFactor);
  const paypalCaptured = Math.round(36840 * mult * scaleFactor);
  const diffAmount = Math.round(320 * (period === "today" ? 1 : period === "7d" ? 2 : 4) * (scaleFactor >= 0.7 ? 1 : 0.6));
  const paypalSettled = paypalCaptured - diffAmount;
  const bnpl = Math.max(0, rev - shopifyPay - paypalCaptured);

  const d1 = Math.round(diffAmount * 0.5625);
  const d2 = diffAmount - d1;

  return {
    periodLabel,
    aboveFloor,
    floorBadge: aboveFloor ? "高于 28% 红线" : "低于 28% 红线",
    rows: [
      {
        step_key: "rev",
        label: `1. ${periodLabel}净销售额`,
        amount_display: formatMoney(rev, symbol),
        ratio_label: "(100%)",
        note: "已扣除订单折扣、退货与税费调整",
      },
      {
        step_key: "cm1",
        label: "2. 减去商品成本 → 货品毛利",
        amount_display: formatMoney(cm1, symbol),
        ratio_label: `(${cm1Ratio.toFixed(1)}%)`,
        note: "扣除货品采购成本与赠品实耗",
      },
      {
        step_key: "cm2",
        label: "3. 减去物流、包装与支付手续费 → 履约后毛利",
        amount_display: formatMoney(cm2, symbol),
        ratio_label: `(${cm2Ratio.toFixed(1)}%)`,
        note: "含头程、尾程快递、耗材包材与通道费率",
      },
      {
        step_key: "cm3",
        label: "4. 减去 Meta / Google / TikTok 广告实耗 → 广告后真实净利",
        amount_display: formatMoney(cm3, symbol),
        ratio_label: `(${cm3Ratio.toFixed(1)}%)`,
        note: "扣除全渠道广告投放与促销活动分摊",
        is_floor_row: true,
      },
    ],
    channels: [
      {
        channel_id: "ch_shopify_payments",
        channel_name: "Shopify Payments",
        sub_label: "主通道 · 自动T+2结算",
        orders_captured_display: formatMoney(shopifyPay, symbol),
        bank_settled_display: formatMoney(shopifyPay, symbol),
        variance_display: `${symbol}0`,
        status: "MATCHED",
        status_label: "完全一致",
      },
      {
        channel_id: "ch_paypal",
        channel_name: "PayPal 通道",
        sub_label: "2 笔退款在途延迟",
        orders_captured_display: formatMoney(paypalCaptured, symbol),
        bank_settled_display: formatMoney(paypalSettled, symbol),
        variance_display: `-${symbol}${diffAmount.toLocaleString("en-US")}`,
        status: "TIMING_DIFF",
        status_label: `差额 -${symbol}${diffAmount.toLocaleString("en-US")}`,
      },
      {
        channel_id: "ch_local_bnpl",
        channel_name: "分期与本地支付",
        sub_label: "Klarna / Shop Pay 分期",
        orders_captured_display: formatMoney(bnpl, symbol),
        bank_settled_display: formatMoney(bnpl, symbol),
        variance_display: `${symbol}0`,
        status: "MATCHED",
        status_label: "完全一致",
      },
    ],
    discrepancies: [
      {
        order_id: "#MC-98104",
        channel_name: "PayPal 通道",
        refund_amount_display: `-${symbol}${d1.toLocaleString("en-US")}`,
        reason: "买家退回吸嘴尺码差价退款已发起，银行清算中",
        expected_settle_label: "预计 1–2 个工作日入账",
      },
      {
        order_id: "#MC-98119",
        channel_name: "PayPal 通道",
        refund_amount_display: `-${symbol}${d2.toLocaleString("en-US")}`,
        reason: "售后换货部分退款在途时间差，无不明扣费",
        expected_settle_label: "预计 2 个工作日入账",
      },
    ],
    summaryText: "共 3 个收款通道，仅 PayPal 存在 2 笔退款时间差",
    promoChecks: [
      {
        rule_id: "PRM-01",
        name: "S12 Pro 满减 + 0 元赠品配件包",
        combined_discount_label: "折后 10% + 赠品随单",
        estimated_profit_pct: "29.4%",
        status: "SAFE",
        status_label: "安全放行",
        note: "实付金额大于 0，扣除赠品成本后净利仍高于 28%",
      },
      {
        rule_id: "PRM-02",
        name: "V1 Pro 大促折扣 + 红人码叠加",
        combined_discount_label: "叠券最高 18%",
        estimated_profit_pct: "27.6%",
        status: "BLOCKED",
        status_label: "已拦截叠券",
        note: "触发利润底线保护，已推送「收紧至单层 12%」至待我确认",
      },
    ],
  };
}

export function createSeedRoutines(): RoutineItem[] {
  return [
    // REALTIME (4)
    { routine_id: "RT-01", tier: "REALTIME", tier_label: "实时预警", title: "毛利跌破底线预警", trigger_desc: "商品改价时实时检查", action_desc: "低于 28% 自动拦截", enabled: true, last_run_label: "2 分钟前", last_result_label: "已拦截 1 笔叠券" },
    { routine_id: "RT-02", tier: "REALTIME", tier_label: "实时预警", title: "异常大单与欺诈订单识别", trigger_desc: "新订单生成时", action_desc: "高风险单自动打标挂起", enabled: true, last_run_label: "5 分钟前", last_result_label: "挂起 3 笔高危单" },
    { routine_id: "RT-03", tier: "REALTIME", tier_label: "实时预警", title: "爆款断货广告止损", trigger_desc: "库存低于 3 天销量时", action_desc: "自动起草暂停广告申请", enabled: true, last_run_label: "11 分钟前", last_result_label: "正常" },
    { routine_id: "RT-04", tier: "REALTIME", tier_label: "实时预警", title: "线上店铺主题异常变动", trigger_desc: "主题代码被修改时", action_desc: "立即发飞书告警", enabled: true, last_run_label: "实时监听", last_result_label: "零异常变动" },

    // DAILY (9)
    { routine_id: "DL-01", tier: "DAILY", tier_label: "每日巡检", title: "全店商品翻页健康体检", trigger_desc: "每日 08:00 自动运行", action_desc: "校验价格、库存与违禁词", enabled: true, last_run_label: "今天 08:00", last_result_label: "1,284 个商品正常" },
    { routine_id: "DL-02", tier: "DAILY", tier_label: "每日巡检", title: "双支付通道回款对账", trigger_desc: "每日 09:30 自动运行", action_desc: "比对实收与银行结算差额", enabled: true, last_run_label: "今天 09:30", last_result_label: "仅 2 笔在途退款" },
    { routine_id: "DL-03", tier: "DAILY", tier_label: "每日巡检", title: "低效广告组真实净利排查", trigger_desc: "每日 09:00 自动运行", action_desc: "识别亏损词组并草拟暂停", enabled: true, last_run_label: "今天 09:00", last_result_label: "发现 2 组需调整" },
    { routine_id: "DL-04", tier: "DAILY", tier_label: "每日巡检", title: "海外仓超 48 小时未揽收催办", trigger_desc: "每 2 小时滚动扫描", action_desc: "汇总超时包裹并生成催办", enabled: true, last_run_label: "今天 14:00", last_result_label: "11 笔超时待催办" },
    { routine_id: "DL-05", tier: "DAILY", tier_label: "每日巡检", title: "赠品与白名单到期预警", trigger_desc: "每日 10:00 自动运行", action_desc: "临期 15 天自动提醒续审", enabled: true, last_run_label: "今天 10:00", last_result_label: "1 条剩 9 天临期" },
    { routine_id: "DL-06", tier: "DAILY", tier_label: "每日巡检", title: "结账与加购链路模拟巡检", trigger_desc: "每日 07:30 自动运行", action_desc: "双尺码分两行与赠品校验", enabled: true, last_run_label: "今天 07:30", last_result_label: "全部通过" },
    { routine_id: "DL-07", tier: "DAILY", tier_label: "每日巡检", title: "失效链接与跳转状态核对", trigger_desc: "每日 11:00 自动运行", action_desc: "自动清理或补齐 301 跳转", enabled: true, last_run_label: "今天 11:00", last_result_label: "清理 14 条失效链接" },
    { routine_id: "DL-08", tier: "DAILY", tier_label: "每日巡检", title: "买家新差评主题归类", trigger_desc: "每日 12:30 自动运行", action_desc: "聚拢高频抱怨点供改稿", enabled: true, last_run_label: "今天 12:30", last_result_label: "新增 2 组改稿建议" },
    { routine_id: "DL-09", tier: "DAILY", tier_label: "每日巡检", title: "数据接口配额余量检查", trigger_desc: "每日 14:00 自动运行", action_desc: "余量低于 40% 自动限流", enabled: true, last_run_label: "今天 14:00", last_result_label: "剩余 86% · 充裕" },

    // WEEKLY (7)
    { routine_id: "WK-01", tier: "WEEKLY", tier_label: "每周复盘", title: "10 家核心竞品搜索曝光周报", trigger_desc: "每周一 09:00", action_desc: "对比引用占比与问答完整度", enabled: true, last_run_label: "本周一 09:00", last_result_label: "Momcozy 第 2 名" },
    { routine_id: "WK-02", tier: "WEEKLY", tier_label: "每周复盘", title: "重复颜色与尺码写法扫描", trigger_desc: "每周二 10:00", action_desc: "识别可归并属性并预览", enabled: true, last_run_label: "本周二 10:00", last_result_label: "18 组待合并" },
    { routine_id: "WK-03", tier: "WEEKLY", tier_label: "每周复盘", title: "手机端主图与加载速度体检", trigger_desc: "每周三 09:30", action_desc: "检查首屏速度与图片清晰度", enabled: true, last_run_label: "本周三 09:30", last_result_label: "1 项主图待补拍" },
    { routine_id: "WK-04", tier: "WEEKLY", tier_label: "每周复盘", title: "退货原因三分归因周汇总", trigger_desc: "每周四 14:00", action_desc: "分流改稿、质检与风控", enabled: true, last_run_label: "上周四 14:00", last_result_label: "误解类占 38%" },
    { routine_id: "WK-05", tier: "WEEKLY", tier_label: "每周复盘", title: "母婴耗材复购与订阅流失排查", trigger_desc: "每周五 10:00", action_desc: "圈选 30–60 天换新期人群", enabled: true, last_run_label: "上周五 10:00", last_result_label: "1,480 人待触达" },
    { routine_id: "WK-06", tier: "WEEKLY", tier_label: "每周复盘", title: "滞销超 90 天库存清仓测算", trigger_desc: "每周五 15:00", action_desc: "按保本底价测算清仓方案", enabled: true, last_run_label: "上周五 15:00", last_result_label: "6 个滞销商品" },
    { routine_id: "WK-07", tier: "WEEKLY", tier_label: "每周复盘", title: "14 天返工率与修好账目周核", trigger_desc: "每周日 20:00", action_desc: "确保不把去重计作修好功劳", enabled: true, last_run_label: "上周日 20:00", last_result_label: "返工率 0.8% 达标" },

    // MONTHLY (4)
    { routine_id: "MQ-01", tier: "MONTHLY", tier_label: "月度核对", title: "月度利润分层与税费口径核对", trigger_desc: "每月 1 日 09:00", action_desc: "复核美欧英加四站成本与税率", enabled: true, last_run_label: "本月 1 日", last_result_label: "核对无误" },
    { routine_id: "MQ-02", tier: "MONTHLY", tier_label: "月度核对", title: "母婴安全与认证有效期复审", trigger_desc: "每月 5 日 10:00", action_desc: "核查 FDA / CE / 材质证明期限", enabled: true, last_run_label: "本月 5 日", last_result_label: "全站有效" },
    { routine_id: "MQ-03", tier: "MONTHLY", tier_label: "月度核对", title: "插件性能与店铺安全大体检", trigger_desc: "每月 15 日 10:00", action_desc: "清理冗余脚本与失效权限", enabled: true, last_run_label: "本月 15 日", last_result_label: "仅 4 个精选插件" },
    { routine_id: "MQ-04", tier: "MONTHLY", tier_label: "月度核对", title: "合规词库与经验依据季度校准", trigger_desc: "每月 25 日 10:00", action_desc: "刷新 265 条法规与本店实测", enabled: true, last_run_label: "本月 25 日", last_result_label: "已更新 v2.6" },
  ];
}

export function createSeedPostLaunchItems(): PostLaunchTrackItem[] {
  return [
    { track_id: "TRK-01", title: "S12 Pro 详情页防漏奶改稿", sku_code: "SKU-MC-S12P", day_label: "第 6 天（剩 21 小时结案）", metric_summary: "转化率 +1.8%（已达标）", status: "TARGET_MET", status_label: "已达标", due_now: true },
    { track_id: "TRK-02", title: "德国站商品常见问题补全", sku_code: "SKU-EU-S12P", day_label: "第 2 天（剩 6 小时复查）", metric_summary: "页面零报错，等待复查", status: "WAITING_REVIEW", status_label: "等待复查", due_now: true },
    { track_id: "TRK-03", title: "断货款 SKU-MC-089 暂停广告", sku_code: "SKU-MC-089", day_label: "第 7 天（已结案）", metric_summary: "实测省下广告费 $2,140", status: "VERIFIED_DONE", status_label: "已完成复查", due_now: false },
    { track_id: "TRK-04", title: "CozyFit 裸色色号合并上线", sku_code: "SKU-MC-B12", day_label: "第 4 天（剩 3 天结案）", metric_summary: "筛选点击率 +6.2%，零报错", status: "WAITING_REVIEW", status_label: "等待复查", due_now: false },
    { track_id: "TRK-05", title: "M5 吸奶器敏感功效词替换", sku_code: "SKU-MC-M5D", day_label: "第 5 天（剩 2 天结案）", metric_summary: "平台审核零警告，转化持平", status: "TARGET_MET", status_label: "已达标", due_now: true },
    { track_id: "TRK-06", title: "手机端首屏主图自适应升级", sku_code: "THEME-US-PROD", day_label: "第 3 天（剩 4 天结案）", metric_summary: "首屏加载提速 0.38 秒", status: "WAITING_REVIEW", status_label: "等待复查", due_now: false },
    { track_id: "TRK-07", title: "温奶器 °C/°F 操作提示置顶", sku_code: "SKU-MC-W03", day_label: "第 7 天（已结案）", metric_summary: "咨询单量下降 18.4%", status: "VERIFIED_DONE", status_label: "已完成复查", due_now: false },
  ];
}

export function createSeedFulfillmentItems(symbol: string): AbnormalOrderItem[] {
  return [
    {
      object_id: "#MC-98421",
      object_kind: "ORDER",
      title: `订单 #MC-98421 (${symbol}1,280)`,
      subtitle: "高危拦截待复核",
      risk_type_label: "高危欺诈",
      risk_tone: "HIGH",
      situation_summary: "收货地址与发卡地不符 · 同设备 4 次尝试",
      suggestion: "挂起人工核实",
      action_label: "核验并放行",
      handled_status: null,
    },
    {
      object_id: "US-WEST-3PL",
      object_kind: "WAREHOUSE_SLA",
      title: "美西仓 · 11 笔包裹",
      subtitle: "超过 48 小时未揽收",
      risk_type_label: "履约超时",
      risk_tone: "WARN",
      situation_summary: "已打单 54 小时未见承运商揽收扫描",
      suggestion: "发送催办工单",
      action_label: "一键催办",
      handled_status: null,
    },
    {
      object_id: "SKU-MC-W03",
      object_kind: "CLEARANCE_SKU",
      title: "旧款温奶袋 (SKU-MC-W03)",
      subtitle: "库存 640 件 · 库龄 112 天",
      risk_type_label: "滞销清仓",
      risk_tone: "INFO",
      situation_summary: "动销极慢，资金占用偏高",
      suggestion: "降价 25% 捆绑清仓（保本无亏）",
      action_label: "送审清仓",
      handled_status: null,
      sku: "SKU-MC-W03",
    },
    {
      object_id: "MC-98455",
      object_kind: "ORDER",
      title: `订单 #MC-98455 (${symbol}760)`,
      subtitle: "重复大额下单",
      risk_type_label: "高危欺诈",
      risk_tone: "HIGH",
      situation_summary: "同邮箱 10 分钟内连续下单 3 笔，账单邮编不匹配",
      suggestion: "挂起人工核实",
      action_label: "核验并放行",
      handled_status: null,
    },
    {
      object_id: "MC-98462",
      object_kind: "ORDER",
      title: `订单 #MC-98462 (${symbol}600)`,
      subtitle: "疑似黄牛囤货单",
      risk_type_label: "异常大单",
      risk_tone: "WARN",
      situation_summary: "单笔购买 12 套同型号配件，建议核验地址",
      suggestion: "挂起人工核实",
      action_label: "核验并放行",
      handled_status: null,
    },
  ];
}

export function createSeedReturnBuckets(): ReturnLoopBucket[] {
  return [
    {
      category_key: "buyer_expectation",
      title: "1. 买家预期误解",
      share_label: "38% · 49 单",
      order_count: 49,
      sample_reason: "典型原因：吸奶器口径选错 / 鸭嘴阀安装漏奶",
      action_label: "转详情页改稿",
      routed_status: null,
    },
    {
      category_key: "quality_defect",
      title: "2. 产品质量缺陷",
      share_label: "24% · 31 单",
      order_count: 31,
      sample_reason: "典型原因：某批次充电口松动",
      action_label: "推送供应链核查",
      routed_status: null,
    },
    {
      category_key: "suspected_abuse",
      title: "3. 疑似恶意退货",
      share_label: "9% · 12 单",
      order_count: 12,
      sample_reason: "典型原因：高频空包/掉包退回",
      action_label: "加入风控名单",
      routed_status: null,
    },
  ];
}

export function createSeedRetentionCohorts(symbol: string): RetentionCohortItem[] {
  return [
    {
      cohort_id: "COH-40D",
      title: "已购主机满 40 天宝妈",
      size_label: "1,480 人",
      stage_label: "鸭嘴阀/硅胶膜换新期",
      opportunity_summary: `预估可召回 ${symbol}26,600`,
      action_label: "发起换新提醒",
      action_type: "consumable_recall",
      estimated_revenue_usd: 26600,
      pending_proposal_id: null,
    },
    {
      cohort_id: "COH-VIP",
      title: "孕晚期 → 产后 0–3 月 VIP",
      size_label: "890 人",
      stage_label: "跨品类推荐哺乳文胸与储奶袋",
      opportunity_summary: `预估可增收 ${symbol}31,200`,
      action_label: "生成专属组合",
      action_type: "postpartum_bundle",
      estimated_revenue_usd: 31200,
      pending_proposal_id: null,
    },
    {
      cohort_id: "COH-SKIP",
      title: "订阅临近流失会员",
      size_label: "215 人",
      stage_label: "连续跳过 2 期配送",
      opportunity_summary: "提供跳过/换口径保留方案",
      action_label: "发起挽留流",
      action_type: "skip_winback",
      estimated_revenue_usd: 9400,
      pending_proposal_id: null,
    },
  ];
}

export function createSeedRetentionFlows(symbol: string): RetentionFlowItem[] {
  return [
    {
      flow_id: "FLW-CART",
      title: "弃购挽回流（邮件 + 短信）",
      status_label: "运行良好",
      status_tone: "GOOD",
      metrics_summary: `挽回率 14.2% · 本月增收 ${symbol}18,400`,
      hint_text: "加购 2 小时与 24 小时温和提醒，未叠加过度折扣。",
      pending_proposal_id: null,
    },
    {
      flow_id: "FLW-GUIDE",
      title: "首购开机指导流（防漏奶教程）",
      status_label: "运行良好",
      status_tone: "GOOD",
      metrics_summary: "打开率 62.8% · 退货率降低 2.1%",
      hint_text: "收货当日推送 15 秒安装短视频与口径对照表。",
      pending_proposal_id: null,
    },
    {
      flow_id: "FLW-UPSELL",
      title: "购物车配件增销（推荐 24mm 备用阀）",
      status_label: "可优化",
      status_tone: "OPTIMIZE",
      metrics_summary: "加购率 24.5% · 提示：可新增 27mm 适配推荐",
      hint_text: "当前仅推荐 24mm 配件，补充 27mm 自动匹配后可进一步提高客单价。",
      action_label: "优化推荐规则",
      pending_proposal_id: null,
    },
  ];
}

export function createSeedExceptions(): WhitelistExceptionItem[] {
  return [
    {
      exception_id: "EXC-001",
      scope_label: "所有赠品 · 美国站",
      field_rule: "允许售价为 $0",
      expires_at: "2027-01-31",
      expires_display: "2027-01-31（剩 32 天）",
      is_expiring_soon: false,
      note: "仅免检 0 元定价，断货与违禁词照常报警",
    },
    {
      exception_id: "EXC-002",
      scope_label: "产后护理礼盒 · 美国站",
      field_rule: "暂免重量校对",
      expires_at: "2027-01-08",
      expires_display: "2027-01-08（剩 9 天 · 临期）",
      is_expiring_soon: true,
      note: "礼盒换包材期间临时放行",
    },
    {
      exception_id: "EXC-003",
      scope_label: "德国市场商品 · 欧洲站",
      field_rule: "允许德英双语图说",
      expires_at: "2027-02-15",
      expires_display: "2027-02-15（剩 47 天）",
      is_expiring_soon: false,
      note: "德语本地化过渡期",
    },
    {
      exception_id: "EXC-004",
      scope_label: "英国站储奶袋 · 英国站",
      field_rule: "允许旧版外盒清尾",
      expires_at: "2027-01-20",
      expires_display: "2027-01-20（剩 21 天）",
      is_expiring_soon: false,
      note: "仅针对旧包装库存批次，售完自动关闭",
    },
  ];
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

export const SEED_SOP_LIBRARY: SopLibraryItem[] = [
  // 14 个核心阶段节点（00..10, 90..92）
  { sop_id: "SOP-00", code: "00", group_key: "setup", group_label: "建站与上架 (00–04)", title: "00 · 品牌定位与选品利润底线 SOP", bound_summary: "绑定开站向导第 1 步 · 净利底线 28%", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-01", code: "01", group_key: "setup", group_label: "建站与上架 (00–04)", title: "01 · 新品多市场合规建档 SOP", bound_summary: "已绑定 FDA/CE 商品体检准入校验 · 近 30 天执行 42 次", action_label: "启动流程", kind: "NODE" },
  { sop_id: "SOP-02", code: "02", group_key: "setup", group_label: "建站与上架 (00–04)", title: "02 · 主题速度、插件与安全页配置 SOP", bound_summary: "绑定开站向导第 2 步 · 插件上限 6 个", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-03", code: "03", group_key: "setup", group_label: "建站与上架 (00–04)", title: "03 · 支付通道、运费与多国税率对齐 SOP", bound_summary: "已绑定每日 09:30 回款对账", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-04", code: "04", group_key: "setup", group_label: "建站与上架 (00–04)", title: "04 · 重复属性合并与标准类目映射 SOP", bound_summary: "支持一键预览与撤销", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-05", code: "05", group_key: "growth", group_label: "转化与广告 (05–08)", title: "05 · 详情页结构与首屏转换优化 SOP", bound_summary: "已绑定手机端 LCP 巡检", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-06", code: "06", group_key: "growth", group_label: "转化与广告 (05–08)", title: "06 · 广告真实毛利止损与放量 SOP", bound_summary: "已绑定每日 09:00 自动巡检", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-07", code: "07", group_key: "growth", group_label: "转化与广告 (05–08)", title: "07 · 搜索露出与竞品问答对比 SOP", bound_summary: "每周一自动刷新 10 家竞品对比", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-08", code: "08", group_key: "growth", group_label: "转化与广告 (05–08)", title: "08 · 母婴耗材周期订阅与邮件挽留 SOP", bound_summary: "覆盖 3 组高价值复购人群", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-09", code: "09", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "09 · 订单风控、海外仓催办与清仓 SOP", bound_summary: "每 30 分钟自动扫描异常单", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-10", code: "10", group_key: "review", group_label: "复盘与闭环 (09–10 · A–M)", title: "10 · 差评回流改详情页闭环 SOP", bound_summary: "已绑定 7 天上线后自动复查", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-90", code: "90", group_key: "emergency", group_label: "应急与安全 (90–92)", title: "90 · 多店铺隔离与权限最小化 SOP", bound_summary: "强制开启 · 四站数据互不串店", action_label: "查看规则", kind: "NODE" },
  { sop_id: "SOP-91", code: "91", group_key: "emergency", group_label: "应急与安全 (90–92)", title: "91 · 大促前全链路结账压测与回滚 SOP", bound_summary: "上线前强制运行 · 保障大促零故障", action_label: "试跑一次", kind: "NODE" },
  { sop_id: "SOP-92", code: "92", group_key: "emergency", group_label: "应急与安全 (90–92)", title: "92 · 高危欺诈单与异常改价熔断 SOP", bound_summary: "实时预警已启用 · 联动 FDA/CE 合规红线熔断", action_label: "查看规则", kind: "NODE" },
  // A–M 13 条执行闭环模板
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

export const SEED_COMPLIANCE_RULES: ComplianceRuleItem[] = [
  {
    rule_id: "CMP-01",
    source_type: "PLATFORM",
    source_label: "平台法规",
    badge_label: "强制拦截",
    title: "美国 FDA / 欧盟 CE 吸奶器医疗宣称禁用词表（v2.6）",
    summary: "覆盖 84 组母婴高频违规词，自动拦截含医疗疗效暗示的文案",
    group_key: "setup",
  },
  {
    rule_id: "CMP-02",
    source_type: "EMPIRICAL",
    source_label: "本店实测",
    badge_label: "已验证有效",
    title: "S12 Pro 首屏增加 24mm 测量图降低退货 2.9% 复盘",
    summary: "实测 14 天样本 1,840 单，已设为吸奶器品类上架默认参考",
    group_key: "growth",
  },
  {
    rule_id: "CMP-03",
    source_type: "PLATFORM",
    source_label: "平台法规",
    badge_label: "强制拦截",
    title: "欧盟 VAT / IOSS 含税价与 CE 220V 电器标注规范",
    summary: "欧洲站涉及电源电器商品上架前必须绑定 CE 编号与欧标插头说明",
    group_key: "setup",
  },
  {
    rule_id: "CMP-04",
    source_type: "PLATFORM",
    source_label: "平台法规",
    badge_label: "强制拦截",
    title: "加拿大英法双语包装与母婴安全提示规定",
    summary: "加拿大站核心商品须同时具备英语与法语使用及安全声明",
    group_key: "setup",
  },
  {
    rule_id: "CMP-05",
    source_type: "EMPIRICAL",
    source_label: "本店实测",
    badge_label: "已验证有效",
    title: "V1 Pro 大促关闭叠券后真实净利恢复至 28.9%",
    summary: "基于 214 笔订单对比测算，推荐单层最高 12% 优惠封顶",
    group_key: "growth",
  },
  {
    rule_id: "CMP-06",
    source_type: "EMPIRICAL",
    source_label: "本店实测",
    badge_label: "已验证有效",
    title: "上线后 7 天返工率与真实修好账目核对规范",
    summary: "仅达标结案计入修好功劳，重复剔除单独统计避免虚高",
    group_key: "review",
  },
  {
    rule_id: "CMP-07",
    source_type: "PLATFORM",
    source_label: "平台法规",
    badge_label: "强制拦截",
    title: "高危操作禁止 AI 自动删除商品、退款或变更收款",
    summary: "所有涉及资金与线上数据删除动作必须经负责人人工确认",
    group_key: "emergency",
  },
];

export function createSeedLaunchpadChecklist(storeName: string, isCanada: boolean): LaunchpadChecklistItem[] {
  return [
    {
      item_id: "LP-01",
      title: "首批 18 个核心商品规格参数溯源齐全",
      detail: "尺寸、材质、电压与包装清单均已核对，无缺失、零编造",
      status: "PASS",
      status_label: "已通过",
    },
    {
      item_id: "LP-02",
      title: isCanada ? "加拿大英法双语包装与母婴安全声明核验" : `${storeName}本地语言与母婴安全声明核验`,
      detail: isCanada ? "已自动生成英法双语详情与加拿大母婴用品安全提示" : "已自动生成本地语言详情与安全提示",
      status: "PASS",
      status_label: "已通过",
    },
    {
      item_id: "LP-03",
      title: "主图与 15 秒短视频素材已就绪 16 / 18 个",
      detail: "2 个替换配件缺少竖版 9:16 短视频，建议补齐后同步上线",
      status: "ATTENTION",
      status_label: "建议补齐",
      action_label: "去素材工厂补齐",
    },
    {
      item_id: "LP-04",
      title: "Google / Meta 商品目录预检发现 1 个类目待映射",
      detail: isCanada ? "“便携温奶器”需绑定加拿大站母婴喂养标准类目编号" : "“便携温奶器”需绑定目标市场母婴喂养标准类目编号",
      status: "ATTENTION",
      status_label: "待映射",
      action_label: "一键自动匹配",
    },
  ];
}

export function createSeedLaunchpadSafety(currencyLabel: string): LaunchpadSafetyItem[] {
  return [
    {
      item_id: "SF-01",
      title: "1. 主题速度与代码安全",
      status_label: "已通过",
      detail: "首屏 1.6 秒 · 仅安装 4 个精选必要插件（零性能拖累）",
    },
    {
      item_id: "SF-02",
      title: "2. 政策与合规页面",
      status_label: "已通过",
      detail: "隐私条款 / 30 天退换货 / 保修页已按当地法规生成",
    },
    {
      item_id: "SF-03",
      title: "3. 收款、物流与税率",
      status_label: "已通过",
      detail: `Shopify Payments + PayPal + ${currencyLabel} 含税口径已连通`,
    },
  ];
}
