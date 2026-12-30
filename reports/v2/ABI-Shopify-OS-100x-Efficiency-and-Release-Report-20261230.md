# ABI-Shopify OS（Wave 6 收官）百倍提效与发布验收报告

- **报告日期**：2026-12-30（Wave 6 终验实测执行于 2026-12-31 04:45 CST）
- **开发分支**：`feat/v2-4a-refactor`（基于 Wave 5 提交 `9eb9fa1` / Wave 4 基线 `a290909`；**未触碰 `main`，未执行 `git push`**）
- **发布结论**：
  - **双解释器 5/5 发布门禁全绿**：系统 `python3`（`rc=0`，`61.38s`）与 `.venv-v2` + `--native-browser`（`rc=0`，`112.06s`）均 **5/5 PASS**；
  - **242/242 自动化测试通过（`223` 既有 + `19` Wave 6，0 失败）**；`scripts/kb_baseline.py --check` 输出 `OK: 结构基线通过`；`scripts/v2/shadow_preflight.py --offline-dry-run` 输出 `VERDICT: GO (OFFLINE_DRY_RUN_SELF_CHECK_PASSED)`；
  - **合并树 5 镜像 + 7 容器本地实弹 Burn-In PASS（`57.04s`）**：`workbench` standalone 镜像体积从 `975.28 MiB` 压缩至 **`305.00 MiB`**（`-68.7%`）；`sandbox` 容器内激活真实 **`ruby_liquid_strict2`**（Ruby `3.3.14` + `liquid 5.14.1`）与 **`playwright_chromium`**；清理后残留容器/卷均为 `0`；
  - **冻结历史路径 0 字节差异**；仓库 0 私钥/0 凭据泄漏；临时目录 `/tmp/abi_pg16_*` 与 `/tmp/abi_cms_*` 已清空。

> **诚实口径声明**：本报告全部数字、耗时、引擎模式与对拍结果均直接采集自 `/tmp/abi_w6_artifacts/*.json` 实跑输出，**不包含任何虚构指标或未执行的生产流量压测声明**。macOS 宿主机系统 Ruby `2.6.10` 不支持真正的 `:strict2` 语法拒止（实测 `liquid 5.3.0` 静默回退 `:lax`），故宿主机 `python3` 与 `.venv-v2` 均如实报告 `python_strict2_fallback`；真正生产执行面 `sandbox` 容器（Ruby `3.3.14` + `liquid 5.14.1`）已实测激活 `ruby_liquid_strict2`。

---

## 1. 双解释器五道发布门禁（Gate 1–5）实测结果

