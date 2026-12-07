---
title: Loop D UCP/Catalog 本地 Readiness 验收包
date: 2026-07-01
status: local_readiness_passed_blocked_by_t7_auth
verification_level: local_validation_only
boundary: no-external-mcp-no-agent-profile-no-cart-checkout-no-payment
loop_id: loop-d-ucp-catalog-readiness
---

# Loop D UCP/Catalog 本地 Readiness 验收包

## 1. 本轮目标

在 Loop C 尚未完成真实测试店只读授权前,先确认 UCP/Catalog 接入所需的本地知识、插件 skill、检索入口和人审边界是否齐备。

本轮不执行真实 UCP/Catalog 接入,不注册 agent profile,不调用公共 MCP/Catalog 端点,不创建购物车、结账或支付授权。

## 2. 五组件落地

| 组件 | 本轮定义 | 当前结果 |
|---|---|---|
| 目标 | 把 UCP/Catalog 从“后续方向”拆成可执行前置条件和风险门禁。 | 已完成本地 readiness。 |
| 状态 | `blocked_by_t7_auth` -> `local_readiness_passed_blocked_by_t7_auth`。 | 本地知识与 skill 可用,真实接入仍被测试店授权阻塞。 |
| 动作 | 读取 UCP SOP、代理式商务技术栈、UCP skill,执行三组本地 RAG 检索。 | 资产存在,检索能召回 UCP/Catalog/MCP/人审闸。 |
| 评价 | 检查是否具备 agent profile、Catalog Search/Lookup、Cart、Identity、Checkout、Order Management 和支付/人审边界的知识入口。 | 入口齐备,但外部能力未验证。 |
| 记忆/反馈 | 将 Loop D 拆成 local readiness、read-only discovery、cart/checkout/payment gate 三段。 | 已回写 `.kiro/plan/*`。 |

## 3. 本地资产检查

| 资产 | 状态 | 作用 |
|---|---|---|
| `kb/10-自动化编排/UCP接入SOP.md` | 存在 | UCP/Catalog 接入主 SOP。 |
| `kb/02-建站与基础设施/Shopify代理式商务技术栈2026.md` | 存在 | 解释 UCP、Catalog API、MCP 家族和 agentic commerce 背景。 |
| `kb/marketplace/plugins/shopify-ai-kb/skills/shopify-ucp-onboarding/SKILL.md` | 存在 | 本地插件化触发入口。 |
| `kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md` | 存在 | 真实店铺读写前的人审/回滚 Runbook。 |
| `kb/10-自动化编排/T7测试店授权前置包.md` | 存在 | T7 授权前置依赖。 |
| `kb/site/kb_data.js` | 存在 | 网站/RAG 数据入口。 |

## 4. 本地检索证据

命令:

```bash
python3 kb/_rag/kb_index/cli.py search 'UCP Catalog API Agent profile 商品被 AI Agent 发现' -k 5
python3 kb/_rag/kb_index/cli.py search 'Storefront Catalog MCP product search checkout' -k 5
python3 kb/_rag/kb_index/cli.py search '支付 授权 身份链接 订单管理 人审 UCP' -k 5
```

输出已保存:

- `tmp/loop-d-ucp-catalog-readiness/search_ucp_catalog.txt`
- `tmp/loop-d-ucp-catalog-readiness/search_storefront_mcp.txt`
- `tmp/loop-d-ucp-catalog-readiness/search_ucp_risk_gate.txt`

召回摘要:

| 查询 | Top 召回 | 判断 |
|---|---|---|
| UCP/Catalog/Agent profile | `10-自动化编排/UCP接入SOP.md` | 可召回主接入路径。 |
| Storefront/Catalog MCP/product search/checkout | `shopify-ucp-onboarding/SKILL.md`、`Shopify代理式商务技术栈2026.md` | 可召回技能入口和 MCP 家族说明。 |
| 支付授权/身份链接/订单管理/人审 | `shopify-ucp-onboarding/SKILL.md`、`UCP接入SOP.md` 人审闸 | 可召回风险边界。 |

## 5. 事实、推断与不确定项

**事实**

- 本地 UCP/Catalog SOP、技术栈文档、marketplace skill 和 T7 依赖文档均存在。
- 本地 RAG 可召回 UCP/Catalog/MCP/checkout/人审相关材料。
- 本轮没有注册 agent profile,没有调用公共 MCP/Catalog 端点,没有执行 cart/checkout/payment。
- Loop C 仍停留在 `local_pass_auth_required`,真实测试店只读授权未完成。

**推断**

- 当前项目已经具备 UCP/Catalog 接入的知识入口和插件触发入口。
- 下一步真正的价值断点不是继续扩写概念,而是先完成 Loop C 测试店只读授权,再做外部 MCP/Catalog 只读发现验证。

**不确定项**

- 仓库内 UCP 官方资料最近一次标注更新时间为 2026-06-25/2026-06-26,本轮未重新联网核验官方文档是否变化。
- 当前没有真实测试店、agent profile、商品 Catalog endpoint 或测试 checkout 证据。

## 6. 下一步门禁

进入真实 Loop D 前,必须满足:

1. Loop C 至少完成 `test_store_readonly_authorized`。
2. 重新核验 Shopify/UCP/Catalog 官方文档和当前命令入口。
3. 用户明确同意只读发现验证范围,且不触发 cart/checkout/payment。
4. 若进入 cart/checkout/payment/AP2,必须单独审批支付授权、身份链接和订单管理边界。

## 7. 状态迁移

| 当前状态 | 下一状态 | 触发条件 |
|---|---|---|
| `local_readiness_passed_blocked_by_t7_auth` | `official_docs_refreshed` | 联网只读核验官方 UCP/Catalog/Shopify docs。 |
| `official_docs_refreshed` | `catalog_readonly_discovery_ready` | Loop C 测试店只读授权完成,并明确外部只读验证范围。 |
| `catalog_readonly_discovery_ready` | `catalog_readonly_verified` | agent profile / Catalog Search/Lookup 只读证据通过,无 cart/checkout/payment。 |
| `catalog_readonly_verified` | `cart_checkout_gate_ready` | 用户单独批准 cart/checkout 测试链路和资金/订单边界。 |
