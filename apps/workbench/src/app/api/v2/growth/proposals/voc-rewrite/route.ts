import { NextResponse } from "next/server";
import type { VocRewriteProposalRequest } from "@/lib/types";
import {
  resolveRequestStoreContext,
  submitVocRewriteProposal,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const body = await parseJsonBody<VocRewriteProposalRequest>(request);
    const data = await submitVocRewriteProposal(body, ctx);
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
