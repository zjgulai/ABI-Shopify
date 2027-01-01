import { NextResponse } from "next/server";
import { ControlPlaneHttpError } from "@/server/httpError";
import {
  buildOperatorCookieOptions,
  createSignedOperatorCookieValue,
  getOperatorById,
  OPERATOR_ROSTER,
  OPERATOR_SESSION_COOKIE_NAME,
  resolveOperatorFromRequest,
} from "@/server/operatorSession";
import { handleRouteError, parseJsonObjectBody } from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<NextResponse> {
  try {
    const session = resolveOperatorFromRequest(request.headers);
    return NextResponse.json(session, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const current = resolveOperatorFromRequest(request.headers);
    if (!current.can_switch) {
      throw new ControlPlaneHttpError(
        403,
        "当前身份由统一登录系统托管，无法手动切换岗位",
      );
    }

    const body = await parseJsonObjectBody(request, { allowEmpty: false });
    const rawId =
      typeof body.operatorId === "string"
        ? body.operatorId.trim()
        : typeof body.operator_id === "string"
          ? body.operator_id.trim()
          : "";
    const target = getOperatorById(rawId);
    if (!target) {
      throw new ControlPlaneHttpError(
        400,
        "请选择有效的操作身份（运营专员、审批主管或站点管理员）",
      );
    }

    const signedValue = createSignedOperatorCookieValue(target.operator_id);
    const response = NextResponse.json(
      {
        operator: target,
        operators: [...OPERATOR_ROSTER],
        source: "signed_session",
        can_switch: true,
      },
      { status: 200 },
    );
    response.cookies.set(
      OPERATOR_SESSION_COOKIE_NAME,
      signedValue,
      buildOperatorCookieOptions(request.headers, request.url),
    );
    return response;
  } catch (error) {
    return handleRouteError(error);
  }
}
