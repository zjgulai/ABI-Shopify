import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitProductDraftProposal,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalBoolean,
  optionalTrimmedString,
  parseJsonObjectBody,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  context: { params: Promise<{ sku: string }> },
): Promise<NextResponse> {
  try {
    const { sku } = await context.params;
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: true });
    const data = await submitProductDraftProposal(
      sku,
      {
        actor_id: optionalTrimmedString(raw, "actor_id"),
        material_name: optionalTrimmedString(raw, "material_name"),
        size_spec: optionalTrimmedString(raw, "size_spec"),
        material_cert_verified: optionalBoolean(raw, "material_cert_verified"),
        specs_verified: optionalBoolean(raw, "specs_verified"),
      },
      ctx,
    );
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
