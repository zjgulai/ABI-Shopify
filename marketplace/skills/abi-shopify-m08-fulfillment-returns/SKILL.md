---
name: abi-shopify-m08-fulfillment-returns
description: "ABI-Shopify OS v2 m08 (08-订单履约与供应链) — 履约风控与退货闭环 / Fulfillment, SLA & Returns"
version: "2.0.0"
module_id: m08
kb_node: 08-订单履约与供应链
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m08_inspect_fulfillment_and_returns
  - m08_propose_clearance_or_return_route
  - m08_verify_bom_and_addresses
  - m08_propose_po_replenish
  - m08_propose_address_fix
---

# abi-shopify-m08-fulfillment-returns — 履约风控与退货闭环（Fulfillment, SLA & Returns）

## 1. 适用触发场景

- **节点定位**：`m08` 对应知识库节点 `08-订单履约与供应链`，默认自治等级 `L2`。
- **业务职责**：欺诈大单评分、3PL 48h 揽收超时预警、超 90 天保本清仓与退货三分派单。
- **绑定能力**：`fulfillment_returns_ops.score_order_fraud_risk`、`fulfillment_returns_ops.detect_3pl_sla_breaches`、`fulfillment_returns_ops.compute_clearance_pricing`、`fulfillment_returns_ops.classify_returns_three_way`、`fulfillment_returns_ops.verify_multi_carton_bom`、`fulfillment_returns_ops.audit_unfulfilled_addresses`。
- **关联例行巡检**：`RT-02`、`DL-04`、`WK-04`、`MQ-01`。
- **受控工具清单**：
- `m08_inspect_fulfillment_and_returns`（`READ`）：扫描欺诈订单、3PL 48h 履约超时、库龄清仓与退货三分归因
- `m08_propose_clearance_or_return_route`（`PROPOSE`）：生成超 90 天保本清仓或退货三分派单提案
- `m08_verify_bom_and_addresses`（`READ`）：核验多箱套装齐套与发货前异常收货地址
- `m08_propose_po_replenish`（`PROPOSE`）：起草起订量补货采购四门禁审批提案
- `m08_propose_address_fix`（`PROPOSE`）：起草发货前地址纠错挂起四门禁审批提案

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 缺少库龄/成本底价或海外仓轨迹时必须 HOLD，禁止盲目打折清仓或误判欺诈

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m08_inspect_fulfillment_and_returns`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m08_inspect_fulfillment_and_returns`、`m08_verify_bom_and_addresses` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m08_propose_clearance_or_return_route`、`m08_propose_po_replenish`、`m08_propose_address_fix`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 严禁 create_refund 或 write_orders，清仓与退货派单仅限 PROPOSE

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 催办与退货沟通须匹配目标仓时区、站点币种与母语客服话术

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m08`），零高危黑名单工具暴露。
