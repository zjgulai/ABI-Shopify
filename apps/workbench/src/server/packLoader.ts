import fs from "node:fs";
import path from "node:path";
import type {
  BrandSummary,
  PacksListResponse,
  StoreIsolationContext,
  StoreSummary,
  VerticalSummary,
} from "@/lib/types";
import { ControlPlaneHttpError } from "./httpError";

export interface RawComplianceProfile {
  market_required_certs: Record<string, string[]>;
  required_specs: string[];
  forbidden_claim_terms: string[];
  neutral_compatibility_prefixes: string[];
  compliance_gate_label: string;
}

export interface RawLifecycleTemplate {
  template_id: string;
  cohort_code: string;
  plain_title: string;
  window_min_days: number;
  window_max_days: number;
  primary_categories: string[];
  default_recall_value: number;
  opt_out_label: string;
  recommended_action: string;
}

export interface RawEvidenceBasisCard {
  card_id: string;
  category: "PLATFORM_REGULATION" | "STORE_EMPIRICAL" | "OPERATIONAL_GUARDRAIL";
  category_label: string;
  title: string;
  summary: string;
  rule_count_note: string;
  markets: string[];
  keywords: string[];
  version: string;
  target_operator_id: string;
}

export interface RawVerticalPack {
  vertical_id: string;
  display_name: string;
  short_label: string;
  compliance_profile: RawComplianceProfile;
  lifecycle_templates: RawLifecycleTemplate[];
  evidence_basis_cards: RawEvidenceBasisCard[];
  default_sop_tags: string[];
}

export interface RawBrandStoreSpec {
  store_id: string;
  slug: string;
  display_name: string;
  myshopify_domain: string;
  currency_code: string;
  currency_symbol: string;
  fx_rate_from_usd: string;
  tax_regime: string;
  tax_note: string;
  store_status: string;
  status_label: string;
  market_code: string;
  market_label: string;
  market_pill: string;
  markets: string[];
  locales: string[];
  compliance_tags: string[];
  is_benchmark_store: boolean;
  product_count: number;
  sku_count_label: string;
  isolation_note: string;
  summary_note: string;
  timezone: string;
  primary_route: string;
}

export interface RawBrandCompetitor {
  rank: number;
  brand: string;
  domain: string;
  is_self: boolean;
  geo_citation_share_pct: number;
  ai_answer_presence_pct: number;
  schema_readiness: string;
  webmcp_status: string;
  avg_mention_position: number;
  delta_vs_self_pp: number;
  price_segment?: string;
}

export interface RawBrandDefaultException {
  rule_ref: string;
  store_id: string;
  entity_selector: Record<string, unknown>;
  rule_code: string;
  target_field: string;
  reason_code: string;
  approved_by: string;
  plain_summary: string;
}

export interface RawBrandPack {
  brand_id: string;
  legacy_brand_ids: string[];
  vertical_id: string;
  tenant_id: string;
  brand_name: string;
  short_brand_name: string;
  workbench_title: string;
  operator_handle: string;
  operator_display_name: string;
  operator_initials: string;
  cm3_floor: number;
  default_store_id: string;
  launchpad_default_store_id: string;
  stores: RawBrandStoreSpec[];
  competitors: RawBrandCompetitor[];
  default_exceptions: RawBrandDefaultException[];
  demo_fixtures: Record<string, unknown>;
}

export interface ResolvedPackBundle {
  brand: RawBrandPack;
  vertical: RawVerticalPack;
  store: RawBrandStoreSpec;
  cm3FloorPct: number;
}

export interface CookieStoreLike {
  get(name: string): { value: string } | undefined;
}

export interface ResolveContextOptions {
  forLaunchpad?: boolean;
}

interface PackIndex {
  packsDir: string;
  verticalsById: Map<string, RawVerticalPack>;
  brandsById: Map<string, RawBrandPack>;
  brandByAlias: Map<string, RawBrandPack>;
  brandByTenant: Map<string, RawBrandPack>;
  storeOwnerById: Map<string, { brand: RawBrandPack; store: RawBrandStoreSpec }>;
  storeOwnerBySlug: Map<string, { brand: RawBrandPack; store: RawBrandStoreSpec }>;
  defaultBrand: RawBrandPack;
}

let cachedIndex: PackIndex | null = null;
let cachedDirKey = "";

