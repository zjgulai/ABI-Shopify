import { NextResponse } from "next/server";
import { resolveRequestStoreContext } from "@/server/packLoader";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";
import { submitReverifyLearn } from "@/server/wave11ProxyClient";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const data = await submitReverifyLearn(raw, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
