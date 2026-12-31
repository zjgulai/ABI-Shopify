"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { BrandSummary } from "@/lib/types";
import { MobileBottomNav } from "./MobileBottomNav";
import { StitchIcon, type StitchIconName } from "./StitchIcon";
import { useWorkbenchState, WorkbenchProvider } from "./WorkbenchContext";

interface NavItem {
  href: string;
  label: string;
  icon: StitchIconName;
  showBadge?: boolean;
}

const PRIMARY_NAV_ITEMS: NavItem[] = [
  { href: "/cockpit", label: "经营概览", icon: "cockpit" },
  { href: "/approvals", label: "待我确认", icon: "approvals", showBadge: true },
  { href: "/catalog", label: "商品管理", icon: "catalog" },
  { href: "/growth", label: "广告与评价", icon: "growth" },
  { href: "/routines", label: "自动巡检", icon: "routines" },
  { href: "/governance", label: "安全与规则", icon: "governance" },
];

interface AppShellProps {
  initialBrand: BrandSummary;
  initialStoreId: string;
  initialPendingCount?: number;
  initialPendingL2Count?: number;
  initialUrgentStopCount?: number;
  children: ReactNode;
}

export function AppShell({
  initialBrand,
  initialStoreId,
  initialPendingCount = 5,
  initialPendingL2Count = 4,
  initialUrgentStopCount = 1,
  children,
}: AppShellProps) {
  return (
    <WorkbenchProvider
      initialBrand={initialBrand}
      initialStoreId={initialStoreId}
      initialPendingCount={initialPendingCount}
      initialPendingL2Count={initialPendingL2Count}
      initialUrgentStopCount={initialUrgentStopCount}
    >
      <AppShellFrame>{children}</AppShellFrame>
    </WorkbenchProvider>
  );
}