export function resolvePacksDir(): string {
  const envDir = process.env.ABI_PACKS_DIR?.trim();
  if (envDir) {
    return path.resolve(envDir);
  }
  const cwdPacks = path.resolve(process.cwd(), "packs");
  if (fs.existsSync(cwdPacks) && fs.statSync(cwdPacks).isDirectory()) {
    return cwdPacks;
  }
  const parentPacks = path.resolve(process.cwd(), "../../packs");
  if (fs.existsSync(parentPacks) && fs.statSync(parentPacks).isDirectory()) {
    return parentPacks;
  }
  throw new Error(`Unable to locate packs directory (tried ${cwdPacks} and ${parentPacks})`);
}

function assertNoSymlink(targetPath: string, rootDir: string): void {
  let current = targetPath;
  while (true) {
    if (fs.lstatSync(current).isSymbolicLink()) {
      throw new Error(`Symlink is forbidden inside packs directory: ${current}`);
    }
    if (current === rootDir || path.dirname(current) === current) {
      break;
    }
    current = path.dirname(current);
  }
}

function readJsonObject<T>(filePath: string, rootDir: string): T {
  assertNoSymlink(filePath, rootDir);
  const raw = fs.readFileSync(filePath, "utf-8");
  const parsed = JSON.parse(raw) as unknown;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`Pack JSON must be an object: ${filePath}`);
  }
  return parsed as T;
}

function loadPackIndex(): PackIndex {
  const packsDir = resolvePacksDir();
  if (cachedIndex && cachedDirKey === packsDir) {
    return cachedIndex;
  }

  const verticalsDir = path.join(packsDir, "verticals");
  const brandsDir = path.join(packsDir, "brands");
  assertNoSymlink(verticalsDir, packsDir);
  assertNoSymlink(brandsDir, packsDir);

  const verticalsById = new Map<string, RawVerticalPack>();
  for (const name of fs.readdirSync(verticalsDir).sort()) {
    if (name.startsWith(".")) continue;
    const child = path.join(verticalsDir, name);
    assertNoSymlink(child, packsDir);
    if (!fs.statSync(child).isDirectory()) continue;
    const vPack = readJsonObject<RawVerticalPack>(path.join(child, "vertical.json"), packsDir);
    verticalsById.set(vPack.vertical_id, vPack);
  }

  const brandsById = new Map<string, RawBrandPack>();
  const brandByAlias = new Map<string, RawBrandPack>();
  const brandByTenant = new Map<string, RawBrandPack>();
  const storeOwnerById = new Map<string, { brand: RawBrandPack; store: RawBrandStoreSpec }>();
  const storeOwnerBySlug = new Map<string, { brand: RawBrandPack; store: RawBrandStoreSpec }>();

  for (const name of fs.readdirSync(brandsDir).sort()) {
    if (name.startsWith(".")) continue;
    const child = path.join(brandsDir, name);
    assertNoSymlink(child, packsDir);
    if (!fs.statSync(child).isDirectory()) continue;
    const bPack = readJsonObject<RawBrandPack>(path.join(child, "brand.json"), packsDir);
    brandsById.set(bPack.brand_id, bPack);
    brandByAlias.set(bPack.brand_id, bPack);
    brandByTenant.set(bPack.tenant_id, bPack);
    for (const legacy of bPack.legacy_brand_ids ?? []) {
      brandByAlias.set(legacy, bPack);
    }
    for (const st of bPack.stores) {
      storeOwnerById.set(st.store_id, { brand: bPack, store: st });
      storeOwnerBySlug.set(st.slug.toLowerCase(), { brand: bPack, store: st });
    }
  }

  const defaultBrand =
    brandsById.get("momcozy-demo") ?? Array.from(brandsById.values())[0];
  if (!defaultBrand) {
    throw new Error(`No BrandPack JSON files found in ${brandsDir}`);
  }

  cachedIndex = {
    packsDir,
    verticalsById,
    brandsById,
    brandByAlias,
    brandByTenant,
    storeOwnerById,
    storeOwnerBySlug,
    defaultBrand,
  };
  cachedDirKey = packsDir;
  return cachedIndex;
}

export function roundCm3FloorPct(cm3Floor: number): number {
  return Math.round(cm3Floor * 1000) / 10;
}