| 门禁 | 检验范围 | 系统 `python3` | `.venv-v2 --native-browser` | 核心实测结果 |
| :--- | :--- | :---: | :---: | :--- |
| **Gate 1** | Code & Static Contracts | **PASS** (`5.86s`) | **PASS** (`5.24s`) | `git diff --check` clean；未跟踪文本 0 尾随空格/CRLF；冻结路径 `0 diffs`（含 `apps/workbench/package*.json`）；`DS_STORE_LEFT=0`；`compileall` 通过；`apps/workbench` `npm run build`（Next.js `16.5.3` / React `19.3.1`）`rc=0`；GraphQL + Pydantic 守恒自检 PASS |
| **Gate 2** | Offline Operators & Multi-Tenant Isolation | **PASS** (`44.13s`) | **PASS** (`60.84s`) | `59 + 10 + 41 + 44 + 32 + 37 + 19 = 242` tests PASS（双解释器全绿）；`TMP_PG16_EMPTY`；`scripts/kb_baseline.py --check` `OK: 结构基线通过`；`scripts/lark_daily_report.py --selftest` `15/15 绿` |
| **Gate 3** | Security Baseline & Visual/Anti-Jargon | **PASS** (`2.01s`) | **PASS** (`1.80s`) | `SECRET_SCAN_CLEAN (66 files)`；`packages/control-plane/` `0 mcp imports`；`apps/public-portal/index.html`（`24,899 B`）`noindex, nofollow` + 暗色令牌 + 0 外链；`deploy/v2/` 5 进程加固 + **5/5 Dockerfile 多阶段/固定基础镜像/`10001:10001`/`HEALTHCHECK`/0 密钥**；`shadow_preflight.py --offline-dry-run` `VERDICT: GO`；`apps/` 0 纯白 / 0 渐变 / 0 `as any` / 0 工程黑话 |
| **Gate 4** | Dual-Endpoint 4-Mode & E2E | **PASS** (`5.36s`) | **PASS** (`40.84s`) | `STANDALONE` 与 `LIVE_PROXY` 7/7 页面 HTTP 200；Screen 14 `MAIN` 券后 CM3 **`29.4%` vs `29.4%`（`0.0pp` 零漂移）** + 4 角色定价矩阵逐项一致；`sop-search?q=CE` 双端 `2 + 2 = 4`；`#MC-98421` 双端一致；`.venv-v2` 额外实跑 **`native_browser_4mode_e2e`**：`32/32` 渲染 PASS、`overflow=0`、`console_err=0`、`page_err=0`、`sidebar_wrap=0`、`4/4` 交互流 PASS、`playwright_chromium` 结账 E2E `passed=True` / `err=0.0` / `js=0`（`1078.83ms`） |
| **Gate 5** | Reversible WAL, Migration & CMS Rollback | **PASS** (`3.72s`) | **PASS** (`3.09s`) | PG16 `0001`+`0002` 双遍幂等迁移 + 9/9 表 `FORCE ROW LEVEL SECURITY`（系统 `psycopg2` 与 `.venv-v2` `psycopg 3.3.11` 双驱动验证）；L2 与 L3 `ORDER_RISK_TAG` 写入 → 读回 → 补偿回滚哈希 **100% 匹配**，分母守恒 `drift=0`；OpenSSL CMS `pkg=0/0 d1=0 sym=21 mark=22 d2=0 rb=0 hash_match=True`；`TMP_CMS_EMPTY=True`、`TMP_PG16_EMPTY=True` |

---

## 2. 自动化测试全量分解（242 Tests = 223 + 19 Wave 6）

| 批次 | 测试文件数 | 用例数 | 覆盖重点 |
| :--- | :---: | :---: | :--- |
| Legacy `tests/test_*.py` | 5 | **59** | 冻结期存量治理、`paginate_products`、RAG 作用域与 HTTP 回归（`PYTHONPATH=src`） |
| Wave 1 (`tests/v2/`) | 1 | **10** | `test_wave1_foundation.py`：Monorepo 骨架、Pydantic v2 契约与基础隔离 |
| Wave 2 (`tests/v2/`) | 3 | **41** | `test_wave2_graphql_validator.py`（23）、`test_wave2_operators_golden.py`（12，兼容 Pillow/stdlib 双后端）、`test_wave2_pg16_rls_and_ledger.py`（6） |
| Wave 3 (`tests/v2/`) | 5 | **44** | 目录增长、诊断指标、前端合规、飞书审批卡、Liquid & Checkout 沙箱（21） |
| Wave 4 (`tests/v2/`) | 5 | **32** | 前端合规、KB SOP 清单、多站点 API、全生命周期算子、24 例行巡检（含 `daemon.py`/`__main__.py` 零禁用导入校验） |
| Wave 5 (`tests/v2/`) | 4 | **37** | Lakehouse/Connectors/FastMCP（15）、只读门户与 OpenSSL CMS（7）、发布门禁与容器加固（6）、Screen 14 与 L3（9） |
| **Wave 6 (`tests/v2/`)** | **4** | **19** | `test_wave6_docker_hardening.py`（**7**）、`test_wave6_native_engines.py`（**5**）、`test_wave6_preflight.py`（**5**）、`test_wave6_dual_mode_parity.py`（**2**） |
| **合计** | **27** | **242** | **双解释器（系统 `python3` + `.venv-v2`）全量 242/242 PASS，0 失败** |

---

## 3. Screen 14 双端零漂移（0.0pp / $0.00）与 4 模式真实浏览器验收

### 3.1 `STANDALONE` vs `LIVE_PROXY` 精确对拍（Wave 5 遗留 `0.2pp` 归零）

通过新增 `apps/workbench/src/server/strategyMediaCalc.ts`（BigInt 有理数 `ROUND_HALF_UP`，精确对齐 Python `Decimal`）、修复 `proxyNormalizers.ts` 字段映射与 `orchestrator/scheduler.py` `DL-08` 样例（`29.2 -> 29.4`），并在 `repository.py` 补齐 `committed_mutation_id` / `pre_commit_mutation_id` 暴露（零 SQL 迁移）：

