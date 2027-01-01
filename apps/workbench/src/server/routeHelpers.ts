import { NextResponse } from "next/server";
import { translateUpstreamErrorDetail } from "./controlPlaneHttp";
import { ControlPlaneHttpError } from "./httpError";

export function handleRouteError(error: unknown): NextResponse {
  if (error instanceof ControlPlaneHttpError) {
    const detail =
      error.status === 403
        ? translateUpstreamErrorDetail(403, error.message, undefined, "")
        : error.message;
    return NextResponse.json({ detail }, { status: error.status });
  }
  const message = error instanceof Error ? error.message : "服务处理异常，请稍后重试";
  return NextResponse.json({ detail: message }, { status: 500 });
}

export async function parseJsonObjectBody(
  request: Request,
  options?: { allowEmpty?: boolean },
): Promise<Record<string, unknown>> {
  const allowEmpty = options?.allowEmpty ?? false;
  let rawText: string;
  try {
    rawText = await request.text();
  } catch {
    throw new ControlPlaneHttpError(400, "无法读取请求体内容");
  }

  if (!rawText.trim()) {
    if (allowEmpty) {
      return {};
    }
    throw new ControlPlaneHttpError(400, "请求体不能为空，请传入有效的 JSON 对象");
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(rawText);
  } catch {
    throw new ControlPlaneHttpError(400, "请求体 JSON 格式无效");
  }

  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new ControlPlaneHttpError(400, "请求体必须是 JSON 对象");
  }

  return parsed as Record<string, unknown>;
}

export function requireNonBlankString(
  body: Record<string, unknown>,
  key: string,
  label?: string,
): string {
  const value = body[key];
  if (typeof value !== "string" || !value.trim()) {
    throw new ControlPlaneHttpError(400, `缺少有效的 ${label ?? key} 字段`);
  }
  return value.trim();
}

export function optionalTrimmedString(
  body: Record<string, unknown>,
  key: string,
): string | undefined {
  const value = body[key];
  if (value === undefined || value === null) {
    return undefined;
  }
  if (typeof value !== "string") {
    throw new ControlPlaneHttpError(400, `${key} 字段必须是字符串`);
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : undefined;
}

export function optionalBoolean(
  body: Record<string, unknown>,
  key: string,
): boolean | undefined {
  const value = body[key];
  if (value === undefined) {
    return undefined;
  }
  if (typeof value !== "boolean") {
    throw new ControlPlaneHttpError(400, `${key} 字段必须是布尔值`);
  }
  return value;
}

export async function parseJsonBody<T>(request: Request): Promise<T> {
  const obj = await parseJsonObjectBody(request, { allowEmpty: false });
  return obj as T;
}