export function toStoreSummary(brand: RawBrandPack, store: RawBrandStoreSpec): StoreSummary {
  const statusUpper = store.store_status.toUpperCase();
  const statusCode: StoreSummary["status_code"] =
    statusUpper === "PROVISIONING"
      ? "PROVISIONING"
      : statusUpper === "READY" || statusUpper === "READ_ONLY"
        ? "READY"
        : "ACTIVE";
  const labelDisplay =
    store.currency_code === "CAD" && store.currency_symbol === "CA$"
      ? "CAD $"
      : `${store.currency_code} ${store.currency_symbol}`;
  return {
    store_id: store.store_id,
    slug: store.slug,
    tenant_id: brand.tenant_id,
    brand_id: brand.brand_id,
    myshopify_domain: store.myshopify_domain,
    display_name: store.display_name,
    currency_code: store.currency_code,
    currency_symbol: store.currency_symbol,
    status_label: store.status_label,
    status_code: statusCode,
    sku_count_label: store.sku_count_label,
    tax_note: store.tax_note,
    market_label: labelDisplay,
    isolation_note: store.isolation_note,
    market_code: store.market_code,
    market_pill: store.market_pill,
    markets: [...store.markets],
    compliance_tags: [...store.compliance_tags],
    fx_rate_from_usd: store.fx_rate_from_usd,
  };
}

export function toBrandSummary(brand: RawBrandPack): BrandSummary {
  const idx = loadPackIndex();
  const vertical = idx.verticalsById.get(brand.vertical_id);
  return {
    brand_id: brand.brand_id,
    legacy_brand_ids: [...(brand.legacy_brand_ids ?? [])],
    vertical_id: brand.vertical_id,
    vertical_display_name: vertical?.display_name ?? brand.vertical_id,
    tenant_id: brand.tenant_id,
    brand_name: brand.brand_name,
    short_brand_name: brand.short_brand_name,
    workbench_title: brand.workbench_title,
    operator_handle: brand.operator_handle,
    operator_display_name: brand.operator_display_name,
    operator_initials: brand.operator_initials,
    cm3_floor: brand.cm3_floor,
    cm3_floor_pct: roundCm3FloorPct(brand.cm3_floor),
    default_store_id: brand.default_store_id,
    launchpad_default_store_id: brand.launchpad_default_store_id,
    stores: brand.stores.map((st) => toStoreSummary(brand, st)),
  };
}

export function toVerticalSummary(vertical: RawVerticalPack): VerticalSummary {
  return {
    vertical_id: vertical.vertical_id,
    display_name: vertical.display_name,
    short_label: vertical.short_label,
    compliance_gate_label: vertical.compliance_profile.compliance_gate_label,
    market_required_certs: { ...vertical.compliance_profile.market_required_certs },
    required_specs: [...vertical.compliance_profile.required_specs],
  };
}

export function listRawBrandPacks(): RawBrandPack[] {
  const idx = loadPackIndex();
  return Array.from(idx.brandsById.values());
}

export function listRawVerticalPacks(): RawVerticalPack[] {
  const idx = loadPackIndex();
  return Array.from(idx.verticalsById.values());
}

export function listBrandSummaries(): BrandSummary[] {
  return listRawBrandPacks().map(toBrandSummary);
}

export function listVerticalSummaries(): VerticalSummary[] {
  return listRawVerticalPacks().map(toVerticalSummary);
}

export function getDefaultBrandPack(): RawBrandPack {
  return loadPackIndex().defaultBrand;
}

export function findBrandPack(brandIdOrAlias?: string | null): RawBrandPack | null {
  const cleaned = brandIdOrAlias?.trim();
  if (!cleaned) return null;
  return loadPackIndex().brandByAlias.get(cleaned) ?? null;
}

export function findBrandByTenant(tenantId?: string | null): RawBrandPack | null {
  const cleaned = tenantId?.trim();
  if (!cleaned) return null;
  return loadPackIndex().brandByTenant.get(cleaned) ?? null;
}

export function findStoreOwner(storeIdOrSlug?: string | null): {
  brand: RawBrandPack;
  store: RawBrandStoreSpec;
} | null {
  const cleaned = storeIdOrSlug?.trim();
  if (!cleaned) return null;
  const idx = loadPackIndex();
  return idx.storeOwnerById.get(cleaned) ?? idx.storeOwnerBySlug.get(cleaned.toLowerCase()) ?? null;
}

