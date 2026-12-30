# `schemas/shopify-graphql`

Shopify Admin GraphQL 参数化查询契约目录。

## 规范

- 商品与变体列表查询必须采用游标分页参数（`$first: Int!`, `$after: String`）并返回 `pageInfo { hasNextPage endCursor }`。
- 禁止编写固定单页截断查询导致超规模店铺静默漏检。
