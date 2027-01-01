import { NextResponse } from "next/server";
import {
  fetchGovernanceSopSearch,
  resolveRequestStoreContext,
} from "@/server/controlPlaneClient";
import { handleRouteError } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const url = new URL(request.url);
    const q = url.searchParams.get("q") ?? "";
    const group = url.searchParams.get("group") ?? "";
    const data = await fetchGovernanceSopSearch(q, group, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
