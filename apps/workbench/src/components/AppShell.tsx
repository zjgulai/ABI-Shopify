"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { MarketCode } from "@/lib/types";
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

const MARKET_OPTIONS: { code: MarketCode; label: string }[] = [
  { code: "ALL", label: "全部" },
  { code: "US", label: "美" },
  { code: "EU", label: "欧" },
  { code: "UK", label: "英" },
];

interface AppShellProps {
  initialPendingCount?: number;
  initialPendingL2Count?: number;
  initialUrgentStopCount?: number;
  children: ReactNode;
}

export function AppShell({
  initialPendingCount = 5,
  initialPendingL2Count = 4,
  initialUrgentStopCount = 1,
  children,
}: AppShellProps) {
  return (
    <WorkbenchProvider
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
  const { marketFilter, setMarketFilter, pendingCount, setPendingCounts } =
    useWorkbenchState();
  const [storeMenuOpen, setStoreMenuOpen] = useState(false);
  const storeMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/v2/proposals", { cache: "no-store" })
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
  }, [pathname, setPendingCounts]);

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

  return (
    <div className="min-h-screen bg-cream text-on-cream flex">
      {/* 固定左侧深林绿导航栏（精确 232px） */}
      <aside
        className="fixed inset-y-0 left-0 z-30 w-[232px] shrink-0 bg-store-green text-on-store-green border-r border-hairline flex flex-col"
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
            <span className="font-display text-xl font-semibold tracking-tight text-on-store-green whitespace-nowrap">
              Momcozy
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

        <div className="px-5 py-4 border-t border-hairline text-xs text-neutral-70 whitespace-nowrap">
          Momcozy 运营台
        </div>
      </aside>

      {/* 主内容区域 */}
      <div
        className="flex-1 min-w-0 flex flex-col"
        style={{ paddingLeft: "232px" }}
      >
        <header className="sticky top-0 z-20 bg-cream border-b border-hairline-cream px-6 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            {/* 左侧：站点切换按钮 + 全部/美/欧/英 */}
            <div className="flex flex-wrap items-center gap-3 min-w-0">
              <div className="relative" ref={storeMenuRef}>
                <button
                  type="button"
                  onClick={() => setStoreMenuOpen((open) => !open)}
                  aria-expanded={storeMenuOpen}
                  className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs font-medium cursor-pointer whitespace-nowrap hover:bg-forest-elevated transition-colors motion-fast"
                >
                  <StitchIcon name="storefront" size={13} className="text-gold shrink-0" />
                  <span className="whitespace-nowrap">Momcozy 美国站</span>
                  <StitchIcon name="chevronDown" size={13} className="text-neutral-70 shrink-0" />
                </button>

                {storeMenuOpen ? (
                  <div className="absolute left-0 mt-2 w-60 rounded-card bg-cream border border-hairline-cream p-2 shadow-lg z-30 space-y-1">
                    <div className="px-3 py-2 rounded-sm bg-cream-soft">
                      <div className="text-xs font-semibold text-on-cream">
                        Momcozy 美国站（当前）
                      </div>
                      <div className="font-mono text-[11px] text-on-cream-muted tabular-nums mt-0.5">
                        momcozy-us.myshopify.com
                      </div>
                    </div>
                    <div className="px-3 py-1.5 text-[11px] text-on-cream-muted">
                      仅展示当前站点数据，防止多店误操作。
                    </div>
                  </div>
                ) : null}
              </div>

              <div
                role="group"
                aria-label="站点市场筛选"
                className="inline-flex items-center gap-1 p-1 rounded-pill bg-cream-soft border border-hairline-cream"
              >
                {MARKET_OPTIONS.map((opt) => {
                  const selected = marketFilter === opt.code;
                  return (
                    <button
                      key={opt.code}
                      type="button"
                      onClick={() => setMarketFilter(opt.code)}
                      aria-pressed={selected}
                      className={[
                        "px-3 py-1 rounded-pill text-xs font-medium transition-colors motion-fast cursor-pointer whitespace-nowrap",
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

            {/* 右侧：系统正常 + 负责人 */}
            <div className="flex items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-cream-soft border border-hairline-cream text-xs text-on-cream whitespace-nowrap">
                <span className="h-2 w-2 rounded-full bg-primary shrink-0" aria-hidden="true" />
                <span className="whitespace-nowrap">系统正常</span>
              </span>

              <div className="inline-flex items-center gap-2 pl-1 pr-3 py-1 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs whitespace-nowrap">
                <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-pill bg-gold text-on-gold font-mono text-[11px] font-bold">
                  LC
                </span>
                <span className="font-medium whitespace-nowrap">L. Chen</span>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 px-6 py-6 max-w-[1440px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
