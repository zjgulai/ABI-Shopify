---
name: abi-shopify-m92-sop-knowledge-base
description: "ABI-Shopify OS v2 m92 (92-组织与SOP) — SOP 知识库与返工归因 / SOP Knowledge Base & Rework"
version: "2.0.0"
module_id: m92
kb_node: 92-组织与SOP
autonomy_default: L0
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - search_sop_and_compliance
  - m92_query_rag_kg_and_rework_rate
  - m92_query_empirical_knowledge
  - m92_export_override_eval_pack
---

# abi-shopify-m92-sop-knowledge-base — SOP 知识库与返工归因（SOP Knowledge Base & Rework）

## 1. 适用触发场景

- **节点定位**：`m92` 对应知识库节点 `92-组织与SOP`，默认自治等级 `L0`。
- **业务职责**：14 节点 73 篇 SOP 与 Loop A-M 检索、离线 RAG/KG 查询及 14 天可信返工率归因。
- **绑定能力**：`sop_catalog.load_kb_sop_inventory`、`sop_catalog.search_sop_and_compliance_basis`、`voc_audit_ops.rework_attribution.snapshot_agents`、`ai_runtime.evolution.distill_empirical_entry`、`ai_runtime.evolution.export_override_eval_cases`。
- **关联例行巡检**：按需调用（无固定周期 Routine）。
- **受控工具清单**：
- `search_sop_and_compliance`（`READ`）：检索 14 节点 73 篇 SOP 与合规依据卡（兼容 Wave 5）
- `m92_query_rag_kg_and_rework_rate`（`READ`）：离线检索 KB RAG/KG 知识切片并计算 14 天可信返工率
- `m92_query_empirical_knowledge`（`READ`）：检索本店实测有效经验与人工打回规矩
- `m92_export_override_eval_pack`（`READ`）：按品牌导出人工打回归因回归评测用例包

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 14 天返工率样本不足时必须如实返回 None 与 blockers，严禁编造指标或污染 T0 只读 Agent

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool search_sop_and_compliance`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `search_sop_and_compliance`、`m92_query_rag_kg_and_rework_rate`、`m92_query_empirical_knowledge`、`m92_export_override_eval_pack` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：本模块仅提供只读分析工具，不发起写提案；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 本模块严格 L0 READ-only，不产生任何外部或内部状态写入

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 知识检索结果须保留一手出处路径，严禁拼接未核实外部结论

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m92`），零高危黑名单工具暴露。