function AppShellFrame({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const isStandaloneLaunchpad = pathname?.startsWith("/launchpad");
  const {
    marketFilter,
    setMarketFilter,
    marketOptions,
    pendingCount,
    setPendingCounts,
    brands,
    activeBrand,
    selectBrand,
    stores,
    activeStore,
    setActiveStoreId,
    storeHeaders,
    theme,
    toggleTheme,
  } = useWorkbenchState();
  const [storeMenuOpen, setStoreMenuOpen] = useState(false);
  const storeMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (isStandaloneLaunchpad) {
      return;
    }
    let active = true;
    fetch("/api/v2/proposals", { cache: "no-store", headers: storeHeaders })
      .then((res) => (res.ok ? res.json() : null))
      .then(
        (
          payload: {
            pending_count?: number;
            pending_l2_count?: number;
            urgent_ad_stop_count?: number;
          } | null,
        ) => {
          if (!active || !payload) {
            return;
          }
          if (
            typeof payload.pending_count === "number" &&
            typeof payload.pending_l2_count === "number"
          ) {
            setPendingCounts(
              payload.pending_count,
              payload.pending_l2_count,
              typeof payload.urgent_ad_stop_count === "number"
                ? payload.urgent_ad_stop_count
                : undefined,
            );
          }
        },
      )
      .catch(() => {
        // 离线检查时保留服务端初始数量。
      });
    return () => {
      active = false;
    };
  }, [isStandaloneLaunchpad, pathname, setPendingCounts, storeHeaders]);

  useEffect(() => {
    if (!storeMenuOpen) {
      return;
    }
    function handleOutsideClick(event: MouseEvent) {
      if (
        storeMenuRef.current &&
        event.target instanceof Node &&
        !storeMenuRef.current.contains(event.target)
      ) {
        setStoreMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [storeMenuOpen]);

  // 独立全屏建站向导：隐藏侧栏、顶栏与手机底栏
  if (isStandaloneLaunchpad) {
    return (
      <div className="min-h-screen bg-cream text-on-cream overflow-x-hidden">
        {children}
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-cream text-on-cream flex overflow-x-hidden">
      {/* 固定左侧深林绿导航栏（桌面端精确 232px，手机端隐藏） */}
      <aside
        className="hidden md:flex fixed inset-y-0 left-0 z-30 w-[232px] shrink-0 bg-store-green text-on-store-green border-r border-hairline flex-col"
        style={{ width: "232px" }}
      >
        <div className="px-5 py-6 border-b border-hairline">
          <Link
            href="/cockpit"
            className="flex items-center gap-3 focus:outline-none whitespace-nowrap"
          >
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary border border-primary-80/30">
              <StitchIcon name="storefront" size={18} />
            </span>
            <span className="font-display text-xl font-semibold tracking-tight text-on-store-green whitespace-nowrap truncate">
              {activeBrand.short_brand_name}
            </span>
          </Link>
        </div>

        <nav
          aria-label="主导航"
          className="flex-1 px-3 py-5 flex flex-col gap-1.5 overflow-y-auto workbench-scroll-dark"
        >
          {PRIMARY_NAV_ITEMS.map((item) => {
            const isActive =
              pathname === item.href ||
              (item.href === "/cockpit" && pathname === "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                className={[
                  "flex items-center justify-between gap-2 px-3.5 py-2.5 rounded-pill text-sm font-medium transition-colors motion-fast border whitespace-nowrap",
                  isActive
                    ? "bg-forest-elevated text-on-store-green border-primary-80/40"
                    : "text-neutral-90/85 border-transparent hover:bg-neutral-20 hover:text-on-store-green hover:border-hairline",
                ].join(" ")}
              >
                <span className="flex items-center gap-2.5 min-w-0 whitespace-nowrap">
                  <StitchIcon
                    name={item.icon}
                    size={16}
                    className={
                      isActive ? "text-primary-80 shrink-0" : "text-neutral-70 shrink-0"
                    }
                  />
                  <span className="whitespace-nowrap">{item.label}</span>
                </span>
                {item.showBadge ? (
                  <span
                    data-testid="approvals-badge"
                    className="inline-flex min-w-6 h-5 shrink-0 items-center justify-center px-2 rounded-pill bg-gold text-on-gold font-mono text-xs font-semibold tabular-nums whitespace-nowrap"
                  >
                    {pendingCount}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>

        <div className="px-5 py-4 border-t border-hairline text-xs text-neutral-70 whitespace-nowrap truncate">
          {activeBrand.workbench_title}
        </div>
      </aside>

      {/* 主内容区域 */}
      <div className="flex-1 min-w-0 flex flex-col md:pl-[232px] pb-24 md:pb-0">
        <header className="sticky top-0 z-20 bg-cream border-b border-hairline-cream px-4 md:px-6 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            {/* 左侧：多品牌 × 多店铺防串店切换器 + 市场筛选 */}
            <div className="flex flex-wrap items-center gap-2.5 min-w-0">
              <div className="relative" ref={storeMenuRef}>
                <button
                  type="button"
                  onClick={() => setStoreMenuOpen((open) => !open)}
                  aria-expanded={storeMenuOpen}
                  data-testid="store-switcher-button"
                  className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs font-medium cursor-pointer whitespace-nowrap hover:bg-forest-elevated transition-colors motion-fast"
                >
                  <StitchIcon name="storefront" size={13} className="text-gold shrink-0" />
                  <span className="whitespace-nowrap">
                    {activeStore.display_name} ({activeStore.market_label})
                  </span>
                  <StitchIcon name="chevronDown" size={13} className="text-neutral-70 shrink-0" />
                </button>

                {storeMenuOpen ? (
                  <div
                    role="menu"
                    aria-label="多品牌与多店铺安全切换"
                    className="absolute left-0 mt-2 w-[320px] sm:w-[376px] rounded-card bg-cream border border-store-green p-3 shadow-xl z-40 space-y-2.5"
                  >
                    <div className="flex items-center justify-between gap-2 px-1">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-cream">
                        <StitchIcon name="lock" size={13} className="text-primary shrink-0" />
                        <span>多品牌 × 多站点安全切换（防串店）</span>
                      </span>
                    </div>

                    {/* 顶部品牌胶囊组 */}
                    <div
                      role="group"
                      aria-label="品牌切换"
                      data-testid="brand-switcher-group"
                      className="flex flex-wrap items-center gap-1.5 p-1.5 rounded-card bg-cream-soft border border-hairline-cream"
                    >
                      {brands.map((brand) => {
                        const isBrandActive = brand.brand_id === activeBrand.brand_id;
                        return (
                          <button
                            key={brand.brand_id}
                            type="button"
                            data-testid={`brand-pill-${brand.brand_id}`}
                            aria-pressed={isBrandActive}
                            onClick={() => selectBrand(brand.brand_id)}
                            className={[
                              "flex-1 min-w-[120px] px-3 py-1.5 rounded-pill text-xs font-semibold cursor-pointer transition-colors motion-fast whitespace-nowrap text-center",
                              isBrandActive
                                ? "bg-store-green text-on-store-green border border-gold"
                                : "bg-cream text-on-cream-muted border border-hairline-cream hover:border-store-green hover:text-on-cream",
                            ].join(" ")}
                          >
                            {brand.brand_name}
                          </button>
                        );
                      })}
                    </div>

                    <div className="px-1 flex items-center justify-between text-[11px] text-on-cream-muted">
                      <span>{activeBrand.vertical_display_name}</span>
                      <span className="font-mono tabular-nums">
                        {`净利红线 ${activeBrand.cm3_floor_pct.toFixed(1)}%`}
                      </span>
                    </div>

                    <div className="grid grid-cols-1 gap-1.5">
                      {stores.map((store) => {
                        const selected = store.store_id === activeStore.store_id;
                        return (
                          <button
                            key={store.store_id}
                            type="button"
                            role="menuitem"
                            onClick={() => {
                              setActiveStoreId(store.store_id);
                              setStoreMenuOpen(false);
                            }}
                            className={[
                              "w-full text-left px-3 py-2.5 rounded-card border cursor-pointer transition-colors motion-fast space-y-0.5",
                              selected
                                ? "bg-store-green text-on-store-green border-gold"
                                : "bg-cream-soft text-on-cream border-hairline-cream hover:border-store-green",
                            ].join(" ")}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-xs font-semibold">
                                {store.display_name}
                              </span>
                              <span
                                className={[
                                  "px-2 py-0.5 rounded-pill text-[10px] font-semibold whitespace-nowrap",
                                  selected
                                    ? "bg-gold text-on-gold"
                                    : store.status_code === "ACTIVE"
                                      ? "bg-primary-20 text-primary-80"
                                      : "bg-cream text-on-cream-muted border border-hairline-cream",
                                ].join(" ")}
                              >
                                {selected ? "当前选中" : store.status_label}
                              </span>
                            </div>
                            <div
                              className={[
                                "font-mono text-[11px] tabular-nums",
                                selected ? "text-neutral-90/85" : "text-on-cream-muted",
                              ].join(" ")}
                            >
                              {store.market_label} · {store.tax_note}
                            </div>
                          </button>
                        );
                      })}
                    </div>

                    <div className="rounded-sm bg-cream-soft border border-hairline-cream px-3 py-2 text-[11px] text-on-cream-muted leading-relaxed">
                      不同品牌与站点的商品、库存、利润红线与审批记录完全隔离，互不串店。
                    </div>

                    <Link
                      href="/launchpad"
                      onClick={() => setStoreMenuOpen(false)}
                      className="flex items-center justify-center gap-1.5 w-full min-h-[40px] px-4 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap"
                    >
                      <StitchIcon name="plus" size={14} />
                      <span>新建 / 接入独立站</span>
                    </Link>
                  </div>
                ) : null}
              </div>

              <div
                role="group"
                aria-label="站点市场筛选"
                className="inline-flex items-center gap-1 p-1 rounded-pill bg-cream-soft border border-hairline-cream overflow-x-auto max-w-full"
              >
                {marketOptions.map((opt) => {
                  const selected = marketFilter === opt.code;
                  return (
                    <button
                      key={opt.code}
                      type="button"
                      onClick={() => setMarketFilter(opt.code)}
                      aria-pressed={selected}
                      className={[
                        "px-2.5 sm:px-3 py-1 rounded-pill text-xs font-medium transition-colors motion-fast cursor-pointer whitespace-nowrap",
                        selected
                          ? "bg-primary text-on-primary"
                          : "text-on-cream-muted hover:text-on-cream hover:bg-hairline-cream/60",
                      ].join(" ")}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 右侧：日夜主题切换 + 系统正常 + 负责人 */}
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={toggleTheme}
                data-testid="theme-toggle-pill"
                aria-label={theme === "light" ? "切换夜间暗色" : "切换暖白日间"}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer hover:border-store-green transition-colors motion-fast whitespace-nowrap"
              >
                <StitchIcon name={theme === "light" ? "moon" : "sun"} size={13} className="text-gold shrink-0" />
                <span className="whitespace-nowrap">
                  {theme === "light" ? "夜间暗色" : "暖白日间"}
                </span>
              </button>

              <span className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-cream-soft border border-hairline-cream text-xs text-on-cream whitespace-nowrap">
                <span className="h-2 w-2 rounded-full bg-primary shrink-0" aria-hidden="true" />
                <span className="whitespace-nowrap">系统正常</span>
              </span>

              <div className="hidden sm:inline-flex items-center gap-2 pl-1 pr-3 py-1 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs whitespace-nowrap">
                <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-pill bg-gold text-on-gold font-mono text-[11px] font-bold">
                  {activeBrand.operator_initials}
                </span>
                <span className="font-medium whitespace-nowrap">
                  {activeBrand.operator_display_name}
                </span>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 px-4 md:px-6 py-5 md:py-6 max-w-[1440px] w-full mx-auto">
          {children}
        </main>
      </div>

      <MobileBottomNav />
    </div>
  );
}