| 校验项 | `STANDALONE` 实测 | `LIVE_PROXY` 实测 | 偏差 / 结论 |
| :--- | :--- | :--- | :--- |
| 7 个页面路由（`/cockpit` `/approvals` `/catalog` `/growth` `/routines` `/governance` `/launchpad`） | 7/7 HTTP 200 | 7/7 HTTP 200 | **0 差异** |
| Screen 14 `MAIN` 券后 CM3（US 站点） | **`29.4%`** | **`29.4%`** | **`0.0pp` 零漂移**（原 Wave 5 `0.2pp` 差异彻底消除） |
| 全 4 站点（`USD/$`、`EUR/€`、`GBP/£`、`CAD/CA$`）× 4 SKU 角色（`MAIN`/`BUNDLE`/`GIFT`/`ACCESSORY`） | 16 组完整定价矩阵 + 5 段谷值分析 | 16 组完整定价矩阵 + 5 段谷值分析 | **`$0.00` / `0.0pp` 逐字段一致** |
| `DL-08` 巡检样例 `cm3_pct` | `29.4`（底线 `28.0`） | `29.4`（底线 `28.0`） | **一致** |
| Screen 14 `package-draft`（合法 `{}` / 4 类违规载荷） | `200 DRAFT` / `422` | `200 DRAFT` / `422` | **一致** |
| `sop-search?q=CE` & `#MC-98421` 动作 | `2+2=4` / `#MC-98421` | `2+2=4` / `#MC-98421` | **一致** |
| Screen 07 只读简报（`apps/public-portal/index.html`） | `24,899 B`，SHA-256 `99aba112...f25f18` | 新增 `[data-theme="dark"]` 与 `prefers-color-scheme: dark` 暗色令牌 | `build_public_portal.py --check` PASS |

### 3.2 真实无头 Chromium 4 模式 × 8 页面 & 交互流 E2E（`scripts/v2/verify_browser_e2e.py`）

| 运行模式 | 4 模式 × 8 页面渲染 | 布局 / 运行时错误 | 4 条实时桌面交互流 | `playwright_chromium` 结账 E2E | 总耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **LIVE_PROXY**（`uvicorn` + `next start`） | **32/32 PASS** | `overflow=0`, `console_err=0`, `page_err=0`, `sidebar_wrap=0`（232px / 6 项 `<= 44px`） | **4/4 PASS**（站点切换 US↔EU、暗色切换 `rgb(4,32,26)`、Screen 14 建草稿角标 `5->6`、`/approvals` 实测弹窗 + 确认上线 + **一键撤回弹窗**） | **PASS**（`1078.83ms`，24mm+27mm 拆分 2 行，小计 `$279.98`，优惠 `$42.00`，应付 `$237.98`，`total_error=0.0`，`js_error_count=0`，JSON-LD + WebMCP 均为 `true`） | `35.33s` |
| **STANDALONE**（独立 `next start`） | **32/32 PASS** | `overflow=0`, `console_err=0`, `page_err=0`, `sidebar_wrap=0` | **4/4 PASS** | 复用校验跳过（已在 LIVE_PROXY 与沙箱验证） | `32.29s` |

---

## 4. 五大核心引擎原生 vs 降级矩阵（诚实披露）

