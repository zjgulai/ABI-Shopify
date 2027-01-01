---
name: abi-shopify-m06-cro-aeo-geo
description: "ABI-Shopify OS v2 m06 (06-转化优化CRO) — 转化优化与 AEO/GEO / CRO, AEO/GEO & WebMCP"
version: "2.0.0"
module_id: m06
kb_node: 06-转化优化CRO
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - get_cockpit_overview
  - m06_audit_cro_geo_and_webmcp
  - propose_voc_rewrite
  - m06_evaluate_ab_experiment
  - m06_generate_aeo_product_entity
---

# abi-shopify-m06-cro-aeo-geo — 转化优化与 AEO/GEO（CRO, AEO/GEO & WebMCP）

## 1. 适用触发场景

- **节点定位**：`m06` 对应知识库节点 `06-转化优化CRO`，默认自治等级 `L2`。
- **业务职责**：10 视图 30 指标诊断、SEO/质量审计、WebMCP 探测、结账 E2E 沙箱与差评误解改稿。
- **绑定能力**：`diagnostics_distill.load_brand_diagnostic_bundle`、`visual_theme_ops.catalog_inspectors.audit_product_seo`、`connectors.webmcp_probe.probe_storefront_webmcp`、`sandbox.checkout_e2e.run_checkout_e2e_verification`、`voc_audit_ops.analyze_voc_misunderstandings`、`visual_theme_ops.evaluate_ab_experiment`、`visual_theme_ops.build_aeo_product_entity`。
- **关联例行巡检**：`WK-01`、`MQ-02`。
- **受控工具清单**：
- `get_cockpit_overview`（`READ`）：读取站点经营驾驶舱总览（兼容 Wave 5）
- `m06_audit_cro_geo_and_webmcp`（`READ`）：执行 10 视图 30 指标、SEO/质量、WebMCP 与结账 E2E 体检
- `propose_voc_rewrite`（`PROPOSE`）：基于误解差评聚类起草详情页改稿提案（兼容 Wave 5）
- `m06_evaluate_ab_experiment`（`READ`）：执行 A/B 实验分流偏差守护与双比例显著性检验
- `m06_generate_aeo_product_entity`（`READ`）：基于核验规格生成结构化商品实体（缺参先 HOLD）

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 硬件/物流缺陷聚类必须隔离不予改稿；缺少真实差评或 E2E 报错时必须 HOLD

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool get_cockpit_overview`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `get_cockpit_overview`、`m06_audit_cro_geo_and_webmcp`、`m06_evaluate_ab_experiment`、`m06_generate_aeo_product_entity` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`propose_voc_rewrite`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 详情页改稿仅限 PROPOSE 并绑定上线后 7 天复查，禁止直接覆写线上 PDP

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 详情页改稿与结构化问答须采用目标市场原生表达，零医疗夸大宣称

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m06`），零高危黑名单工具暴露。
