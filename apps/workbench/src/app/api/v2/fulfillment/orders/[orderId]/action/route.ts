import { NextResponse } from "next/server";
import {
  ControlPlaneHttpError,
  resolveRequestStoreContext,
  submitFulfillmentOrderAction,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
  requireNonBlankString,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

const ALLOWED_ORDER_ACTIONS = new Set([
  "verify_release",
  "hold_review",
  "escalate_3pl",
  "HOLD",
  "RELEASE",
  "VERIFY",
  "ESCALATE_3PL",
]);

export async function POST(
  request: Request,
  context: { params: Promise<{ orderId: string }> },
): Promise<NextResponse> {
  try {
    const { orderId } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const rawAction = requireNonBlankString(raw, "action", "action");
    const matched = ALLOWED_ORDER_ACTIONS.has(rawAction)
      ? rawAction
      : ALLOWED_ORDER_ACTIONS.has(rawAction.toUpperCase())
        ? rawAction.toUpperCase()
        : ALLOWED_ORDER_ACTIONS.has(rawAction.toLowerCase())
          ? rawAction.toLowerCase()
          : null;
    if (!matched) {
      throw new ControlPlaneHttpError(
        400,
        "action 仅支持 verify_release/hold_review/escalate_3pl 或 HOLD/RELEASE/VERIFY/ESCALATE_3PL",
      );
    }
    const note = optionalTrimmedString(raw, "note");
    const data = await submitFulfillmentOrderAction(
      orderId,
      {
        action: matched as
          | "verify_release"
          | "hold_review"
          | "escalate_3pl"
          | "HOLD"
          | "RELEASE"
          | "VERIFY"
          | "ESCALATE_3PL",
        note,
      },
      ctx,
    );
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
