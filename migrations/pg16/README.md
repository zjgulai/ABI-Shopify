# PostgreSQL 16 Control-Plane Migrations

本目录保存 ABI-Shopify 控制面的 PostgreSQL 16 DDL 迁移脚本，遵循 **Expand-and-Contract** 演进原则与 **Fail-Closed** 多租户/多店铺行级隔离策略。

## 迁移策略

1. **只增不删优先（Expand-and-Contract）**：新列、新表、新索引先通过向后兼容迁移展开；待所有读写方切换完成后，再通过后续独立迁移收缩旧结构。
2. **事务化与幂等**：每个迁移文件均以 `BEGIN; ... COMMIT;` 包裹，并使用 `CREATE TABLE IF NOT EXISTS`、`CREATE INDEX IF NOT EXISTS`、`CREATE OR REPLACE FUNCTION`、`DROP TRIGGER IF EXISTS ...; CREATE TRIGGER ...`、`DROP POLICY IF EXISTS ...; CREATE POLICY ...`，允许安全重复执行。
3. **禁止入仓凭据**：本目录绝不包含密码、Token、`.env` 或 SSH 私钥文件路径；运行时连接参数仅通过仓外环境变量注入。

## 核心对象清单（`0001_core_control_plane.sql`）

| 表名 | 隔离粒度 | 关键约束 / 触发器 |
| --- | --- | --- |
| `tenants` | 租户级（`tenant_id`） | `tenant_slug` 唯一，`status` 枚举，`trg_tenants_set_updated_at` |
| `brands` | 租户级（`tenant_id`） | `UNIQUE (tenant_id, brand_id)`、`UNIQUE (tenant_id, brand_code)`，`trg_brands_set_updated_at` |
| `stores` | 租户 + 店铺级 | `myshopify_domain` 格式与唯一性、加密凭据非空 `BYTEA`、`dek_key_id` 非空、复合外键 `(tenant_id, brand_id)`、`trg_stores_set_updated_at` |
| `ledger_mutations` | 租户 + 店铺级 | 追加写不可变账本；`idempotency_key` 唯一、`entity_gid LIKE 'gid://shopify/%'`、同租户同店铺复合外键、`trg_ledger_mutations_immutable`（`BEFORE UPDATE OR DELETE` 抛 `ERRCODE '55000'`） |
| `waitpoints` | 租户 + 店铺级 | `isfinite(expires_at) AND expires_at > created_at`、同租户同店铺复合外键、活跃 `WAITING` 部分索引、`trg_waitpoints_set_updated_at` |
| `policy_field_exceptions` | 租户 + 店铺级 | `entity_selector_json` 为非空 JSON 对象、`target_field` 禁止空值/`*`/`all`、`chk_policy_exception_finite_expiry` |
| `audit_denominator_ledger` | 租户 + 店铺级 | 守恒方程生成列 `is_balanced` 与 `chk_audit_denominator_balanced` 强约束 |

- **辅助函数**：`app_current_tenant_id()`、`app_current_store_id()`（均 `STABLE`）、`set_row_updated_at()`、`forbid_ledger_mutations_mutation()`。
- **RLS**：全部 7 张表均启用 `ENABLE ROW LEVEL SECURITY` 与 `FORCE ROW LEVEL SECURITY`，并建立 `FOR ALL` 策略（含 `USING` 与 `WITH CHECK`）。

## Wave 2 扩展清单（`0002_wave2_control_plane_proposals_and_wal.sql`）

遵循 Expand-and-Contract，`0001_core_control_plane.sql` 与 `trg_ledger_mutations_immutable` 保持不变：

| 对象 | 变更 / 隔离粒度 | 关键约束 / 触发器 |
| --- | --- | --- |
| `ledger_mutations`（扩展） | 租户 + 店铺级 | 新增可空列 `proposal_id`、`before_state_hash`、`after_state_hash` 及部分索引；`chk_ledger_mutations_verify_status` 扩展为 `PENDING / PRE_COMMIT / READBACK_PASSED / VERIFIED / FAILED / ROLLED_BACK` |
| `proposals`（新增） | 租户 + 店铺级 | 主键 `(tenant_id, store_id, proposal_id)`、复合外键指向 `stores`、`autonomy_level`（`L0`–`L3`）、`status` 枚举、`dry_run_diff_json` 非空对象、`trg_proposals_set_updated_at`、`p_proposals_isolation`（`ENABLE` + `FORCE RLS`） |
| `proposal_review_notes`（新增） | 租户 + 店铺级 | 追加写审批批注表；`action`（`APPROVE / REJECT / RETURN_FOR_REWRITE`）、`RETURN_FOR_REWRITE` 强制非空 `comment`、复合外键指向 `proposals`、`trg_proposal_review_notes_immutable`（`BEFORE UPDATE OR DELETE` 抛 `55000`）、`p_proposal_review_notes_isolation`（`ENABLE` + `FORCE RLS`） |

生产最小权限补充：对 `proposal_review_notes` 同样仅授予 `SELECT, INSERT`；即使发生误授权，触发器仍会无条件拦截 `UPDATE`/`DELETE`。

## Wave 11 扩展清单（`0003_wave11_ai_traces_and_empirical_kb.sql`）

遵循 Expand-and-Contract，`0001_core_control_plane.sql` 与 `0002_wave2_control_plane_proposals_and_wal.sql` 保持 0 diff；本次新增 2 张租户 + 店铺级表，控制面实现 **11/11 表 `ENABLE + FORCE ROW LEVEL SECURITY`** 全覆盖：

