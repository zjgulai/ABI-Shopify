import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitFulfillmentReturnRoute,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ category: string }> },
): Promise<NextResponse> {
  try {
    const { category } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    await parseJsonObjectBody(request, { allowEmpty: true });
    const data = await submitFulfillmentReturnRoute(category, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
