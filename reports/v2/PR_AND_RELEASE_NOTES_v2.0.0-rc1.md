# ABI-Shopify OS `v2.0.0-rc1` PR 说明与商业发布说明

- **目标版本**：`v2.0.0-rc1`（Wave 1–12 生产候选版）
- **开发分支**：`feat/v2-4a-refactor`（相对本地 `main` `b29a2e1` 共 12 个原子 Wave 提交；已与 `origin/main` `ce0b893` 字节对齐 `LICENSE` `e2be10dc4cad9233f64117e6724432224cd78a94`，3-way 合并 0 冲突；**本地未触碰 `main`，未执行 `git push`**）
- **核心验收状态**：
  - **330/330 单脑自动化测试全绿**（Wave 1–11 `324` + Wave 12 `6`，共 `33` 个测试文件，0 失败）；
  - **8/8 生产拓扑容器本地实弹 Burn-In 全绿（`42.31s`）**：全部 6 项线上实弹探针（PG16 `11/11` `FORCE RLS` + `DELETE 55000`、真实 `redis7` Webhook 幂等去重 + 严格 `RBAC/SoD`、`mcp-gateway` 常驻 `14` 模块/`46` 工具、`sandbox` 真 `ruby_liquid_strict2` + `playwright_chromium` 结账 E2E + 只读根文件系统 `Errno 30`、`egress` 403 拒止、`workbench` 全路由 200 + `NordicAir` 零串词）100% PASS，清理后 `0` 容器 / `0` 卷残留；
  - **零密钥入仓与完整静态合规**：`kb_baseline.py --check` `OK`、`rules_migrate.py --check` `OK (84 条)`、`build_marketplace.py --check` `SYNC_OK (14 Skills / max 1,786 tokens / 72 golden cases)`、`lark_daily_report.py --selftest` `15/15 绿`、`shadow_preflight.py --offline-dry-run` `VERDICT: GO`。

---

## 1. Wave 1–12 演进总览

| 波次 | 核心交付 | 关键验证里程碑 |
| :--- | :--- | :--- |
| **Wave 1–2** | 4A Monorepo 骨架、Pydantic v2 契约、PG16 `0001`+`0002` 9/9 RLS & WAL 账本、离线 GraphQL 门禁 | `52` tests，9/9 `FORCE RLS`，不可变账本哈希守恒 |
| **Wave 3–4** | 30 指标诊断、Liquid & Checkout 沙箱、飞书审批卡、24 例行巡检、4 站点控制面与工作台 Screens 01–17 | `76` tests，27 SOP / 73 md 清单，0 纯白/0 工程黑话 |
| **Wave 5–6** | Screen 14 定价素材、`L3` WAL 护栏、DuckDB 湖仓、Screen 07 CMS 加密门户、5 加固 Dockerfile、4 模式无头浏览器 E2E、Shadow Preflight | `56` tests，双端 `0.0pp` 零漂移，`32/32` Chromium 渲染 |
| **Wave 7–8** | 单脑化彻底吸收 v1 内核、3-Tier `packs/` 解耦（`momcozy-demo` vs `nordic-home-demo`）、`m00` 智能开站 | `82` tests，0 旧路径，30.0% CM3 双品牌动态底线 |
| **Wave 9–10** | 14 节点标准模块层、窄接口 MCP 网关、`marketplace/` 14 套外部 Agent Skills、Day-1 CSV 冷启动与 6 大商业盲区算子 | `42` tests，14 Skills `< 4,500` tokens，`0` 品牌硬编码 |
| **Wave 11** | `m90` 受控多模型推理运行时（4 层 Fail-Closed 护栏）、PG16 `0003` `11/11` `FORCE RLS` + `DELETE 55000`、双自演进闭环、治理页实测学习面板 | `16` tests，46 窄接口 MCP 工具（`30 READ + 16 PROPOSE`），72 黄金用例 |
| **Wave 12 (`v2.0.0-rc1`)** | Shopify Webhook HMAC 双锁入口 + Redis RESP2 幂等去重 + 隔离 DLQ；4 级 `RBAC` 中间件 + 职责分离（`SoD`）自批阻断与审计归属；`mcp-gateway --daemon` 常驻模式；`LICENSE` 与 `origin/main` 字节对齐；8 容器实弹 Burn-In | `6` tests（总计 **`330`**），`8/8` 容器 `running+healthy`，`6/6` 实弹探针 PASS |

