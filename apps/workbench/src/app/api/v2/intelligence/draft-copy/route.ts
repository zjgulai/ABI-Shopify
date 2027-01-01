import { NextResponse } from "next/server";
import { resolveRequestStoreContext } from "@/server/packLoader";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";
import { submitControlledDraftCopy } from "@/server/wave11ProxyClient";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: true });
    const result = await submitControlledDraftCopy(raw, ctx);
    return NextResponse.json(result.payload, { status: result.status });
  } catch (error) {
    return handleRouteError(error);
  }
}