| 能力域 | 系统 `python3`（离线默认） | `.venv-v2`（本机原生环境） | 生产 `sandbox` / `orchestrator` 容器 | 实测版本 / 备注 |
| :--- | :--- | :--- | :--- | :--- |
| **订单湖仓（`OrderLakehouse`）** | `stdlib_jsonl_archive` | **`duckdb_parquet`** | **`duckdb_parquet`**（`orchestrator`） | `duckdb 1.5.6`，真实 SQL `DECIMAL(18,2)` + `ROW_NUMBER()` 去重 + Parquet 分区写入 |
| **图像审计（`visual_theme_ops`）** | `stdlib_png` | **`pillow`** | **`pillow`**（`orchestrator`） | `pillow 11.3.0`，9×1600×1600 主图实测 |
| **PG16 驱动与 RLS** | `psycopg2-binary 2.9.12` | **`psycopg 3.3.11`** | **`psycopg`**（`control-plane`） | PG16 `16.11` 真实集群，9/9 `FORCE ROW LEVEL SECURITY` |
| **结账 E2E（`checkout_e2e`）** | `local_http_verifier` | **`playwright_chromium`** | **`playwright_chromium`**（`sandbox`） | `playwright 1.66.1` + Chromium，`total_error=0.0`，`js_error_count=0` |
| **4 模式 UI 验收** | `static_ssr_contract_verifier` | **`playwright_headless`** | — | 32/32 真实 Chromium 渲染 + 4/4 实时交互流 |
| **Liquid 模板沙箱（`liquid_sandbox`）** | `python_strict2_fallback` | `python_strict2_fallback`（macOS Ruby 2.6.10 实测无真 `:strict2`） | **`ruby_liquid_strict2`**（`sandbox` 容器） | 容器内 `ruby 3.3.14` + `liquid 5.14.1` 实测通过合法模板并拒止 `'{{ x \| }}'` |

---

## 5. 五个加固 Dockerfile 与合并树 7 容器实弹 Burn-In

在合并代码树上重建 5 个多阶段加固镜像并拉起 `-p abi-w6-smoke` 完整 7 容器拓扑（`docker_burnin.json`，总耗时 `57.04s`，事后已执行 `down -v --remove-orphans` 确认 0 容器 / 0 卷残留）：

| 服务 | 基础镜像（固定标签） | 合并树镜像体积 | 运行用户与安全基线 | 实弹健康与功能探针 |
| :--- | :--- | :---: | :--- | :--- |
| **`workbench`** | `node:22-alpine3.21` | **`305.00 MiB`**（较非 standalone `975.28 MiB` 下降 `68.7%`） | `10001:10001`, `read_only=true`, `cap_drop=[ALL]`, `no-new-privileges:true` | `/app/server.js` 独立产物存在；接通已灌数 PG16 后 `/cockpit` HTTP 200（`50,377 B`）、`/launchpad` HTTP 200（`20,824 B`） |
| **`control-plane`** | `python:3.12-slim` | `366.04 MiB` | 同上（补充 `chmod -R a+rX /app` 兼容宿主 `0700` `kb/` 权限） | `/healthz` HTTP 200；`load_kb_sop_inventory()` 返回 `27` SOP / `73` md / `graph_report_verified=true` |
| **`orchestrator`** | `python:3.12-slim` | `335.19 MiB` | 同上 | `/healthz` HTTP 200：`routines_count=24`、`lake_engine=duckdb_parquet`、`image_engine=pillow` |
| **`sandbox`** | `python:3.12-slim` + Ruby `3.3.14` + Chromium | `1983.22 MiB` | 同上（只读根文件系统实测拒写 `Errno 30`） | `ruby_liquid_strict2`（`liquid 5.14.1`）合法 PASS / 非法拒止；`playwright_chromium` 结账 E2E PASS（`4355.85ms`, `total_error=0.0`, `js_error_count=0`） |
| **`egress`** | `python:3.12-slim`（纯标准库） | `193.68 MiB` | 同上（唯一接入 `egress_net`） | `DEFAULT_POLICY=DENY`；实测阻断 `evil.example.com:443`、`169.254.169.254:443`、`momcozy-us.myshopify.com:80` 全部返回 `HTTP/1.1 403 Forbidden` |
| **`pg16` + `redis7`** | `postgres:16-alpine` / `redis:7-alpine` | 官方基础镜像 | 仅挂 `internal_net`（`internal: true`） | `7/7` 容器全达 `running` + `healthy`；`migrations/pg16` 自动初始化并通过 `seed_all_stores()` |

---

## 6. 百倍提效（100x）核心场景能力拆解

以下拆解仅描述**已落盘代码与容器实弹验证的确定性自动化链路与人工收口边界**（尚未接入真实生产店铺流量，不虚构节省百分比或美元收益）：

