import { NextResponse } from "next/server";
import type { AdActionProposalRequest } from "@/lib/types";
import {
  resolveRequestStoreContext,
  submitAdActionProposal,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const body = await parseJsonBody<AdActionProposalRequest>(request);
    const data = await submitAdActionProposal(body, ctx);
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
