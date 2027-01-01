"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { StitchIcon, type StitchIconName } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

interface MobileNavEntry {
  to: string;
  caption: string;
  icon: StitchIconName;
  badge?: boolean;
}

const MOBILE_ENTRIES: MobileNavEntry[] = [
  { to: "/cockpit", caption: "概览", icon: "cockpit" },
  { to: "/approvals", caption: "待确认", icon: "approvals", badge: true },
  { to: "/catalog", caption: "商品", icon: "catalog" },
  { to: "/routines", caption: "巡检", icon: "routines" },
];

export function MobileBottomNav() {
  const pathname = usePathname();
  const { pendingCount } = useWorkbenchState();

  return (
    <nav
      aria-label="手机端底部导航"
      className="fixed inset-x-0 bottom-0 z-40 md:hidden bg-store-green border-t border-hairline px-2 pt-2 pb-[calc(0.5rem+env(safe-area-inset-bottom))]"
    >
      <div className="grid grid-cols-4 gap-1">
        {MOBILE_ENTRIES.map((entry) => {
          const isActive =
            pathname === entry.to || (entry.to === "/cockpit" && pathname === "/");
          return (
            <Link
              key={entry.to}
              href={entry.to}
              aria-current={isActive ? "page" : undefined}
              className={[
                "relative flex flex-col items-center justify-center gap-0.5 py-1.5 rounded-pill text-[11px] font-semibold transition-colors motion-fast whitespace-nowrap",
                isActive
                  ? "bg-forest-elevated text-primary-80 border border-primary-80/40"
                  : "text-neutral-90/80 border border-transparent",
              ].join(" ")}
            >
              <StitchIcon name={entry.icon} size={17} />
              <span>{entry.caption}</span>
              {entry.badge && pendingCount > 0 ? (
                <span className="absolute top-0.5 right-3 inline-flex min-w-4 h-4 items-center justify-center px-1 rounded-pill bg-gold text-on-gold font-mono text-[10px] font-bold tabular-nums">
                  {pendingCount}
                </span>
              ) : null}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
