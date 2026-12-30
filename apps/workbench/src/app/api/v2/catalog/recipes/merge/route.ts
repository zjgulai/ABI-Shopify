import { NextResponse } from "next/server";
import type { CatalogMergeRequest } from "@/lib/types";
import {
  resolveRequestStoreContext,
  submitCatalogRecipeMerge,
} from "@/server/controlPlaneClient";
import { handleRouteError } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    let body: CatalogMergeRequest = {};
    try {
      body = (await request.json()) as CatalogMergeRequest;
    } catch {
      body = {};
    }
    const data = await submitCatalogRecipeMerge(body, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
