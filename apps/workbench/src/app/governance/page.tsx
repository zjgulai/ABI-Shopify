import { GovernanceView } from "@/components/GovernanceView";
import { fetchGovernanceOverview, fetchLedger } from "@/server/controlPlaneClient";

export const dynamic = "force-dynamic";

export default async function GovernancePage() {
  const [governance, ledger] = await Promise.all([
    fetchGovernanceOverview(),
    fetchLedger(),
  ]);

  return (
    <GovernanceView
      initialData={governance}
      initialLedger={ledger}
    />
  );
}
