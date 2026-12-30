# `schemas/shopify-graphql`

Shopify Admin GraphQL 参数化查询与离线精简 Schema 契约目录。

## 文件清单

- `products_cursor_page.graphql`：商品列表游标分页查询契约（`$first: Int!`, `$after: String`, `$query: String`）。
- `shopify_admin_2026_10_slim.graphql`：Shopify Admin GraphQL API `2026-10` 离线精简 SDL Schema，供 `packages/sandbox` 在零网络、零第三方依赖条件下执行静态校验。

## 规范

- 商品与变体列表查询必须采用游标分页参数（`$first: Int!`, `$after: String`）并返回 `pageInfo { hasNextPage endCursor }`。
- 禁止编写固定单页截断查询导致超规模店铺静默漏检。
- 高危写操作（删除、取消订单、退款、发布商品/主题等）在离线 SDL 中保留签名，仅用于让 `graphql_validator` 显式报出 `FORBIDDEN_MUTATION`，不构成执行授权。
