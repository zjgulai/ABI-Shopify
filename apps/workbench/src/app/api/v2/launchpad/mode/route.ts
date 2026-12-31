import { NextResponse } from "next/server";
import {
  ControlPlaneHttpError,
  resolveRequestStoreContext,
  submitLaunchpadMode,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  parseJsonObjectBody,
  requireNonBlankString,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers, undefined, { forLaunchpad: true });
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const mode = requireNonBlankString(raw, "mode", "mode");
    if (mode !== "new_store" && mode !== "migration") {
      throw new ControlPlaneHttpError(400, "mode 仅支持 new_store 或 migration");
    }
    const data = await submitLaunchpadMode(mode, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
