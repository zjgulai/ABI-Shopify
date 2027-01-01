import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitVocRewriteProposal,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
  requireNonBlankString,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const clusterId = requireNonBlankString(raw, "cluster_id", "cluster_id");
    const actorId = optionalTrimmedString(raw, "actor_id");
    const data = await submitVocRewriteProposal(
      { cluster_id: clusterId, actor_id: actorId },
      ctx,
    );
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
