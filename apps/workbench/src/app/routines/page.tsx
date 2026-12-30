import { ModuleReadyView } from "@/components/ModuleReadyView";

export default function RoutinesPage() {
  return (
    <ModuleReadyView
      badgeLabel="自动巡检已启用"
      title="自动巡检"
      subtitle="每天按计划完整检查全店商品、价格底线、手机端加载速度与买家差评变化；发现异常自动整理成方案放到「待我确认」，不擅自改店。"
      icon="routines"
      highlights={["完整翻页无漏检", "上线后盯盘 7 天", "异常立即提醒"]}
      capabilities={[
        {
          code: "CHECK-01",
          title: "全店商品每日完整扫描",
          detail: "逐页检查在售商品、赠品与草稿，确保不会因为商品数量多而漏掉任何一款。",
          statusText: "运行正常",
        },
        {
          code: "CHECK-02",
          title: "上线后 7 天效果复查",
          detail: "每次确认上线的修改都会自动跟踪一周，发现转化下滑或投诉增多立即提示撤回。",
          statusText: "已开启",
        },
        {
          code: "CHECK-03",
          title: "利润与违禁词实时守望",
          detail: "叠券导致净利跌破 28% 底线、详情页出现敏感功效词时第一时间拦截并通知负责人。",
          statusText: "已开启",
        },
      ]}
    />
  );
}
