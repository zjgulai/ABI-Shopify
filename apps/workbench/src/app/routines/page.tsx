import { RoutinesView } from "@/components/RoutinesView";
import {
  fetchFulfillmentOverview,
  fetchRoutinesOverview,
} from "@/server/controlPlaneClient";
import { resolveServerPageContext } from "@/server/packLoader";

export const dynamic = "force-dynamic";

export default async function RoutinesPage() {
  const ctx = await resolveServerPageContext();
  const [routines, fulfillment] = await Promise.all([
    fetchRoutinesOverview(ctx),
    fetchFulfillmentOverview(ctx),
  ]);

  return (
    <RoutinesView
      initialRoutines={routines}
      initialFulfillment={fulfillment}
    />
  );
}
