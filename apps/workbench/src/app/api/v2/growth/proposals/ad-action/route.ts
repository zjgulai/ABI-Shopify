import { NextResponse } from "next/server";
import {
  ControlPlaneHttpError,
  resolveRequestStoreContext,
  submitAdActionProposal,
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
    const adGroupId = requireNonBlankString(raw, "ad_group_id", "ad_group_id");
    const action = requireNonBlankString(raw, "action", "action");
    if (action !== "pause" && action !== "reduce" && action !== "scale") {
      throw new ControlPlaneHttpError(400, "action 仅支持 pause、reduce 或 scale");
    }
    const actorId = optionalTrimmedString(raw, "actor_id");
    const data = await submitAdActionProposal(
      { ad_group_id: adGroupId, action, actor_id: actorId },
      ctx,
    );
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
