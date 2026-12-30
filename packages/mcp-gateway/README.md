# `packages/mcp-gateway`

对外工具协议网关边界占位包。

- 与 `packages/control-plane/`、`packages/operators/` 保持单向解耦：仅由网关调用控制面公开契约，禁止核心控制面反向依赖本包。
- 所有工具调用必须透传 `tenant_id` 与 `store_id` 隔离上下文。
