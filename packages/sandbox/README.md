# `packages/sandbox`

变更预览（Dry-Run Diff）、回滚快照模拟、离线 GraphQL 门禁校验与 E2E 读回验收沙箱边界包。

## 模块

- `sandbox/graphql_validator.py`（亦可通过顶层 `graphql_validator` 导入，或从 `sandbox` 包根导出）：纯 Python 标准库实现的递归下降 SDL 解析器与 GraphQL 操作校验器，默认加载 `schemas/shopify-graphql/shopify_admin_2026_10_slim.graphql`（API `2026-10`）。
  - 导出：`validate_graphql_operation`、`GraphQLValidationIssue`、`GraphQLValidationResult`、`FORBIDDEN_MUTATIONS`。
  - 拦截类别：`SYNTAX_ERROR`、`UNSUPPORTED_OPERATION`、`FORBIDDEN_MUTATION`（含别名与根级片段绕过）、`UNKNOWN_FIELD`、`UNKNOWN_ARGUMENT`、`MISSING_REQUIRED_ARGUMENT`、`MISSING_VARIABLE`、`UNDEFINED_VARIABLE`。
  - 永久黑名单（10 项）：`productDelete`、`productDeleteAsync`、`productVariantsBulkDelete`、`orderDelete`、`orderCancel`、`refundCreate`、`publishablePublish`、`publishablePublishToCurrentChannel`、`themePublish`、`themeDelete`。

## 约束

- 写前必须在沙箱内生成结构化 `diff_patch_json` 并通过离线 GraphQL 门禁，禁止未经预演直接下发生产变更。
- 严格与生产写凭据隔离，零网络调用、零第三方 GraphQL 依赖。
