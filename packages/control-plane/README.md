# `packages/control-plane`

ABI-Shopify OS v2 控制面核心骨架，强制实行 `tenant_id` 与 `store_id` 双重 Fail-Closed 隔离契约。

## 关键组件

- `control_plane/context.py`：Pydantic v2 `RequestTenantStoreContext`、`ContextVar` 访问器与 PostgreSQL RLS 会话设置映射（`app.tenant_id` / `app.store_id`）。
- `control_plane/middleware.py`：纯 ASGI `TenantStoreContextMiddleware`，仅豁免 `/healthz`，其余路由缺失或为空白 `x-tenant-id` / `x-store-id` 时返回 HTTP 400。
- `control_plane/app.py`：FastAPI 应用工厂 `create_app()` 与实例 `app`，提供 `GET /healthz` 与受保护的 `GET /api/v2/context`。

## 依赖红线

- 严禁在本包内引入任何协议网关传输客户端模块，确保控制面与外部工具网关解耦。
- 严禁硬编码店铺凭据或私钥路径；后续数据库会话须通过 `pg_rls_settings()` 绑定当前请求上下文。
