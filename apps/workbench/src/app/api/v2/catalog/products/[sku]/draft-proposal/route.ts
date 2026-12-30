import { NextResponse } from "next/server";
import type { ProductDraftProposalRequest } from "@/lib/types";
import {
  resolveRequestStoreContext,
  submitProductDraftProposal,
} from "@/server/controlPlaneClient";
import { handleRouteError, parseJsonBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ sku: string }> },
): Promise<NextResponse> {
  try {
    const { sku } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const body = await parseJsonBody<ProductDraftProposalRequest>(request);
    const data = await submitProductDraftProposal(sku, body, ctx);
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
