import { NextResponse } from "next/server";
import { resolveRequestStoreContext } from "@/server/packLoader";
import { handleRouteError } from "@/server/routeHelpers";
import { fetchSupplyDefense } from "@/server/wave10ProxyClient";

export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const data = await fetchSupplyDefense(ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
