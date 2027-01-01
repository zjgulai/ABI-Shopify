---
name: abi-shopify-m07-finance-attribution
description: "ABI-Shopify OS v2 m07 (07-数据与归因) — 财务利润与湖仓归因 / Finance Waterfall & Attribution"
version: "2.0.0"
module_id: m07
kb_node: 07-数据与归因
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m07_evaluate_cm_waterfall_and_reconcile
  - m07_propose_promo_guardrail_patch
  - m07_evaluate_creator_economics
---

# abi-shopify-m07-finance-attribution — 财务利润与湖仓归因（Finance Waterfall & Attribution）

## 1. 适用触发场景

- **节点定位**：`m07` 对应知识库节点 `07-数据与归因`，默认自治等级 `L2`。
- **业务职责**：品牌动态 CM1-CM3 瀑布流、促销叠券零元防穿透、双支付通道对账与 180 天订单湖仓去重。
- **绑定能力**：`finance_ops.compute_cm_waterfall`、`finance_ops.simulate_promo_stacking`、`finance_ops.reconcile_dual_payments`、`connectors.order_lakehouse.OrderLakehouse`、`finance_ops.evaluate_creator_unit_economics`。
- **关联例行巡检**：`RT-01`、`DL-01`、`DL-08`。
- **受控工具清单**：
- `m07_evaluate_cm_waterfall_and_reconcile`（`READ`）：核算 CM1-CM3 瀑布流、叠券防穿透、双支付对账与湖仓状态
- `m07_propose_promo_guardrail_patch`（`PROPOSE`）：校验品牌 CM3 红线并提交促销叠券上限补丁提案
- `m07_evaluate_creator_economics`（`READ`）：全口径核算达人寄样、坑位费、阶梯佣金与真实净利

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 缺少净收/成本项或促销组合实付<=0、击穿品牌 CM3 底线时必须 HOLD

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m07_evaluate_cm_waterfall_and_reconcile`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m07_evaluate_cm_waterfall_and_reconcile`、`m07_evaluate_creator_economics` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m07_propose_promo_guardrail_patch`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 严禁 update_ledger、create_refund 或 modify_payment_gateway，仅允许 READ/PROPOSE

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 财务对账金额须严格按站点本币与税制口径呈现，严禁混币种相加

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m07`），零高危黑名单工具暴露。
