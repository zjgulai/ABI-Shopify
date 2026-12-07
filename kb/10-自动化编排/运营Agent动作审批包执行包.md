---
title: 运营 Agent 动作审批包执行包
stage: 10-自动化编排
layer: 流程阶段
tags: [operating-agent, action-approval, manual-review, rollback, audit]
sources: [运营Agent只读巡检报告执行包, 合规与风控, 组织与SOP]
status: action_approval_packet_ready
updated: 2026-07-01
summary: 将只读巡检报告中的候选任务拆成逐条动作审批包,绑定 owner、目标、证据、预期价值、风险、回滚、审批文本和执行后复查字段;审批包默认不授权外部写入。
---

# 运营 Agent 动作审批包执行包

> 目标:把只读巡检报告里的候选任务拆成可逐条审批的 action packet。它解决“发现了问题但不能直接动系统”的中间层:先把动作、风险、回滚和复查字段写清楚,再由 owner 人审。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| Data intake | `sanitized_data_packet_ready` | 已有 snapshot 校验 |
| Patrol report | `readonly_patrol_packet_ready` | 已有只读报告模板 |
| Action approval packet | `action_approval_packet_ready` | 本文和脚本已生成逐条审批包草稿 |
| Live execution | `blocked_manual_approval` | 需后续逐条审批和外部系统执行授权 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 将巡检候选任务拆成 owner 可审批的动作包 |
| 状态 | `action_approval_packet_ready`;等待真实 owner 和审批文本 |
| 动作 | 读取本地 snapshot 和 validation summary,输出 Markdown/JSON 审批包草稿 |
| 评价 | 检查每个包是否包含 owner、目标、证据、预期价值、风险、回滚、审批文本和复查字段 |
| 记忆/反馈 | 审批包草稿写入 `tmp/loop-e-action-approval-packet/`;执行前继续保持 blocked |

## 3. 输入

必须先有:

1. `ops_snapshot.json`:真实/脱敏经营快照。
2. `validation_summary.json`:本地校验结果。
3. 可选:只读巡检报告草稿,用于业务 owner 阅读。

## 4. 渲染命令

```bash
python3 kb/tools/render_ops_action_approval_packet.py \
  --snapshot tmp/loop-e-data-intake-packet/sample_sanitized_snapshot.json \
  --summary tmp/loop-e-data-intake-packet/validation_summary.json \
  --out-md tmp/loop-e-action-approval-packet/sample_action_approval_packet.md \
  --out-json tmp/loop-e-action-approval-packet/sample_action_approval_packet.json
```

脚本只读本地 JSON,输出审批包草稿;不访问 Shopify、广告平台、GA4/GSC、WMS/3PL、客服或 VOC 系统。

## 5. 审批包字段

| 字段 | 说明 |
|---|---|
| `packet_id` | 稳定草稿 ID |
| `status` | 默认 `draft_manual_review_required` |
| `approved` | 默认 `false` |
| `execution_status` | 默认 `blocked_manual_approval` |
| `owner` | 业务负责人 |
| `target` | SKU、campaign、stock lane、issue 或 claim/asset |
| `evidence` | 来自只读巡检的证据摘要 |
| `proposed_action` | 建议先做的复核或方案动作 |
| `expected_value` | 预算、库存、转化、VOC、合规等价值 |
| `risk` | 执行风险 |
| `rollback` | 回滚或保持现状方案 |
| `approval_text_template` | 用户可复制的人审文本 |
| `post_check_fields` | 执行后复查指标 |

## 6. 任务到审批包映射

| task_type | Owner | 审批包用途 |
|---|---|---|
| `ad_roi_review` | 投放负责人 | 形成预算/否词/素材建议草案 |
| `activity_stock_guard` | 供应链 / 履约负责人 | 形成补货、限量或活动风险预案 |
| `listing_localization_review` | Listing / 内容负责人 | 形成 PDP、FAQ、本地化素材补齐 brief |
| `voc_service_risk_review` | 客服 / VOC 负责人 | 形成风险台账、FAQ、履约或产品反馈草案 |
| `compliance_claim_asset_review` | 合规 / 品牌负责人 | 形成宣称和素材授权人审包 |

## 7. 禁止升级

- 审批包草稿不授权任何外部系统写入。
- 不调广告预算、否词、受众或素材上线。
- 不写 Shopify 商品、价格、库存、页面、折扣、订单或客户数据。
- 不触发退款、赔付、客服承诺、EDM、短信、社媒、履约或站外发布。
- 后续执行必须单独补充 owner、审批时间、执行窗口、回滚记录和执行后复查证据。

## 8. 下一段 gate

只有用户逐条批准某个 packet 后,才能进入对应执行 runbook:

- 广告动作 -> 广告平台人审/执行 runbook。
- 库存/履约动作 -> 库存同步与履约 SOP。
- Listing 动作 -> Listing 内容工厂 / 页面发布流程。
- VOC/客服动作 -> 客户会员与 VOC 闭环 SOP。
- 合规/素材动作 -> 合规与风控 / 素材授权 SOP。

## 9. 关联文件

- [运营 Agent 只读巡检报告执行包](运营Agent只读巡检报告执行包.md)
- [运营 Agent 真实/脱敏数据接入执行包](运营Agent真实数据接入执行包.md)
- [合规与风控](../91-合规与风控/README.md)
- [组织与 SOP](../92-组织与SOP/README.md)