| 表名 | 隔离粒度 | 关键约束 / 索引 / 触发器 |
| --- | --- | --- |
| `ai_call_traces`（表 10） | 租户 + 店铺级 | 主键 `(tenant_id, store_id, trace_id)`、复合外键指向 `stores`、`run_id`/`waitpoint_id`/`proposal_id` 可空且非空时禁空白、`module_id` 匹配 `^m(0[0-9]\|10\|9[0-2])$`、用量非负、JSON 数组校验、`guardrail_verdict` 与 `human_override_status` 枚举；索引 `idx_ai_call_traces_store_created` 与部分索引 `idx_ai_call_traces_proposal`；触发器 `trg_ai_call_traces_forbid_delete`（`BEFORE DELETE FOR EACH STATEMENT` 抛 `55000`，同时允许受控 `UPDATE` 人工覆写字段）；策略 `p_ai_call_traces_isolation`（`ENABLE` + `FORCE RLS`） |
| `empirical_knowledge_entries`（表 11） | 租户 + 店铺级 | 主键 `(tenant_id, store_id, entry_id)`、复合外键指向 `stores`、`actionable_rule` 与 `avoid_rule` 至少一项非空、`module_id` 匹配 `^m(0[0-9]\|10\|9[0-2])$`、`entry_type`（`E_EMPIRICAL_SOP / AVOID_PATTERN / HUMAN_OVERRIDE_EVAL`）、`evidence_grade`（`E / R`）、`tags_json` 数组与 `p_value ∈ [0, 1]`；索引 `idx_empirical_kb_brand_module` 与 `idx_empirical_kb_entry_type`；策略 `p_empirical_knowledge_entries_isolation`（`ENABLE` + `FORCE RLS`） |

- **辅助函数**：新增 `forbid_ai_call_traces_delete()`（拒绝 `DELETE` 并返回 SQLSTATE `55000`）。

## RLS 上下文键与生产最小权限

控制面在每个数据库事务中必须显式设置：

- `app.tenant_id`：当前租户 ID（用于全部 **11 张表**）。
- `app.store_id`：当前店铺 ID（用于 9 张店铺级表：`stores`、`ledger_mutations`、`waitpoints`、`policy_field_exceptions`、`audit_denominator_ledger`、`proposals`、`proposal_review_notes`、`ai_call_traces`、`empirical_knowledge_entries`）。

策略条件均显式使用 `NULLIF(current_setting('app.tenant_id', true), '')`（以及 9 张店铺级表上的 `NULLIF(current_setting('app.store_id', true), '')`）。当上下文缺失或为空串时，表达式求值为 `NULL`：读查询返回 0 行，写操作被 RLS 拒绝（`42501`）。

生产应用角色应遵循最小权限原则：

- 使用 `NOSUPERUSER NOBYPASSRLS` 角色连接数据库（不得使用表属主或超级用户）。
- 对 `ledger_mutations`、`audit_denominator_ledger` 与 `proposal_review_notes` 仅授予 `SELECT, INSERT`（不授予 `UPDATE`、`DELETE`、`TRUNCATE`）；即使发生误授权，不可变触发器仍会无条件拦截 `UPDATE`/`DELETE`。
- 对 `ai_call_traces` 仅授予 `SELECT, INSERT` 及受控人工覆写列（`human_override_status`、`human_override_reason`）的 `UPDATE`，绝不授予 `DELETE`/`TRUNCATE`；触发器 `trg_ai_call_traces_forbid_delete` 亦会无条件拦截 `DELETE`（`55000`）。

## 本地 PG 16 隔离验证流程

使用 Homebrew PostgreSQL 16 二进制（`/opt/homebrew/opt/postgresql@16/bin/`），在临时 Unix socket 目录启动独立实例，严禁连接默认 5432 端口，并通过 `trap` 确保进程停止与目录清理：

1. `initdb -D "$TMPDIR/data" -U postgres --auth=trust --encoding=UTF8 --locale=C`
2. 启动临时实例（`listen_addresses=''`，`unix_socket_directories="$TMPDIR"`），创建数据库 `abi_control_plane`。
3. 使用 `psql -v ON_ERROR_STOP=1` 连续执行 `0001` + `0002` + `0003` **两次**，验证全链路幂等性，并断言 `11/11` 张 `public` 表均满足 `relrowsecurity AND relforcerowsecurity`。
4. 创建 `NOSUPERUSER NOBYPASSRLS` 测试角色，依次验证：
   - 缺失 `app.tenant_id` / `app.store_id` 时，`SELECT` 返回 0 行，`INSERT` 被 RLS 拦截（`42501`）。
   - 跨租户 / 跨店铺上下文读取 `ai_call_traces`、`empirical_knowledge_entries` 及既有表返回 0 行，跨租户写入被 RLS 拦截（`42501`）。
   - 匹配上下文时，全部 11 张表正常写入（包含 `468 - 284 - 142 + 16 = 58` 守恒样本、无 `proposal_id` 阻断 trace 与实证 KB 记录）。
   - 对 `ledger_mutations` 与 `proposal_review_notes` 执行 `UPDATE`/`DELETE` 抛出 `55000`；对 `ai_call_traces` 执行 `DELETE` 抛出 `55000`（含 0 行匹配场景），而受控 `UPDATE` 覆写 `human_override_status`/`human_override_reason` 正常成功。
   - 向 `audit_denominator_ledger` 写入不守恒记录、向 `policy_field_exceptions` 写入 `'infinity'::timestamptz` 的 `expires_at`、向 `ai_call_traces` / `empirical_knowledge_entries` 写入非法 `module_id` 或空规则均失败（`23514`）。
5. 执行 `pg_ctl stop -m fast` 并删除临时目录。
