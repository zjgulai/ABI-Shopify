---
name: abi-shopify-m04-creative-media-factory
description: "ABI-Shopify OS v2 m04 (04-内容与素材生产) — 图文视频素材工厂 / Creative Media Factory"
version: "2.0.0"
module_id: m04
kb_node: 04-内容与素材生产
autonomy_default: L2
required_context:
  - tenant_id
  - store_id
  - brand_id
mcp_tools:
  - m04_audit_media_and_storyboard
  - m04_propose_media_bundle_draft
---

# abi-shopify-m04-creative-media-factory — 图文视频素材工厂（Creative Media Factory）

## 1. 适用触发场景

- **节点定位**：`m04` 对应知识库节点 `04-内容与素材生产`，默认自治等级 `L2`。
- **业务职责**：9 张白底主图像素实审与 3 条 9:16 15s 分镜脚本合规校验，打包生成 DRAFT 素材提案。
- **绑定能力**：`strategy_media_ops.build_launch_media_pack`、`strategy_media_ops.validate_video_storyboard_and_timing`、`visual_theme_ops.audit_product_image`。
- **关联例行巡检**：`WK-03`。
- **受控工具清单**：
- `m04_audit_media_and_storyboard`（`READ`）：审校 9 张主图像素合规性与 15s 分镜脚本文案
- `m04_propose_media_bundle_draft`（`PROPOSE`）：打包图文与 15s 短视频生成 DRAFT 提案

## 2. 必填上下文与缺数据先 HOLD 禁编造铁律

- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。
- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。
- 主图分辨率/白底不达标、视频超 15s 或脚本命中违禁医疗宣称时必须拦截 HOLD

## 3. 标准受控工作流

1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool m04_audit_media_and_storyboard`，返回 `status=PASS` 后方可调用 MCP。
2. **只读取证（READ）**：调用 `m04_audit_media_and_storyboard` 获取确定性诊断、账本指标或合规基线。
3. **受控提案（PROPOSE）**：`m04_propose_media_bundle_draft`；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。

## 4. R > E > M 证据分级与合规红线

- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。
- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。
- 素材打包仅生成 DRAFT 提案，严禁直接发布线上商品或覆盖已生效素材

## 5. 母语原生表达规范

- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。
- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。
- 短视频口播与主图卖点须符合目标市场母语自然口吻，零绝对化夸大词

## 6. 自检清单

- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。
- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。
- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules m04`），零高危黑名单工具暴露。
