import { NextResponse } from "next/server";
import {
  ControlPlaneHttpError,
  resolveRequestStoreContext,
  submitProposalRejection,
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
    const mode = requireNonBlankString(raw, "mode", "mode");
    if (mode !== "REJECT" && mode !== "RETURN_FOR_REWRITE") {
      throw new ControlPlaneHttpError(400, "mode 仅支持 REJECT 或 RETURN_FOR_REWRITE");
    }
    const comment = optionalTrimmedString(raw, "comment") ?? "";
    if (mode === "RETURN_FOR_REWRITE" && !comment) {
      throw new ControlPlaneHttpError(400, "打回重写必须填写 comment 修改意见");
    }
    const actorId = optionalTrimmedString(raw, "actor_id");
    const data = await submitProposalRejection(
      proposalId,
      { mode, comment, actor_id: actorId },
      ctx,
    );
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
