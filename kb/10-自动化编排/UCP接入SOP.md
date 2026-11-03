---
title: UCP 接入 SOP — 让商品被 AI Agent 发现并成交
stage: 10-自动化编排
layer: 流程阶段
tags: [ucp, catalog-api, ap2, mcp, agentic-commerce, sop]
sources: [shopify官方, web]
status: official_docs_checked_2026-07-01
updated: 2026-07-01
summary: Universal Commerce Protocol 接入 SOP:按 Catalog discovery、Cart、Checkout、Order 和 Payment/AP2 分层推进,让独立站商品进入 AI 渠道前先建立认证、只读、资金和订单门禁。
---

# UCP 接入 SOP

> 目标:让 Shopify 商品/店铺具备被 AI Agent 发现、加购、结账和订单跟踪的接入路径。UCP 是公开 agentic commerce 标准,但项目执行必须按 **Catalog discovery -> Cart -> Checkout -> Order -> Payment/AP2** 分层授权,并把凭据、身份、资金和订单动作留在人审闸内。

## 1. 适用判断
- 想让商品出现在 AI 购物渠道(如 Copilot 等)并在对话内成交 → 做。
- 仅自有站 DTC、暂不接 AI 渠道 → 可缓,先把 Catalog 数据规范好(见 [[03-商品上架与Listing]])。

## 2. 接入分层

| 阶段 | 目标 | 最小证据 | 边界 |
|---|---|---|---|
| 0. Docs / local readiness | 确认 UCP/Catalog 文档、skill、Runbook 和数据契约 | 本地检索、公开文档刷新、无凭据台账 | 只做公开资料和本地文件,不触发外部端点 |
| 1. Agent profile / credentials | 在 Developer Dashboard 准备 agent profile 或教程所需 credentials | profile/credentials 状态摘要,不记录密钥值 | 凭据、client secret、bearer token 不写入仓库或报告 |
| 2. Catalog discovery | 验证 Global Catalog 或 Storefront Catalog 的 search/lookup/get_product | 只读查询摘要、范围、限流和响应结构 | 只读发现;不创建 cart、checkout 或订单动作 |
| 3. Cart building | 验证可将候选商品加入 cart 会话 | cart 草案和字段摘要 | cart 仍需用户/业务授权,不得进入支付 |
| 4. Checkout | 验证 checkout 会话和认证/签名要求 | checkout draft 或 sandbox 摘要 | 资金动作、Shop Pay、支付授权必须单独审批 |
| 5. Order monitoring | 验证订单状态、履约、退换货监控路径 | order read-only 摘要和访问 scope | 订单、客户、售后数据受隐私与审计约束 |

## 3. 开发者侧接入

1. **注册或配置 Agent profile**:在 Shopify Developer Dashboard 处理 agent profile/业务 profile。公开文档显示开发入口存在,但具体账号状态必须现场确认。
2. **区分 Catalog 范围**:
   - **Global Catalog**:跨 Shopify 生态的商品发现,适合先做 search/lookup/get_product 只读 smoke。
   - **Storefront Catalog**:单店商品、政策和 FAQ 发现,依赖目标店铺公开或授权配置。
3. **实现 UCP 核心能力**:Catalog Search/Lookup · Cart Building · Identity Linking(OAuth 2.0) · Checkout · Order Management。
4. **认证与凭据**:完整教程可能涉及 Dev Dashboard API credentials、client credentials 和 runtime bearer token。所有凭据只允许由用户现场处理,不得写入仓库、前端、截图或聊天正文。
5. **支付**:AP2(payment mandates + verifiable credentials) 属于资金/身份授权层,必须单独人审。

## 4. 商家侧(让"我的"商品进 AI 渠道)
- **Catalog 数据规范化**:用 **Catalog API** 让商品标准化、实时准确(价格/库存),AI 才能正确发现与展示。
- **政策/FAQ 齐全**:Storefront MCP 的 `search_shop_policies_and_faqs` 会被 Agent 调用。
- **开通 Shop Pay**:支持对话内结账。
- **可发现性证据**:没有 agent profile / Catalog Search/Lookup 响应前,只能标记为 `local_readiness` 或 `public_docs_checked`。

## 5. 人审 / 合规闸(见 [[91-合规与风控]])
- 支付授权(AP2 mandate)、身份链接(OAuth)、订单管理需**审计日志**。
- 价格/库存必须实时准确(避免 Agent 报错单)。
- 资金动作:本助手不替你执行;授权与上线由你确认。
- Cart、Checkout、Order、退款、换货、客户身份和 payment mandate 均不得由本地 readiness 自动升级。

## 6. 验证

推荐按四段验收:

1. **Catalog read-only discovery**:只测 search/lookup/get_product,记录 query、范围、响应摘要和限流信息。
2. **Cart gate**:只在测试链路创建 cart draft,记录商品、数量、价格和回滚/废弃方式。
3. **Checkout/payment gate**:单独审批 checkout、Shop Pay、AP2/payment mandate 和身份链接。
4. **Order monitoring gate**:只读订单状态、履约、退换货和售后事件前,先确认 scope、隐私和审计。

真实店铺读写前,按 `AI-Toolkit_UCP测试店受控写验收Runbook.md` 先完成测试店授权、只读检查、写入预案、人审批准、低风险写入、写后复查与回滚记录。

### 来源
- shopify.dev《Build commerce agents with UCP》https://shopify.dev/docs/agents · 《About Catalogs》https://shopify.dev/docs/agents/catalog
- shopify.dev《Global Catalog MCP》https://shopify.dev/docs/agents/catalog/global-catalog
- shopify.dev《Authenticate your agent》https://shopify.dev/docs/agents/get-started/authentication
- shopify.dev《Carts and checkout for agents》https://shopify.dev/docs/agents/carts-and-checkout
- shopify.dev《About orders》https://shopify.dev/docs/agents/orders
- ucp.dev 与 Core Concepts:http://ucp.dev/documentation/core-concepts/
- Google UCP Guide:https://developers.google.com/merchant/ucp
- Google Developers《Under the Hood: UCP》https://developers.googleblog.com/under-the-hood-universal-commerce-protocol-ucp/
- Shopify Engineering《Building the UCP (2026)》https://shopify.engineering/ucp
