import { CockpitView } from "@/components/CockpitView";
import { fetchCockpitOverview } from "@/server/controlPlaneClient";

export const dynamic = "force-dynamic";

export default async function CockpitPage() {
  const overview = await fetchCockpitOverview();
  return <CockpitView overview={overview} />;
}
