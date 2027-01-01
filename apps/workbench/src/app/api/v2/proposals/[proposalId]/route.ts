import { NextResponse } from "next/server";
import { fetchProposalById, resolveRequestStoreContext } from "@/server/controlPlaneClient";
import { handleRouteError } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function GET(
  request: Request,
  context: { params: Promise<{ proposalId: string }> },
): Promise<NextResponse> {
  try {
    const { proposalId } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const data = await fetchProposalById(proposalId, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