export function normalizeStoreSlugForTenant(tenantId: string, rawStoreId: string): string {
  const cleanedTenant = tenantId.trim();
  const cleanedStore = rawStoreId.trim();
  if (!cleanedTenant || !cleanedStore) {
    return cleanedStore;
  }
  const brand = loadPackIndex().brandByTenant.get(cleanedTenant);
  if (!brand) {
    return cleanedStore;
  }
  const lowered = cleanedStore.toLowerCase();
  for (const st of brand.stores) {
    if (st.store_id === cleanedStore || st.slug.toLowerCase() === lowered) {
      return st.store_id;
    }
  }
  return cleanedStore;
}

export function toStoreContextFromPack(
  brand: RawBrandPack,
  store: RawBrandStoreSpec,
  overrides?: Partial<StoreIsolationContext>,
): StoreIsolationContext {
  return {
    tenant_id: overrides?.tenant_id?.trim() || brand.tenant_id,
    brand_id: overrides?.brand_id?.trim() || brand.brand_id,
    store_id: store.store_id,
    myshopify_domain: overrides?.myshopify_domain?.trim() || store.myshopify_domain,
    display_name: store.display_name,
    currency_code: store.currency_code,
    currency_symbol: store.currency_symbol,
    tax_label: store.tax_note,
    vertical_id: brand.vertical_id,
    cm3_floor_pct: roundCm3FloorPct(brand.cm3_floor),
    operator_handle: brand.operator_handle,
  };
}

export function getDefaultStoreContext(options?: ResolveContextOptions): StoreIsolationContext {
  const brand = getDefaultBrandPack();
  const targetId = options?.forLaunchpad
    ? brand.launchpad_default_store_id
    : brand.default_store_id;
  const store = brand.stores.find((s) => s.store_id === targetId) ?? brand.stores[0];
  return toStoreContextFromPack(brand, store);
}

export function resolvePackForContext(ctx?: Partial<StoreIsolationContext> | null): ResolvedPackBundle {
  const idx = loadPackIndex();
  let brand: RawBrandPack | null = null;
  let store: RawBrandStoreSpec | null = null;

  if (ctx?.tenant_id && ctx?.store_id) {
    const tBrand = idx.brandByTenant.get(ctx.tenant_id.trim());
    if (tBrand) {
      brand = tBrand;
      const normStore = normalizeStoreSlugForTenant(tBrand.tenant_id, ctx.store_id);
      store = tBrand.stores.find((s) => s.store_id === normStore) ?? null;
    }
  }
  if (!brand && ctx?.brand_id) {
    brand = idx.brandByAlias.get(ctx.brand_id.trim()) ?? null;
  }
  if (!brand && ctx?.tenant_id) {
    brand = idx.brandByTenant.get(ctx.tenant_id.trim()) ?? null;
  }
  if (!brand && ctx?.store_id) {
    const found = findStoreOwner(ctx.store_id);
    if (found) {
      brand = found.brand;
      store = found.store;
    }
  }
  if (!brand) {
    brand = idx.defaultBrand;
  }
  if (!store && ctx?.store_id) {
    const norm = normalizeStoreSlugForTenant(brand.tenant_id, ctx.store_id);
    store = brand.stores.find((s) => s.store_id === norm) ?? null;
  }
  if (!store) {
    store =
      brand.stores.find((s) => s.store_id === brand.default_store_id) ?? brand.stores[0];
  }
  const vertical = idx.verticalsById.get(brand.vertical_id);
  if (!vertical) {
    throw new Error(`Missing VerticalPack ${brand.vertical_id} for brand ${brand.brand_id}`);
  }
  return {
    brand,
    vertical,
    store,
    cm3FloorPct: roundCm3FloorPct(brand.cm3_floor),
  };
}

export function buildPacksListResponse(ctx: StoreIsolationContext): PacksListResponse {
  const { brand, store } = resolvePackForContext(ctx);
  return {
    active_brand_id: brand.brand_id,
    active_store_id: store.store_id,
    verticals: listVerticalSummaries(),
    brands: listBrandSummaries(),
  };
}

function parseCookieHeader(rawCookie: string | null): Map<string, string> {
  const map = new Map<string, string>();
  if (!rawCookie) return map;
  for (const part of rawCookie.split(";")) {
    const eqIdx = part.indexOf("=");
    if (eqIdx <= 0) continue;
    const key = part.slice(0, eqIdx).trim();
    const val = part.slice(eqIdx + 1).trim();
    if (!key) continue;
    try {
      map.set(key, decodeURIComponent(val));
    } catch {
      map.set(key, val);
    }
  }
  return map;
}

