import type {
  SkuPricingRole,
  StrategyMediaPriceBand,
  StrategyMediaPricingRow,
  StrategyMediaValleyAnalysis,
} from "@/lib/types";
import { normalizeStoreId } from "./wave4SeedData";

export const STRATEGY_CM3_FLOOR_PCT = 28.0;
export const DEFAULT_HERO_SKU = "SKU-MC-M10";
export const DEFAULT_HERO_NAME = "M10 静音无痛吸奶器";
export const DEFAULT_HERO_ENTITY_GID = "gid://shopify/Product/8842091010";
export const DEFAULT_HERO_SELLING_POINT = "42dB 图书馆级轻音 · 微震贴合零拉扯吸乳";

export interface ExactDecimal { readonly num: bigint; readonly den: bigint; }

export interface StrategyCurrencySpec {
  currency_code: "USD" | "EUR" | "GBP" | "CAD";
  currency_symbol: "$" | "€" | "£" | "CA$";
  fx_rate: ExactDecimal;
}

export interface StrategyPricingComputation {
  rows: StrategyMediaPricingRow[];
  main_breakeven: number;
  main_breakeven_display: string;
  main_target: number;
  main_target_display: string;
  cm3_floor_pct: number;
}

export interface StrategyValleyComputation {
  valley_analysis: StrategyMediaValleyAnalysis;
  opportunity_band_competitor_count: number;
  opportunity_band_share_pct_text: string;
  hhi_index_text: string;
}

const ZERO: ExactDecimal = { num: 0n, den: 1n };
const ONE: ExactDecimal = { num: 1n, den: 1n };
const TWO: ExactDecimal = { num: 2n, den: 1n };
const TEN: ExactDecimal = { num: 10n, den: 1n };
const HUNDRED: ExactDecimal = { num: 100n, den: 1n };
const CENT: ExactDecimal = { num: 1n, den: 100n };
const CHARM_99: ExactDecimal = { num: 99n, den: 100n };
const NET_FACTOR: ExactDecimal = { num: 9n, den: 10n }; // 1 - (0.029 + 0.071)
const CM3_FLOOR_DEC: ExactDecimal = { num: 28n, den: 1n };

const BASE_BAND_EDGES = ["59", "89", "119", "149", "179", "209"] as const;
const BASE_COMPETITOR_PRICES = [
  "69", "75", "79", "82", "85", "88", "95", "99", "105", "109",
  "112", "115", "129", "155", "159", "165", "169", "179", "189", "199",
] as const;

const absBig = (v: bigint): bigint => (v < 0n ? -v : v);

function gcdBig(a: bigint, b: bigint): bigint {
  let x = absBig(a);
  let y = absBig(b);
  while (y !== 0n) {
    const t = x % y;
    x = y;
    y = t;
  }
  return x === 0n ? 1n : x;
}

function makeDec(num: bigint, den: bigint): ExactDecimal {
  if (den === 0n) throw new RangeError("Division by zero");
  if (num === 0n) return ZERO;
  const sNum = den < 0n ? -num : num;
  const pDen = den < 0n ? -den : den;
  const g = gcdBig(sNum, pDen);
  return { num: sNum / g, den: pDen / g };
}

