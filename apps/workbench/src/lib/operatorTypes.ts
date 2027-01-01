export type OperatorRoleCode = "OPERATOR" | "APPROVER" | "ADMIN";

export type OperatorSessionSource = "upstream_sso" | "signed_session" | "default_fallback";

export interface OperatorProfile {
  operator_id: string;
  role: OperatorRoleCode;
  name_zh: string;
  title_zh: string;
  display_label: string;
  compact_label: string;
  initials: string;
  permissions_summary: string;
}

export interface OperatorSessionResponse {
  operator: OperatorProfile;
  operators: OperatorProfile[];
  source: OperatorSessionSource;
  can_switch: boolean;
}
