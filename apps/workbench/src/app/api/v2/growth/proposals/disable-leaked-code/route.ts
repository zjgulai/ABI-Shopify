import { NextResponse } from "next/server";
import { resolveRequestStoreContext } from "@/server/packLoader";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
  requireNonBlankString,
} from "@/server/routeHelpers";
import { submitDisableLeakedCode } from "@/server/wave10ProxyClient";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const code = requireNonBlankString(raw, "code", "code");
    const reason = optionalTrimmedString(raw, "reason");
    const actorId = optionalTrimmedString(raw, "actor_id");
    const data = await submitDisableLeakedCode(
      { code, reason, actor_id: actorId },
      ctx,
    );
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
