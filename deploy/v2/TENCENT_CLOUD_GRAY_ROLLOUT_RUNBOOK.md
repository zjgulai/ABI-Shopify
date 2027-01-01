# ABI-Shopify OS v2 — 腾讯云单店只读灰度上线与应急回滚手册

> 适用范围：基于 `deploy/v2/` 单一真源（Single-Brain v2）在腾讯云 Linux 主机部署 **Momcozy 单店只读影子灰度（Shadow Read-Only Canary）**。
> 核心纪律：**Fail-Closed、零凭据入仓、零明文回显、同机存量服务零干扰**。

---

## 目录

1. [仓外凭据目录与 SSH 安全登录](#1-仓外凭据目录与-ssh-安全登录)
2. [KMS / KEK + DEK 信封加密与域锁](#2-kms--kek--dek-信封加密与域锁)
3. [迁移前 `pg_dump` 备份与 PG16 幂等迁移（9/9 FORCE RLS）](#3-迁移前-pg_dump-备份与-pg16-幂等迁移99-force-rls)
4. [上线前强制预检门禁（`shadow_preflight.py` → `VERDICT: GO`）](#4-上线前强制预检门禁shadow_preflightpy--verdict-go)
5. [5 服务加固容器启动与健康核验](#5-5-服务加固容器启动与健康核验)
6. [宿主机 Nginx SSE 零缓冲反向代理](#6-宿主机-nginx-sse-零缓冲反向代理)
7. [Screen 07 零凭据公共门户 OpenSSL CMS 发布与回滚](#7-screen-07-零凭据公共门户-openssl-cms-发布与回滚)
8. [14 天只读影子观察期与可信返工率解锁门槛](#8-14-天只读影子观察期与可信返工率解锁门槛)
9. [一键应急回滚清单](#9-一键应急回滚清单)

---

## 1. 仓外凭据目录与 SSH 安全登录

所有运行期环境变量、密钥材料、证书与数据库备份必须保存在 Git 仓库外部目录 `/opt/abi-shopify/`，严禁落入代码目录、终端回显或聊天记录。

### 1.1 安全 SSH 登录（禁止硬编码主机 IP 与明文密钥路径）

在本地运维终端通过环境变量 `$DEPLOY_TARGET_HOST` 与 `$SSH_IDENTITY_FILE` 注入连接目标与私钥路径（若非默认端口可附加 `-p "$SSH_PORT"`）：

```bash
export DEPLOY_TARGET_HOST="<host-or-ssh-alias>"
export SSH_IDENTITY_FILE="<out-of-repo-ssh-identity-path>"

ssh -i "$SSH_IDENTITY_FILE" \
    -o IdentitiesOnly=yes \
    -o StrictHostKeyChecking=accept-new \
    "ubuntu@${DEPLOY_TARGET_HOST}"
```

### 1.2 仓外目录与 `.env.v2` 权限基线

```bash
sudo install -d -m 0700 -o ubuntu -g ubuntu /opt/abi-shopify/shared
sudo install -d -m 0700 -o ubuntu -g ubuntu /opt/abi-shopify/backups
sudo install -d -m 0700 -o ubuntu -g ubuntu /opt/abi-shopify/cms

# 仅首次从仓库模板复制至仓外保险箱路径（后续由运维在宿主机或 KMS 静默注入）
cp deploy/v2/.env.v2.example /opt/abi-shopify/shared/.env.v2
chmod 0600 /opt/abi-shopify/shared/.env.v2

# 核验权限：目录必须 0700，文件必须 0600
stat -c '%a %U:%G %n' /opt/abi-shopify/shared /opt/abi-shopify/shared/.env.v2 /opt/abi-shopify/backups
```

硬红线：
- 严禁将已填充真实值的 `.env.v2` 放入仓库根目录或任何子目录。
- 严禁读取、打印或修改同机其他存量项目的 `.env` 文件。
- 任一密钥核对仅允许输出变量名、是否存在及字符长度，严禁 `cat` 或 `echo` 明文值。

---

## 2. KMS / KEK + DEK 信封加密与域锁

Shopify Admin 店铺凭据严禁以明文或简单 Base64 形式存放于 `.env.v2` 或数据库。必须经由 KMS / KEK 信封加密后再注入运行时：

| 环境变量 | 职责与约束 |
|---|---|
| `CREDENTIAL_KEK_ID` | KMS 主密钥标识（例如 `kms-momcozy-us-kek-v1`） |
| `CREDENTIAL_KEK_REF` | 外部 KMS/Vault 版本引用 URI（不得含占位符） |
| `CREDENTIAL_ENVELOPE_B64` | 经 KEK/DEK 封装后的 Base64 密文信封（最小 24 字符，严禁包含明文 Shopify `shp*` 前缀或其 Base64 解码原文） |

运行时解密与防跨店误用机制（定义于 `packages/connectors/connectors/shopify_admin.py`）：
- `CredentialEnvelope` 字段与 PG16 `stores` 表严格一一对应：`(tenant_id, store_id, dek_key_id, encrypted_credentials_blob)`，其 `__repr__` 仅输出元信息与字节长度，永不打印密文或明文。
- `EnvelopeCipher` 采用 HKDF-SHA256 派生 + 流加密 + HMAC-SHA256 认证标签，**AAD 强制绑定 `(tenant_id, store_id, dek_key_id)`**。发生任意字节篡改、跨店铺复用或未知 `dek_key_id` 时，一律 Fail-Closed 抛出 `EnvelopeCipherError`。
- 域锁双校（`DomainLockError`）：所有外发请求在发送前必须与注册的 `(TENANT_ID, BRAND_ID, STORE_ID, EXPECTED_MYSHOPIFY_DOMAIN)` 完全匹配，否则 0 次出网请求直接拦截。

---

## 3. 迁移前 `pg_dump` 备份与 PG16 幂等迁移（9/9 FORCE RLS）

执行任何数据库结构变更前，必须先落盘 `0600` 权限备份，再按顺序执行不可变幂等迁移 SQL。

### 3.1 迁移前 `pg_dump` 备份（首次建库后及每次升级必跑）

```bash
set -a
source /opt/abi-shopify/shared/.env.v2
set +a

BACKUP_TS="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="/opt/abi-shopify/backups/abi_control_plane_${BACKUP_TS}.dump"

# 先确保仅 pg16 运行（若尚未启动数据库容器）
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml up -d pg16

# 等待 pg16 健康就绪
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml exec -T pg16 \
  pg_isready -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"

# 导出自定义格式备份并强制 0600 权限
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml exec -T pg16 \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --format=custom \
  > "${BACKUP_FILE}"
chmod 0600 "${BACKUP_FILE}"
ls -lh "${BACKUP_FILE}"
```

### 3.2 执行 PG16 幂等迁移

两个迁移文件均使用 `BEGIN; ... COMMIT;` 事务包裹及 `IF NOT EXISTS` / `CREATE OR REPLACE` 幂等写法（注意：`docker-entrypoint-initdb.d` 仅在空卷首次初始化时执行，存量升级需显式执行）：

```bash
for sql_file in \
  migrations/pg16/0001_core_control_plane.sql \
  migrations/pg16/0002_wave2_control_plane_proposals_and_wal.sql
do
  echo "Applying ${sql_file} ..."
  docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
    -f deploy/v2/docker-compose.v2.yml exec -T pg16 \
    psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
    < "${sql_file}"
done
```

### 3.3 验证 9/9 核心表 `FORCE ROW LEVEL SECURITY`

两份迁移覆盖的全部 9 张租户隔离表：
- `0001_core_control_plane.sql`（7 张）：`tenants`、`brands`、`stores`、`ledger_mutations`、`waitpoints`、`policy_field_exceptions`、`audit_denominator_ledger`
- `0002_wave2_control_plane_proposals_and_wal.sql`（2 张）：`proposals`、`proposal_review_notes`

执行只读核验，要求输出 `9` 行且每行 `rls_enabled = t`、`force_rls = t`：

```bash
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml exec -T pg16 \
  psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -c "
    SELECT relname,
           relrowsecurity       AS rls_enabled,
           relforcerowsecurity  AS force_rls
    FROM pg_class
    WHERE relname IN (
      'tenants', 'brands', 'stores', 'ledger_mutations',
      'waitpoints', 'policy_field_exceptions', 'audit_denominator_ledger',
      'proposals', 'proposal_review_notes'
    )
    ORDER BY relname;
  "
```

---

## 4. 上线前强制预检门禁（`shadow_preflight.py` → `VERDICT: GO`）

启动任何应用容器前，**必须**先在离线只读模式下运行 `scripts/v2/shadow_preflight.py`，且退出码为 `0`、首行输出 `VERDICT: GO`：

```bash
python3 scripts/v2/shadow_preflight.py \
  --env-file /opt/abi-shopify/shared/.env.v2
```

如需同时落盘审计 JSON（脚本严格零回显任何明文密钥）：

```bash
python3 scripts/v2/shadow_preflight.py \
  --env-file /opt/abi-shopify/shared/.env.v2 \
  --report-json /opt/abi-shopify/backups/shadow_preflight_latest.json
chmod 0600 /opt/abi-shopify/backups/shadow_preflight_latest.json
```

该闸门强制核验 7 项上线不变量（任一项不满足即返回退出码 `2` 与 `VERDICT: NO-GO`，必须立即中止上线）：

1. **`required_keys_complete`**：18 个必填运行期环境变量齐全。
2. **`secrets_hygiene_and_envelope`**：5 个密文字段（`POSTGRES_PASSWORD`、`REDIS_PASSWORD`、`CONTROL_PLANE_SERVICE_TOKEN`、`SESSION_SIGNING_KEY`、`CREDENTIAL_ENVELOPE_B64`）长度均 `>= 24`，无占位符，且不含明文或 Base64 编码的原始 Shopify 令牌。报告仅输出 `name / present / length / status`。
3. **`endpoint_and_kek_refs_valid`**：`DATABASE_URL`、`CREDENTIAL_KEK_ID`、`CREDENTIAL_KEK_REF`、`LARK_WEBHOOK_URL`（必须 `https://`）、`LARK_SIGNING_SECRET_REF` 均无占位符。
4. **`store_domain_dual_lock`**：`TENANT_ID=tnt_momcozy`、`BRAND_ID=brd_momcozy`、`STORE_ID=str_momcozy_us` 与 `EXPECTED_MYSHOPIFY_DOMAIN=momcozy-us.myshopify.com` 双锁完全匹配，且 `STOREFRONT_PUBLIC_DOMAIN=momcozy.com` 非 `.myshopify.com`。
5. **`shadow_readonly_enforced`**：`SHADOW_READONLY_MODE=true`。
6. **`conservative_l3_lock_empty`**：`ALLOWED_L3_ACTIONS=""`（严禁在灰度期开启任何 L3 自主写动作）。
7. **`diagnostics_audit_data`**：`LUTE_MOMCOZY_AUDIT_DATA_DIR` 留空时验证黄金基线回退；若显式配置只读挂载目录，则严格 Fail-Closed 校验真实诊断目录结构。

---

## 5. 5 服务加固容器启动与健康核验

仅在 `shadow_preflight.py` 返回 `VERDICT: GO` 后，拉起完整的 `deploy/v2/docker-compose.v2.yml` 拓扑（项目名 `abi-shopify-os-v2`，与同机存量容器完全隔离）：

```bash
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml up -d
```

### 5.1 5 个加固应用容器 + 2 个内部数据服务规格

全部 5 个应用容器统一启用非 root `user: "10001:10001"`、`read_only: true`、`cap_drop: [ALL]`、`security_opt: [no-new-privileges:true]`、`tmpfs`（`rw,noexec,nosuid,nodev`）与 `pids_limit`：

| 服务 | 监听端口 | 挂载网络 | 出网与安全边界 | 健康探针 |
|---|---|---|---|---|
| `workbench` | `127.0.0.1:${WORKBENCH_HOST_PORT:-3000}:3000` | `edge_net`, `internal_net` | 仅绑定宿主机回环；走 `egress:3128` | `GET /launchpad` |
| `control-plane` | `8000`（仅内网） | `internal_net` | 无直接公网出口；走 `egress:3128` | `GET /healthz` |
| `orchestrator` | `8090`（仅内网） | `internal_net` | 无直接公网出口；走 `egress:3128` | `GET /healthz` |
| `sandbox` | `8080`（仅内网） | `internal_net` | `SANDBOX_STRICT_OFFLINE=true` | `GET /healthz` |
| `egress` | `3128`（仅内网） | `internal_net`, `egress_net` | 唯一可出公网容器；默认 `DENY`，只读挂载 `egress-allowlist.conf`，禁止裸 IP 与内网 CIDR | `GET /healthz` |
| `pg16` | `5432`（仅内网） | `internal_net` | `postgres:16-alpine`，数据持久化至 `pg16_data` | `pg_isready` |
| `redis7` | `6379`（仅内网） | `internal_net` | `redis:7-alpine --appendonly yes --requirepass` | `redis-cli ping` |

### 5.2 启动后健康核验

```bash
# 1. 查看全部 7 个容器均为 Up (healthy)
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml ps

# 2. 宿主机回环探测 Workbench（应返回 HTTP 200）
curl -fsS -o /dev/null -w '%{http_code}\n' "http://127.0.0.1:${WORKBENCH_HOST_PORT:-3000}/launchpad"

# 3. 验证内网隔离：仅 egress 属于 egress_net
docker network inspect abi-shopify-os-v2_egress_net --format '{{range .Containers}}{{.Name}} {{end}}'
```

---

## 6. 宿主机 Nginx SSE 零缓冲反向代理

使用仓库模板 `deploy/v2/nginx-workbench-sse.conf` 为新工作台域名单独生成独立站点配置，**禁止修改或重载无关存量业务的 Nginx 配置，且保持同机存量容器零重启**。

### 6.1 渲染并加载独立站点配置

```bash
export WORKBENCH_DOMAIN="<workbench-fqdn>"
export WORKBENCH_TLS_CERT_PATH="<host-tls-fullchain-path>"
export WORKBENCH_TLS_KEY_PATH="<host-tls-privkey-path>"

envsubst '${WORKBENCH_DOMAIN} ${WORKBENCH_TLS_CERT_PATH} ${WORKBENCH_TLS_KEY_PATH}' \
  < deploy/v2/nginx-workbench-sse.conf \
  | sudo tee "/etc/nginx/conf.d/${WORKBENCH_DOMAIN}.conf" >/dev/null

# 先语法自检，通过后再热加载（不中断存量长连接）
sudo nginx -t && sudo nginx -s reload
```

### 6.2 必须保留的 SSE 零缓冲与安全响应头

模板已针对 `^/api/v2/(?:events/stream|approvals/stream|routines/[^/]+/stream|stream)(?:/.*)?$` 强制开启：
- 上游仅指向本机回环 `upstream abi_workbench_upstream { server 127.0.0.1:3000; keepalive 32; }`
- `proxy_http_version 1.1;` 与 `proxy_set_header Connection "";`
- `proxy_buffering off;`、`proxy_request_buffering off;`、`proxy_cache off;`
- `chunked_transfer_encoding off;`、`gzip off;`
- `add_header X-Accel-Buffering "no" always;`、`add_header Cache-Control "no-cache, no-transform" always;`
- `proxy_read_timeout 3600s;`、`proxy_send_timeout 3600s;`
- 全站安全头：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: strict-origin-when-cross-origin`、`X-Robots-Tag: noindex, nofollow`，并阻断 `/.well-known` 之外的所有隐藏文件。

验证 SSE 响应头与存量容器零重启：

```bash
curl -fsSI "https://${WORKBENCH_DOMAIN}/launchpad" | grep -iE 'x-robots-tag|x-frame-options|x-content-type-options'
docker ps --format 'table {{.Names}}\t{{.Status}}'
```

---

## 7. Screen 07 零凭据公共门户 OpenSSL CMS 发布与回滚

Screen 07 公共门户为纯静态零凭据只读页面，经由 `deploy/v2/publish_public_portal_cms.sh` 完成 **OpenSSL CMS AES-256-CBC 加密打包 → 解密验签与清单校验 → 同文件系统原子切换**。

### 7.1 首次初始化目标目录与 `.abi-portal-root` 哨兵

目标路径必须是真实目录（严禁为软链），且包含精确内容的 `.abi-portal-root` 哨兵文件（严禁为软链）：

```bash
export TARGET_ROOT="/opt/abi-shopify/public-portal"
sudo install -d -m 0755 -o ubuntu -g ubuntu "${TARGET_ROOT}"
printf 'abi-shopify-public-portal\n' > "${TARGET_ROOT}/.abi-portal-root"
chmod 0644 "${TARGET_ROOT}/.abi-portal-root"
```

### 7.2 打包、部署与回滚命令

```bash
export CMS_CERT="/opt/abi-shopify/cms/portal-recipient.crt"
export CMS_KEY="/opt/abi-shopify/cms/portal-recipient.key"
export CMS_BUNDLE="/opt/abi-shopify/cms/public-portal-$(date -u +%Y%m%dT%H%M%SZ).cms"

# 1. 打包（自动调用 scripts/v2/build_public_portal.py + 安全扫描 + manifest.sha256 + CMS 加密）
deploy/v2/publish_public_portal_cms.sh \
  --package \
  --cert "${CMS_CERT}" \
  --bundle "${CMS_BUNDLE}"

# 2. 原子部署（校验 .abi-portal-root -> CMS 解密 -> tar 安全解包 -> manifest/tree_sha256 核验 -> 原子切换 html/）
deploy/v2/publish_public_portal_cms.sh \
  --deploy \
  --key "${CMS_KEY}" \
  --bundle "${CMS_BUNDLE}" \
  --target-root "${TARGET_ROOT}"

# 3. 异常一键回滚（校验 previous.manifest.sha256 -> 原子互换 previous_backup <-> html -> 复验 tree_sha256）
deploy/v2/publish_public_portal_cms.sh \
  --rollback \
  --target-root "${TARGET_ROOT}"
```

### 7.3 Fail-Closed 退出码速查表

| 退出码 | 触发原因 | 处置方式 |
|---|---|---|
| `0` | 成功（输出 `PACKAGE_OK` / `DEPLOY_OK` / `ROLLBACK_OK` 及 `tree_sha256`） | 记录摘要入发布台账 |
| `10` | 未找到可用 `openssl` 可执行文件 | 安装 OpenSSL 3 或设置 `OPENSSL_BIN` |
| `20` | CLI 参数错误或输入文件缺失 | 补齐 `--cert`/`--key`/`--bundle`/`--target-root` |
| `21` | `TARGET_ROOT`、`html` 或 `previous_backup` 为软链（Fail-Closed） | 立即排查路径劫持，严禁软链目标 |
| `22` | `TARGET_ROOT` 不存在或 `.abi-portal-root` 缺失/为软链/内容非精确 `abi-shopify-public-portal\n` | 核对目标目录并按 7.1 规范重建哨兵 |
| `31` | OpenSSL CMS 解密失败（密钥不匹配或密文损坏） | 核对 `$CMS_KEY` 与 `$CMS_BUNDLE` 匹配性 |
| `32` | tar.gz 含非法路径/软链/越界成员，或 `manifest.sha256` 校验/原子切换失败 | 中止发布，重新执行 `--package` 产包 |
| `33` | 安全、视觉或防黑话扫描失败（或缺少 `noindex, nofollow`、混入禁止后缀文件） | 按报错修复静态产包来源后重打 |
| `41` | 回滚失败：`previous_backup` 目录不存在 | 确认此前是否至少完成两次有效部署 |
| `42` | 回滚失败：`previous.manifest.sha256` 缺失、损坏或与备份树不匹配 | 禁止强行切换，改用已知干净历史 `.cms` 包重新 `--deploy` |
| `43` | 回滚后 `html/` 目录树 `tree_sha256` 复验不一致 | 立即隔离流量并排查宿主机磁盘/并发写入冲突 |

---

## 8. 14 天只读影子观察期与可信返工率解锁门槛

灰度上线后进入 **14 天强制只读观察期**，所有运行态与返工率唯一由运行账本与审批决定账本经 `packages/operators/voc_audit_ops/rework_attribution.py`（`compute_agent_status` / `snapshot_agents`）实时派生，严禁人工填报或跨 Agent 混摊。

### 8.1 解锁受控写（DRAFT 级）前必须同时满足的 4 项硬门槛

| 序号 | 指标字段 | 硬门槛 | 说明与防作弊不变量 |
|---|---|---|---|
| 1 | `proposals_in_window` | `>= 10` | 14 天滑动窗口内去重真实提案数（`run_kind == "real"`；同一 `product_id` 按跨时区真实时间戳取首次实审决定） |
| 2 | `week_proposals` | `[w0 >= 5, w1 >= 5]` | 连续两周各自至少 5 条真实提案，防止集中突击凑数 |
| 3 | `review_seconds` / `rework_blockers` | 全量非空且 `rework_blockers == []` | 任一提案缺失 `review_seconds` 时 `rework_rate` 强制为 `None` |
| 4 | `rework_rate` | `< 0.20`（`< 20%`） | 仅计 `decision == "reject" and reject_reason_code == "agent"`；未归因决策（`unattributed_decisions`）单独展示、绝不摊派给任何 Agent |

额外不变量核验：
- 仅具备写能力的非 T0 Agent（如 `listing`）统计 `produced_live`；全部 T0 只读 Agent（`inspector` / `seo` / `dedup` / `site_ready`）的 `produced_live` 必须恒为 `None`。
- 观察期内持续保持 `SHADOW_READONLY_MODE=true` 与 `ALLOWED_L3_ACTIONS=""`，并通过 `python3 scripts/kb_baseline.py --check` 与 `python3 scripts/rules_migrate.py --check` 确认 84 条规则锁（39 hard / 45 soft）零漂移。

---

## 9. 一键应急回滚清单

发生异常时按影响面由小到大执行对应回滚步骤，每步均需留存原始命令退出码与核验哈希：

### 9.1 场景 A — Screen 07 公共门户一键回滚

```bash
deploy/v2/publish_public_portal_cms.sh \
  --rollback \
  --target-root "${TARGET_ROOT}"
# 预期：退出码 0，输出包含 ROLLBACK_OK 与复验通过的 tree_sha256
```

### 9.2 场景 B — 控制面单条写变更 WAL 秒级补偿回滚（未来解锁受控写后适用）

调用控制面追加写补偿端点 `POST /api/v2/ledger/{mutation_id}/rollback`（容器内网或经授权运维通道）：

```bash
set -a
source /opt/abi-shopify/shared/.env.v2
set +a
export TARGET_MUTATION_ID="<mutation-id-to-rollback>"

docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml exec -T \
  -e TARGET_MUTATION_ID -e TENANT_ID -e BRAND_ID -e STORE_ID -e EXPECTED_MYSHOPIFY_DOMAIN \
  control-plane python -c "
import json, os, urllib.request
mid = os.environ['TARGET_MUTATION_ID']
req = urllib.request.Request(
    f'http://127.0.0.1:8000/api/v2/ledger/{mid}/rollback',
    data=json.dumps({
        'idempotency_key': f'rb-{mid}-emergency',
        'actor_id': 'ops_oncall',
        'reason': 'emergency_rollback',
    }).encode('utf-8'),
    headers={
        'Content-Type': 'application/json',
        'X-Tenant-Id': os.environ['TENANT_ID'],
        'X-Brand-Id': os.environ['BRAND_ID'],
        'X-Store-Id': os.environ['STORE_ID'],
        'X-Myshopify-Domain': os.environ['EXPECTED_MYSHOPIFY_DOMAIN'],
    },
    method='POST',
)
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with op.open(req, timeout=10) as resp:
    print(resp.read().decode('utf-8'))
"
```

核验返回 JSON 必须同时满足：
- 写入新的追加补偿记录 `rollback_mutation`（不覆盖历史 WAL）
- `hash_verified == true`（严格验证 `rollback_mutation.after_state_hash == target.before_state_hash`）

### 9.3 场景 C — 应用容器版本一键回退

```bash
# 切回上一个已验证镜像标签并无构建重启（仅影响 abi-shopify-os-v2，不影响同机存量容器）
export WORKBENCH_IMAGE="abi-shopify/workbench:<previous-known-good-tag>"
export CONTROL_PLANE_IMAGE="abi-shopify/control-plane:<previous-known-good-tag>"
export ORCHESTRATOR_IMAGE="abi-shopify/orchestrator:<previous-known-good-tag>"
export SANDBOX_IMAGE="abi-shopify/sandbox:<previous-known-good-tag>"
export EGRESS_IMAGE="abi-shopify/egress-proxy:<previous-known-good-tag>"

docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml up -d --no-build

docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml ps
```

### 9.4 场景 D — PG16 数据库备份恢复（`pg_restore`）

```bash
set -a
source /opt/abi-shopify/shared/.env.v2
set +a

RESTORE_FILE="/opt/abi-shopify/backups/<chosen-backup>.dump"

# 1. 先停应用层，防止恢复过程中并发写入
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml stop workbench control-plane orchestrator sandbox

# 2. 使用 pg_restore 清理并恢复目标数据库
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml exec -T pg16 \
  pg_restore -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
  --clean --if-exists --no-owner --exit-on-error \
  < "${RESTORE_FILE}"

# 3. 复验 9/9 FORCE ROW LEVEL SECURITY 与预检后重新拉起应用层
python3 scripts/v2/shadow_preflight.py --env-file /opt/abi-shopify/shared/.env.v2
docker compose --env-file /opt/abi-shopify/shared/.env.v2 \
  -f deploy/v2/docker-compose.v2.yml start sandbox control-plane orchestrator workbench
```
