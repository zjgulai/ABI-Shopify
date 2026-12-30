import { ModuleReadyView } from "@/components/ModuleReadyView";

export default function GrowthPage() {
  return (
    <ModuleReadyView
      waveLabel="WAVE 3 · READY"
      title="增长与声音闭环"
      subtitle="打通 10 大母婴竞品 GEO 引用对标、WebMCP 工具契约健康度、大促折扣 CM3 弹性测算与 14 天 VoC 负评聚类回流，形成从信号到修复草案的闭环。"
      icon="growth"
      operatorFamilies={["growth_inv_ops", "voc_audit_ops", "finance_ops"]}
      capabilities={[
        {
          code: "GRW-01",
          title: "GEO / AEO 引用份额追踪",
          detail: "持续对标 Elvie、Willow、Medela 等 10 家品牌 AI 答案引用占比与 Schema 完备度。",
          grade: "E",
        },
        {
          code: "GRW-02",
          title: "CM3 折扣护栏与库存平衡",
          detail: "自动拦截叠加优惠击穿 28.0% 毛利底线的促销组合，联动安全库存与补货窗口。",
          grade: "R",
        },
        {
          code: "GRW-03",
          title: "VoC 退货原因聚类与图卡回流",
          detail: "按 SKU 聚合退货反馈并标注 M 级推断边界，严禁纯 M 级信号直接触发 L3 自动写入。",
          grade: "M",
        },
      ]}
    />
  );
}
