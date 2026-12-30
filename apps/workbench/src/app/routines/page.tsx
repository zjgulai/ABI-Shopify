import { RoutinesView } from "@/components/RoutinesView";
import {
  fetchFulfillmentOverview,
  fetchRoutinesOverview,
} from "@/server/controlPlaneClient";

export const dynamic = "force-dynamic";

export default async function RoutinesPage() {
  const [routines, fulfillment] = await Promise.all([
    fetchRoutinesOverview(),
    fetchFulfillmentOverview(),
  ]);

  return (
    <RoutinesView
      initialRoutines={routines}
      initialFulfillment={fulfillment}
    />
  );
}
