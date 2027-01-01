---
name: abi-shopify-m02-storefront-launchpad
description: "ABI-Shopify OS v2 m02 (02-建站与基础设施) — 建站与主题基础设施 / Storefront Launchpad & Infra"
version: "2.0.0"
module_id: m02
kb_node: 02-建站与基础设施
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m02_audit_launchpad_and_liquid
  - m02_propose_migration_redirects
---

# abi-shopify-m02-storefront-launchpad — 建站与主题基础设施（Storefront Launchpad & Infra）

## 1. 适用触发场景

- **节点定位**：`m02` 对应知识库节点 `02-建站与基础设施`，默认自治等级 `L2`。
- **业务职责**：新店/迁移 6 步向导、Liquid strict2 离线沙箱、17 项就绪度与 301 重定向体检。
- **绑定能力**：`launchpad_ops.evaluate_launchpad_state`、`launchpad_ops.validate_redirect_rules_301`、`sandbox.liquid_sandbox.audit_liquid_template`、`visual_theme_ops.catalog_inspectors.build_site_readiness_checks`。
- **关联例行巡检**：`RT-04`、`MQ-04`。
- **受控工具清单**：
- `m02_audit_launchpad_and_liquid`（`READ`）：体检建站步骤、Liquid strict2 沙箱与 17 项上线就绪度
- `m02_propose_migration_redirects`（`PROPOSE`）：校验 301 重定向并提交迁移跳转提案

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- Liquid 存在语法/高危过滤器报错或 301 规则存在死链/环路时必须 HOLD

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m02_audit_launchpad_and_liquid`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m02_audit_launchpad_and_liquid` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m02_propose_migration_redirects`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 严禁 publish_theme 或直接发布线上主题，所有迁移变更必须走 PROPOSE

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 政策页与站点提示文案须与目标站币种、税制及母语一致

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m02`），零高危黑名单工具暴露。