| 业务场景 | 自动化闭环链路（代码已实现） | 确定性硬护栏（Fail-Closed） | 人工拍板节点 |
| :--- | :--- | :--- | :--- |
| **新品上架** | `strategy_media_ops` + `strategyMediaCalc.ts`（双端 `0.0pp` 一致：谷值 `$119–$149`、4 角色定价 `$94.20 / $139.99`、`MAIN` 券后 CM3 `29.4%`、9×1600×1600 Pillow 校验 + 3×15s 9:16 分镜）→ Screen 14 `package-draft` → `DRAFT` 提案 | 多卖点拼接/医疗夸大/超时 `>15.0s`/券后 CM3 `<28.0%` 一律 422 拦截；强制 `status="DRAFT"` 且写后读回校验 | 审批流 `WAITING_APPROVAL` 点击确认后才可进入后续发布流程 |
| **全站巡检** | `orchestrator.daemon` 加载 **24** 个例行巡检 + `shopify_admin.iter_products` 全量游标分页 + `webmcp_probe` + `sop_catalog`（27 SOP / 73 md） | `validate_graphql_operation` 拦截 10 类高危变更；`DomainLockError` 双锁域名防串店；`<20%` 配额退避 | 阻断项与低置信建议写入提案队列，绝不静默删改线上商品 |
| **每日对账** | `OrderLakehouse`（DuckDB SQL `DECIMAL(18,2)` + `ROW_NUMBER()` 去重 + Parquet 分区）+ `audit_denominator_ledger` 守恒方程 + `lark_daily_report.py` | 订单头/行物理分离防重复计收；数据库 `CHECK` 强制分母守恒 `drift=0` | 异常差异人工复核，禁止覆盖写账本 |
| **断货止损** | `growth_inv_ops` + `fulfillment_returns_ops` + L3 `l3_auto_execute` 仅放行 `ORDER_RISK_TAG` 与 `LINK_HYGIENE`（影子试运行期 `ALLOWED_L3_ACTIONS=""` 全锁） | 6 类高危动作 / 纯 `M` 级证据 / `cm3 < 28.0%` 返回 422；4 门禁不全返回 409 | L3 执行后自动挂起 48h `DELAY_REVERIFY`；审批台支持「一键撤回」补偿回滚 |
| **大促结账验收** | `sandbox` 容器（`ruby_liquid_strict2` + `playwright_chromium` 实时 DOM/Cart/Checkout 重放）+ OpenSSL CMS 加密发布只读简报 | 结账总价偏差 `0.0`（门限 `<= 0.01`）；`egress` 白名单阻断未授权外呼（403）；CMS 拒软链（`rc=21`）与缺标记（`rc=22`） | 大促变更须经审批回放 + 确认回滚基线 SHA-256 后放行 |

---

## 7. 影子试运行（Shadow Canary）上线 Runbook（人工确认后执行）

> 当前分支仅在本地完成 Wave 6 原子提交，**未执行 `git push` 或合并 `main`**。人工拍板后按以下顺序推进：

1. **推送前本地复核**
   ```bash
   git status --short
   python3 scripts/v2/run_release_gates.py
   .venv-v2/bin/python scripts/v2/run_release_gates.py --native-browser
   ```
2. **准备仓外只读影子环境文件（零密钥入仓）**
   - 复制 `deploy/v2/.env.v2.example` 到仓外保险路径（如 `/opt/abi-shopify/shared/.env.v2`，`chmod 0600`），填入强随机密码、KMS/KEK 封装凭据与飞书 Webhook，保持 `SHADOW_READONLY_MODE=true` 与 `ALLOWED_L3_ACTIONS=""`。
   - 执行上线前预检并确认输出 `VERDICT: GO`：
     ```bash
     python3 scripts/v2/shadow_preflight.py --env-file /opt/abi-shopify/shared/.env.v2
     ```
3. **生产 PG16 备份与 5 进程启动**
   - 迁移前先做 `pg_dump` 备份（`chmod 0600`），确认 `0001` → `0002` 幂等落库与 9/9 `FORCE RLS`。
   - 使用仓外环境文件启动容器栈并加载宿主机 `deploy/v2/nginx-workbench-sse.conf`：
     ```bash
     docker compose --env-file /opt/abi-shopify/shared/.env.v2 -f deploy/v2/docker-compose.v2.yml up -d
     ```
4. **应急回滚命令**
   - 公网只读简报：`bash deploy/v2/publish_public_portal_cms.sh --rollback --target-root <PORTAL_ROOT>`
   - 控制面业务变更：`POST /api/v2/ledger/{mutation_id}/rollback` 或 `/approvals`「一键撤回」，校验 `hash_verified == true`。
