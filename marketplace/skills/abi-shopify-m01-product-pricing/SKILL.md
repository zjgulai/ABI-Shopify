---
name: abi-shopify-m01-product-pricing
description: "ABI-Shopify OS v2 m01 (01-选品与市场调研) — 选品与定价矩阵 / Product & Pricing Matrix"
version: "2.0.0"
module_id: m01
kb_node: 01-选品与市场调研
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m01_evaluate_pricing_matrix
  - m01_propose_pricing_strategy
  - m01_compute_landed_cost_and_po
---

# abi-shopify-m01-product-pricing — 选品与定价矩阵（Product & Pricing Matrix）

## 1. 适用触发场景

- **节点定位**：`m01` 对应知识库节点 `01-选品与市场调研`，默认自治等级 `L2`。
- **业务职责**：竞品价格带洼地分析、四角色 SKU 定价与品牌动态 CM3 红线守卫。
- **绑定能力**：`strategy_media_ops.build_strategy_and_pricing_matrix`、`strategy_media_ops.analyze_price_band_valleys`、`fulfillment_returns_ops.compute_landed_cost_and_po`。
- **关联例行巡检**：`WK-06`。
- **受控工具清单**：
- `m01_evaluate_pricing_matrix`（`READ`）：按品牌净利底线测算选品四角色定价矩阵
- `m01_propose_pricing_strategy`（`PROPOSE`）：校验品牌 CM3 红线并提交定价策略草稿提案
- `m01_compute_landed_cost_and_po`（`READ`）：核算到岸成本波动、断货风险与起订量补货建议

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 缺少成本/履约数据或击穿品牌 CM3 底线时必须拦截并 HOLD

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m01_evaluate_pricing_matrix`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m01_evaluate_pricing_matrix`、`m01_compute_landed_cost_and_po` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m01_propose_pricing_strategy`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 定价变更仅允许经 PROPOSE 进入四门禁审批，严禁直接线上改价

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 核心单卖点须符合目标市场母语表达习惯且零医疗夸大宣称

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m01`），零高危黑名单工具暴露。
