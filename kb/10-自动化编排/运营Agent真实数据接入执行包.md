---
title: 运营 Agent 真实/脱敏数据接入执行包
stage: 10-自动化编排
layer: 流程阶段
tags: [operating-agent, data-intake, sanitized-data, roi, inventory, voc, approval-gate]
sources: [全自动运营蓝图, 广告诊断SOP, 订单履约与库存同步SOP, 客户会员与VOC闭环SOP, business_insight只读盘点]
status: sanitized_data_packet_ready
updated: 2026-07-01
summary: 运营 Agent 巡检进入真实或脱敏数据前的数据接入执行包,定义 SKU、Listing、广告、库存履约、VOC、合规/授权等字段、脱敏边界、校验命令和状态迁移。
---

# 运营 Agent 真实/脱敏数据接入执行包

> 目标:让经营复盘 Agent 从 synthetic fixture 进入真实/脱敏数据前,先统一对象模型、字段口径、隐私边界和本地校验。通过后只能进入只读巡检报告,不能直接进入预算、库存、页面、客服或履约动作。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| Synthetic contract | `synthetic_contract_passed_real_data_required` | 已用 3 个合成 SKU 生成 11 条任务候选 |
| Business Insight 只读盘点 | `method_asset_only` | 该工作区有决策合同/证据图谱方法资产,但未发现 Shopify/Ads/WMS/VOC 真实经营快照 |
| 数据接入包 | `sanitized_data_packet_ready` | 本文和 `validate_ops_snapshot.py` 已定义本地 intake 门禁 |
| 真实/脱敏数据 | `requires_user_input` | 等待用户提供 JSON/CSV/导出报表 |
| 只读巡检报告 | `blocked_data` | 数据通过校验后再生成异常、证据和待人审动作清单 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 接收一个 7/14/30 天 SKU 级真实或脱敏经营快照,让 Agent 能发现广告 ROI、库存履约、Listing 本地化、VOC 和合规/授权风险 |
| 状态 | `sanitized_data_packet_ready`;等待用户提供脱敏 snapshot |
| 动作 | 只做本地 schema 校验、隐私边界检查和任务候选生成 |
| 评价 | 检查必填字段、敏感字段、证据等级、禁止动作和任务候选可解释性 |
| 记忆/反馈 | 校验结果写入 `tmp/loop-e-data-intake/`;通过后回写进度,再进入 read-only patrol report |

## 3. 输入方式

允许三种输入:

1. **单 JSON snapshot**:推荐。直接符合 `abi_ops_agent_snapshot_v0.2`。
2. **CSV 包**:SKU 主表、广告表、库存履约表、VOC 聚合表、合规/素材授权表;先由人工或脚本合并成 JSON snapshot。
3. **手工导出摘要**:Shopify、广告平台、GA4/GSC、WMS/3PL、客服/VOC 系统的聚合指标,必须先去标识化。

本执行包不接收 token、API key、cookie、完整订单、完整客户、手机号、邮箱、地址、支付、退款流水或客服原文。

## 4. JSON Snapshot 契约

顶层结构:

```json
{
  "schema_version": "abi_ops_agent_snapshot_v0.2",
  "evidence_level": "LO-R-sanitized",
  "source_boundary": {
    "synthetic": false,
    "real_customer_data": false,
    "provider_call": false,
    "shopify_access": false,
    "ad_platform_access": false,
    "fulfillment_system_access": false
  },
  "time_window": {
    "start": "YYYY-MM-DD",
    "end": "YYYY-MM-DD",
    "timezone": "Asia/Shanghai"
  },
  "market": "US",
  "currency": "USD",
  "targets": {
    "min_roas": 2.5,
    "min_inventory_days_cover": 7,
    "max_negative_voc_rate": 0.15,
    "min_pdp_completion": 0.9,
    "min_asset_auth_coverage": 0.95
  },
  "constraints": {
    "external_write_allowed": false,
    "budget_change_requires_approval": true,
    "shopify_write_requires_approval": true,
    "customer_pii_included": false,
    "production_side_effect": "none"
  },
  "products": []
}
```

SKU 最小字段:

