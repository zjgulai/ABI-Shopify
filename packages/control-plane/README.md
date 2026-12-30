# `packages/control-plane`

ABI-Shopify OS v2 控制面核心，强制实行 `tenant_id` 与 `store_id` 双重 Fail-Closed 隔离契约、追加写不可变 WAL 账本与可逆补偿回滚。

## 关键组件

- `control_plane/context.py`：Pydantic v2 `RequestTenantStoreContext`、`ContextVar` 访问器与 PostgreSQL RLS 会话设置映射（`app.tenant_id` / `app.store_id`）。
- `control_plane/middleware.py`：纯 ASGI `TenantStoreContextMiddleware`，仅豁免 `/healthz`，其余路由缺失或为空白 `x-tenant-id` / `x-store-id` 时返回 HTTP 400。
- `control_plane/db.py`：`find_pg16_binary()`、`connect_pg()`（`psycopg` v3 优先，回退 `psycopg2`）、`canonical_state_hash()` 与事务级 `tenant_store_transaction()`（`SET LOCAL` / `set_config(..., true)`）。
- `control_plane/seed_data.py`：Momcozy US（`tnt_momcozy` / `str_momcozy_us`）基准数据集（Screen 1 驾驶舱 + 30 指标字典 + G1–G11 矩阵 + 5 条提案含 `#R-042`）。
- `control_plane/repository.py`：双模仓储（`PostgresControlPlaneRepository` 与离线 `InMemoryControlPlaneRepository`），强制四门禁校验、`ChangeProposal` 契约、幂等重放、纯追加写 `PRE_COMMIT -> READBACK_PASSED` WAL、48h `DELAY_REVERIFY` 与哈希校验补偿回滚。
- `control_plane/app.py`：FastAPI 应用工厂 `create_app()` 与实例 `app`，暴露 `/healthz`、`/api/v2/context`、`/api/v2/cockpit/overview`、`/api/v2/proposals`、`/api/v2/proposals/{proposal_id}`、`POST .../approve`、`POST .../reject`、`/api/v2/ledger` 与 `POST /api/v2/ledger/{mutation_id}/rollback`。

## 依赖红线

- 严禁在本包内引入任何协议网关传输客户端模块，确保控制面与外部工具网关解耦。
- 严禁硬编码店铺凭据或私钥路径；所有数据库事务须通过 `tenant_store_transaction()` 绑定事务级 RLS 上下文。
