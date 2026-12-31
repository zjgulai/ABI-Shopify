const TECHNICAL_PATTERNS = [
  /RBAC_FORBIDDEN/i,
  /SOD_SELF_APPROVAL_FORBIDDEN/i,
  /x-operator-(?:role|id)/i,
  /\brequired\s+role\b/i,
  /\bstrict\s+mode\b/i,
  /\bRBAC\b/i,
  /\bSoD\b/i,
];

function containsTechnicalTerms(text: string): boolean {
  return TECHNICAL_PATTERNS.some((pattern) => pattern.test(text));
}

export interface PlainErrorNotice {
  title: string;
  detail: string;
}

/**
 * 将后端返回的错误文本安全整理为前端可直接展示的大白话中文，
 * 避免任何内部权限术语或技术字段泄露到业务页面。
 */
export function formatPlainActionError(
  status: number,
  rawDetail: string | undefined,
  fallbackDetail: string,
  actionHint?: "approve" | "reject" | "rollback" | "config" | "submit",
): PlainErrorNotice {
  const cleaned = typeof rawDetail === "string" ? rawDetail.trim() : "";

  if (status === 403) {
    if (cleaned && !containsTechnicalTerms(cleaned)) {
      const isSelfApproval = cleaned.includes("自己") || cleaned.includes("自审");
      return {
        title: isSelfApproval ? "防自审保护已拦截" : "当前身份暂无此权限",
        detail: cleaned,
      };
    }

    if (/self|own\s+proposal|SOD_SELF/i.test(cleaned)) {
      return {
        title: "防自审保护已拦截",
        detail: "不能审批自己提交的申请，请切换审批主管复核",
      };
    }

    if (actionHint === "approve") {
      return {
        title: "当前身份暂无上线权限",
        detail: "仅审批主管可执行上线，请先在右上角切换为审批主管（周明）",
      };
    }
    if (actionHint === "reject") {
      return {
        title: "当前身份暂无审批权限",
        detail: "仅审批主管可执行拒绝或打回重写，请先切换为审批主管（周明）",
      };
    }
    if (actionHint === "rollback") {
      return {
        title: "当前身份暂无撤回权限",
        detail: "仅审批主管可执行一键撤回，请先切换为审批主管（周明）",
      };
    }
    if (actionHint === "config") {
      return {
        title: "当前身份暂无配置权限",
        detail: "仅站点管理员可修改该项系统配置，请先切换为站点管理员（陈岚）",
      };
    }
    return {
      title: "当前身份暂无此权限",
      detail: "当前岗位无权执行该操作，请在右上角切换对应身份后再试",
    };
  }

  return {
    title: `操作未完成（${status}）`,
    detail: cleaned && !containsTechnicalTerms(cleaned) ? cleaned : fallbackDetail,
  };
}
