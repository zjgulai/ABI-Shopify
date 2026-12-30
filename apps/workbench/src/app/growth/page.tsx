import { GrowthView } from "@/components/GrowthView";
import { fetchGrowthOverview } from "@/server/controlPlaneClient";

export const dynamic = "force-dynamic";

export default async function GrowthPage() {
  const growth = await fetchGrowthOverview();
  return <GrowthView initialData={growth} />;
}
