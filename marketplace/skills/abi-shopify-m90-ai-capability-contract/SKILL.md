---
name: abi-shopify-m90-ai-capability-contract
description: "ABI-Shopify OS v2 m90 (90-AI能力地图) — AI 能力契约与证据门禁 / AI Capability Map & R>E>M Gate"
version: "2.0.0"
module_id: m90
kb_node: 90-AI能力地图
autonomy_default: L1
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m90_discover_module_capabilities
  - m90_validate_rem_and_trace_contract
  - m90_run_controlled_copy_draft
  - m90_get_intelligence_trace_summary
---

# abi-shopify-m90-ai-capability-contract — AI 能力契约与证据门禁（AI Capability Map & R>E>M Gate）

## 1. 适用触发场景

- **节点定位**：`m90` 对应知识库节点 `90-AI能力地图`，默认自治等级 `L1`。
- **业务职责**：14 模块能力目录自发现、R>E>M 证据优先级裁决与 AICallTrace 成本遥测契约。
- **绑定能力**：`modules.contracts.evaluate_rem_evidence_gate`、`modules.contracts.AICallTrace`、`modules.registry.ModuleRegistry`、`ai_runtime.ControlledInferenceRuntime`、`control_plane.intelligence_service.IntelligenceService`。
- **关联例行巡检**：按需调用（无固定周期 Routine）。
- **受控工具清单**：
- `m90_discover_module_capabilities`（`READ`）：发现全部 14 模块能力目录、工具模式与 24 巡检映射
- `m90_validate_rem_and_trace_contract`（`READ`）：校验 R>E>M 证据门禁与 AICallTrace 审计契约
- `m90_run_controlled_copy_draft`（`READ`）：运行四护栏受控文案起草并记录调用轨迹
- `m90_get_intelligence_trace_summary`（`READ`）：查询本店智能调用轨迹、采纳率与预算耗用

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 证据列表为空必须 HOLD；L3 仅含纯 M 级模型推断时必须 REJECT (PURE_M_FORBIDDEN_FOR_L3)

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m90_discover_module_capabilities`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m90_discover_module_capabilities`、`m90_validate_rem_and_trace_contract`、`m90_run_controlled_copy_draft`、`m90_get_intelligence_trace_summary` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：本模块仅提供只读分析工具，不发起写提案；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 本模块 100% READ-only，禁止任何写操作或绕过 R>E>M 证据门禁

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 能力发现与裁决说明须保持术语一致、无内部敏感凭据暴露

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m90`），零高危黑名单工具暴露。
