import { Suspense } from "react";
import { ApprovalsView } from "@/components/ApprovalsView";
import { fetchLedger, fetchProposals } from "@/server/controlPlaneClient";

export const dynamic = "force-dynamic";

export default async function ApprovalsPage() {
  const [proposalsData, ledgerData] = await Promise.all([
    fetchProposals(),
    fetchLedger(),
  ]);

  return (
    <Suspense
      fallback={
        <div className="rounded-lg bg-cream-soft border border-hairline-cream p-8 text-sm text-on-cream-muted">
          正在加载审批队列与账本快照…
        </div>
      }
    >
      <ApprovalsView
        initialProposals={proposalsData.items}
        initialLedger={ledgerData.items}
        initialWaitpoints={ledgerData.waitpoints}
        storeDomain={proposalsData.context.myshopify_domain}
      />
    </Suspense>
  );
}
