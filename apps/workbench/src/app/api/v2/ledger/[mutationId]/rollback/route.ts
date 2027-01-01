import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitMutationRollback,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
  requireNonBlankString,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ mutationId: string }> },
): Promise<NextResponse> {
  try {
    const { mutationId } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const idempotencyKey = requireNonBlankString(raw, "idempotency_key", "idempotency_key");
    const actorId = optionalTrimmedString(raw, "actor_id");
    const reason = optionalTrimmedString(raw, "reason");
    const data = await submitMutationRollback(
      mutationId,
      { idempotency_key: idempotencyKey, actor_id: actorId, reason },
      ctx,
    );
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
