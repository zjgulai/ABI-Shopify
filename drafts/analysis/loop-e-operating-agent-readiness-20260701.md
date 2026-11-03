---
title: Loop E 运营 Agent 巡检本地 Readiness 验收包
date: 2026-07-01
status: synthetic_contract_passed_real_data_required
verification_level: LO-S-synthetic
boundary: no-real-business-data-no-provider-no-shopify-no-ad-platform-no-fulfillment-access
loop_id: loop-e-operating-agent-readiness
---

# Loop E 运营 Agent 巡检本地 Readiness 验收包

## 1. 本轮目标

在没有真实或脱敏经营数据输入前,先把运营 Agent 巡检所需的数据契约、任务类型、风险门禁和本地校验跑通。目标是证明“巡检框架可组织输入并生成候选任务”,不是证明真实经营异常已经存在。

本轮不读取 Shopify 店铺、广告后台、GA4、WMS/3PL、客服系统或 VOC 生产数据;不调用 provider;不执行任何预算、库存、页面、客服或履约写操作。

## 2. 五组件落地

| 组件 | 本轮定义 | 当前结果 |
|---|---|---|
| 目标 | 定义运营 Agent 巡检最小数据包,覆盖广告 ROI、Listing、本地化、库存履约、VOC、合规和素材授权。 | 已生成 synthetic fixture 并完成本地校验。 |
| 状态 | `blocked_real_or_sanitized_data` -> `synthetic_contract_passed_real_data_required`。 | 合成数据契约通过;真实巡检仍待真实或脱敏数据。 |
| 动作 | 补读自动运营蓝图、AI 工作流、广告诊断、履约库存、客户 VOC SOP;生成样本快照并校验。 | 3 个 SKU 样本生成 11 条巡检任务候选。 |
| 评价 | 检查必需字段、敏感字段、证据边界、任务候选产出和禁止动作。 | 校验 `pass`,错误数 0。 |
| 记忆/反馈 | 将 Loop E 拆为 synthetic contract、real/sanitized data intake、read-only patrol、action approval 四段。 | 已回写 `.kiro/plan/*`。 |

## 3. 数据契约

样本文件:

- `tmp/loop-e-operating-agent-readiness/synthetic_operating_snapshot.json`
- `tmp/loop-e-operating-agent-readiness/validation_summary.json`

顶层字段:

| 字段 | 说明 |
|---|---|
| `schema_version` | 当前为 `abi_ops_agent_snapshot_v0.1`。 |
| `evidence_level` | 当前为 `LO-S-synthetic`。 |
| `source_boundary` | 声明 synthetic、无真实客户数据、无 provider、无 Shopify/广告/履约系统访问。 |
| `time_window` | 巡检窗口。 |
| `market` / `currency` | 市场和币种。 |
| `targets` | ROAS、库存天数、负面 VOC、PDP 完整率、素材授权覆盖率等阈值。 |
| `constraints` | 外部写入、预算调整、Shopify 写入、PII 和生产副作用边界。 |
| `products` | SKU 级经营快照。 |
| `offsite_events` | Deal、红人、联盟或站外活动事件。 |

SKU 最小字段:

| 模块 | 字段示例 | 对应 Agent |
|---|---|---|
| `inventory` | `available_units`, `reserved_promo_units`, `safety_stock_units`, `days_cover` | 经营复盘 / 履约库存 |
| `listing` | `locale`, `pdp_completion`, `faq_missing_count`, `localized_assets_ready` | Listing / SEO-GEO / 内容素材 |
| `ads` | `platform`, `spend`, `revenue`, `roas`, `ctr`, `cvr`, `asset_tag` | 广告诊断 |
| `fulfillment` | `on_time_ship_rate`, `late_orders`, `avg_delivery_days` | 履约库存 / 客服 |
| `voc` | `negative_rate`, `urgent_count`, `top_issues` | VOC / 客服风险 |
| `compliance` | `claim_review_status`, `asset_auth_coverage`, `risk_terms` | 合规 / 素材授权 |

## 4. 校验证据

校验摘要:

| 项目 | 结果 |
|---|---|
| status | `pass` |
| evidence_level | `LO-S-synthetic` |
| product_count | `3` |
| task_count | `11` |
| errors | `[]` |
| real_customer_data | `false` |
| provider_call | `false` |
| shopify_access | `false` |
| external_write_allowed | `false` |
| production_side_effect | `none` |

任务候选分布:

| task_type | 数量 | 含义 |
|---|---:|---|
| `ad_roi_review` | 2 | 广告花费与 ROAS 低于阈值,只能生成诊断草案。 |
| `activity_stock_guard` | 2 | 活动或投放前库存天数不足,只能生成库存风险 brief。 |
| `listing_localization_review` | 3 | PDP/FAQ/本地化素材不完整,可生成内容缺口 brief。 |
| `voc_service_risk_review` | 2 | 负面 VOC 或 urgent 信号触发,只能进入风险台账草案。 |
| `compliance_claim_asset_review` | 2 | 宣称或素材授权不足,必须进入人工复核包。 |

## 5. 事实、推断与不确定项

**事实**

- 本轮生成并校验了 synthetic 经营快照,不包含真实客户 PII。
- 本轮没有调用 provider。
- 本轮没有访问 Shopify、广告平台、GA4、WMS/3PL、客服或 VOC 生产系统。
- 本轮没有执行任何外部写入、预算调整、库存同步、页面修改、客服触达或履约动作。

**推断**

- 当前项目已有足够的 SOP 和 Agent 工作流基础,可以支撑运营巡检的数据契约设计。
- 真正进入经营价值验证前,最小下一步是提供真实或脱敏的 7/14/30 天经营快照,而不是继续扩大样本字段。

**不确定项**

- 合成样本中的异常只用于验证规则路径,不能代表公司真实 SKU、市场、渠道或经营问题。
- 真实数据源字段映射仍需按 Shopify Orders、广告平台、GA4/GSC、WMS/3PL、客服/VOC 系统逐项确认。

## 6. 下一步门禁

进入真实或脱敏巡检前,需要提供以下任一输入包:

1. 脱敏 CSV/JSON:SKU、市场、价格、毛利、库存天数、广告 spend/revenue/ROAS、订单、履约、VOC 聚合指标。
2. 只读导出:Shopify Orders/Products、广告平台报表、GA4/GSC、WMS/3PL、客服/VOC 聚合数据。
3. 明确授权的 read-only 系统连接;必须先说明凭据读取状态、连接状态、查询状态和生产副作用。

禁止把 synthetic 结果升级为真实经营结论。真实执行动作仍需人审:

- 广告预算、否词、受众、素材替换。
- Shopify 页面、价格、库存、商品状态写入。
- 退款、赔付、客服承诺、会员触达。
- Deal、红人、社区发帖和联盟佣金规则。

## 7. 状态迁移

| 当前状态 | 下一状态 | 触发条件 |
|---|---|---|
| `synthetic_contract_passed_real_data_required` | `sanitized_data_ready` | 用户提供脱敏经营快照,字段满足最小数据契约。 |
| `sanitized_data_ready` | `readonly_patrol_report_ready` | 只读巡检产出异常、证据和待人审动作清单。 |
| `readonly_patrol_report_ready` | `action_review_packet_ready` | 每条动作建议绑定 owner、风险、预期收益和审批文本。 |
| `action_review_packet_ready` | `authorized_live_action` | 用户逐条批准后,才允许进入对应系统执行。 |
