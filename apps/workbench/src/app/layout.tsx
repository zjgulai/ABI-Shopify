import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppShell } from "@/components/AppShell";
import { fetchProposals } from "@/server/controlPlaneClient";
import { resolveServerOperatorSession } from "@/server/operatorSession";
import {
  resolvePackForContext,
  resolveServerPageContext,
  toBrandSummary,
} from "@/server/packLoader";
import "../styles/tokens.css";

export const dynamic = "force-dynamic";

export async function generateMetadata(): Promise<Metadata> {
  const ctx = await resolveServerPageContext();
  const { brand } = resolvePackForContext(ctx);
  return {
    title: `${brand.workbench_title} — 店铺经营与审批工作台`,
    description: "面向店铺日常经营的概览、审批、商品管理与广告评价工作台（禁用纯白与渐变）。",
  };
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const [ctx, operatorSession] = await Promise.all([
    resolveServerPageContext(),
    resolveServerOperatorSession(),
  ]);
  const { brand } = resolvePackForContext(ctx);
  const initialBrand = toBrandSummary(brand);

  let pendingCount = 5;
  let pendingL2Count = 4;
  let urgentStopCount = 1;
  try {
    const proposals = await fetchProposals(ctx);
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
          initialBrand={initialBrand}
          initialStoreId={ctx.store_id}
          initialPendingCount={pendingCount}
          initialPendingL2Count={pendingL2Count}
          initialUrgentStopCount={urgentStopCount}
          initialOperator={operatorSession.operator}
          initialOperators={operatorSession.operators}
          initialCanSwitchOperator={operatorSession.can_switch}
        >
          {children}
        </AppShell>
      </body>
    </html>
  );
}
