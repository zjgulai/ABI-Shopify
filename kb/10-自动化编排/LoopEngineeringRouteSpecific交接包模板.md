---
title: Loop Engineering Route-specific 交接包模板
stage: 10-自动化编排
tags:
  - loop-engineering
  - handoff-template
  - route-specific
  - manual-review
status: route_handoff_templates_ready
summary: 为 Loop A/B/C/D/E 及 owner review cadence 生成收到材料后的本地交接包模板,保持真实执行仍等待 owner 回复和对应 gate。
---

# Loop Engineering Route-specific 交接包模板

> 目标:把 Loop K 验证过的路由结果转成每个目标 loop 可直接接收的交接模板。它解决“知道该路由到哪个 loop,但真实材料到位后谁检查、检查什么、留下什么证据”的落地问题。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| 输入 | `stakeholder_response_intake.json` + `routing_smoke_summary.json` | 来自 Loop J/K |
| 输出 | `route_handoff_templates.md/json` | 6 个 route-specific 交接模板 |
| 状态 | `route_handoff_templates_ready` | 模板已生成,真实输入仍等待 owner 回复 |
| 真实输入 | `0` | 本轮不接收真实材料 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 为 Loop A/B/C/D/E 生成收到材料后的本地交接模板 |
| 状态 | `route_handoff_templates_ready` |
| 动作 | 读取 intake 与 smoke summary,输出每个 route 的入口条件、预检查、证据要求和禁止升级 |
| 评价 | 检查 handoff_count、target_loop 分布、real_input_count、boundary 和建议命令 |
| 记忆/反馈 | 真实 owner 回复到位后,先按交接模板补证据,再进入对应 loop gate |

## 3. 渲染命令

```bash
python3 kb/tools/render_route_specific_handoff_templates.py \
  --intake-json tmp/loop-stakeholder-response-intake/stakeholder_response_intake.json \
  --smoke-json tmp/loop-stakeholder-response-smoke/routing_smoke_summary.json \
  --out-md tmp/loop-route-handoff-templates/route_handoff_templates.md \
  --out-json tmp/loop-route-handoff-templates/route_handoff_templates.json
```

## 4. 交接范围

| 目标 | 交接重点 |
|---|---|
| Loop A | provider smoke 时间窗、问题清单、截图/摘要和 no-store 边界 |
| Loop B | 真实材料 manifest、来源边界、离线草稿和人审记录 |
| Loop C | development store 域名、用户现场 CLI auth、只读摘要 |
| Loop D | Loop C 前置、agent profile/tool schema、Catalog read-only discovery |
| Loop E | 脱敏经营快照、schema、validation summary、只读巡检 |
| Owner review cadence | 固定会议、证据台账和下一 loop 指派规则 |

## 5. 禁止升级

- 交接模板不能写成真实 owner 回复已到位。
- 交接模板不能替代 provider call、Shopify auth、Catalog discovery、经营数据 intake 或真实材料入库。
- 建议命令只是收到真实材料后的下一步模板,不得自动执行。
- 任何外部动作仍必须回到对应 loop gate 和人工授权边界。

## 6. 关联文件

- [Stakeholder 回复接收与路由包](LoopEngineeringStakeholder回复接收与路由包.md)
- [Stakeholder 回复 Fixture 路由 Smoke 包](LoopEngineeringStakeholder回复Fixture路由Smoke包.md)
- [交接包模板渲染脚本](../tools/render_route_specific_handoff_templates.py)