| 模块 | 字段 | 说明 |
|---|---|---|
| 商品事实 | `sku`, `category`, `market`, `price`, `gross_margin_rate` | SKU 可为脱敏编号,但同一包内要稳定 |
| 库存 | `available_units`, `reserved_promo_units`, `safety_stock_units`, `days_cover` | 用于活动库存水位和超卖风险 |
| Listing | `locale`, `pdp_completion`, `faq_missing_count`, `review_rating`, `review_count`, `localized_assets_ready` | 用于本地化、FAQ 和转化承接 |
| 广告 | `platform`, `campaign_id`, `spend`, `revenue`, `roas`, `ctr`, `cvr`, `asset_tag` | campaign_id 可脱敏,但要能回溯到内部台账 |
| 履约 | `on_time_ship_rate`, `late_orders`, `avg_delivery_days` | 用于广告放量和活动前置检查 |
| VOC | `negative_rate`, `urgent_count`, `top_issues` | 只保留聚合标签,不要放客服原文 |
| 合规/授权 | `claim_review_status`, `asset_auth_coverage`, `risk_terms` | 用于宣称、素材授权和本地化风险 |

## 5. CSV 包字段映射

| CSV | 必填列 |
|---|---|
| `sku_master.csv` | `sku,category,market,price,gross_margin_rate,locale` |
| `ads_summary.csv` | `sku,platform,campaign_id,spend,revenue,roas,ctr,cvr,asset_tag` |
| `inventory_fulfillment.csv` | `sku,available_units,reserved_promo_units,safety_stock_units,days_cover,on_time_ship_rate,late_orders,avg_delivery_days` |
| `listing_voc.csv` | `sku,pdp_completion,faq_missing_count,review_rating,review_count,localized_assets_ready,negative_rate,urgent_count,top_issues` |
| `compliance_assets.csv` | `sku,claim_review_status,asset_auth_coverage,risk_terms` |

CSV 包进入巡检前必须合并为 JSON snapshot,并通过本地校验脚本。

## 6. 本地校验命令

```bash
python3 kb/tools/validate_ops_snapshot.py path/to/ops_snapshot.json \
  --out tmp/loop-e-data-intake/validation_summary.json
```

校验范围:

- 必填字段是否齐全。
- 数值字段是否为 number。
- `real_customer_data=false`, `customer_pii_included=false`, `external_write_allowed=false`, `production_side_effect=none`。
- 是否出现 `email`、`phone`、`address`、`token`、`password`、`secret`、`api_key`、`authorization`、`cookie`、`customer_id`、`order_id`、`payment` 等敏感字段名。
- 是否可生成候选任务:广告 ROI、活动库存、Listing 本地化、VOC 服务风险、合规/素材授权。

## 7. 输出状态

| 状态 | 含义 | 下一步 |
|---|---|---|
| `blocked_invalid_snapshot` | 字段、边界或敏感信息不合格 | 修正数据包 |
| `sanitized_intake_ready_with_warnings` | 可读,但存在需人工确认的来源/访问提示 | 人审后再继续 |
| `sanitized_intake_passed` | 数据包满足本地 intake 门禁 | 进入 read-only patrol report |

## 8. 只读巡检允许动作

通过 intake 后,Agent 仍只能输出:

- `ad_roi_review`:广告 ROI 诊断草案。
- `activity_stock_guard`:活动/投放前库存风险 brief。
- `listing_localization_review`:PDP、FAQ、本地化和素材缺口 brief。
- `voc_service_risk_review`:VOC/客服风险台账草案。
- `compliance_claim_asset_review`:宣称和素材授权人审包。

## 9. 禁止动作

- 不调广告预算、否词、受众、素材上线。
- 不写 Shopify 商品、价格、库存、页面、折扣、订单、客户。
- 不触发退款、赔付、客服承诺、EDM/短信/社媒触达。
- 不调用 provider 生成确定性经营结论。
- 不把脱敏 intake 结果表达为已完成真实经营优化。

## 10. 与 Business Insight 的关系

本轮只读盘点 `business_insight` 后得到的方法启发是:可借鉴其 `decision_contract`、`evidence_graph`、反例审计和管理层报告思路,用于把跨境电商运营判断变成可审计决策合同。

边界:该工作区当前主要是 AUTO-HI / 物理商机洞察资料,未发现可直接作为 Shopify SKU、广告、订单、库存、VOC 的真实经营快照。它只能作为方法资产,不能作为 ABI 店铺经营事实。

## 11. 关联文件

- [广告诊断 SOP](../07-数据与归因/广告诊断SOP.md)
- [订单履约与库存同步 SOP](../08-订单履约与供应链/订单履约与库存同步SOP.md)
- [客户会员与 VOC 闭环 SOP](../09-客户与会员运营/客户会员与VOC闭环SOP.md)
- [独立站全自动运营蓝图](全自动运营蓝图.md)
