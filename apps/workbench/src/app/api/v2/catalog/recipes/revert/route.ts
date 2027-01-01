import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitCatalogRecipeRevert,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: true });
    const actorId = optionalTrimmedString(raw, "actor_id");
    const data = await submitCatalogRecipeRevert({ actor_id: actorId }, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
