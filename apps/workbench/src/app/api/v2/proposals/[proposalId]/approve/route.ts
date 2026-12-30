import { NextResponse } from "next/server";
import type { ApproveProposalRequest } from "@/lib/types";
import {
  resolveRequestStoreContext,
  submitProposalApproval,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ proposalId: string }> },
): Promise<NextResponse> {
  try {
    const { proposalId } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const body = await parseJsonBody<ApproveProposalRequest>(request);
    const data = await submitProposalApproval(proposalId, body, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
