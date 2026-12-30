import { NextResponse } from "next/server";
import type { RollbackMutationRequest } from "@/lib/types";
import {
  resolveRequestStoreContext,
  submitMutationRollback,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ mutationId: string }> },
): Promise<NextResponse> {
  try {
    const { mutationId } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const body = await parseJsonBody<RollbackMutationRequest>(request);
    const data = await submitMutationRollback(mutationId, body, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