function readCookieValue(
  name: string,
  cookieStore?: CookieStoreLike | null,
  parsedHeaderCookies?: Map<string, string>,
): string | undefined {
  const fromStore = cookieStore?.get(name)?.value?.trim();
  if (fromStore) return fromStore;
  const fromHeader = parsedHeaderCookies?.get(name)?.trim();
  return fromHeader || undefined;
}

function resolveBrandDefaultStore(
  brand: RawBrandPack,
  forLaunchpad: boolean,
): RawBrandStoreSpec {
  const targetId = forLaunchpad ? brand.launchpad_default_store_id : brand.default_store_id;
  return brand.stores.find((s) => s.store_id === targetId) ?? brand.stores[0];
}

function resolveFromTriple(
  rawBrand: string | undefined,
  rawTenant: string | undefined,
  rawStore: string | undefined,
  headerDomain: string | undefined,
  forLaunchpad: boolean,
): StoreIsolationContext {
  const idx = loadPackIndex();

  if (rawBrand) {
    const brand = idx.brandByAlias.get(rawBrand);
    if (!brand) {
      throw new ControlPlaneHttpError(403, `未知的品牌标识 '${rawBrand}'，已拒绝跨品牌访问`);
    }
    if (rawTenant && rawTenant !== brand.tenant_id) {
      throw new ControlPlaneHttpError(
        403,
        `跨品牌归属冲突：品牌 '${brand.brand_id}' 归属租户 '${brand.tenant_id}'，不允许混用 '${rawTenant}'`,
      );
    }
    if (rawStore) {
      const normalizedStore = normalizeStoreSlugForTenant(brand.tenant_id, rawStore);
      const matchedStore = brand.stores.find((s) => s.store_id === normalizedStore);
      if (!matchedStore) {
        throw new ControlPlaneHttpError(
          403,
          `跨品牌站点冲突：站点 '${rawStore}' 不属于品牌 '${brand.brand_id}'`,
        );
      }
      return toStoreContextFromPack(brand, matchedStore, {
        myshopify_domain: headerDomain || undefined,
      });
    }
    const defaultStore = resolveBrandDefaultStore(brand, forLaunchpad);
    return toStoreContextFromPack(brand, defaultStore, {
      myshopify_domain: headerDomain || undefined,
    });
  }

  // No explicit brand header/cookie
  if (rawTenant && !rawStore) {
    const brand = idx.brandByTenant.get(rawTenant);
    if (brand) {
      const defaultStore = resolveBrandDefaultStore(brand, forLaunchpad);
      return toStoreContextFromPack(brand, defaultStore, {
        myshopify_domain: headerDomain || undefined,
      });
    }
    return {
      tenant_id: rawTenant,
      brand_id: "unknown",
      store_id: "unknown",
      myshopify_domain: headerDomain || `${rawTenant}.myshopify.com`,
      display_name: rawTenant,
      currency_code: "USD",
      currency_symbol: "$",
      tax_label: "标准税率口径",
    };
  }

  if (!rawTenant && rawStore) {
    const owner = findStoreOwner(rawStore);
    if (owner) {
      return toStoreContextFromPack(owner.brand, owner.store, {
        myshopify_domain: headerDomain || undefined,
      });
    }
    const fallbackBrand = idx.defaultBrand;
    return {
      tenant_id: fallbackBrand.tenant_id,
      brand_id: fallbackBrand.brand_id,
      store_id: rawStore,
      myshopify_domain: headerDomain || `${rawStore}.myshopify.com`,
      display_name: `${rawStore} (${headerDomain || `${rawStore}.myshopify.com`})`,
      currency_code: "USD",
      currency_symbol: "$",
      tax_label: "标准税率口径",
      vertical_id: fallbackBrand.vertical_id,
      cm3_floor_pct: roundCm3FloorPct(fallbackBrand.cm3_floor),
      operator_handle: fallbackBrand.operator_handle,
    };
  }

  if (rawTenant && rawStore) {
    const normalizedStore = normalizeStoreSlugForTenant(rawTenant, rawStore);
    const brandByTenant = idx.brandByTenant.get(rawTenant);
    const storeOwnerById = idx.storeOwnerById.get(normalizedStore);
    const storeOwnerBySlug = idx.storeOwnerBySlug.get(normalizedStore.toLowerCase());

    if (storeOwnerById) {
      if (storeOwnerById.brand.tenant_id !== rawTenant) {
        throw new ControlPlaneHttpError(
          403,
          `跨租户站点冲突：站点 '${normalizedStore}' 归属租户 '${storeOwnerById.brand.tenant_id}'，不允许使用 '${rawTenant}' 访问`,
        );
      }
      return toStoreContextFromPack(storeOwnerById.brand, storeOwnerById.store, {
        myshopify_domain: headerDomain || undefined,
      });
    }

    if (brandByTenant && storeOwnerBySlug && storeOwnerBySlug.brand.tenant_id !== rawTenant) {
      throw new ControlPlaneHttpError(
        403,
        `跨品牌站点别名冲突：站点 '${rawStore}' 归属品牌 '${storeOwnerBySlug.brand.brand_id}'，不允许使用 '${rawTenant}' 访问`,
      );
    }

    // Wave 4 compatibility: unregistered tenant + raw slug, or registered tenant + unknown store_id
    return {
      tenant_id: rawTenant,
      brand_id: brandByTenant?.brand_id ?? "unknown",
      store_id: normalizedStore,
      myshopify_domain: headerDomain || `${normalizedStore}.myshopify.com`,
      display_name: `${normalizedStore} (${headerDomain || `${normalizedStore}.myshopify.com`})`,
      currency_code: "USD",
      currency_symbol: "$",
      tax_label: "标准税率口径",
      vertical_id: brandByTenant?.vertical_id,
      cm3_floor_pct: brandByTenant ? roundCm3FloorPct(brandByTenant.cm3_floor) : 28.0,
      operator_handle: brandByTenant?.operator_handle,
    };
  }

  return getDefaultStoreContext({ forLaunchpad });
}

