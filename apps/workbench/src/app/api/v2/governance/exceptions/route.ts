import { NextResponse } from "next/server";
import {
  ControlPlaneHttpError,
  resolveRequestStoreContext,
  submitGovernanceException,
} from "@/server/controlPlaneClient";
import {
  handleRouteError,
  optionalTrimmedString,
  parseJsonObjectBody,
} from "@/server/routeHelpers";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: false });
    const scopeLabel = optionalTrimmedString(raw, "scope_label");
    const fieldRule = optionalTrimmedString(raw, "field_rule");
    const targetField = optionalTrimmedString(raw, "target_field");
    const ruleCode = optionalTrimmedString(raw, "rule_code");
    const reasonCode = optionalTrimmedString(raw, "reason_code");
    const approvedBy = optionalTrimmedString(raw, "approved_by");
    const expiresRaw = raw["expires_at"];
    if (expiresRaw !== undefined && expiresRaw !== null && typeof expiresRaw !== "string") {
      throw new ControlPlaneHttpError(400, "expires_at 字段必须是字符串");
    }
    const expiresAt = typeof expiresRaw === "string" ? expiresRaw.trim() : "";
    const note = optionalTrimmedString(raw, "note");
    const entitySelectorRaw = raw["entity_selector"];
    if (
      entitySelectorRaw !== undefined &&
      (entitySelectorRaw === null ||
        typeof entitySelectorRaw !== "object" ||
        Array.isArray(entitySelectorRaw))
    ) {
      throw new ControlPlaneHttpError(400, "entity_selector 字段必须是 JSON 对象");
    }

    const hasUiShape = Boolean(scopeLabel || fieldRule);
    const hasCanonicalShape = Boolean(entitySelectorRaw || targetField || ruleCode);
    if (!hasUiShape && !hasCanonicalShape) {
      throw new ControlPlaneHttpError(
        400,
        "请提供适用范围与放行规则（scope_label + field_rule 或 entity_selector + target_field）",
      );
    }
    if (hasUiShape && !hasCanonicalShape && (!scopeLabel || !fieldRule)) {
      throw new ControlPlaneHttpError(400, "缺少有效的 scope_label 或 field_rule 字段");
    }
    if (!expiresAt) {
      throw new ControlPlaneHttpError(422, "白名单必须设置明确的有限到期时间，禁止永久放行。");
    }

    const data = await submitGovernanceException(
      {
        scope_label: scopeLabel,
        field_rule: fieldRule,
        expires_at: expiresAt,
        note,
        tenant_id: optionalTrimmedString(raw, "tenant_id"),
        store_id: optionalTrimmedString(raw, "store_id"),
        entity_selector: entitySelectorRaw as Record<string, unknown> | undefined,
        rule_code: ruleCode,
        target_field: targetField,
        reason_code: reasonCode,
        approved_by: approvedBy,
      },
      ctx,
    );
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    return handleRouteError(error);
  }
}
