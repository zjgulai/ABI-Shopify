import { ModuleReadyView } from "@/components/ModuleReadyView";

export default function RoutinesPage() {
  return (
    <ModuleReadyView
      waveLabel="WAVE 4 · READY"
      title="例程与守望中心"
      subtitle="承载游标全量商品巡检、主题性能守望、48 小时延迟复核 Waitpoint 调度与异常熔断通知，保障 Momcozy 多站点长期自治运行且零静默漏检。"
      icon="routines"
      operatorFamilies={["visual_theme_ops", "compliance_ops", "voc_audit_ops"]}
      capabilities={[
        {
          code: "RTN-01",
          title: "游标全量分页巡检引擎",
          detail: "强制采用 GraphQL cursor pagination，禁止硬编码单页拉取导致超规模店铺静默漏检。",
          grade: "R",
        },
        {
          code: "RTN-02",
          title: "48h DELAY_REVERIFY 延迟复核队列",
          detail: "所有 L2/L3 已提交变更自动挂载 48 小时回访 Waitpoint，异常立即触发补偿回滚建议。",
          grade: "E",
        },
        {
          code: "RTN-03",
          title: "P0 熔断与飞书告警编排",
          detail: "毛利破线、禁词新增、LCP 劣化或 API 限流告警按租户隔离路由，保留审计证据链。",
          grade: "R",
        },
      ]}
    />
  );
}
