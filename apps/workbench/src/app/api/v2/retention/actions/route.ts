import { NextResponse } from "next/server";
import type { RetentionActionRequest } from "@/lib/types";
import {
  ControlPlaneHttpError,
  resolveRequestStoreContext,
  submitRetentionAction,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

const ALLOWED_ACTION_TYPES = new Set([
  "consumable_recall",
  "postpartum_bundle",
  "skip_winback",
  "upsell_optimize",
]);

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const actionKey = optionalTrimmedString(raw, "action_key");
    const actionType = optionalTrimmedString(raw, "action_type");
    const targetId = optionalTrimmedString(raw, "target_id");
    const title = optionalTrimmedString(raw, "title");
    const note = optionalTrimmedString(raw, "note");

    if (!actionKey && !actionType) {
      throw new ControlPlaneHttpError(400, "缺少有效的 action_key 或 action_type 字段");
    }

    if (actionType && !ALLOWED_ACTION_TYPES.has(actionType)) {
      throw new ControlPlaneHttpError(400, "action_type 参数不受支持");
    }

    if (!actionKey && !targetId) {
      throw new ControlPlaneHttpError(400, "缺少有效的 target_id 字段");
    }

    const payload: RetentionActionRequest = {
      action_key: actionKey,
      action_type: actionType as RetentionActionRequest["action_type"],
      target_id: targetId,
      title,
      note,
    };
    const data = await submitRetentionAction(payload, ctx);
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
