import { NextResponse } from "next/server";
import { resolveRequestStoreContext } from "@/server/packLoader";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
  requireNonBlankString,
} from "@/server/routeHelpers";
import { submitAddressFixProposal } from "@/server/wave10ProxyClient";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const orderId = requireNonBlankString(raw, "order_id", "order_id");
    const suggestedAddress = optionalTrimmedString(raw, "suggested_address");
    const actorId = optionalTrimmedString(raw, "actor_id");
    const data = await submitAddressFixProposal(
      { order_id: orderId, suggested_address: suggestedAddress, actor_id: actorId },
      ctx,
    );
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
