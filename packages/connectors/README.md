# `packages/connectors`

外部平台连接器适配层骨架（Shopify Admin GraphQL 等）。

## 核心约束

- 商品列表查询必须使用游标分页契约（`$first` + `$after` + `pageInfo { hasNextPage endCursor }`），严禁单页固定拉取导致静默漏检。
- 店铺凭据仅允许以信封密文（`CredentialEnvelope`）形态传递，由独立 KMS / 密钥管理服务解密，禁止明文落盘或硬编码默认值。
