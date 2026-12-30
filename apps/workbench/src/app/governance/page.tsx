import { ModuleReadyView } from "@/components/ModuleReadyView";

export default function GovernancePage() {
  return (
    <ModuleReadyView
      badgeLabel="安全规则生效中"
      title="安全与规则"
      subtitle="集中管理店铺隔离、0 元赠品白名单、上线前模拟下单测试与操作留痕规则，确保每一次改动都安全、可核对、可撤回。"
      icon="governance"
      highlights={["多店数据严格隔离", "操作全程留档", "支持一键撤回"]}
      capabilities={[
        {
          code: "RULE-01",
          title: "单店操作边界保护",
          detail: "当前仅查看并操作 Momcozy 美国站授权数据，防止不同国家站点之间误改价格或库存。",
          statusText: "严格保护",
        },
        {
          code: "RULE-02",
          title: "0 元赠品定向白名单",
          detail: "仅对登记过且在有效期内的赠品配件放行低价检查，库存异常与违禁词继续严格拦截。",
          statusText: "生效中",
        },
        {
          code: "RULE-03",
          title: "上线前对比与留档撤回",
          detail: "任何影响销售、价格或商品详情的改动都先生成前后对比，确认上线后保留撤回入口。",
          statusText: "强制执行",
        },
      ]}
    />
  );
}
