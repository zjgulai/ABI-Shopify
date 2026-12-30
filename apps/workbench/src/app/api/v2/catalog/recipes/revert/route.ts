import { NextResponse } from "next/server";
import type { CatalogRevertRequest } from "@/lib/types";
import {
  resolveRequestStoreContext,
  submitCatalogRecipeRevert,
} from "@/server/controlPlaneClient";
import { handleRouteError } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    let body: CatalogRevertRequest = {};
    try {
      body = (await request.json()) as CatalogRevertRequest;
    } catch {
      body = {};
    }
    const data = await submitCatalogRecipeRevert(body, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
