---
name: abi-shopify-m09-retention-lifecycle
description: "ABI-Shopify OS v2 m09 (09-客户与会员运营) — 复购生命周期与留存 / Retention & Lifecycle Cohorts"
version: "2.0.0"
module_id: m09
kb_node: 09-客户与会员运营
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m09_analyze_lifecycle_cohorts
  - m09_propose_retention_recall
  - m09_build_chargeback_defense_pack
---

# abi-shopify-m09-retention-lifecycle — 复购生命周期与留存（Retention & Lifecycle Cohorts）

## 1. 适用触发场景

- **节点定位**：`m09` 对应知识库节点 `09-客户与会员运营`，默认自治等级 `L2`。
- **业务职责**：基于行业包生命周期模板的耗材换新分群、退订过滤与弃购增销流审计。
- **绑定能力**：`retention_sub_ops.segment_lifecycle_cohorts`、`retention_sub_ops.audit_retention_flows_and_upsell`、`fulfillment_returns_ops.build_chargeback_defense_pack`。
- **关联例行巡检**：`WK-05`、`WK-07`。
- **受控工具清单**：
- `m09_analyze_lifecycle_cohorts`（`READ`）：按行业包生命周期模板分群复购耗材并审计挽回自动化流
- `m09_propose_retention_recall`（`PROPOSE`）：过滤退订人群并起草耗材换新或订阅挽留提案
- `m09_build_chargeback_defense_pack`（`READ`）：组装防编造拒付抗辩证据包并评估就绪度

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 未完成已退订/停用用户过滤或缺少行业包周期模板时必须 HOLD

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m09_analyze_lifecycle_cohorts`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m09_analyze_lifecycle_cohorts`、`m09_build_chargeback_defense_pack` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m09_propose_retention_recall`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 复购触达仅允许经 PROPOSE 进入审批队列，严禁未经确认直接群发

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 召回邮件与短信须使用目标市场原生母语并符合退订合规声明

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m09`），零高危黑名单工具暴露。
