import type {
  SkuPricingRole,
  StoreIsolationContext,
  StrategyMediaPriceBand,
  StrategyMediaPricingRow,
  StrategyMediaValleyAnalysis,
} from "@/lib/types";
import { resolvePackForContext, type RawBrandPack } from "./packLoader";

export interface ExactDecimal {
  readonly num: bigint;
  readonly den: bigint;
}

export interface StrategyCurrencySpec {
  currency_code: string;
  currency_symbol: string;
  fx_rate: ExactDecimal;
}

export interface StrategyFixtureRoleDef {
  role: SkuPricingRole;
  role_label: string;
  sku: string;
  title: string;
  unit_cogs: string;
  fulfillment_cost: string;
  payment_fee_rate?: string;
  ad_cost_rate?: string;
  target_price: string;
  coupon_discount_pct: string;
}

export interface StrategyFixtureData {
  hero_sku: string;
  product_name: string;
  entity_gid: string;
  core_selling_point: string;
  breakeven_est_usd: string;
  base_band_edges_usd: string[];
  base_competitor_prices_usd: string[];
  gift_exception_ref: string;
  sku_roles: StrategyFixtureRoleDef[];
  main_image_specs: Array<{
    slot: number;
    title: string;
    scene_label: string;
    rgb?: number[];
  }>;
  short_videos: Array<{
    video_id: string;
    title: string;
    aspect_ratio: string;
    segments: Array<{
      phase: string;
      time_range_label: string;
      duration_sec: number;
      visual_note?: string;
      voiceover_script: string;
    }>;
  }>;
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
const DEFAULT_NET_FACTOR: ExactDecimal = { num: 9n, den: 10n };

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
  const raw =
    typeof input === "number"
      ? Number.isFinite(input)
        ? String(input)
        : "0"
      : input.trim();
  const m = /^([+-]?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(raw);
  if (!m) throw new RangeError(`Invalid decimal value: ${raw}`);
  const sign = m[1] === "-" ? -1n : 1n;
  const frac = m[3] ?? "";
  const exp = (m[4] ? Number.parseInt(m[4], 10) : 0) - frac.length;
  const digits = BigInt(m[2] + frac);
  return exp >= 0
    ? makeDec(sign * digits * 10n ** BigInt(exp), 1n)
    : makeDec(sign * digits, 10n ** BigInt(-exp));
}

const addDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal =>
  makeDec(a.num * b.den + b.num * a.den, a.den * b.den);
const subDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal =>
  makeDec(a.num * b.den - b.num * a.den, a.den * b.den);
const mulDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal =>
  makeDec(a.num * b.num, a.den * b.den);
const divDec = (a: ExactDecimal, b: ExactDecimal): ExactDecimal =>
  makeDec(a.num * b.den, a.den * b.num);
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

export const decToNumber = (value: ExactDecimal, places: number): number =>
  Number(formatDecFixed(value, places));

export const roundHalfUpNumber = (value: number, places: number): number =>
  Number.isFinite(value) ? decToNumber(dec(value), places) : 0;

const formatPriceNum = (value: ExactDecimal): string =>
  value.num % value.den === 0n ? (value.num / value.den).toString() : formatDecFixed(value, 2);

const scaleMoney = (usdAmount: string, fxRate: ExactDecimal): ExactDecimal =>
  quantizeHalfUp(mulDec(dec(usdAmount), fxRate), 2);

export function getBrandStrategyFixture(brand: RawBrandPack): StrategyFixtureData {
  const raw = brand.demo_fixtures.strategy_media as StrategyFixtureData | undefined;
  if (!raw) {
    throw new Error(`BrandPack ${brand.brand_id} missing demo_fixtures.strategy_media`);
  }
  return raw;
}

export function resolveStrategyCurrencyForContext(
  ctx: Partial<StoreIsolationContext>,
): StrategyCurrencySpec {
  const { store } = resolvePackForContext(ctx);
  return {
    currency_code: store.currency_code,
    currency_symbol: store.currency_symbol,
    fx_rate: dec(store.fx_rate_from_usd || "1.00"),
  };
}

export function computeExactStrategyPricingMatrix(
  ctx: Partial<StoreIsolationContext>,
  heroSkuOverride?: string,
  overrideTarget?: number,
  overrideCouponPct?: number,
): StrategyPricingComputation {
  const bundle = resolvePackForContext(ctx);
  const fixture = getBrandStrategyFixture(bundle.brand);
  const cur = resolveStrategyCurrencyForContext(ctx);
  const sym = cur.currency_symbol;
  const p = (usd: string): ExactDecimal => scaleMoney(usd, cur.fx_rate);
  const cm3FloorDec = quantizeHalfUp(mulDec(dec(bundle.brand.cm3_floor), HUNDRED), 1);
  const cm3FloorText = formatDecFixed(cm3FloorDec, 1);
  const heroSku = heroSkuOverride?.trim() || fixture.hero_sku;

  let mainBreakeven = ZERO;
  let mainTargetOut = ZERO;

  const rows: StrategyMediaPricingRow[] = fixture.sku_roles.map((def) => {
    const unitCogs = p(def.unit_cogs);
    const fulfill = p(def.fulfillment_cost);
    const feeRate = def.payment_fee_rate ? dec(def.payment_fee_rate) : dec("0.029");
    const adRate = def.ad_cost_rate ? dec(def.ad_cost_rate) : dec("0.071");
    const netFactor = subDec(ONE, addDec(feeRate, adRate));
    const effectiveNet = cmpDec(netFactor, ZERO) > 0 ? netFactor : DEFAULT_NET_FACTOR;

    const sku =
      def.role === "MAIN"
        ? heroSku
        : def.role === "BUNDLE" && heroSku !== fixture.hero_sku
          ? `${heroSku}-BND`
          : def.sku;

    const targetPrice =
      def.role === "MAIN" && overrideTarget !== undefined
        ? quantizeHalfUp(dec(overrideTarget), 2)
        : def.role === "GIFT"
          ? ZERO
          : p(def.target_price);
    const couponPct =
      def.role === "MAIN" && overrideCouponPct !== undefined
        ? dec(overrideCouponPct)
        : def.role === "GIFT"
          ? ZERO
          : dec(def.coupon_discount_pct);

    const fixedCost = quantizeHalfUp(addDec(unitCogs, fulfill), 2);
    const couponFactor = subDec(ONE, divDec(couponPct, HUNDRED));
    const breakeven =
      cmpDec(couponFactor, ZERO) > 0
        ? quantizeHalfUp(divDec(fixedCost, mulDec(couponFactor, effectiveNet)), 2)
        : quantizeHalfUp(divDec(fixedCost, effectiveNet), 2);
    const targetRounded = quantizeHalfUp(targetPrice, 2);
    const couponRounded = quantizeHalfUp(couponPct, 1);
    const afterCoupon = quantizeHalfUp(mulDec(targetPrice, couponFactor), 2);
    const cm3Amount = quantizeHalfUp(subDec(mulDec(afterCoupon, effectiveNet), fixedCost), 2);

    if (def.role === "MAIN") {
      mainBreakeven = breakeven;
      mainTargetOut = targetRounded;
    }

    let cm3Pct = ZERO;
    let belowFloor = false;
    let statusLabel = `赠品免检（${fixture.gift_exception_ref}）`;
    if (def.role !== "GIFT") {
      cm3Pct =
        cmpDec(afterCoupon, ZERO) > 0
          ? quantizeHalfUp(divDec(mulDec(cm3Amount, HUNDRED), afterCoupon), 1)
          : dec("-100.0");
      belowFloor =
        cmpDec(targetPrice, breakeven) < 0 ||
        cmpDec(afterCoupon, ZERO) <= 0 ||
        cmpDec(cm3Pct, cm3FloorDec) < 0;
      statusLabel = belowFloor ? `低于 ${cm3FloorText}% 底线` : "毛利健康";
    }
    const couponLabel =
      def.role === "GIFT"
        ? "0%（赠品）"
        : cmpDec(couponRounded, ZERO) > 0
          ? `${formatDecFixed(couponRounded, 1)}% 券`
          : "无券";

    return {
      role: def.role,
      role_label: def.role_label,
      sku,
      title: def.title,
      cost_and_fulfillment_display: `${sym}${formatDecFixed(fixedCost, 2)}`,
      breakeven_display: `${sym}${formatDecFixed(breakeven, 2)}`,
      target_price_display: `${sym}${formatDecFixed(targetRounded, 2)}`,
      coupon_label: couponLabel,
      after_coupon_price_display: `${sym}${formatDecFixed(afterCoupon, 2)}`,
      net_margin_pct: decToNumber(cm3Pct, 1),
      net_margin_display: def.role === "GIFT" ? "赠品免检" : `${formatDecFixed(cm3Pct, 1)}%`,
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
    cm3_floor_pct: decToNumber(cm3FloorDec, 1),
  };
}

function pickCharmPrice(
  low: ExactDecimal,
  high: ExactDecimal,
  breakeven: ExactDecimal,
): ExactDecimal {
  const floor = cmpDec(low, breakeven) >= 0 ? low : breakeven;
  if (cmpDec(high, floor) <= 0) return quantizeHalfUp(high, 2);
  const tensQuot = divDec(subDec(high, CENT), TEN);
  const topTen = subDec(mulDec(dec(tensQuot.num / tensQuot.den), TEN), CENT);
  if (cmpDec(floor, topTen) <= 0 && cmpDec(topTen, high) <= 0) {
    return quantizeHalfUp(topTen, 2);
  }
  const mid = divDec(addDec(floor, high), TWO);
  const midCharm = addDec(dec(mid.num / mid.den), CHARM_99);
  return cmpDec(floor, midCharm) <= 0 && cmpDec(midCharm, high) <= 0
    ? quantizeHalfUp(midCharm, 2)
    : quantizeHalfUp(mid, 2);
}

export function computeExactValleyAnalysis(
  ctx: Partial<StoreIsolationContext>,
): StrategyValleyComputation {
  const bundle = resolvePackForContext(ctx);
  const fixture = getBrandStrategyFixture(bundle.brand);
  const cur = resolveStrategyCurrencyForContext(ctx);
  const sym = cur.currency_symbol;
  const isUsd = cur.currency_code === "USD";
  const p = (usd: string): ExactDecimal => scaleMoney(usd, cur.fx_rate);

  const edges = isUsd
    ? fixture.base_band_edges_usd.map((e) => dec(e))
    : fixture.base_band_edges_usd.map((e) => quantizeHalfUp(p(e), 0));
  const bandSpecs = edges.slice(0, -1).map((low, idx) => ({ low, high: edges[idx + 1] }));
  const prices = isUsd
    ? fixture.base_competitor_prices_usd.map((v) => dec(v))
    : fixture.base_competitor_prices_usd.map((v) => p(v));
  const breakevenEst = isUsd ? dec(fixture.breakeven_est_usd) : p(fixture.breakeven_est_usd);

  const counts = new Array<number>(bandSpecs.length).fill(0);
  for (const price of prices) {
    for (let idx = 0; idx < bandSpecs.length; idx += 1) {
      const spec = bandSpecs[idx];
      const inHigh =
        idx === bandSpecs.length - 1
          ? cmpDec(price, spec.high) <= 0
          : cmpDec(price, spec.high) < 0;
      if (cmpDec(spec.low, price) <= 0 && inHigh) {
        counts[idx] += 1;
        break;
      }
    }
  }

  const total = prices.length;
  const shares = counts.map((c) => quantizeHalfUp(divDec(mulDec(dec(c), HUNDRED), dec(total)), 1));
  const hhi = quantizeHalfUp(shares.reduce((acc, s) => addDec(acc, mulDec(s, s)), ZERO), 1);

  const strictProf = bandSpecs
    .map((s, i) => ({ s, i }))
    .filter(({ s }) => cmpDec(s.low, breakevenEst) >= 0)
    .map(({ i }) => i);
  const profIndices =
    strictProf.length > 0
      ? strictProf
      : bandSpecs
          .map((s, i) => ({ s, i }))
          .filter(({ s }) => cmpDec(s.high, breakevenEst) > 0)
          .map(({ i }) => i);

  let valleyIdx = profIndices[0] ?? 0;
  for (const idx of profIndices.slice(1)) {
    if (
      counts[idx] < counts[valleyIdx] ||
      (counts[idx] === counts[valleyIdx] &&
        cmpDec(bandSpecs[idx].low, bandSpecs[valleyIdx].low) < 0)
    ) {
      valleyIdx = idx;
    }
  }
  let topIdx = 0;
  for (let idx = 1; idx < bandSpecs.length; idx += 1) {
    if (counts[idx] > counts[topIdx]) topIdx = idx;
  }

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
  const recommended = pickCharmPrice(
    quantizeHalfUp(bandSpecs[valleyIdx].low, 2),
    quantizeHalfUp(bandSpecs[valleyIdx].high, 2),
    breakevenEst,
  );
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
