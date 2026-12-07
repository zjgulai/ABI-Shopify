---
title: Loop D UCP/Catalog Canonical KB Sync 验收包
date: 2026-07-01
status: canonical_kb_sync_passed_external_execution_blocked
verification_level: local_validation
boundary: docs-only-no-provider-no-shopify-login-no-mcp-call-no-store-read-write
loop_id: loop-d-canonical-kb-sync
---

# Loop D UCP/Catalog Canonical KB Sync 验收包

## 1. 本轮目标

将上一轮官方文档刷新后的认证、Catalog discovery、Cart、Checkout、Order 和 Payment/AP2 分层口径同步到正式 KB/Runbook/skill,并完成本地 RAG/site 重建验证。

本轮不执行 Shopify 登录、Dev Dashboard 操作、agent profile 注册、credentials 读取、MCP/Catalog/Cart/Checkout/Order 调用、provider call 或任何店铺读写。

## 2. 五组件落地

| 组件 | 本轮定义 | 当前结果 |
|---|---|---|
| 目标 | 将 UCP/Catalog 官方刷新口径写回正式知识资产。 | 已同步主 SOP、技术栈文档、Runbook 和两个 UCP skill。 |
| 状态 | `official_docs_refreshed_external_execution_blocked` -> `canonical_kb_sync_passed_external_execution_blocked`。 | 正式 KB 已同步;真实外部执行仍阻塞。 |
| 动作 | 更新 Markdown/skill,重建 RAG/site 和持久检索索引。 | 构建与检索评测通过。 |
| 评价 | 检查 chunks/site/JS/eval/定向检索是否反映新口径。 | `chunks=689`,site data `1084 KB`,eval `5/5`。 |
| 记忆/反馈 | 记录索引刷新顺序:build_rag/site 后还需 `kb_index cli.py build`。 | 已回写 `.kiro/plan/*`。 |

## 3. 同步范围

| 文件 | 变更 |
|---|---|
| `kb/10-自动化编排/UCP接入SOP.md` | 从单条“接入全流程”改成 Catalog discovery、Cart、Checkout、Order、Payment/AP2 分层门禁。 |
| `kb/02-建站与基础设施/Shopify代理式商务技术栈2026.md` | 补充 Global/Storefront Catalog 差异、认证与 cart/checkout/order/payment 边界。 |
| `kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md` | UCP 后续验收拆成 profile/credentials、Catalog discovery、Cart、Checkout/payment、Order monitoring。 |
| `kb/skills/shopify-ucp-onboarding/SKILL.md` | skill 输出改为 readiness 包和分层门禁。 |
| `kb/marketplace/plugins/shopify-ai-kb/skills/shopify-ucp-onboarding/SKILL.md` | marketplace 版本同步。 |

## 4. 验收命令

```bash
python3 kb/_build/build_rag.py
python3 kb/_build/build_site_data.py
node --check kb/site/kb_data.js
python3 kb/_rag/kb_index/cli.py build
python3 kb/_rag/kb_index/cli.py status
python3 kb/_rag/kb_index/eval_retrieval.py --min-pass-rate 1.0
python3 kb/_rag/kb_index/cli.py search 'UCP Catalog discovery Cart Checkout Order payment gate credentials' -k 5
```

结果摘要:

| 项目 | 结果 |
|---|---|
| RAG chunks | `689` |
| docs | `125` |
| site data | `1084 KB`,nodes `14`,chunks `689` |
| JS check | `node --check kb/site/kb_data.js` 通过 |
| persistent index | `chunks_loaded=689`,embedder `lsa`,store `numpy` |
| default eval | `5/5`,pass_rate `1.00`,top1 `0.40`,MRR `0.55` |
| targeted retrieval | 命中 Runbook UCP 后续验收、两个 UCP skill、UCP 接入 SOP 的分层门禁 |

## 5. 证据边界

**事实**

- 正式 KB/Runbook/skill 已同步分层口径。
- 本地 RAG/site/持久索引均已重建并通过检索评测。
- 本轮没有外部系统副作用。

**推断**

- 后续问答和站点检索会优先召回 UCP/Catalog 分层门禁,降低把 discovery、checkout、payment、order 混成一个状态的风险。

**不确定项**

- 真实 agent profile、Catalog endpoint、cart、checkout、payment 和 order 能力仍未执行。
- 官方文档后续可能继续变化;真实外部执行前仍需刷新。

## 6. 下一步门禁

允许的下一步:

1. 准备 Catalog read-only discovery 的命令模板和证据台账。
2. 等待 Loop C 测试店只读授权或用户明确给出 Catalog 只读验证范围。

仍然禁止:

- 读取或输出 credentials/token。
- 调用 MCP/Catalog/Cart/Checkout/Order 端点。
- 创建 cart、checkout、payment mandate、order lookup 或 webhook。
- 声称商品已进入 AI 渠道或 UCP 已真实接入。
