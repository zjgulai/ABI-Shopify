import { NextResponse } from "next/server";
import {
  resolveRequestStoreContext,
  submitOnboardingRecommend,
} from "@/server/controlPlaneClient";
import { parseOnboardingProfileInput } from "@/server/onboardingLocal";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const profile = parseOnboardingProfileInput(raw);
    const data = await submitOnboardingRecommend(profile, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
