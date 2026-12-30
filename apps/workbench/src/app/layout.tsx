import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppShell } from "@/components/AppShell";
import { fetchProposals } from "@/server/controlPlaneClient";
import "../styles/tokens.css";

export const metadata: Metadata = {
  title: "ABI-Shopify OS — 多店铺智能经营工作台",
  description: "面向多租户、多品牌与多店铺的经营驾驶舱与审批变更控制面（禁用纯白与渐变）。",
};

export const dynamic = "force-dynamic";

export default async function RootLayout({ children }: { children: ReactNode }) {
  let pendingCount = 5;
  let pendingL2Count = 4;
  try {
    const proposals = await fetchProposals();
    pendingCount = proposals.pending_count;
    pendingL2Count = proposals.pending_l2_count;
  } catch {
    // Keep benchmark defaults if upstream control-plane is temporarily unreachable.
  }

  return (
    <html lang="zh-CN">
      <body>
        <AppShell
          initialPendingCount={pendingCount}
          initialPendingL2Count={pendingL2Count}
        >
          {children}
        </AppShell>
      </body>
    </html>
  );
}
