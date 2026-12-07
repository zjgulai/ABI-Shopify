---
title: Loop D UCP/Catalog 官方文档刷新验收包
date: 2026-07-01
status: official_docs_refreshed_external_execution_blocked
verification_level: L1-public-readonly
boundary: no-agent-profile-no-mcp-call-no-cart-checkout-payment-no-shopify-store-access
loop_id: loop-d-official-docs-refresh
---

# Loop D UCP/Catalog 官方文档刷新验收包

## 1. 本轮目标

在真实接入 UCP/Catalog 前,用 2026-07-01 只读打开的官方资料刷新本项目口径,明确哪些可以作为当前事实,哪些仍然只是待授权执行路径。

本轮只做公开文档核验,不注册 agent profile,不生成或读取 API credentials,不调用 Catalog/Storefront/Cart/Checkout/Order MCP,不执行 Shopify 店铺登录、读写、cart、checkout、payment 或 order 查询。

## 2. 五组件落地

| 组件 | 本轮定义 | 当前结果 |
|---|---|---|
| 目标 | 刷新 UCP/Catalog/AI Toolkit/Cart/Checkout/Order 官方口径。 | 已完成公开文档只读核验。 |
| 状态 | `local_readiness_passed_blocked_by_t7_auth` -> `official_docs_refreshed_external_execution_blocked`。 | 可进入下一步 KB/Runbook 口径同步,但不能进入真实 MCP/Catalog 执行。 |
| 动作 | 打开 Shopify Dev Docs、UCP.dev、Google UCP Guide/Blog 等公开资料。 | 形成 source ledger 和门禁判断。 |
| 评价 | 核对 Catalog 范围、认证、工具链、cart/checkout/order 边界和支付/订单风险。 | 发现需强化认证与 checkout/payment 门禁表达。 |
| 记忆/反馈 | 回写 `.kiro/plan/*`;正式 KB 同步作为后续 loop。 | 已写入计划状态。 |

## 3. Source Ledger

