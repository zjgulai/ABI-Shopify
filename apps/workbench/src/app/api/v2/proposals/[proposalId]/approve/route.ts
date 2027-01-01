import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitProposalApproval,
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
  context: { params: Promise<{ proposalId: string }> },
): Promise<NextResponse> {
  try {
    const { proposalId } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const idempotencyKey = requireNonBlankString(raw, "idempotency_key", "idempotency_key");
    const actorId = optionalTrimmedString(raw, "actor_id");
    const comment = optionalTrimmedString(raw, "comment");
    const data = await submitProposalApproval(
      proposalId,
      { idempotency_key: idempotencyKey, actor_id: actorId, comment },
      ctx,
    );
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
