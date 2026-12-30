"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { MarketCode, StoreSummary } from "@/lib/types";

export type WorkbenchTheme = "light" | "dark";

export interface MarketOption {
  code: MarketCode;
  label: string;
}

const DEFAULT_STORES: StoreSummary[] = [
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

const DEFAULT_MARKET_OPTIONS: MarketOption[] = [
  { code: "ALL", label: "全部" },
  { code: "US", label: "美" },
  { code: "EU", label: "欧" },
  { code: "UK", label: "英" },
];

const EU_MARKET_OPTIONS: MarketOption[] = [
  { code: "ALL", label: "全部欧洲" },
  { code: "DE", label: "德" },
  { code: "FR", label: "法" },
  { code: "IT", label: "意" },
  { code: "ES", label: "西" },
];

const THEME_STORAGE_KEY = "momcozy_workbench_theme_v1";
const STORE_STORAGE_KEY = "momcozy_workbench_store_v1";

interface WorkbenchContextValue {
  marketFilter: MarketCode;
  setMarketFilter: (market: MarketCode) => void;
  marketOptions: MarketOption[];
  pendingCount: number;
  pendingL2Count: number;
  urgentStopCount: number;
  setPendingCounts: (total: number, l2: number, urgentStop?: number) => void;
  activeStoreId: string;
  setActiveStoreId: (storeId: string) => void;
  stores: StoreSummary[];
  activeStore: StoreSummary;
  storeHeaders: Record<string, string>;
  theme: WorkbenchTheme;
  toggleTheme: () => void;
  refreshStores: () => Promise<void>;
}

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

interface WorkbenchProviderProps {
  initialPendingCount: number;
  initialPendingL2Count: number;
  initialUrgentStopCount: number;
  children: ReactNode;
}

export function WorkbenchProvider({
  initialPendingCount,
  initialPendingL2Count,
  initialUrgentStopCount,
  children,
}: WorkbenchProviderProps) {
  const [marketFilter, setMarketFilter] = useState<MarketCode>("ALL");
  const [pendingCount, setPendingCount] = useState(initialPendingCount);
  const [pendingL2Count, setPendingL2Count] = useState(initialPendingL2Count);
  const [urgentStopCount, setUrgentStopCount] = useState(initialUrgentStopCount);
  const [stores, setStores] = useState<StoreSummary[]>(DEFAULT_STORES);
  const [activeStoreId, setActiveStoreIdState] = useState<string>("str_momcozy_us");
  const [theme, setTheme] = useState<WorkbenchTheme>("light");
  const [hydrated, setHydrated] = useState(false);

  // 客户端安全恢复偏好，避免服务端与客户端渲染不一致
  useEffect(() => {
    try {
      const savedTheme = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (savedTheme === "dark" || savedTheme === "light") {
        setTheme(savedTheme);
        document.documentElement.setAttribute("data-theme", savedTheme);
      } else {
        document.documentElement.setAttribute("data-theme", "light");
      }
      const savedStore = window.localStorage.getItem(STORE_STORAGE_KEY);
      if (savedStore && DEFAULT_STORES.some((s) => s.store_id === savedStore)) {
        setActiveStoreIdState(savedStore);
      }
    } catch {
      document.documentElement.setAttribute("data-theme", "light");
    } finally {
      setHydrated(true);
    }
  }, []);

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

  const setActiveStoreId = useCallback((storeId: string) => {
    setActiveStoreIdState(storeId);
    setMarketFilter("ALL");
    try {
      window.localStorage.setItem(STORE_STORAGE_KEY, storeId);
    } catch {
      // 忽略无痕模式存储限制
    }
  }, []);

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

  const activeStore = useMemo(() => {
    return stores.find((item) => item.store_id === activeStoreId) ?? stores[0] ?? DEFAULT_STORES[0];
  }, [stores, activeStoreId]);

  const storeHeaders = useMemo<Record<string, string>>(
    () => ({
      "x-tenant-id": activeStore.tenant_id,
      "x-brand-id": activeStore.brand_id,
      "x-store-id": activeStore.store_id,
      "x-myshopify-domain": activeStore.myshopify_domain,
    }),
    [activeStore],
  );

  const marketOptions = useMemo<MarketOption[]>(() => {
    if (activeStore.store_id === "str_momcozy_eu") {
      return EU_MARKET_OPTIONS;
    }
    return DEFAULT_MARKET_OPTIONS;
  }, [activeStore.store_id]);

  const refreshStores = useCallback(async () => {
    try {
      const res = await fetch("/api/v2/stores", {
        cache: "no-store",
        headers: {
          "x-tenant-id": activeStore.tenant_id,
          "x-brand-id": activeStore.brand_id,
          "x-store-id": activeStore.store_id,
          "x-myshopify-domain": activeStore.myshopify_domain,
        },
      });
      if (!res.ok) {
        return;
      }
      const payload = (await res.json()) as { stores?: StoreSummary[] };
      if (Array.isArray(payload.stores) && payload.stores.length > 0) {
        setStores(payload.stores);
      }
    } catch {
      // 离线模式下保留默认店铺清单
    }
  }, [activeStore.brand_id, activeStore.myshopify_domain, activeStore.store_id, activeStore.tenant_id]);

  useEffect(() => {
    void refreshStores();
  }, [refreshStores]);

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
        activeStoreId,
        setActiveStoreId,
        stores,
        activeStore,
        storeHeaders,
        theme,
        toggleTheme,
        refreshStores,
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