| 来源 | 只读核验内容 | 本项目采用口径 |
|---|---|---|
| [Shopify Dev Docs: Build commerce agents with UCP](https://shopify.dev/docs/agents) | Shopify 将 UCP 和 UCP-compliant MCP servers 作为 agentic commerce 主入口;UCP CLI 可覆盖 Catalog、cart、checkout、order tracking 等流程。 | UCP 是当前 Shopify 代理式商务主线,但完整流程不等于已授权执行。 |
| [Shopify Dev Docs: About Catalogs](https://shopify.dev/docs/agents/catalog) | Shopify 提供 Global Catalog 与 Storefront Catalog 两类接口;前者跨商家,后者单店;二者都实现 UCP Catalog capability,但范围和可用功能不同。 | 本项目必须区分 Global Catalog discovery 与单店 Storefront Catalog discovery。 |
| [Shopify Dev Docs: Global Catalog MCP](https://shopify.dev/docs/agents/catalog/global-catalog) | Global Catalog MCP 用于跨 Shopify 生态搜索发现产品;工具流包含 search/lookup/get_product;AI Toolkit 的 `ucp` skill 可辅助调用。 | 后续只读 discovery 可先从 search/lookup/get_product 做最小验证,不能直接跳到 checkout。 |
| [Shopify Dev Docs: AI Toolkit](https://shopify.dev/docs/apps/build/ai-toolkit) | AI Toolkit 提供 plugin、skills、Dev MCP server;当前要求 Node.js 18+;Dev MCP server 本身不要求认证,但 store execute / store access 仍要另行分层。 | 本项目 T7 preflight 里 Node 22.12+ 是更保守口径;AI Toolkit 文档刷新后可在正式 SOP 中标注最低要求与本项目推荐要求。 |
| [Shopify Dev Docs: Authenticate your agent](https://shopify.dev/docs/agents/get-started/authentication) | 完整教程涉及 Dev Dashboard、API credentials、client credentials、runtime bearer token;token 有时效。 | 不能把“agent profile/no API key”泛化成所有 UCP 调用都无需凭据;credential 和 token 不得写入仓库或报告。 |
| [Shopify Dev Docs: Carts and checkout for agents](https://shopify.dev/docs/agents/carts-and-checkout) | Cart 用于浏览期迭代,Checkout 是购买期会话;Checkout 请求要求认证或 signed request。 | Cart/Checkout 必须单独门禁;checkout/payment 不属于当前 read-only discovery。 |
| [Shopify Dev Docs: About orders](https://shopify.dev/docs/agents/orders) | Checkout 后可通过 Order MCP / webhooks 监控履约、退货、退款、换货等生命周期;工具使用受访问和限流约束。 | Order monitoring 涉及订单状态和售后风险,需要额外授权和审计。 |
| [UCP.dev](https://ucp.dev/) | UCP 覆盖 Catalog Search/Lookup、Cart Building、Identity Linking、Checkout、Order Management。 | 本项目的能力地图保持五类能力,但按读/写/资金/订单分层授权。 |
| [Google UCP Guide](https://developers.google.com/merchant/ucp) 与 [Google Developers Blog](https://developers.googleblog.com/under-the-hood-universal-commerce-protocol-ucp/) | Google 将 UCP 定位为 open standard,连接 AI surfaces、businesses、payment providers,并强调 merchant of record、trust/accountability、AP2 兼容等。 | 支付授权、身份链接和订单管理必须作为 L4 authorized-live 边界,不能被本地 readiness 或公开文档核验替代。 |

## 4. 事实、推断与不确定项

**事实**

- 本轮完成公开官方文档只读核验,证据等级为 `L1-public-readonly`。
- Shopify 官方文档显示 UCP/Catalog/Cart/Checkout/Order 已形成 agentic commerce 文档体系。
- Global Catalog 与 Storefront Catalog 范围不同,均需按接口范围和认证边界处理。
- 完整教程会涉及 Dev Dashboard/API credentials/bearer token;本轮没有读取、创建或保存任何凭据。
- 本轮没有调用任何 MCP/Catalog/Cart/Checkout/Order 端点,没有执行 Shopify 店铺登录、读取或写入。

**推断**

- 本项目本地 UCP/Catalog 方向仍成立,且可以进入“正式 SOP 口径同步”小 loop。
- 下一步真实价值验证应按 `Catalog read-only discovery -> cart gate -> checkout/payment gate -> order monitoring gate` 拆开,不能把它们合并成“UCP 已接入”。

**不确定项**

- 本轮没有进入 Dev Dashboard,因此不能确认我们账号是否已有 Catalog API credentials、agent profile 或业务 profile。
- 本轮没有测试任何商家 `/.well-known/ucp` 或 `/api/ucp/mcp`,因此不能证明任一具体店铺已支持 Storefront Catalog/Cart/Checkout。
- 官方文档仍可能继续快速变化;真实执行前应再次刷新对应页面。

## 5. 当前项目需要修正的表达

| 原表达风险 | 修正口径 |
|---|---|
| “UCP/Catalog 接入无需审批” | 可保留为“公开文档显示开发入口存在”,但真实 credential、agent profile、cart/checkout/payment/order 都需要按范围授权和审计。 |
| “调用公共 MCP 端点即可走全流程” | 应拆成 Global/Storefront Catalog discovery、Cart、Checkout、Order 四个阶段;每阶段不同认证、限流和风险。 |
| “Catalog 已可被 AI 渠道发现” | 没有 agent profile / Catalog Search/Lookup 证据前,只能说“项目具备本地接入准备和公开文档口径”。 |
| “Shopify AI Toolkit 可管理店铺” | 必须分清 docs/schema/dev MCP、本地 CLI store execute、真实 store access 和生产写入。 |

## 6. 下一步门禁

允许的下一步:

1. **正式 KB/Runbook 口径同步**:更新 UCP SOP、T7 Runbook 或计划文档中的认证、Catalog、Cart/Checkout/Order 分层表达。
2. **Catalog read-only discovery 准备**:准备不含凭据的命令模板、证据台账和审批文本。

仍然禁止:

- 注册或修改 agent profile。
- 创建、读取或输出 API credentials / client secret / bearer token。
- 调用 Global/Storefront Catalog MCP、Cart MCP、Checkout MCP、Order MCP。
- 创建 cart、checkout、payment mandate、order lookup 或 webhook。
- 把公开文档刷新说成真实 Shopify/UCP/Catalog 接入完成。

## 7. 状态迁移

| 当前状态 | 下一状态 | 触发条件 |
|---|---|---|
| `official_docs_refreshed_external_execution_blocked` | `canonical_kb_sync_ready` | 用户继续授权 docs-only/KB 同步 loop。 |
| `canonical_kb_sync_ready` | `catalog_readonly_discovery_ready` | Loop C 测试店只读授权或明确 Catalog 只读发现范围完成。 |
| `catalog_readonly_discovery_ready` | `catalog_readonly_verified` | 真实 search/lookup/get_product 只读证据通过,且无 cart/checkout/payment。 |
| `catalog_readonly_verified` | `cart_checkout_payment_gate_required` | 用户单独批准购物车、结账、支付和订单边界评估。 |
