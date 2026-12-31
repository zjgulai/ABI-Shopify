# `packages/mcp-gateway`

ABI-Shopify OS v2 14 域按需挂载窄口 MCP 协议网关（仅开放 `READ` / `PROPOSE` 契约，单向解耦）。

## 核心安全边界

1. **单向依赖隔离**：仅由本网关单向消费 `packages/modules/`、`packages/control-plane/` 与 `packages/operators/pack_registry/` 公开契约；核心业务包（`control-plane`、`operators`、`modules`）严禁反向导入 `mcp` 或 `mcp_gateway`。
2. **14 模块按需挂载**：默认挂载 `m00`–`m10`、`m90`–`m92` 全部 14 个模块（31 个工具：18 `READ` + 13 `PROPOSE`），也支持通过 `enabled_modules=["m03", "m05"]` 或 CLI `--modules m03,m05` 仅挂载所需领域，未启用模块的已知工具返回结构化拒绝 `error_code="MODULE_NOT_ENABLED"` 并记录审计日志。
3. **100% 向后兼容 Wave 5 六工具**：完整保留 `get_cockpit_overview`、`list_pending_proposals`、`search_sop_and_compliance`、`propose_draft_product`、`propose_ad_action`、`propose_voc_rewrite` 签名与语义。
4. **8 项高危黑名单与 `DIRECT_WRITE` 零容忍**：无论在注册（`register_tool` / `register_module_spec`）还是调用阶段，任何黑名单工具（`delete_product`、`publish_product`、`create_refund`、`modify_payment_gateway`、`publish_theme`、`update_ledger`、`write_orders`、`bulk_delete_variants`）或 `DIRECT_WRITE` 模式均抛出 `McpForbiddenToolError`（同时继承 `SecurityPolicyError`）并落盘审计。
5. **三元组多租户隔离（Fail-Closed）**：所有工具经 `PackRegistry.validate_affiliation` 严格校验 `(tenant_id, store_id, brand_id)` 归属；模块化工具强制三项非空且同属同一品牌，跨品牌混传直接触发 `McpIsolationError`。

## CLI 使用示例

```bash
# 健康检查（验证 14 模块加载完整且 0 高危工具暴露）
python3 -m mcp_gateway --healthcheck

# 列出全部 14 模块已挂载工具清单（JSON）
python3 -m mcp_gateway --modules all --list-tools-json

# 按需仅挂载商品合规 (m03) 与广告止损 (m05)
python3 -m mcp_gateway --modules m03,m05 --list-tools-json
python3 -m mcp_gateway --modules m03,m05
```
