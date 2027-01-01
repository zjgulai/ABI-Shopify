import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitRoutineToggle,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalBoolean,
  parseJsonObjectBody,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ routineId: string }> },
): Promise<NextResponse> {
  try {
    const { routineId } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: true });
    const enabled = optionalBoolean(raw, "enabled");
    const data = await submitRoutineToggle(routineId, enabled, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
