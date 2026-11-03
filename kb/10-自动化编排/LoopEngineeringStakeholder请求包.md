---
title: Loop Engineering Stakeholder 请求包
stage: 10-自动化编排
tags:
  - loop-engineering
  - stakeholder-request
  - owner-review
  - manual-send
status: stakeholder_request_pack_ready
summary: 将 owner review 决策表拆成给各 owner 的手动请求文本、材料清单、验收证据和边界说明。
---

# Loop Engineering Stakeholder 请求包

> 目标:把 owner review 会议包中的决策行拆成可手动发送给各 owner 的请求文本。它解决“会议包有了,但下一步该向谁要什么材料、怎么说、要留下什么证据”的执行落差。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| 输入 | `owner_review_briefing.json` | 来自 Loop H |
| 输出 | `stakeholder_request_pack.md/json` | 请求文本、材料清单、验收证据 |
| 状态 | `stakeholder_request_pack_ready` | 请求文本已生成,等待人工发送 |
| 发送状态 | `draft_not_sent` | 本脚本不调用 IM/邮件/外部系统 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 将 owner review 决策表拆成 stakeholder 请求文本 |
| 状态 | `stakeholder_request_pack_ready` |
| 动作 | 读取会议包 JSON,生成 Markdown/JSON 请求包 |
| 评价 | 检查 request count、owner、subject、materials、evidence、send_status |
| 记忆/反馈 | owner 回复后,进入 response intake 和下一 loop 路由 |

## 3. 渲染命令

```bash
python3 kb/tools/render_stakeholder_request_pack.py \
  --briefing-json tmp/loop-owner-review/owner_review_briefing.json \
  --out-md tmp/loop-stakeholder-requests/stakeholder_request_pack.md \
  --out-json tmp/loop-stakeholder-requests/stakeholder_request_pack.json
```

## 4. 请求包字段

| 字段 | 说明 |
|---|---|
| `message_id` | 请求文本 ID |
| `ask_id` | 对应资源投入项 |
| `decision_owner` | 目标 owner |
| `subject` | 可复制的请求主题 |
| `materials_needed` | 需要 owner 提供或确认的材料 |
| `evidence_required` | 收到材料后必须留下的证据 |
| `send_status` | 默认 `draft_not_sent` |
| `send_channel` | 默认 `manual` |

## 5. Owner 分组

| Owner | 请求重点 |
|---|---|
| 业务负责人 / 页面操作者 | DeepSeek Key 页面 smoke 时间窗和证据 |
| Shopify 店铺管理员 / 工程负责人 | development store 域名和只读授权窗口 |
| 运营负责人 / 数据负责人 | 脱敏经营快照字段和交付路径 |
| 内容/增长负责人 | 字幕、帖子、截图文字、评论摘要等真实材料 |
| Shopify / UCP 技术 owner | Catalog discovery 前置状态和 tool schema 复核 |
| 项目 owner / 业务负责人 / 工程负责人 | 每周 owner review cadence 和证据台账 |

## 6. 禁止升级

- 本请求包只生成草稿文本,不自动发送。
- 本请求包不调用 provider。
- 本请求包不登录 Shopify、不读取店铺、不写店铺。
- 本请求包不访问广告平台、GA4/GSC、WMS/3PL、客服或 VOC 系统。
- owner 回复后,仍需按对应 loop gate 执行,不能直接进入外部写入。

## 7. 关联文件

- [Loop Engineering Owner Review 会议包](LoopEngineeringOwnerReview会议包.md)
- [请求包渲染脚本](../tools/render_stakeholder_request_pack.py)
