import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitFulfillmentClearancePropose,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ sku: string }> },
): Promise<NextResponse> {
  try {
    const { sku } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    await parseJsonObjectBody(request, { allowEmpty: true });
    const data = await submitFulfillmentClearancePropose(sku, ctx);
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
