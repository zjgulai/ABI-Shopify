import { NextResponse } from "next/server";
import type { StrategyMediaPackageDraftRequest } from "@/lib/types";
import {
  ControlPlaneHttpError,
  resolveRequestStoreContext,
  submitCatalogStrategyMediaPackageDraft,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

function optionalStringArray(
  body: Record<string, unknown>,
  key: string,
): string[] | undefined {
  const val = body[key];
  if (val === undefined || val === null) {
    return undefined;
  }
  if (!Array.isArray(val) || !val.every((entry) => typeof entry === "string")) {
    throw new ControlPlaneHttpError(400, `${key} 字段必须是字符串数组`);
  }
  return val;
}

function optionalNumberArray(
  body: Record<string, unknown>,
  key: string,
): number[] | undefined {
  const val = body[key];
  if (val === undefined || val === null) {
    return undefined;
  }
  if (
    !Array.isArray(val) ||
    !val.every((entry) => typeof entry === "number" && Number.isFinite(entry))
  ) {
    throw new ControlPlaneHttpError(400, `${key} 字段必须是数字数组`);
  }
  return val;
}

function optionalNumber(
  body: Record<string, unknown>,
  key: string,
): number | undefined {
  const val = body[key];
  if (val === undefined || val === null) {
    return undefined;
  }
  if (typeof val !== "number" || !Number.isFinite(val)) {
    throw new ControlPlaneHttpError(400, `${key} 字段必须是数字`);
  }
  return val;
}

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: true });

    if (
      raw.core_selling_point !== undefined &&
      raw.core_selling_point !== null &&
      typeof raw.core_selling_point !== "string"
    ) {
      throw new ControlPlaneHttpError(400, "core_selling_point 字段必须是字符串");
    }

    const payload: StrategyMediaPackageDraftRequest = {
      sku: optionalTrimmedString(raw, "sku"),
      core_selling_point:
        typeof raw.core_selling_point === "string"
          ? raw.core_selling_point
          : undefined,
      selling_points: optionalStringArray(raw, "selling_points"),
      target_price: optionalNumber(raw, "target_price"),
      coupon_discount_pct: optionalNumber(raw, "coupon_discount_pct"),
      video_durations_sec: optionalNumberArray(raw, "video_durations_sec"),
      video_scripts: optionalStringArray(raw, "video_scripts"),
      actor_id: optionalTrimmedString(raw, "actor_id"),
    };

    const data = await submitCatalogStrategyMediaPackageDraft(payload, ctx);
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
