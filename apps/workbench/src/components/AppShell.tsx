"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, type ReactNode } from "react";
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
  { href: "/cockpit", label: "经营驾驶舱与 360", icon: "cockpit" },
  { href: "/approvals", label: "审批与变更中心", icon: "approvals", showBadge: true },
  { href: "/catalog", label: "商品与数据治理台", icon: "catalog" },
  { href: "/growth", label: "增长与声音闭环", icon: "growth" },
  { href: "/routines", label: "例程与守望中心", icon: "routines" },
  { href: "/governance", label: "治理与知识底座", icon: "governance" },
];

const MARKET_OPTIONS: { code: MarketCode; label: string }[] = [
  { code: "ALL", label: "All Markets" },
  { code: "US", label: "US" },
  { code: "EU", label: "EU" },
  { code: "UK", label: "UK" },
];

interface AppShellProps {
  initialPendingCount?: number;
  initialPendingL2Count?: number;
  children: ReactNode;
}

export function AppShell({
  initialPendingCount = 5,
  initialPendingL2Count = 4,
  children,
}: AppShellProps) {
  return (
    <WorkbenchProvider
      initialPendingCount={initialPendingCount}
      initialPendingL2Count={initialPendingL2Count}
    >
      <AppShellFrame>{children}</AppShellFrame>
    </WorkbenchProvider>
  );
}

function AppShellFrame({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { marketFilter, setMarketFilter, pendingCount, setPendingCounts } =
    useWorkbenchState();

  useEffect(() => {
    let active = true;
    fetch("/api/v2/proposals", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then((payload: { pending_count?: number; pending_l2_count?: number } | null) => {
        if (!active || !payload) {
          return;
        }
        if (
          typeof payload.pending_count === "number" &&
          typeof payload.pending_l2_count === "number"
        ) {
          setPendingCounts(payload.pending_count, payload.pending_l2_count);
        }
      })
      .catch(() => {
        // Fallback keeps SSR-seeded count when offline during static checks.
      });
    return () => {
      active = false;
    };
  }, [pathname, setPendingCounts]);

  return (
    <div className="min-h-screen bg-cream text-on-cream flex">
      {/* Left Fixed Store Green Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 w-64 bg-store-green text-on-store-green border-r border-hairline flex flex-col">
        <div className="px-5 pt-6 pb-5 border-b border-hairline">
          <Link href="/cockpit" className="block group focus:outline-none">
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-pill bg-primary text-on-primary border border-primary-80/30">
                <StitchIcon name="shield" size={16} />
              </span>
              <div>
                <div className="font-display text-lg font-semibold leading-tight tracking-tight text-on-store-green">
                  ABI-Shopify OS
                </div>
                <div className="text-[11px] uppercase tracking-[0.12em] text-neutral-70">
                  Autonomous DTC
                </div>
              </div>
            </div>
          </Link>
        </div>

        <nav aria-label="主导航" className="flex-1 px-3 py-5 flex flex-col gap-1.5 overflow-y-auto workbench-scroll-dark">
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
                  "flex items-center justify-between gap-2 px-3.5 py-2.5 rounded-pill text-sm font-medium transition-colors motion-fast border",
                  isActive
                    ? "bg-forest-elevated text-on-store-green border-primary-80/40"
                    : "text-neutral-90/85 border-transparent hover:bg-neutral-20 hover:text-on-store-green hover:border-hairline",
                ].join(" ")}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <StitchIcon
                    name={item.icon}
                    size={16}
                    className={isActive ? "text-primary-80 shrink-0" : "text-neutral-70 shrink-0"}
                  />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.showBadge ? (
                  <span
                    data-testid="approvals-badge"
                    className="inline-flex min-w-6 h-5 items-center justify-center px-2 rounded-pill bg-gold text-on-gold font-mono text-xs font-semibold tabular-nums"
                  >
                    {pendingCount}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>

        <div className="px-5 py-4 border-t border-hairline bg-neutral-10/40 text-xs">
          <div className="text-neutral-70 tracking-wide">首期标杆品牌</div>
          <div className="mt-0.5 font-medium text-on-store-green">Momcozy 全球独立站</div>
          <div className="mt-1.5 font-mono text-[11px] text-primary-80 tabular-nums">
            Ledger Snapshot v2.4.1
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 pl-64 min-w-0 flex flex-col">
        {/* Global Top Bar */}
        <header className="sticky top-0 z-20 bg-cream border-b border-hairline-cream px-6 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            {/* Left: Store Isolation Lock + Markets Filter */}
            <div className="flex flex-wrap items-center gap-3 min-w-0">
              <div
                className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs"
                title="PostgreSQL RLS 双键硬隔离锁定"
              >
                <StitchIcon name="lock" size={13} className="text-gold shrink-0" />
                <span className="font-medium">Momcozy · US Store</span>
                <span className="font-mono text-neutral-70 hidden sm:inline">
                  (momcozy-us.myshopify.com)
                </span>
              </div>

              <div
                role="group"
                aria-label="市场范围筛选"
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
                        "px-3 py-1 rounded-pill text-xs font-medium transition-colors motion-fast cursor-pointer",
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

            {/* Right: Runtime Health + Operator Identity */}
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-cream-soft border border-hairline-cream text-xs text-on-cream">
                <StitchIcon name="pulse" size={13} className="text-primary" />
                <span>API 限流余量</span>
                <span className="font-mono font-semibold tabular-nums text-primary">86%</span>
              </span>

              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-cream-soft border border-hairline-cream text-xs text-on-cream">
                <span className="h-2 w-2 rounded-full bg-primary" aria-hidden="true" />
                <span>Egress 白名单正常</span>
              </span>

              <div className="inline-flex items-center gap-2 pl-1 pr-3 py-1 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs">
                <span className="inline-flex h-6 w-6 items-center justify-center rounded-pill bg-gold text-on-gold font-mono text-[11px] font-bold">
                  LC
                </span>
                <span className="font-medium">L. Chen · 运营官</span>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 px-6 py-6 max-w-[1480px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
