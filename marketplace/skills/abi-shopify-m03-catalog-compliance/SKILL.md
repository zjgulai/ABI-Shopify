---
name: abi-shopify-m03-catalog-compliance
description: "ABI-Shopify OS v2 m03 (03-商品上架与Listing) — 商品上架与合规体检 / Catalog Listing & Compliance"
version: "2.0.0"
module_id: m03
kb_node: 03-商品上架与Listing
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m03_audit_catalog_compliance
  - propose_draft_product
  - m03_propose_attribute_recipe
---

# abi-shopify-m03-catalog-compliance — 商品上架与合规体检（Catalog Listing & Compliance）

## 1. 适用触发场景

- **节点定位**：`m03` 对应知识库节点 `03-商品上架与Listing`，默认自治等级 `L2`。
- **业务职责**：84 条合规规则与行业包动态资质校验、可撤销属性归一化、重复商品查重及 DRAFT-only 上架。
- **绑定能力**：`compliance_ops.audit_product_compliance`、`compliance_ops.evaluate_intake_gate`、`refine_ops.apply_recipe`、`refine_ops.find_duplicate_products`、`connectors.shopify_draft.DraftProductInput`。
- **关联例行巡检**：`DL-05`、`DL-07`、`WK-02`。
- **受控工具清单**：
- `m03_audit_catalog_compliance`（`READ`）：按行业包资质与 84 条规则体检商品及重复项
- `propose_draft_product`（`PROPOSE`）：起草强制 DRAFT 状态商品上架提案（兼容 Wave 5）
- `m03_propose_attribute_recipe`（`PROPOSE`）：生成可原样撤销的商品属性归一化提案

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 缺失必填参数、缺少目标市场合规认证或超过 128KB 扩展字段上限时立即 HOLD 严禁编造

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m03_audit_catalog_compliance`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m03_audit_catalog_compliance` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`propose_draft_product`、`m03_propose_attribute_recipe`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 商品创建强制 DRAFT-only，严禁传入 status=ACTIVE、publish_product 或 delete_product

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- Listing 标题与描述须使用目标市场原生合规表达，禁用未经核实对比宣称

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m03`），零高危黑名单工具暴露。
