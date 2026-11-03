---
title: 运营 Agent 只读巡检报告执行包
stage: 10-自动化编排
layer: 流程阶段
tags: [operating-agent, patrol-report, readonly, approval-gate, roi, inventory, voc]
sources: [运营Agent真实数据接入执行包, 广告诊断SOP, 订单履约与库存同步SOP, 客户会员与VOC闭环SOP]
status: readonly_patrol_packet_ready
updated: 2026-07-01
summary: 在真实/脱敏经营快照通过本地 intake 校验后,生成只读巡检报告草稿;报告只能沉淀异常、证据、owner 和待人审包,不得直接执行外部动作。
---

# 运营 Agent 只读巡检报告执行包

> 目标:把运营 Agent 的输出从“任务候选”整理成管理层可审阅的只读巡检报告,但仍停留在 `review-only` 层。报告可以提示广告 ROI、活动库存、Listing 本地化、VOC、合规/素材授权风险;执行动作必须进入下一段 `action approval packet`。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| Data intake packet | `sanitized_data_packet_ready` | 已有 snapshot schema 和本地校验脚本 |
| Patrol report packet | `readonly_patrol_packet_ready` | 本文和 `render_ops_patrol_report.py` 已定义报告结构 |
| 真实/脱敏巡检报告 | `blocked_data` | 等待用户提供真实或脱敏经营数据 |
| 外部执行 | `blocked_approval` | 任何预算、库存、页面、客服、履约动作都进入后续审批包 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 将通过 intake 的任务候选转成只读巡检报告,让 owner 能审阅异常、证据和下一步 |
| 状态 | `readonly_patrol_packet_ready`;等待真实/脱敏数据通过 intake 后填充 |
| 动作 | 读取本地 snapshot 和 validation summary,生成 Markdown 报告草稿 |
| 评价 | 检查报告是否包含边界、任务分布、证据摘要、owner、允许输出和禁止升级 |
| 记忆/反馈 | 报告草稿写入 `tmp/loop-e-patrol-report-packet/`;正式数据通过后再进入审批包 |

## 3. 报告输入

必须先有两份本地文件:

1. `ops_snapshot.json`:符合 `abi_ops_agent_snapshot_v0.2`。
2. `validation_summary.json`:由 `validate_ops_snapshot.py` 生成,状态为 `sanitized_intake_passed` 或 `sanitized_intake_ready_with_warnings`。

synthetic 样例可用于模板验收,但不能作为经营结论。

## 4. 渲染命令

```bash
python3 kb/tools/render_ops_patrol_report.py \
  --snapshot tmp/loop-e-data-intake-packet/sample_sanitized_snapshot.json \
  --summary tmp/loop-e-data-intake-packet/validation_summary.json \
  --out tmp/loop-e-patrol-report-packet/sample_readonly_patrol_report.md
```

脚本只读取本地 JSON 并输出 Markdown,不读取 Shopify、广告平台、GA4/GSC、WMS/3PL、客服或 VOC 系统。

## 5. 报告结构

| 模块 | 内容 |
|---|---|
| 执行摘要 | intake 状态、schema、时间窗、市场、币种、SKU 数、候选任务数 |
| 任务分布 | 五类任务数量:广告 ROI、活动库存、Listing 本地化、VOC 服务风险、合规/素材授权 |
| 边界 | synthetic、real_customer_data、provider_call、shopify_access、external_write_allowed 等字段 |
| 候选任务 | task_type、SKU、严重度、证据摘要、owner、允许输出 |
| 待人审包 | 按任务类型聚合 owner、预期价值和审批边界 |
| 禁止升级 | 明确禁止直接执行预算、库存、页面、客服、履约和站外动作 |
| 下一步 | owner 确认、补收益估算、进入 action approval packet |

## 6. Owner 映射

| task_type | Owner | 允许输出 |
|---|---|---|
| `ad_roi_review` | 投放负责人 | 广告 ROI 诊断草案 |
| `activity_stock_guard` | 供应链 / 履约负责人 | 库存风险 brief |
| `listing_localization_review` | Listing / 内容负责人 | 内容缺口 brief |
| `voc_service_risk_review` | 客服 / VOC 负责人 | 风险台账草案 |
| `compliance_claim_asset_review` | 合规 / 品牌负责人 | 人审包 |

## 7. 严重度口径

| 严重度 | 解释 | 处理 |
|---|---|---|
| `high` | 可能影响预算、库存、客诉、合规或平台审核 | 必须进入 owner 人审 |
| `medium` | 影响转化、内容承接或局部效率 | 可进入排期或补数据 |
| `low` | 信息补充或观察项 | 保留在周报 backlog |

## 8. 管理层价值表达

只读巡检报告要把“发现异常”翻译成管理动作:

- 广告 ROI:保护预算利用率,避免继续把预算压到低承接 SKU。
- 活动库存:避免 Deal、红人、广告放量时发生断货、超卖和客服峰值。
- Listing 本地化:减少多语言、多市场 PDP 返工,提升流量承接。
- VOC 服务风险:把评论和客服聚合成产品、页面、履约的闭环任务。
- 合规/素材授权:把宣称和授权风险前置为 launch gate。

## 9. 禁止升级

- 不调广告预算、否词、受众或素材上线。
- 不写 Shopify 商品、价格、库存、页面、折扣、订单或客户数据。
- 不触发退款、赔付、客服承诺、EDM、短信、社媒或履约动作。
- 不调用 provider 生成不可复核的经营结论。
- 不把只读报告表达为真实经营优化已执行。

## 10. 下一段 gate

只读巡检报告通过 owner 人审后,才能进入 `action approval packet`。审批包必须包含:

- owner。
- 动作类型。
- 目标 SKU / campaign / page / stock lane。
- 证据路径。
- 预期收益。
- 风险和回滚方式。
- 审批文本。
- 执行后复查字段。

## 11. 关联文件

- [运营 Agent 真实/脱敏数据接入执行包](运营Agent真实数据接入执行包.md)
- [广告诊断 SOP](../07-数据与归因/广告诊断SOP.md)
- [订单履约与库存同步 SOP](../08-订单履约与供应链/订单履约与库存同步SOP.md)
- [客户会员与 VOC 闭环 SOP](../09-客户与会员运营/客户会员与VOC闭环SOP.md)
