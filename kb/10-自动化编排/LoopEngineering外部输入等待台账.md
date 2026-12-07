---
title: Loop Engineering 外部输入等待台账
stage: 10-自动化编排
tags:
  - loop-engineering
  - owner-reply-ledger
  - external-input
  - manual-review
status: external_input_tracker_ready
summary: 把 Loop L 的 route-specific 交接模板汇总成 owner 回复等待台账,跟踪材料、证据路径、隐私检查和下一 gate。
---

# Loop Engineering 外部输入等待台账

> 目标:把 A/B/C/D/E 和 owner review cadence 的交接模板变成一张可追踪的 owner 回复等待台账。它解决“现在到底等谁、等什么材料、材料到了先查什么、下一 gate 是什么”的管理问题。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| 输入 | `route_handoff_templates.json` | 来自 Loop L |
| 输出 | `external_input_tracker.md/json` | 6 条 owner 回复等待台账 |
| 状态 | `external_input_tracker_ready` | 台账已生成,真实输入仍等待 owner 回复 |
| 真实输入 | `0` | 本轮不接收真实材料 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 把 route-specific 交接模板汇总成 owner 回复等待台账 |
| 状态 | `external_input_tracker_ready` |
| 动作 | 读取交接模板,输出 owner、优先级、预期输入、证据路径、隐私检查、下一 gate 和禁止动作 |
| 评价 | 检查 ledger_count、waiting_owner_reply_count、real_input_count、target_loop 分布和 boundary |
| 记忆/反馈 | 后续收到真实 owner 回复时,先更新台账状态和隐私检查,再进入对应 loop gate |

## 3. 渲染命令

```bash
python3 kb/tools/render_external_input_tracker.py \
  --handoff-json tmp/loop-route-handoff-templates/route_handoff_templates.json \
  --out-md tmp/loop-external-input-tracker/external_input_tracker.md \
  --out-json tmp/loop-external-input-tracker/external_input_tracker.json
```

## 4. 台账范围

| 目标 | 等待输入 |
|---|---|
| Loop A | 页面手动 Key smoke 时间窗、操作者、问题数量、证据位置 |
| Loop B | 字幕、帖子正文、截图文字、评论摘要、来源 manifest 和人审 owner |
| Loop C | development store 域名、现场 CLI auth 时间窗、只读检查证据位置 |
| Loop D | Loop C 只读证据、agent profile 状态、当天 tool schema 复核记录 |
| Loop E | 脱敏经营快照路径、字段说明、脱敏说明、数据 owner 确认 |
| Owner review cadence | 会议时间、主持人、证据台账路径、下周 loop 指派规则 |

## 5. 禁止升级

- 台账不能写成真实 owner 回复已到位。
- 台账不能替代 provider call、Shopify auth、Catalog discovery、经营数据 intake 或真实材料入库。
- 证据路径建议只是收到真实材料后的保存位置,不得自动创建外部动作。
- 任何外部动作仍必须回到对应 loop gate 和人工授权边界。

## 6. 关联文件

- [Route-specific 交接包模板](LoopEngineeringRouteSpecific交接包模板.md)
- [Stakeholder 回复接收与路由包](LoopEngineeringStakeholder回复接收与路由包.md)
- [外部输入台账渲染脚本](../tools/render_external_input_tracker.py)
