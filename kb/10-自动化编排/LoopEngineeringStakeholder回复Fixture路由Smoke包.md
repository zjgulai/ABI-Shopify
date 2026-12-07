---
title: Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包
stage: 10-自动化编排
tags:
  - loop-engineering
  - stakeholder-response
  - fixture-smoke
  - routing
status: fixture_routing_smoke_ready
summary: 使用 synthetic owner reply fixture 验证 Loop J 回复 intake 的字段检查、脱敏边界和 Loop A/B/C/D/E 路由输出。
---

# Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包

> 目标:在没有真实 owner 回复时,用 synthetic fixture 先验证 Loop J 的回复字段、禁止材料拦截和目标 loop 路由。它解决“模板有了,但路由规则是否真的能跑通”的本地验证问题。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| 输入 | `stakeholder_response_intake.json` | 来自 Loop J |
| 输出 | `synthetic_owner_replies.json`、`routing_smoke_summary.md/json` | synthetic 回复和路由检查摘要 |
| 状态 | `fixture_routing_smoke_ready` | 本地 fixture smoke 包已定义 |
| 证据等级 | `fixture_dry_run` | 不代表真实 owner 回复已到位 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 验证 owner 回复 intake 的字段检查、脱敏边界和路由输出 |
| 状态 | `fixture_routing_smoke_ready` |
| 动作 | 读取 Loop J intake JSON,生成 synthetic 回复和 smoke summary |
| 评价 | 检查 route_ready_count、redaction_probe_blocked_count、target_loop 分布和 boundary |
| 记忆/反馈 | 真实 owner 回复到位后,先套用同一字段与脱敏检查,再进入对应 Loop gate |

## 3. Smoke 命令

```bash
python3 kb/tools/smoke_stakeholder_response_routing.py \
  --intake-json tmp/loop-stakeholder-response-intake/stakeholder_response_intake.json \
  --fixture-json tmp/loop-stakeholder-response-smoke/synthetic_owner_replies.json \
  --out-md tmp/loop-stakeholder-response-smoke/routing_smoke_summary.md \
  --out-json tmp/loop-stakeholder-response-smoke/routing_smoke_summary.json
```

## 4. 验收口径

| 检查项 | 期望 |
|---|---|
| 回复槽位 | `6` |
| 目标路由 | Loop A/B/C/D/E + owner review cadence |
| required fields | synthetic 回复全部填充 |
| forbidden materials | 只用字段名做负向探针,不写真实敏感值 |
| route status | `route_ready_fixture_only` |
| production side effect | `none` |

## 5. 禁止升级

- fixture smoke 不能写成真实 owner 回复。
- fixture smoke 不能写成 provider call、Shopify auth、Catalog discovery、经营数据 intake 或材料入库。
- 禁止写入真实 API Key、token、password、private key、完整认证 header。
- 禁止写入客户 PII、完整订单、支付/退款流水或完整客服原文。
- 真实回复到位后仍需逐条进入对应 loop gate。

## 6. 关联文件

- [Loop Engineering Stakeholder 回复接收与路由包](LoopEngineeringStakeholder回复接收与路由包.md)
- [Fixture 路由 smoke 脚本](../tools/smoke_stakeholder_response_routing.py)
