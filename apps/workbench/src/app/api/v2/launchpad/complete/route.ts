import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitLaunchpadComplete,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers, undefined, { forLaunchpad: true });
    await parseJsonObjectBody(request, { allowEmpty: true });
    const data = await submitLaunchpadComplete(ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
