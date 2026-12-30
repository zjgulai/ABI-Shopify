import { NextResponse } from "next/server";
import { fetchCockpitOverview, resolveRequestStoreContext } from "@/server/controlPlaneClient";
import { handleRouteError } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const data = await fetchCockpitOverview(ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
