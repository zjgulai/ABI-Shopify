import { GovernanceView } from "@/components/GovernanceView";
import { fetchGovernanceOverview, fetchLedger } from "@/server/controlPlaneClient";
import { resolveServerPageContext } from "@/server/packLoader";

export const dynamic = "force-dynamic";

export default async function GovernancePage() {
  const ctx = await resolveServerPageContext();
  const [governance, ledger] = await Promise.all([
    fetchGovernanceOverview(ctx),
    fetchLedger(ctx),
  ]);

  return (
    <GovernanceView
      initialData={governance}
      initialLedger={ledger}
    />
  );
}