---

## 2. 安全基线与 8 容器实弹 Burn-In 验收指标

### 2.1 Wave 12 新增安全门禁

- **Shopify Webhook 入口（`POST /api/v2/webhooks/shopify`、`GET /api/v2/webhooks/dlq`）**：
  - 强校验 `X-Shopify-Hmac-Sha256`（`hmac.compare_digest`，缺密/错签一律 `401 WEBHOOK_HMAC_INVALID`）；
  - 已注册 `PackRegistry` 域名双锁（未注册域名一律 `403 WEBHOOK_DOMAIN_FORBIDDEN`）；
  - 纯标准库 `RedisRespWebhookDedupStore`（`SET key 1 NX EX 86400`，自动回退内存去重），重复 `X-Shopify-Webhook-Id` 返回 `200 duplicate_ignored=true` 且 0 次重复哨兵触发；
  - 精确路由 4 条实时哨兵（`products/update -> RT-01`、`orders/create -> RT-02`、`inventory_levels/update -> RT-03`、`themes/update -> RT-04`）；畸形 JSON / 未知 topic / 哨兵异常落盘按 `(tenant_id, store_id)` 隔离的 DLQ 并返回 `202`。
- **4 级操作员 RBAC 与职责分离 SoD（`ENFORCE_STRICT_RBAC=true`）**：
  - 角色阶梯 `VIEWER < OPERATOR < APPROVER < ADMIN`；`GET`/`HEAD`/`OPTIONS` 与无状态试算 `POST /api/v2/onboarding/recommend` 归类 `VIEWER`（保障工作台 SSR 与健康检查在严格模式下返回 `200`）；所有写操作严格校验 `x-operator-role` + `x-operator-id`（缺失或越权返回 `403 RBAC_FORBIDDEN`）；
  - `RbacRepositoryProxy` 零 DDL 变更在 `cm3_impact_json` 持久化创建者归属；提案创建者尝试自批（即使提权为 `APPROVER`/`ADMIN`）一律拦截返回 `403 SOD_SELF_APPROVAL_FORBIDDEN`（0 账本写入）；异人审批在 `ledger_mutations.actor_id` 写入 `<operator_id>:<ROLE>` 并记入按店铺隔离的 `GET /api/v2/governance/rbac-audit`。

### 2.2 8 容器本地实弹 Burn-In 实测（`-p abi-w12-burnin`，总耗时 `42.31s`）

| 服务 | 镜像 | 实测镜像体积 | 容器状态 | 核心探针实测结果 |
| :--- | :--- | :---: | :---: | :--- |
| **`pg16`** | `postgres:16-alpine` | `406.05 MiB` | `running (healthy)` | `0001+0002+0003` 自动初始化，`11/11` 表 `FORCE RLS`，`DELETE FROM ai_call_traces` 抛出 SQLSTATE **`55000`** |
| **`redis7`** | `redis:7-alpine` | `56.05 MiB` | `running (healthy)` | `AOF` + 密码鉴权 `PONG`，支撑真实 Webhook `SET NX EX` 幂等去重 |
| **`control-plane`** | `abi-shopify/control-plane:v2-local` | `368.38 MiB` | `running (healthy)` | `/api/v2/modules/catalog` 返回 `14` 模块/`46` 工具；Webhook 错签 `401` / 错域 `403` / 首次 `200 RT-01 (dedup_backend=redis)` / 重放 `200 (duplicate_ignored=true)`；严格 `RBAC/SoD`：`OPERATOR` 审批 `403 RBAC_FORBIDDEN`、自批 `403 SOD_SELF_APPROVAL_FORBIDDEN`、异人 `appr_bob:APPROVER` `200 APPROVED_COMMITTED` |
| **`mcp-gateway`** | `abi-shopify/mcp-gateway:v2-local` | `368.28 MiB` | `running (healthy)` | `--daemon` 常驻运行，`--healthcheck` 返回 `HEALTHY`（`14` 模块、`46` 工具 = `30R+16P`、`0` 高危工具暴露） |
| **`orchestrator`** | `abi-shopify/orchestrator:v2-local` | `336.43 MiB` | `running (healthy)` | 内部网络健康就绪，接通 `control-plane` / `redis7` / `sandbox` |
| **`sandbox`** | `abi-shopify/sandbox:v2-local` | `1,984.46 MiB` | `running (healthy)` | 真 **`ruby_liquid_strict2`** 合法通过/非法拒止；真 **`playwright_chromium`** 结账 E2E `passed=True` / `total_error=0.0` / `js_error_count=0`（`1,577.56ms`）；只读根文件系统写 `/app/ro_probe` 返回 `Errno 30` |
| **`egress`** | `abi-shopify/egress-proxy:v2-local` | `193.68 MiB` | `running (healthy)` | 唯一接入 `egress_net`；非白名单 `CONNECT evil.example.com:443` 返回 `HTTP/1.1 403 Forbidden` |
| **`workbench`** | `abi-shopify/workbench:v2-local` | `306.41 MiB` | `running (healthy)` | 宿主机 `127.0.0.1:13280` `/cockpit`、`/governance`、`/launchpad` 全返回 `HTTP 200`；`NordicAir` 双 API 返回 `HTTP 200` 且 `momcozy_leaks=0` |

