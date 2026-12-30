import { ModuleReadyView } from "@/components/ModuleReadyView";

export default function GovernancePage() {
  return (
    <ModuleReadyView
      waveLabel="WAVE 4 · READY"
      title="治理与知识底座"
      subtitle="集中管控 G1–G11 十一道治理门禁、metrics_v1.yaml 统一指标口径、离线 GraphQL Schema 黑名单与只读知识门户映射，保持单一事实源。"
      icon="governance"
      operatorFamilies={["compliance_ops", "finance_ops", "refine_ops"]}
      capabilities={[
        {
          code: "GOV-01",
          title: "PG16 FORCE RLS 与不可变账本",
          detail: "所有控制面表强绑定 app.tenant_id / app.store_id 双键隔离，ledger_mutations 禁止 UPDATE/DELETE。",
          grade: "R",
        },
        {
          code: "GOV-02",
          title: "Shopify 2026-10 离线 Schema 校验",
          detail: "拦截幻觉字段与高危删除/发布变更别名绕过，确保所有写请求处于受控边界。",
          grade: "R",
        },
        {
          code: "GOV-03",
          title: "单一事实源与知识检索契约",
          detail: "与 kb/site/ 只读门户零凭据解耦，运行态指标统一由不可变账本与复核决策派生。",
          grade: "R",
        },
      ]}
    />
  );
}
