"use client";

import { useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type {
  BrandSummary,
  MarketCode,
  PacksListResponse,
  StoreSummary,
} from "@/lib/types";
import type {
  OperatorProfile,
  OperatorSessionResponse,
} from "@/lib/operatorTypes";

const FALLBACK_OPERATORS: OperatorProfile[] = [
  {
    operator_id: "op_lin",
    role: "OPERATOR",
    name_zh: "林晨",
    title_zh: "运营专员",
    display_label: "运营专员（林晨）",
    compact_label: "林晨 · 运营专员",
    initials: "LC",
    permissions_summary: "可查看经营数据、运行离线体检与起草送审；确认上线需由审批主管复核",
  },
  {
    operator_id: "appr_zhou",
    role: "APPROVER",
    name_zh: "周明",
    title_zh: "审批主管",
    display_label: "审批主管（周明）",
    compact_label: "周明 · 审批主管",
    initials: "ZM",
    permissions_summary: "可审批他人提交的提案并执行撤回；不能审批自己提交的申请",
  },
  {
    operator_id: "admin_chen",
    role: "ADMIN",
    name_zh: "陈岚",
    title_zh: "站点管理员",
    display_label: "站点管理员（陈岚）",
    compact_label: "陈岚 · 站点管理员",
    initials: "CL",
    permissions_summary: "可配置特殊商品白名单、应用店铺画像与启停巡检开关",
  },
];

export type WorkbenchTheme = "light" | "dark";

export interface MarketOption {
  code: MarketCode;
  label: string;
}

const MARKET_LABEL_MAP: Record<Exclude<MarketCode, "ALL">, string> = {
  US: "美",
  EU: "欧",
  UK: "英",
  CA: "加",
  DE: "德",
  FR: "法",
  IT: "意",
  ES: "西",
  SE: "瑞",
};

export const THEME_STORAGE_KEY = "abi_workbench_theme_v2";
export const BRAND_STORAGE_KEY = "abi_workbench_brand_v2";
export const STORE_STORAGE_KEY = "abi_workbench_store_v2";

function writeCookie(name: string, value: string): void {
  if (typeof document === "undefined") {
    return;
  }
  document.cookie = `${name}=${encodeURIComponent(value)}; path=/; SameSite=Lax`;
}

function hasContextCookie(): boolean {
  if (typeof document === "undefined") {
    return false;
  }
  return /(?:^|;\s*)(?:abi_brand_id|abi_tenant_id|abi_store_id)=/.test(document.cookie);
}

function persistSelection(brand: BrandSummary, store: StoreSummary): void {
  writeCookie("abi_brand_id", brand.brand_id);
  writeCookie("abi_tenant_id", brand.tenant_id);
  writeCookie("abi_store_id", store.store_id);
  try {
    window.localStorage.setItem(BRAND_STORAGE_KEY, brand.brand_id);
    window.localStorage.setItem(STORE_STORAGE_KEY, store.store_id);
  } catch {
    // 忽略无痕模式存储限制
  }
  if (typeof document !== "undefined") {
    document.title = `${brand.workbench_title} — 店铺经营与审批工作台`;
  }
}

function toMarketCode(raw: string): Exclude<MarketCode, "ALL"> | null {
  const up = raw.trim().toUpperCase();
  if (up in MARKET_LABEL_MAP) {
    return up as Exclude<MarketCode, "ALL">;
  }
  return null;
}

interface WorkbenchContextValue {
  marketFilter: MarketCode;
  setMarketFilter: (market: MarketCode) => void;
  marketOptions: MarketOption[];
  pendingCount: number;
  pendingL2Count: number;
  urgentStopCount: number;
  setPendingCounts: (total: number, l2: number, urgentStop?: number) => void;
  brands: BrandSummary[];
  activeBrand: BrandSummary;
  selectBrand: (brandId: string, storeId?: string) => void;
  activeStoreId: string;
  setActiveStoreId: (storeId: string) => void;
  stores: StoreSummary[];
  activeStore: StoreSummary;
  storeHeaders: Record<string, string>;
  theme: WorkbenchTheme;
  toggleTheme: () => void;
  refreshStores: () => Promise<void>;
  currentOperator: OperatorProfile;
  operatorOptions: OperatorProfile[];
  canSwitchOperator: boolean;
  operatorSwitching: boolean;
  sessionRevision: number;
  switchOperator: (operatorId: string) => Promise<{ ok: boolean; error?: string }>;
}

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

interface WorkbenchProviderProps {
  initialBrand: BrandSummary;
  initialStoreId: string;
  initialPendingCount: number;
  initialPendingL2Count: number;
  initialUrgentStopCount: number;
  initialOperator?: OperatorProfile;
  initialOperators?: OperatorProfile[];
  initialCanSwitchOperator?: boolean;
  children: ReactNode;
}

export function WorkbenchProvider({
  initialBrand,
  initialStoreId,
  initialPendingCount,
  initialPendingL2Count,
  initialUrgentStopCount,
  initialOperator,
  initialOperators,
  initialCanSwitchOperator = true,
  children,
}: WorkbenchProviderProps) {
  const router = useRouter();
  const [marketFilter, setMarketFilter] = useState<MarketCode>("ALL");
  const [pendingCount, setPendingCount] = useState(initialPendingCount);
  const [pendingL2Count, setPendingL2Count] = useState(initialPendingL2Count);
  const [urgentStopCount, setUrgentStopCount] = useState(initialUrgentStopCount);
  // SSR 阶段仅注入当前活跃品牌，严禁将非活跃品牌序列化进 RSC Payload
  const [brands, setBrands] = useState<BrandSummary[]>([initialBrand]);
  const [activeBrandId, setActiveBrandId] = useState<string>(initialBrand.brand_id);
  const [stores, setStores] = useState<StoreSummary[]>(initialBrand.stores);
  const [activeStoreId, setActiveStoreIdState] = useState<string>(
    initialBrand.stores.some((s) => s.store_id === initialStoreId)
      ? initialStoreId
      : initialBrand.default_store_id,
  );
  const [theme, setTheme] = useState<WorkbenchTheme>("light");
  const [hydrated, setHydrated] = useState(false);
  const [currentOperator, setCurrentOperator] = useState<OperatorProfile>(
    initialOperator ?? FALLBACK_OPERATORS[0],
  );
  const [operatorOptions, setOperatorOptions] = useState<OperatorProfile[]>(
    initialOperators && initialOperators.length > 0 ? initialOperators : FALLBACK_OPERATORS,
  );
  const [canSwitchOperator, setCanSwitchOperator] = useState<boolean>(
    initialCanSwitchOperator,
  );
  const [operatorSwitching, setOperatorSwitching] = useState(false);
  const [sessionRevision, setSessionRevision] = useState(0);

  const activeBrand = useMemo(() => {
    return (
      brands.find((b) => b.brand_id === activeBrandId) ??
      brands[0] ??
      initialBrand
    );
  }, [brands, activeBrandId, initialBrand]);

  const activeStore = useMemo(() => {
    return (
      stores.find((item) => item.store_id === activeStoreId) ??
      activeBrand.stores.find((item) => item.store_id === activeStoreId) ??
      stores[0] ??
      activeBrand.stores[0]
    );
  }, [stores, activeBrand.stores, activeStoreId]);

  const storeHeaders = useMemo<Record<string, string>>(
    () => ({
      "x-tenant-id": activeBrand.tenant_id,
      "x-brand-id": activeBrand.brand_id,
      "x-store-id": activeStore.store_id,
      "x-myshopify-domain": activeStore.myshopify_domain,
    }),
    [activeBrand.brand_id, activeBrand.tenant_id, activeStore.myshopify_domain, activeStore.store_id],
  );

  // 客户端安全恢复主题偏好与同品牌站点记忆
  useEffect(() => {
    try {
      const savedTheme = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (savedTheme === "dark" || savedTheme === "light") {
        setTheme(savedTheme);
        document.documentElement.setAttribute("data-theme", savedTheme);
      } else {
        document.documentElement.setAttribute("data-theme", "light");
      }
      if (!hasContextCookie()) {
        const savedStore = window.localStorage.getItem(STORE_STORAGE_KEY);
        if (savedStore && initialBrand.stores.some((s) => s.store_id === savedStore)) {
          setActiveStoreIdState(savedStore);
        }
      }
    } catch {
      document.documentElement.setAttribute("data-theme", "light");
    } finally {
      setHydrated(true);
    }
  }, [initialBrand.stores]);

  // 客户端挂载后异步拉取全部品牌包供顶栏多品牌切换弹层展示
  useEffect(() => {
    let active = true;
    fetch("/api/v2/packs", {
      cache: "no-store",
      headers: {
        "x-tenant-id": initialBrand.tenant_id,
        "x-brand-id": initialBrand.brand_id,
        "x-store-id": initialStoreId,
      },
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((payload: PacksListResponse | null) => {
        if (!active || !payload || !Array.isArray(payload.brands) || payload.brands.length === 0) {
          return;
        }
        setBrands(payload.brands);
      })
      .catch(() => {
        // 离线或弱网时保持当前活跃品牌
      });
    return () => {
      active = false;
    };
  }, [initialBrand.brand_id, initialBrand.tenant_id, initialStoreId]);

  useEffect(() => {
    if (!hydrated) {
      return;
    }
    document.documentElement.setAttribute("data-theme", theme);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // 忽略无痕模式存储限制
    }
  }, [theme, hydrated]);

  useEffect(() => {
    if (!hydrated) {
      return;
    }
    document.title = `${activeBrand.workbench_title} — 店铺经营与审批工作台`;
  }, [activeBrand.workbench_title, hydrated]);

  const selectBrand = useCallback(
    (brandId: string, storeId?: string) => {
      const targetBrand = brands.find(
        (b) => b.brand_id === brandId || b.legacy_brand_ids.includes(brandId),
      );
      if (!targetBrand) {
        return;
      }
      const targetStore =
        (storeId ? targetBrand.stores.find((s) => s.store_id === storeId) : undefined) ??
        targetBrand.stores.find((s) => s.store_id === targetBrand.default_store_id) ??
        targetBrand.stores[0];
      if (!targetStore) {
        return;
      }
      setActiveBrandId(targetBrand.brand_id);
      setStores(targetBrand.stores);
      setActiveStoreIdState(targetStore.store_id);
      setMarketFilter("ALL");
      persistSelection(targetBrand, targetStore);
      router.refresh();
    },
    [brands, router],
  );

  const setActiveStoreId = useCallback(
    (storeId: string) => {
      const inCurrent =
        stores.find((s) => s.store_id === storeId) ??
        activeBrand.stores.find((s) => s.store_id === storeId);
      if (inCurrent) {
        setActiveStoreIdState(inCurrent.store_id);
        setMarketFilter("ALL");
        persistSelection(activeBrand, inCurrent);
        router.refresh();
        return;
      }
      for (const candidate of brands) {
        const found = candidate.stores.find((s) => s.store_id === storeId);
        if (found) {
          selectBrand(candidate.brand_id, found.store_id);
          return;
        }
      }
    },
    [activeBrand, brands, router, selectBrand, stores],
  );

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "light" ? "dark" : "light"));
  }, []);

  const setPendingCounts = useCallback(
    (total: number, l2: number, urgentStop?: number) => {
      setPendingCount(total);
      setPendingL2Count(l2);
      if (typeof urgentStop === "number") {
        setUrgentStopCount(urgentStop);
      }
    },
    [],
  );

  const marketOptions = useMemo<MarketOption[]>(() => {
    const isEu =
      activeStore.market_code?.toUpperCase() === "EU" ||
      activeStore.currency_code === "EUR";
    if (isEu) {
      const subMarkets = (activeStore.markets ?? ["DE", "FR", "IT", "ES"])
        .map(toMarketCode)
        .filter((c): c is Exclude<MarketCode, "ALL"> => c !== null && c !== "EU");
      const uniqueSub = Array.from(new Set(subMarkets));
      return [
        { code: "ALL", label: "全部欧洲" },
        ...uniqueSub.map((code) => ({ code, label: MARKET_LABEL_MAP[code] })),
      ];
    }
    const brandMarkets = activeBrand.stores
      .map((s) => toMarketCode(s.market_code ?? ""))
      .filter((c): c is Exclude<MarketCode, "ALL"> => c !== null);
    const uniqueMarkets = Array.from(new Set(brandMarkets)).slice(0, 4);
    return [
      { code: "ALL", label: "全部" },
      ...uniqueMarkets.map((code) => ({ code, label: MARKET_LABEL_MAP[code] })),
    ];
  }, [activeBrand.stores, activeStore.currency_code, activeStore.market_code, activeStore.markets]);

  const refreshStores = useCallback(async () => {
    try {
      const res = await fetch("/api/v2/stores", {
        cache: "no-store",
        headers: storeHeaders,
      });
      if (!res.ok) {
        return;
      }
      const payload = (await res.json()) as { stores?: StoreSummary[] };
      if (
        Array.isArray(payload.stores) &&
        payload.stores.length > 0 &&
        payload.stores.every((s) => s.tenant_id === activeBrand.tenant_id)
      ) {
        setStores(payload.stores);
      }
    } catch {
      // 离线模式下保留当前品牌站点清单
    }
  }, [activeBrand.tenant_id, storeHeaders]);

  useEffect(() => {
    void refreshStores();
  }, [refreshStores]);

  useEffect(() => {
    let active = true;
    fetch("/api/v2/session/operator", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then((payload: OperatorSessionResponse | null) => {
        if (!active || !payload?.operator) {
          return;
        }
        setCurrentOperator(payload.operator);
        if (Array.isArray(payload.operators) && payload.operators.length > 0) {
          setOperatorOptions(payload.operators);
        }
        setCanSwitchOperator(Boolean(payload.can_switch));
      })
      .catch(() => {
        // 离线时保持当前操作员信息
      });
    return () => {
      active = false;
    };
  }, []);

  const switchOperator = useCallback(
    async (operatorId: string): Promise<{ ok: boolean; error?: string }> => {
      setOperatorSwitching(true);
      try {
        const res = await fetch("/api/v2/session/operator", {
          method: "POST",
          cache: "no-store",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ operatorId }),
        });
        const payload = (await res.json()) as Partial<OperatorSessionResponse> & {
          detail?: string;
        };
        if (!res.ok || !payload.operator) {
          return { ok: false, error: payload.detail ?? "切换操作身份失败，请稍后再试" };
        }
        setCurrentOperator(payload.operator);
        if (Array.isArray(payload.operators) && payload.operators.length > 0) {
          setOperatorOptions(payload.operators);
        }
        setCanSwitchOperator(Boolean(payload.can_switch ?? true));
        setSessionRevision((prev) => prev + 1);
        router.refresh();
        return { ok: true };
      } catch {
        return { ok: false, error: "网络异常，暂时无法切换操作身份" };
      } finally {
        setOperatorSwitching(false);
      }
    },
    [router],
  );

  return (
    <WorkbenchContext.Provider
      value={{
        marketFilter,
        setMarketFilter,
        marketOptions,
        pendingCount,
        pendingL2Count,
        urgentStopCount,
        setPendingCounts,
        brands,
        activeBrand,
        selectBrand,
        activeStoreId,
        setActiveStoreId,
        stores,
        activeStore,
        storeHeaders,
        theme,
        toggleTheme,
        refreshStores,
        currentOperator,
        operatorOptions,
        canSwitchOperator,
        operatorSwitching,
        sessionRevision,
        switchOperator,
      }}
    >
      {children}
    </WorkbenchContext.Provider>
  );
}

export function useWorkbenchState(): WorkbenchContextValue {
  const ctx = useContext(WorkbenchContext);
  if (!ctx) {
    throw new Error("useWorkbenchState must be used within WorkbenchProvider");
  }
  return ctx;
}
