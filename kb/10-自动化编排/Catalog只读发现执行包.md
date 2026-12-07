---
title: Catalog 只读发现执行包
stage: 10-自动化编排
layer: 流程阶段
tags: [ucp, catalog, discovery, read-only, evidence, approval-gate]
sources: [shopify官方, UCP接入SOP, T7测试店授权前置包]
status: blocked_auth_packet_ready
updated: 2026-07-01
summary: UCP/Catalog discovery 的只读执行包,用于在测试店授权和 agent profile 准备后验证商品可发现性、字段一致性、限流与证据台账;不进入 cart、checkout、order 或 payment。
---

# Catalog 只读发现执行包

> 目标:把 UCP/Catalog 的第一段真实执行拆成可审计的只读 discovery。它只验证商品能否被 AI channel / Catalog search / lookup 发现,以及价格、币种、库存、履约承诺、政策 FAQ 等关键字段是否和 Shopify 源数据一致。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| 本地知识准备 | packet_ready | UCP SOP、T7 Runbook、官方文档刷新和本执行包已准备 |
| 测试店授权 | blocked_auth | 需要用户现场完成 `shopify auth login` 或等价授权 |
| Agent profile / credentials | blocked_manual_profile | 需要用户在 Developer Dashboard 或官方教程入口现场处理 |
| Catalog discovery | blocked_auth | 授权与 profile 就绪后才能执行只读 search / lookup / get_product |
| Cart / checkout / order / payment | gated_later | 本执行包不覆盖资金、身份链接、订单或购物车创建 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 验证 ABI 测试商品在 Catalog discovery 中可被查询、可被 lookup,且核心展示字段与 Shopify 测试店源数据一致 |
| 状态 | `blocked_auth_packet_ready`;等待测试店只读授权、agent profile/credentials 状态摘要和只读工具可见 |
| 动作 | 只读 search、lookup、get_product,记录 query、范围、响应摘要、限流和字段比对 |
| 评价 | 以可发现性、字段一致性、证据完整度、边界合规四类指标判断是否可进入 Cart gate |
| 记忆/反馈 | 将证据摘要写入 `tmp/loop-d-catalog-discovery/`;通过后再回写 UCP SOP/Runbook 和计划进度 |

## 3. 前置条件

执行前必须同时满足:

1. 测试店或 development store 域名由用户确认。
2. 本地 preflight 通过,或仅剩人工授权项。
3. 用户现场完成 Shopify 只读授权,且 whoami / 目标店摘要显示为测试店。
4. Agent profile / credentials 状态已由用户现场确认,报告只记录状态摘要。
5. 官方文档入口、tool 名称、API version 或 MCP schema 已在执行当天复核。
6. 证据目录已创建,且只保存脱敏摘要。

## 4. 禁止动作

- 不保存 client secret、bearer token、password、private key、API key。
- 不把完整认证响应、cookie、header 或 authorization 字段写入仓库、报告、截图或聊天正文。
- 不创建 cart、checkout、payment mandate、order lookup 或身份链接。
- 不读取生产店、真实客户、真实订单、退款、履约写入或广告预算。
- 不把只读 discovery 结果表达为完整 UCP 接入、AI channel 已成交或支付链路可用。

## 5. 样例查询矩阵

| 查询类型 | 跨境业务问题 | 示例 query | 预期证据 |
|---|---|---|---|
| 品牌词 | AI 渠道能否识别品牌商品 | `ABI wireless charger` | 返回测试店商品或明确无结果原因 |
| 品类词 | 非品牌买家能否按需求发现商品 | `travel fast charging adapter for US EU` | 命中品类、标题、类目或属性摘要 |
| 本地化关键词 | 多语言/多市场 Listing 是否可被发现 | `adaptador de carga rapida para viaje` | 返回语言/市场覆盖状态 |
| 价格币种 | 多币种展示是否与源数据一致 | `ABI charger price USD EUR` | 价格、币种、税费/运费边界摘要 |
| 库存履约 | Agent 是否会展示缺货或不可达承诺 | `ABI charger in stock delivery to Germany` | 库存、配送国家、履约承诺摘要 |
| 政策 FAQ | 售后、退货、保修是否能被 Agent 引用 | `ABI return policy warranty charger` | policy/FAQ 来源和更新时间摘要 |

## 6. 执行命令模板

先做本地与授权摘要:

```bash
RUN_ID="loop-d-catalog-discovery-YYYYMMDD-HHMM"
STORE_DOMAIN="your-dev-store.myshopify.com"
mkdir -p "tmp/loop-d-catalog-discovery/${RUN_ID}"

python3 kb/tools/t7_test_store_preflight.py \
  --store-domain "${STORE_DOMAIN}" \
  --json > "tmp/loop-d-catalog-discovery/${RUN_ID}/00_preflight.json"

shopify auth whoami > "tmp/loop-d-catalog-discovery/${RUN_ID}/01_whoami.summary.txt"
```

Catalog 工具可见后,再把官方当天确认的 tool name 填入下面模板。模板中的 `catalog_tool` 是占位符,不得在未确认真实工具 schema 时直接执行。

