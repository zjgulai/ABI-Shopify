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

## Wave 3：Liquid strict2 沙箱与本地结账 E2E 回放

- `sandbox/liquid_sandbox.py`（亦可通过顶层 `liquid_sandbox` 导入，或从 `sandbox` 包根导出）：
  - 导出：`audit_liquid_template`、`detect_liquid_engine`、`LiquidSandboxIssue`、`LiquidSandboxReport`、`DEPRECATED_LIQUID_FILTERS`、`DEFAULT_FORBIDDEN_LIQUID_FILTERS`、`METAFIELD_MAX_BYTES`。
  - 引擎自适应：检测到本机 `ruby` + `liquid` gem 时走 `ruby_liquid_strict2`（`Liquid::Template.parse(..., error_mode: :strict2)` 子进程），否则诚实回退到纯 Python 标准库校验器 `python_strict2_fallback`。
  - 7 类硬阻断错误码：`LIQUID_SYNTAX_ERROR`、`LIQUID_DEPRECATED_FILTER`、`LIQUID_UNDECLARED_VARIABLE`、`LIQUID_FORBIDDEN_FILTER`、`LIQUID_RENDER_SCORE_EXCEEDED`、`LIQUID_RENDER_BLOCKING_SCRIPT`、`LIQUID_METAFIELD_128KB_EXCEEDED`。
- `sandbox/checkout_e2e.py`（亦可通过顶层 `checkout_e2e` 导入，或从 `sandbox` 包根导出）：
  - 导出：`IsolatedMockStorefront`、`CheckoutE2EScenario`、`E2ECheckItem`、`E2EReplayReport`、`detect_checkout_runner`、`run_checkout_e2e_verification`。
  - 零外网回环：内置 `IsolatedMockStorefront`（`ThreadingHTTPServer` 仅绑定 `127.0.0.1:0`，退出自动 `shutdown()` + `server_close()`），提供 `GET /products/s12-pro`、`POST /cart/add.js`、`GET /cart.js`、`POST /checkout/simulate` 与 6 类故障注入开关。
  - 运行器自适应：检测到 `playwright` 时走 `playwright_chromium`，否则诚实使用零依赖 `local_http_verifier`。
  - 四大电商黄金不变量：同 SKU 不同 `properties` 拆行防合并（`CART_LINE_PROPERTY_COLLISION`）、自动折扣与 `#R-042` `$0.00` 赠品 `SKU-MC-G04` 试算误差 `<= 0.01` 且非负（`DISCOUNT_CALCULATION_DRIFT` / `NEGATIVE_PAYABLE_FLOOR` / `GIFT_LINE_INVALID`）、零未捕获 JS 错误（`UNCAUGHT_JS_ERROR`）、`Product` + `FAQPage` JSON-LD 与 WebMCP `document.modelContext` 契约检测（`MISSING_JSONLD_SCHEMA` / `MISSING_WEBMCP_CONTRACT`），并返回 4 句面向业务的中文判定 `plain_verdicts`。
