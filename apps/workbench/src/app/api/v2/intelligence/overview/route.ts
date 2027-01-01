import { NextResponse } from "next/server";
import { resolveRequestStoreContext } from "@/server/packLoader";
import { handleRouteError } from "@/server/routeHelpers";
import { fetchSmartLearningOverview } from "@/server/wave11ProxyClient";

export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const data = await fetchSmartLearningOverview(ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