```bash
# Replace catalog_tool after official docs / MCP tool list confirms the exact read-only command.
catalog_tool search --query "ABI wireless charger" --limit 5 \
  > "tmp/loop-d-catalog-discovery/${RUN_ID}/10_search_brand.summary.json"

catalog_tool search --query "travel fast charging adapter for US EU" --limit 5 \
  > "tmp/loop-d-catalog-discovery/${RUN_ID}/11_search_category.summary.json"

catalog_tool lookup --product-id "gid-or-catalog-product-id" \
  > "tmp/loop-d-catalog-discovery/${RUN_ID}/20_lookup_product.summary.json"
```

证据写入前必须人工检查输出,删除 token、cookie、header、完整 request、完整 customer/order 字段。

## 7. 证据台账模板

```json
{
  "run_id": "loop-d-catalog-discovery-YYYYMMDD-HHMM",
  "evidence_level": "catalog_readonly_discovery",
  "store_domain": "example-dev.myshopify.com",
  "store_type": "development_store",
  "operator": "user-authorized-local-session",
  "auth_summary": {
    "whoami_checked": true,
    "target_store_confirmed": true,
    "secret_values_recorded": false
  },
  "profile_summary": {
    "agent_profile_checked": true,
    "credentials_values_recorded": false,
    "scope_summary": "catalog-readonly"
  },
  "queries": [
    {
      "query_id": "brand_abi_wireless_charger",
      "query": "ABI wireless charger",
      "surface": "global_or_storefront_catalog",
      "result_count": 0,
      "top_result_summary": "title/category/handle only",
      "field_match": {
        "title": "unknown",
        "price_currency": "unknown",
        "inventory": "unknown",
        "delivery_promise": "unknown",
        "policy_faq": "unknown"
      },
      "raw_response_path": "redacted-or-summary-path"
    }
  ],
  "rate_limit_summary": {
    "observed": false,
    "retry_after": null
  },
  "boundary": {
    "cart_created": false,
    "checkout_created": false,
    "payment_touched": false,
    "order_touched": false,
    "production_store_touched": false
  },
  "evaluation": {
    "discoverability": "blocked|partial|pass",
    "field_consistency": "blocked|partial|pass",
    "evidence_completeness": "blocked|partial|pass",
    "next_gate": "stay_catalog_discovery"
  }
}
```

## 8. 评价标准

| 评价项 | 通过口径 | 停留口径 |
|---|---|---|
| 可发现性 | 至少 3 类 query 返回目标测试商品或明确可解释的无结果原因 | 工具不可见、profile 未就绪、query schema 未确认 |
| 字段一致性 | 标题、handle、价格币种、库存/可售、履约承诺与 Shopify 只读源数据一致 | 响应字段缺失、币种/库存/政策口径冲突 |
| 证据完整度 | run_id、query、范围、响应摘要、限流、字段比对、边界字段齐全 | 原始输出未脱敏、缺少 whoami/profile 摘要 |
| 边界合规 | cart/checkout/payment/order/production 相关字段均为 false | 发现任何资金、订单、客户或生产店触达 |

只有四项均为 `pass`,才允许提出 Cart gate 方案。Cart gate 仍需单独人审。

## 9. 状态码

| 状态码 | 含义 | 下一动作 |
|---|---|---|
| `blocked_missing_auth` | 本地包就绪,但测试店只读授权缺失 | 用户现场授权 |
| `blocked_missing_profile` | 测试店可读,但 agent profile/credentials 状态缺失 | 用户现场确认 Developer Dashboard |
| `blocked_schema_unknown` | tool 名称或 schema 未确认 | 当天复核官方文档和 MCP tool list |
| `blocked_scope_insufficient` | 只读 scope 不足 | 调整 scope 后重新授权 |
| `blocked_rate_limited` | discovery 查询触发限流 | 记录限流和重试窗口 |
| `partial_data_quality` | 商品数据可见,但价格、币种、库存或政策字段不完整 | 回到 Listing/Catalog 数据修正 |
| `pass_catalog_readonly` | 只读发现和字段比对通过 | 准备 Cart gate 审批包 |

## 10. 业务价值

- **选品与 Listing**:提前发现 AI 渠道搜不到商品、关键词错配或多语言字段缺口,避免广告投放和 GEO 内容把流量带到不可识别商品。
- **多市场销售**:核对币种、库存、配送国家和退换货政策,降低跨境买家在对话式购物中的价格/履约误解。
- **合规与资金安全**:把 UCP 第一段限定在只读发现,让 cart、checkout、payment、order 各自保留审批闸。
- **规模复制**:同一证据包可复制到新品类、新国家站、新语言 Listing 和新 AI channel onboarding。

## 11. 关联文件

- [UCP 接入 SOP](UCP接入SOP.md)
- [AI-Toolkit / UCP 测试店受控写验收 Runbook](AI-Toolkit_UCP测试店受控写验收Runbook.md)
- [T7 测试店授权前置包](T7测试店授权前置包.md)
