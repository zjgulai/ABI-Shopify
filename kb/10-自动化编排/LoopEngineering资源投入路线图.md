---
title: Loop Engineering 资源投入路线图
stage: 10-自动化编排
tags:
  - loop-engineering
  - resource-roadmap
  - owner-review
  - investment-ask
status: resource_roadmap_ready
summary: 将 Loop 总控状态面板转成面向 owner/领导的资源投入项、授权清单、业务价值路径和验收证据。
---

# Loop Engineering 资源投入路线图

> 目标:把“哪些 loop 已准备好、哪些要等输入”翻译成管理层可决策的问题:需要谁投入什么资源、打开什么业务价值、用什么证据验收、哪些动作仍然禁止。

## 1. 当前结论

当前项目已经完成所有无需外部输入的准备层 loop。接下来要让产品释放更高价值,关键不在继续写更多本地文档,而在取得五类真实输入:

| 优先级 | 资源投入 | 对应业务价值 |
|---|---|---|
| P0 | 页面手动 DeepSeek Key | 验证 KB 问答可演示、可支撑一线运营咨询 |
| P0 | Shopify development store 只读授权 | 从静态作战台进入测试店可读能力 |
| P0 | 脱敏经营数据快照 | 让运营 Agent 从样例进入真实巡检 |
| P1 | 真实字幕/帖子/评论/截图文字 | 持续补齐跨境电商实战案例和 SOP |
| P1 | agent profile/Catalog 状态确认 | 验证商品进入 AI channel 的只读可发现性 |
| P0 | 每周 owner review | 建立资源、授权、证据和下一 loop 的管理机制 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 将 loop readiness 转为资源投入路线图和授权清单 |
| 状态 | `resource_roadmap_ready` |
| 动作 | 读取 `loop_status_dashboard.json`,生成 owner-facing Markdown/JSON |
| 评价 | 检查 ask 数、P0 数、owner、业务价值、验收证据和边界 |
| 记忆/反馈 | 后续 owner review 以本路线图为输入,按资源到位情况路由下一 loop |

## 3. 渲染命令

```bash
python3 kb/tools/render_loop_resource_roadmap.py \
  --dashboard-json tmp/loop-control-dashboard/loop_status_dashboard.json \
  --out-md tmp/loop-resource-roadmap/loop_resource_roadmap.md \
  --out-json tmp/loop-resource-roadmap/loop_resource_roadmap.json
```

## 4. 资源投入字段

| 字段 | 说明 |
|---|---|
| `ask_id` | 资源投入项 ID |
| `priority` | P0/P1 |
| `loop_id` | 对应 loop |
| `decision_owner` | 应由谁决策或提供资源 |
| `resource_needed` | 具体需要投入的资源或授权 |
| `business_value` | 对跨境电商出海业务的价值 |
| `value_metric` | 可观察的评价指标 |
| `approval_boundary` | 本项投入不能越过的边界 |
| `evidence_required` | 完成后必须留下的证据 |

## 5. 管理层决策问题

| 问题 | 业务含义 |
|---|---|
| 是否批准页面手动 Key 做 provider smoke | 决定问答产品能否从本地检索走向可演示 AI 问答 |
| 是否安排测试店 owner 完成只读授权 | 决定能否进入 Shopify 测试店只读证据层 |
| 是否安排运营/数据负责人提供脱敏经营快照 | 决定运营 Agent 能否从“规则可跑”进入“真实巡检” |
| 是否安排内容/增长负责人提供真实材料队列 | 决定 KB 是否持续吸收最新一线打法 |
| 是否建立每周 owner review | 决定 loop 能否持续推进并保持边界清楚 |

## 6. 禁止升级

- 本路线图只做资源和授权规划,不调用 provider。
- 本路线图不登录 Shopify、不读取店铺、不写店铺。
- 本路线图不访问广告平台、GA4/GSC、WMS/3PL、客服或 VOC 系统。
- 本路线图不得把“资源待批准”写成“能力已运行”。

## 7. 关联文件

- [Loop Engineering 总控状态面板](LoopEngineering总控状态面板.md)
- [路线图渲染脚本](../tools/render_loop_resource_roadmap.py)