export function dec(input: string | number | bigint): ExactDecimal {
  if (typeof input === "bigint") return { num: input, den: 1n };
  const raw = typeof input === "number" ? (Number.isFinite(input) ? String(input) : "0") : input.trim();
  const m = /^([+-]?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(raw);
  if (!m) throw new RangeError(`Invalid decimal value: ${raw}`);
  const sign = m[1] === "-" ? -1n : 1n;
  const frac = m[3] ?? "";
  const exp = (m[4] ? Number.parseInt(m[4], 10) : 0) - frac.length;
  const digits = BigInt(m[2] + frac);
  return exp >= 0 ? makeDec(sign * digits * 10n ** BigInt(exp), 1n) : makeDec(sign * digits, 10n ** BigInt(-exp));
}

const addDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal => makeDec(a.num * b.den + b.num * a.den, a.den * b.den);
const subDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal => makeDec(a.num * b.den - b.num * a.den, a.den * b.den);
const mulDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal => makeDec(a.num * b.num, a.den * b.den);
const divDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal => makeDec(a.num * b.den, a.den * b.num);
const cmpDec = (a: ExactDecimal, b: ExactDecimal): -1 | 0 | 1 => {
  const lhs = a.num * b.den;
  const rhs = b.num * a.den;
  return lhs < rhs ? -1 : lhs > rhs ? 1 : 0;
};

function quantizeScaledInt(value: ExactDecimal, places: number): bigint {
  const absScaled = absBig(value.num) * 10n ** BigInt(places);
  let q = absScaled / value.den;
  if ((absScaled % value.den) * 2n >= value.den) q += 1n;
  return value.num < 0n ? -q : q;
}

export const quantizeHalfUp = (value: ExactDecimal, places: number): ExactDecimal =>
  makeDec(quantizeScaledInt(value, places), 10n ** BigInt(places));

export function formatDecFixed(value: ExactDecimal, places: number): string {
  const scaled = quantizeScaledInt(value, places);
  const sign = scaled < 0n ? "-" : "";
  const abs = absBig(scaled);
  if (places <= 0) return `${sign}${abs.toString()}`;
  const scale = 10n ** BigInt(places);
  return `${sign}${(abs / scale).toString()}.${(abs % scale).toString().padStart(places, "0")}`;
}

export const decToNumber = (value: ExactDecimal, places: number): number => Number(formatDecFixed(value, places));
export const roundHalfUpNumber = (value: number, places: number): number =>
  Number.isFinite(value) ? decToNumber(dec(value), places) : 0;

const formatPriceNum = (value: ExactDecimal): string =>
  value.num % value.den === 0n ? (value.num / value.den).toString() : formatDecFixed(value, 2);

const scaleMoney = (usdAmount: string, fxRate: ExactDecimal): ExactDecimal =>
  quantizeHalfUp(mulDec(dec(usdAmount), fxRate), 2);

export function resolveStrategyCurrency(storeId: string): StrategyCurrencySpec {
  switch (normalizeStoreId(storeId)) {
    case "str_momcozy_eu": return { currency_code: "EUR", currency_symbol: "€", fx_rate: dec("0.92") };
    case "str_momcozy_uk": return { currency_code: "GBP", currency_symbol: "£", fx_rate: dec("0.79") };
    case "str_momcozy_ca": return { currency_code: "CAD", currency_symbol: "CA$", fx_rate: dec("1.36") };
    default: return { currency_code: "USD", currency_symbol: "$", fx_rate: dec("1.00") };
  }
}

interface RoleSpec {
  role: SkuPricingRole;
  role_label: string;
  sku: string;
  title: string;
  unit_cogs: ExactDecimal;
  fulfillment_cost: ExactDecimal;
  target_price: ExactDecimal;
  coupon_discount_pct: ExactDecimal;
}

export function computeExactStrategyPricingMatrix(
  storeId: string,
  heroSku: string,
  overrideTarget?: number,
  overrideCouponPct?: number,
): StrategyPricingComputation {
  const cur = resolveStrategyCurrency(storeId);
  const sym = cur.currency_symbol;
  const p = (usd: string): ExactDecimal => scaleMoney(usd, cur.fx_rate);
  const mainTarget = overrideTarget !== undefined ? quantizeHalfUp(dec(overrideTarget), 2) : p("139.99");
  const mainCoupon = overrideCouponPct !== undefined ? dec(overrideCouponPct) : dec("15.0");

  const defs: RoleSpec[] = [
    { role: "MAIN", role_label: "主推单品", sku: heroSku, title: "M10 静音无痛吸奶器（单机）", unit_cogs: p("53.86"), fulfillment_cost: p("18.20"), target_price: mainTarget, coupon_discount_pct: mainCoupon },
    { role: "BUNDLE", role_label: "双边套装", sku: `${heroSku}-BND`, title: "M10 双边穿戴套装（含收纳包）", unit_cogs: p("82.50"), fulfillment_cost: p("21.50"), target_price: p("209.99"), coupon_discount_pct: dec("15.0") },
    { role: "GIFT", role_label: "随单赠品", sku: "SKU-MC-G04", title: "24mm 喇叭罩随单礼（#R-042）", unit_cogs: p("6.50"), fulfillment_cost: p("3.20"), target_price: ZERO, coupon_discount_pct: ZERO },
    { role: "ACCESSORY", role_label: "高毛利配件", sku: "SKU-MC-V24", title: "硅胶鸭嘴阀 4 只替换装", unit_cogs: p("7.80"), fulfillment_cost: p("4.20"), target_price: p("29.99"), coupon_discount_pct: dec("10.0") },
  ];

  let mainBreakeven = ZERO;
  let mainTargetOut = ZERO;
  const rows: StrategyMediaPricingRow[] = defs.map((item) => {
    const fixedCost = quantizeHalfUp(addDec(item.unit_cogs, item.fulfillment_cost), 2);
    const couponFactor = subDec(ONE, divDec(item.coupon_discount_pct, HUNDRED));
    const breakeven = cmpDec(couponFactor, ZERO) > 0
      ? quantizeHalfUp(divDec(fixedCost, mulDec(couponFactor, NET_FACTOR)), 2)
      : quantizeHalfUp(divDec(fixedCost, NET_FACTOR), 2);
    const targetRounded = quantizeHalfUp(item.target_price, 2);
    const couponRounded = quantizeHalfUp(item.coupon_discount_pct, 1);
    const afterCoupon = quantizeHalfUp(mulDec(item.target_price, couponFactor), 2);
    const cm3Amount = quantizeHalfUp(subDec(mulDec(afterCoupon, NET_FACTOR), fixedCost), 2);
    if (item.role === "MAIN") {
      mainBreakeven = breakeven;
      mainTargetOut = targetRounded;
    }

    let cm3Pct = ZERO;
    let belowFloor = false;
    let statusLabel = "赠品免检（#R-042）";
    if (item.role !== "GIFT") {
      cm3Pct = cmpDec(afterCoupon, ZERO) > 0
        ? quantizeHalfUp(divDec(mulDec(cm3Amount, HUNDRED), afterCoupon), 1)
        : dec("-100.0");
      belowFloor = cmpDec(item.target_price, breakeven) < 0 || cmpDec(afterCoupon, ZERO) <= 0 || cmpDec(cm3Pct, CM3_FLOOR_DEC) < 0;
      statusLabel = belowFloor ? "低于 28.0% 底线" : "毛利健康";
    }
    const couponLabel = item.role === "GIFT"
      ? "0%（赠品）"
      : cmpDec(couponRounded, ZERO) > 0 ? `${formatDecFixed(couponRounded, 1)}% 券` : "无券";

    return {
      role: item.role,
      role_label: item.role_label,
      sku: item.sku,
      title: item.title,
      cost_and_fulfillment_display: `${sym}${formatDecFixed(fixedCost, 2)}`,
      breakeven_display: `${sym}${formatDecFixed(breakeven, 2)}`,
      target_price_display: `${sym}${formatDecFixed(targetRounded, 2)}`,
      coupon_label: couponLabel,
      after_coupon_price_display: `${sym}${formatDecFixed(afterCoupon, 2)}`,
      net_margin_pct: decToNumber(cm3Pct, 1),
      net_margin_display: item.role === "GIFT" ? "赠品免检" : `${formatDecFixed(cm3Pct, 1)}%`,
      below_floor: belowFloor,
      status_label: statusLabel,
    };
  });

  return {
    rows,
    main_breakeven: decToNumber(mainBreakeven, 2),
    main_breakeven_display: `${sym}${formatDecFixed(mainBreakeven, 2)}`,
    main_target: decToNumber(mainTargetOut, 2),
    main_target_display: `${sym}${formatDecFixed(mainTargetOut, 2)}`,
    cm3_floor_pct: STRATEGY_CM3_FLOOR_PCT,
  };
}

function pickCharmPrice(low: ExactDecimal, high: ExactDecimal, breakeven: ExactDecimal): ExactDecimal {
  const floor = cmpDec(low, breakeven) >= 0 ? low : breakeven;
  if (cmpDec(high, floor) <= 0) return quantizeHalfUp(high, 2);
  const tensQuot = divDec(subDec(high, CENT), TEN);
  const topTen = subDec(mulDec(dec(tensQuot.num / tensQuot.den), TEN), CENT);
  if (cmpDec(floor, topTen) <= 0 && cmpDec(topTen, high) <= 0) return quantizeHalfUp(topTen, 2);
  const mid = divDec(addDec(floor, high), TWO);
  const midCharm = addDec(dec(mid.num / mid.den), CHARM_99);
  return cmpDec(floor, midCharm) <= 0 && cmpDec(midCharm, high) <= 0 ? quantizeHalfUp(midCharm, 2) : quantizeHalfUp(mid, 2);
}

export function computeExactValleyAnalysis(storeId: string): StrategyValleyComputation {
  const cur = resolveStrategyCurrency(storeId);
  const sym = cur.currency_symbol;
  const isUsd = cur.currency_code === "USD";
  const p = (usd: string): ExactDecimal => scaleMoney(usd, cur.fx_rate);

  const edges = isUsd ? BASE_BAND_EDGES.map((e) => dec(e)) : BASE_BAND_EDGES.map((e) => quantizeHalfUp(p(e), 0));
  const bandSpecs = edges.slice(0, -1).map((low, idx) => ({ low, high: edges[idx + 1] }));
  const prices = isUsd ? BASE_COMPETITOR_PRICES.map((v) => dec(v)) : BASE_COMPETITOR_PRICES.map((v) => p(v));
  const breakevenEst = isUsd ? dec("94.20") : p("94.20");

  const counts = new Array<number>(bandSpecs.length).fill(0);
  for (const price of prices) {
    for (let idx = 0; idx < bandSpecs.length; idx += 1) {
      const spec = bandSpecs[idx];
      const inHigh = idx === bandSpecs.length - 1 ? cmpDec(price, spec.high) <= 0 : cmpDec(price, spec.high) < 0;
      if (cmpDec(spec.low, price) <= 0 && inHigh) { counts[idx] += 1; break; }
    }
  }

  const total = prices.length;
  const shares = counts.map((c) => quantizeHalfUp(divDec(mulDec(dec(c), HUNDRED), dec(total)), 1));
  const hhi = quantizeHalfUp(shares.reduce((acc, s) => addDec(acc, mulDec(s, s)), ZERO), 1);

  const strictProf = bandSpecs.map((s, i) => ({ s, i })).filter(({ s }) => cmpDec(s.low, breakevenEst) >= 0).map(({ i }) => i);
  const profIndices = strictProf.length > 0
    ? strictProf
    : bandSpecs.map((s, i) => ({ s, i })).filter(({ s }) => cmpDec(s.high, breakevenEst) > 0).map(({ i }) => i);

  let valleyIdx = profIndices[0] ?? 0;
  for (const idx of profIndices.slice(1)) {
    if (counts[idx] < counts[valleyIdx] || (counts[idx] === counts[valleyIdx] && cmpDec(bandSpecs[idx].low, bandSpecs[valleyIdx].low) < 0)) {
      valleyIdx = idx;
    }
  }
  let topIdx = 0;
  for (let idx = 1; idx < bandSpecs.length; idx += 1) if (counts[idx] > counts[topIdx]) topIdx = idx;

  const profSet = new Set(profIndices);
  const bands: StrategyMediaPriceBand[] = bandSpecs.map((spec, idx) => ({
    band_label: `${sym}${formatPriceNum(spec.low)}–${sym}${formatPriceNum(spec.high)}`,
    min_price: decToNumber(quantizeHalfUp(spec.low, 2), 2),
    max_price: decToNumber(quantizeHalfUp(spec.high, 2), 2),
    competitor_count: counts[idx],
    share_pct: decToNumber(shares[idx], 1),
    is_profitable: profSet.has(idx),
    is_valley: idx === valleyIdx,
  }));

  const valleyBand = bands[valleyIdx];
  const topBand = bands[topIdx];
  const recommended = pickCharmPrice(quantizeHalfUp(bandSpecs[valleyIdx].low, 2), quantizeHalfUp(bandSpecs[valleyIdx].high, 2), breakevenEst);
  const hhiText = formatDecFixed(hhi, 1);
  const topShareText = formatDecFixed(shares[topIdx], 1);
  const valleyShareText = formatDecFixed(shares[valleyIdx], 1);
  const summary =
    `竞品最拥挤价格带为 ${topBand.band_label}（占比 ${topShareText}%，HHI ${hhiText}）；` +
    `${valleyBand.band_label} 高于保本价 ${sym}${formatDecFixed(breakevenEst, 2)} 且仅 ` +
    `${valleyBand.competitor_count} 款竞品（占比 ${valleyShareText}%），建议卡位 ${sym}${formatDecFixed(recommended, 2)}。`;

  return {
    valley_analysis: {
      sample_count: total,
      top_band_share_pct: decToNumber(shares[topIdx], 1),
      hhi_index: decToNumber(hhi, 1),
      opportunity_band_label: valleyBand.band_label,
      opportunity_band_min: valleyBand.min_price,
      opportunity_band_max: valleyBand.max_price,
      recommended_price: decToNumber(recommended, 2),
      bands,
      summary,
    },
    opportunity_band_competitor_count: valleyBand.competitor_count,
    opportunity_band_share_pct_text: valleyShareText,
    hhi_index_text: hhiText,
  };
}
