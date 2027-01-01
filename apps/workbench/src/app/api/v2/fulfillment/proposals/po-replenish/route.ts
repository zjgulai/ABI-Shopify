import { NextResponse } from "next/server";
import { ControlPlaneHttpError } from "@/server/httpError";
import { resolveRequestStoreContext } from "@/server/packLoader";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
  requireNonBlankString,
} from "@/server/routeHelpers";
import { submitPoReplenishProposal } from "@/server/wave10ProxyClient";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const sku = requireNonBlankString(raw, "sku", "sku");
    const actorId = optionalTrimmedString(raw, "actor_id");
    let poQty: number | undefined;
    if (raw.po_qty !== undefined && raw.po_qty !== null) {
      if (typeof raw.po_qty !== "number" || !Number.isFinite(raw.po_qty) || raw.po_qty <= 0) {
        throw new ControlPlaneHttpError(400, "po_qty 必须是正整数");
      }
      poQty = Math.round(raw.po_qty);
    }
    const data = await submitPoReplenishProposal(
      { sku, po_qty: poQty, actor_id: actorId },
      ctx,
    );
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
