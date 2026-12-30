import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppShell } from "@/components/AppShell";
import { fetchProposals } from "@/server/controlPlaneClient";
import "../styles/tokens.css";

export const metadata: Metadata = {
  title: "Momcozy 运营台 — 店铺经营与审批工作台",
  description: "面向店铺日常经营的概览、审批、商品管理与广告评价工作台（禁用纯白与渐变）。",
};

export const dynamic = "force-dynamic";

export default async function RootLayout({ children }: { children: ReactNode }) {
  let pendingCount = 5;
  let pendingL2Count = 4;
  let urgentStopCount = 1;
  try {
    const proposals = await fetchProposals();
    pendingCount = proposals.pending_count;
    pendingL2Count = proposals.pending_l2_count;
    urgentStopCount = proposals.urgent_ad_stop_count ?? 1;
  } catch {
    // 服务暂不可用时保留默认展示数量。
  }

  return (
    <html lang="zh-CN">
      <body>
        <AppShell
          initialPendingCount={pendingCount}
          initialPendingL2Count={pendingL2Count}
          initialUrgentStopCount={urgentStopCount}
        >
          {children}
        </AppShell>
      </body>
    </html>
  );
}