export function resolveRequestStoreContext(
  headers?: Headers | null,
  cookieStore?: CookieStoreLike | null,
  options?: ResolveContextOptions,
): StoreIsolationContext {
  const forLaunchpad = Boolean(options?.forLaunchpad);
  const rawHeaderBrand = headers?.get("x-brand-id")?.trim() || undefined;
  const rawHeaderTenant = headers?.get("x-tenant-id")?.trim() || undefined;
  const rawHeaderStore = headers?.get("x-store-id")?.trim() || undefined;
  const headerDomain = headers?.get("x-myshopify-domain")?.trim() || undefined;

  if (rawHeaderBrand || rawHeaderTenant || rawHeaderStore) {
    return resolveFromTriple(
      rawHeaderBrand,
      rawHeaderTenant,
      rawHeaderStore,
      headerDomain,
      forLaunchpad,
    );
  }

  const parsedHeaderCookies = parseCookieHeader(headers?.get("cookie") ?? null);
  const cookieBrand = readCookieValue("abi_brand_id", cookieStore, parsedHeaderCookies);
  const cookieTenant = readCookieValue("abi_tenant_id", cookieStore, parsedHeaderCookies);
  const cookieStoreId = readCookieValue("abi_store_id", cookieStore, parsedHeaderCookies);

  if (cookieBrand || cookieTenant || cookieStoreId) {
    return resolveFromTriple(
      cookieBrand,
      cookieTenant,
      cookieStoreId,
      headerDomain,
      forLaunchpad,
    );
  }

  return getDefaultStoreContext({ forLaunchpad });
}

export async function resolveServerPageContext(
  options?: ResolveContextOptions,
): Promise<StoreIsolationContext> {
  const nextHeaders = await import("next/headers");
  const [hdrs, cookieStore] = await Promise.all([
    nextHeaders.headers(),
    nextHeaders.cookies(),
  ]);
  try {
    return resolveRequestStoreContext(hdrs, cookieStore, options);
  } catch (err) {
    // Page rendering with explicit headers should fail closed; stale browser cookies fall back safely
    const hasExplicitHeader = Boolean(
      hdrs.get("x-brand-id")?.trim() ||
        hdrs.get("x-tenant-id")?.trim() ||
        hdrs.get("x-store-id")?.trim(),
    );
    if (hasExplicitHeader) {
      throw err;
    }
    return getDefaultStoreContext(options);
  }
}
