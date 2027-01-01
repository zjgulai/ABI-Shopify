import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitGovernanceSyncSources,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    await parseJsonObjectBody(request, { allowEmpty: true });
    const data = await submitGovernanceSyncSources(ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
