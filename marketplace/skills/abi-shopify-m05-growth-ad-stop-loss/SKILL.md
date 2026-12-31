---
name: abi-shopify-m05-growth-ad-stop-loss
description: "ABI-Shopify OS v2 m05 (05-营销与引流) — 广告止损与漏斗诊断 / Growth Ad Stop-Loss & Funnel"
version: "2.0.0"
module_id: m05
kb_node: 05-营销与引流
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m05_evaluate_ad_and_funnel_health
  - propose_ad_action
  - m05_detect_leaked_discounts
  - m05_propose_disable_leaked_code
---

# abi-shopify-m05-growth-ad-stop-loss — 广告止损与漏斗诊断（Growth Ad Stop-Loss & Funnel）

## 1. 适用触发场景

- **节点定位**：`m05` 对应知识库节点 `05-营销与引流`，默认自治等级 `L2`。
- **业务职责**：按品牌动态 CM3 底线与库存可售天数输出广告 P0/P1/P2 分级，并定位 5 步漏斗主因。
- **绑定能力**：`growth_inv_ops.evaluate_ad_campaigns`、`growth_inv_ops.localize_conversion_drop`、`growth_inv_ops.detect_leaked_discount_codes`。
- **关联例行巡检**：`RT-03`、`DL-02`、`DL-03`、`DL-06`。
- **受控工具清单**：
- `m05_evaluate_ad_and_funnel_health`（`READ`）：按品牌净利底线评估广告 P0/P1/P2 与 5 步漏斗
- `propose_ad_action`（`PROPOSE`）：提交广告暂停/降额/放量审批提案（兼容 Wave 5）
- `m05_detect_leaked_discounts`（`READ`）：检测私密折扣码外泄、高频抓取与利润失血额
- `m05_propose_disable_leaked_code`（`PROPOSE`）：起草泄露折扣码停用四门禁审批提案

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 缺广告实耗或 3PL 库存可售数据时必须 HOLD，不得仅凭平台虚高 ROAS 放量

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m05_evaluate_ad_and_funnel_health`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m05_evaluate_ad_and_funnel_health`、`m05_detect_leaked_discounts` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`propose_ad_action`、`m05_propose_disable_leaked_code`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 预算调整与暂停一律走 PROPOSE 审批，严禁绕过四门禁直接改线上投放

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 投放调额说明与落地页提示须使用目标站点币种与母语口径

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m05`），零高危黑名单工具暴露。
