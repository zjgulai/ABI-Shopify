---
name: abi-shopify-m00-strategy-onboarding
description: "ABI-Shopify OS v2 m00 (00-战略与定位) — 战略定位与冷启动 / Strategy & Onboarding"
version: "2.0.0"
module_id: m00
kb_node: 00-战略与定位
autonomy_default: L1
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m00_evaluate_onboarding_profile
  - m00_propose_onboarding_activation
---

# abi-shopify-m00-strategy-onboarding — 战略定位与冷启动（Strategy & Onboarding）

## 1. 适用触发场景

- **节点定位**：`m00` 对应知识库节点 `00-战略与定位`，默认自治等级 `L1`。
- **业务职责**：三问冷启动画像与行业包/品牌包动态配置加载，确定性推荐巡检与自治上限。
- **绑定能力**：`pack_registry.PackRegistry`、`onboarding_ops.compute_onboarding_activation_plan`。
- **关联例行巡检**：按需调用（无固定周期 Routine）。
- **受控工具清单**：
- `m00_evaluate_onboarding_profile`（`READ`）：评估三问冷启动画像与巡检推荐矩阵
- `m00_propose_onboarding_activation`（`PROPOSE`）：起草冷启动巡检激活四门禁提案

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 缺少 tenant_id/store_id/brand_id 或三问画像关键字段时必须 HOLD

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m00_evaluate_onboarding_profile`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m00_evaluate_onboarding_profile` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m00_propose_onboarding_activation`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 仅允许 READ 与 PROPOSE；禁止 DIRECT_WRITE 或越权开启高危 L3 动作

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 面向目标市场输出地道母语运营建议，禁止直译腔与跨品牌文案

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m00`），零高危黑名单工具暴露。
