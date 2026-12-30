import { NextResponse } from "next/server";
import { ControlPlaneHttpError } from "./controlPlaneClient";

export function handleRouteError(error: unknown): NextResponse {
  if (error instanceof ControlPlaneHttpError) {
    return NextResponse.json({ detail: error.message }, { status: error.status });
  }
  const message = error instanceof Error ? error.message : "Internal BFF error";
  return NextResponse.json({ detail: message }, { status: 500 });
}

export async function parseJsonBody<T>(request: Request): Promise<T> {
  try {
    return (await request.json()) as T;
  } catch {
    throw new ControlPlaneHttpError(400, "Invalid JSON request body");
  }
}
