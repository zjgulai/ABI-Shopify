---
name: abi-shopify-m10-orchestration-vigil
description: "ABI-Shopify OS v2 m10 (10-自动化编排) — 自动化编排与守夜复核 / Orchestration & 48h/7d Vigil"
version: "2.0.0"
module_id: m10
kb_node: 10-自动化编排
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - list_pending_proposals
  - m10_inspect_routines_and_freshness
  - m10_propose_routine_dry_run
  - m10_run_csv_cold_start
---

# abi-shopify-m10-orchestration-vigil — 自动化编排与守夜复核（Orchestration & 48h/7d Vigil）

## 1. 适用触发场景

- **节点定位**：`m10` 对应知识库节点 `10-自动化编排`，默认自治等级 `L2`。
- **业务职责**：24 项常驻巡检调度、5 源数据新鲜度守护、48h/7d 效果复核与飞书审批卡片同步。
- **绑定能力**：`orchestrator.RoutineOrchestrator`、`orchestrator.FreshnessTracker`、`orchestrator.DelayReverifyEngine`、`connectors.lark_waitpoint.build_waitpoint_approval_card`、`connectors.csv_cold_start.run_csv_cold_start_diagnosis`。
- **关联例行巡检**：`DL-09`。
- **受控工具清单**：
- `list_pending_proposals`（`READ`）：查询当前站点待审批提案列表（兼容 Wave 5）
- `m10_inspect_routines_and_freshness`（`READ`）：巡检 24 项常驻任务、5 源新鲜度、48h/7d 复核与飞书卡预览
- `m10_propose_routine_dry_run`（`PROPOSE`）：离线预演指定巡检任务并写入四门禁审批提案
- `m10_run_csv_cold_start`（`READ`）：运行零凭据离线表格冷启动体检与多算子诊断

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 任一关键外部数据源超时不新鲜时必须降级 HOLD 并禁止自动下发变更

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool list_pending_proposals`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `list_pending_proposals`、`m10_inspect_routines_and_freshness`、`m10_run_csv_cold_start` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m10_propose_routine_dry_run`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 仅限 READ 与离线 PROPOSE 预演，审批通过前 0 次外部写请求

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 飞书待办卡片与巡检播报须使用简洁明确的人话摘要并标明时区

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m10`），零高危黑名单工具暴露。
