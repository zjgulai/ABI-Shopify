---
title: Loop Engineering Stakeholder 回复接收与路由包
stage: 10-自动化编排
tags:
  - loop-engineering
  - stakeholder-response
  - intake-routing
  - manual-review
status: response_intake_template_ready
summary: 将 owner 回复拆成本地 intake 槽位、脱敏检查和 Loop A/B/C/D/E 路由规则。
---

# Loop Engineering Stakeholder 回复接收与路由包

> 目标:承接 Loop I 发出的 owner 请求,把后续回复变成可审计、可脱敏、可路由的本地 intake。它解决“owner 回了材料后,怎么判断进入哪个 loop、需要先删掉什么、下一步能做什么”的执行落差。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| 输入 | `stakeholder_request_pack.json` | 来自 Loop I |
| 输出 | `stakeholder_response_intake.md/json` | 回复槽位、字段模板、路由规则 |
| 状态 | `response_intake_template_ready` | 已建立 intake 模板,等待真实 owner 回复 |
| 回复状态 | `awaiting_owner_reply` | 当前没有真实 owner 材料进入 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 为 owner 回复建立本地 intake 模板和路由规则 |
| 状态 | `response_intake_template_ready` |
| 动作 | 读取 stakeholder 请求包,生成 6 个回复槽位和 Loop 路由表 |
| 评价 | 检查 response slot 数、target loop、required fields、forbidden materials、boundary |
| 记忆/反馈 | 收到回复后先脱敏和字段检查,再回到对应 Loop A/B/C/D/E gate |

## 3. 渲染命令

```bash
python3 kb/tools/render_stakeholder_response_intake.py \
  --request-pack-json tmp/loop-stakeholder-requests/stakeholder_request_pack.json \
  --out-md tmp/loop-stakeholder-response-intake/stakeholder_response_intake.md \
  --out-json tmp/loop-stakeholder-response-intake/stakeholder_response_intake.json
```

## 4. 路由规则

| ask_id | 材料类型 | 目标 loop/gate |
|---|---|---|
| `ask-a-provider-smoke` | provider smoke 时间窗 | Loop A provider smoke |
| `ask-c-test-store-auth` | 测试店只读授权窗口 | Loop C read-only auth |
| `ask-e-ops-data` | 脱敏经营快照 | Loop E real/sanitized data intake |
| `ask-b-real-material` | 真实材料队列 | Loop B real material intake |
| `ask-d-catalog-discovery` | Catalog discovery 前置状态 | Loop D Catalog read-only discovery |
| `ask-g-governance` | owner review 治理机制 | Loop F/G/H cadence |

## 5. 回复接收红线

- 不接收或记录原始 API Key、token、password、private key、完整认证 header。
- 不接收客户邮箱、手机号、地址、完整订单号、支付/退款流水、完整客服原文。
- 不把“owner 说可以”写成外部系统授权;每个 loop 仍要走自己的 gate。
- 不自动发送消息、不自动读取 Shopify、不调用 provider、不访问广告、GA4/GSC、WMS/3PL、客服或 VOC 系统。
- governance cadence 只定义会议和证据台账,不能替代任何具体系统的逐次授权。

## 6. 关联文件

- [Loop Engineering Stakeholder 请求包](LoopEngineeringStakeholder请求包.md)
- [回复 intake 渲染脚本](../tools/render_stakeholder_response_intake.py)