> 清理校验：`down -v --remove-orphans` 退出码 `0`，`remaining_containers=0`、`remaining_volumes=0`，临时环境文件已安全销毁，全程零密钥明文落盘或回显。

---

## 3. 部署与升级检查清单（Shadow Canary -> 正式切流）

1. **仓外安全配置（严禁密钥入仓）**：
   - 将 `deploy/v2/.env.v2.example` 复制至 `/opt/abi-shopify/shared/.env.v2` 并执行 `chmod 0600`；
   - 填入高熵随机 `POSTGRES_PASSWORD`、`REDIS_PASSWORD`、`CONTROL_PLANE_SERVICE_TOKEN`、`SESSION_SIGNING_KEY`、`SHOPIFY_WEBHOOK_SECRET` 及 KMS 封装凭据，保持 `ENFORCE_STRICT_RBAC=true`、`SHADOW_READONLY_MODE=true`、`ALLOWED_L3_ACTIONS=""`；
   - 运行 `python3 scripts/v2/shadow_preflight.py --env-file /opt/abi-shopify/shared/.env.v2` 确认 `VERDICT: GO`。
2. **PG16 备份与幂等迁移**：
   - 升级前执行 `pg_dump` 备份至仓外目录（`chmod 0600`）并核验体积 `> 0`；
   - 依次幂等执行 `0001` → `0002` → `0003`，确认 `11/11` 表 `FORCE RLS` 与 `trg_ai_call_traces_forbid_delete` 触发器生效。
3. **启动 8 容器拓扑（含可选 MCP Gateway）**：
   ```bash
   docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
     -f deploy/v2/docker-compose.v2.yml \
     -f deploy/v2/docker-compose.mcp.yml --profile mcp up -d
   ```
4. **验证上线探针**：确认 8/8 容器 `healthy`、Shopify Webhook 签名验签连通、工作台 `/cockpit` 与 `/governance` 正常加载。

---

## 4. 应急回滚 Runbook

- **控制面业务变更撤回**：通过工作台「安全与规则 → 操作历史与撤回」或调用 `POST /api/v2/ledger/{mutation_id}/rollback`（需携带 `APPROVER` 角色头与幂等键），校验响应 `hash_verified == true`。
- **公共只读门户（Screen 07）回滚**：执行 `bash deploy/v2/publish_public_portal_cms.sh --rollback --target-root <PORTAL_ROOT>`，核验回滚前后目录 SHA-256 一致。
- **应用容器版本回退**：切换回上一已验镜像标签重新 `docker compose up -d`；PG16 `0001`–`0003` 为纯增量 Expand-only 迁移，向后兼容旧只读查询，极端情况使用升级前 `pg_dump` 备份恢复。

---

## 5. 外部 Agent 接入指南（`marketplace/install.sh`）

```bash
# 1. 只读预览全部 14 模块（默认 --dry-run，0 写入，不触碰 $HOME）
bash marketplace/install.sh --target claude --modules all --dry-run

# 2. 按需挂载精选模块到指定目录（支持 claude / cursor / gemini / codex）
bash marketplace/install.sh --target cursor --modules m03,m05,m90,m92 \
  --dest-root /tmp/abi-agent-kit --apply

# 3. 按需启动窄接口 MCP 网关（仅暴露选定模块，其余返回 MODULE_NOT_ENABLED）
python3 -m mcp_gateway --modules m03,m05,m90,m92 --healthcheck
python3 -m mcp_gateway --modules m03,m05,m90,m92 --daemon
```
