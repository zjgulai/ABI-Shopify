import { GrowthView } from "@/components/GrowthView";
import { fetchGrowthOverview } from "@/server/controlPlaneClient";
import { resolveServerPageContext } from "@/server/packLoader";

export const dynamic = "force-dynamic";

export default async function GrowthPage() {
  const ctx = await resolveServerPageContext();
  const growth = await fetchGrowthOverview(ctx);
  return <GrowthView initialData={growth} />;
}
