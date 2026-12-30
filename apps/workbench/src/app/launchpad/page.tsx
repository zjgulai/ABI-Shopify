import { LaunchpadView } from "@/components/LaunchpadView";
import { fetchLaunchpadState } from "@/server/controlPlaneClient";
import { toStoreContext } from "@/server/wave4SeedData";

export const dynamic = "force-dynamic";

export default async function LaunchpadPage() {
  const initialState = await fetchLaunchpadState(toStoreContext("str_momcozy_ca"));
  return <LaunchpadView initialState={initialState} />;
}
