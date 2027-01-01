import { NextResponse } from "next/server";
import type { FinancePeriod } from "@/lib/types";
import {
  fetchFinanceReconciliation,
  resolveRequestStoreContext,
} from "@/server/controlPlaneClient";
import { handleRouteError } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const url = new URL(request.url);
    const rawPeriod = url.searchParams.get("period") ?? "today";
    const period: FinancePeriod =
      rawPeriod === "7d" || rawPeriod === "month" ? rawPeriod : "today";
    const data = await fetchFinanceReconciliation(period, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
