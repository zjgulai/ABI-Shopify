# ABI-Shopify OS v2 — 单脑可控经营操作系统仓库

面向多品牌、多垂直类目演进的**单脑架构仓库（Wave 9 Single-Brain & 14-Module Ecosystem）**：以 `packages/` 七大核心服务包与 `apps/` 双端门户为唯一生产与开发真源，以 `packages/modules/` 14 节点标准闭环模块层（`m00`–`m92`）与根目录 `marketplace/` v2 官方 14 模块外部 Agent 分发中心对外提供受控 `READ` / `PROPOSE` 能力，以 `kb/` 14 节点标准作业程序（73 篇 `.md` + Loop A–M + 84 条合规规则 + RAG/KG 知识底座）为治理事实源。

> 历史归档索引：v1 MAS、旧只读门户与历史脚本完整基线封存于本地只读标签 `archive/v1-mas-baseline`（commit `b27734c`），可通过 `git show archive/v1-mas-baseline` 随时查阅。

## 目录拓扑与职责边界

| 目录 | 定位与核心职责 | 读写与安全边界 |
|---|---|---|
| `apps/workbench/` | Next.js 运营工作台（驾驶舱、审批队列、目录治理、增长、巡检与治理视图） | 仅绑定回环 `127.0.0.1:3000`，由宿主机 Nginx SSE 零缓冲反代 |
| `apps/public-portal/` | 唯一零凭据只读公共门户（Screen 07），由 `scripts/v2/build_public_portal.py` 生成 | 零 Token、零控制面写路由，经 `deploy/v2/publish_public_portal_cms.sh` CMS 加密原子发布 |
| `packages/control-plane/` | FastAPI 控制面、多租户上下文隔离中间件、模块目录接口（`/api/v2/modules/catalog`）、审批提案与追加写 WAL 回滚引擎 | 强制 `X-Tenant-Id` / `X-Store-Id` 上下文；严禁导入 `mcp` 或 `flask` |
| `packages/modules/` | 14 节点标准闭环模块层（`m00`–`m10`、`m90`–`m92`，1:1 映射 `kb/` 14 节点与全部 24 条 Routine），包含 `packages/modules/modules/contracts.py` 与 `packages/modules/modules/registry.py` | 仅声明受控 `READ` / `PROPOSE` 工具；禁止 `DIRECT_WRITE` 与 8 项高危黑名单工具；严禁导入 `mcp` 或 `flask` |
| `packages/operators/` | 12 域确定性业务算子（含 `packages/operators/compliance_ops/precheck_rules.py` 84 条合规准入、`packages/operators/visual_theme_ops/catalog_inspectors.py` 质量/SEO/建站就绪度、`packages/operators/refine_ops/catalog_dedup.py` 查重、`packages/operators/voc_audit_ops/rework_attribution.py` 14 天返工率归因） | 纯确定性无副作用计算；严禁导入 `mcp` 或 `flask` |
| `packages/sandbox/` | 离线受限沙箱（Liquid 模板校验、Checkout E2E 校验、图像与媒体合规校验） | 默认 `SANDBOX_STRICT_OFFLINE=true`，无外网出口 |
| `packages/orchestrator/` | 任务编排、飞书 Waitpoint 审批暂停/恢复与调度守护进程 | 所有出网流量强制经由 `egress:3128` 白名单代理 |
| `packages/connectors/` | 受控外部连接器：`shopify_admin.py`（`EnvelopeCipher` 信封解密 + 9 项游标分页不变量）、`shopify_draft.py`（DRAFT 硬编码 + `_intake_gate` + 孤儿清理）、`lark_ops.py`（飞书日报/商品主数据/机器人事件桥） | `DraftProductInput` 禁用 `status` 字段；写前 0 调用闸门拦截；离线默认 Fail-Closed |
| `packages/mcp-gateway/` | 14 域按需挂载窄接口 MCP 网关（支持 `--modules m03,m05` 精选挂载，向后兼容 Wave 5 6 工具，仅转发受控 `READ` / `PROPOSE`，无发布/删除工具） | 独立隔离进程，不向控制面、算子域或模块层反向渗透 |
| `marketplace/` | **v2 官方 14 模块外部 Agent 分发中心**（品牌中性 14 套标准 Skills、纯 stdlib 输入校验器、`marketplace/catalog.json`、`marketplace/mcp-manifest.json`、POSIX 安全安装器 `marketplace/install.sh` 与 `marketplace/README.md`），由 `scripts/v2/build_marketplace.py` 确定性生成 | 与 `kb/marketplace/` 及 `kb/skills/` 并存且互不污染；默认 `--dry-run` 不写 `$HOME`；单 Skill `< 4,500` tokens 且零品牌硬编码 |
| `packs/` | 垂直类目包与品牌配置包（Brand Pack / Vertical Pack），承载动态 CM3 地板、合规认证与声明模板 | 与核心引擎解耦；运行态严格校验 `(tenant_id, store_id, brand_id)` 归属 |
| `schemas/` · `metrics_registry/` | GraphQL SDL 精简规范与离线校验器、全站指标口径注册表 | 变更需同步通过 Wave 2 GraphQL 契约门禁 |
| `migrations/pg16/` | PostgreSQL 16 幂等迁移：`0001_core_control_plane.sql`（7 表）与 `0002_wave2_control_plane_proposals_and_wal.sql`（2 表） | **不可变基线**（9/9 表 `FORCE ROW LEVEL SECURITY` + 不可变 WAL 触发器） |
| `kb/` | 知识库唯一事实源：14 个数字目录（73 `.md`）、Loop A–M 冻结资产、`kb/_rag/chunks.jsonl`、`kb/_kg/graph.json`、`kb/rules/rules.json`（84 条）+ `kb/rules/rules.id.lock.json`、`kb/tools/`、`kb/marketplace/` 与 `kb/skills/`（7 条相对软链，原样保留） | RAG 仅索引白名单业务节点与核心治理文档；严禁混入 `*(1)*` 副本 |
| `deploy/v2/` | 加固容器拓扑（`docker-compose.v2.yml` + 5 核心及可选 `mcp` profile `Dockerfile`）、`.env.v2.example`、`egress-allowlist.conf`、`nginx-workbench-sse.conf`、`publish_public_portal_cms.sh` 与 `TENCENT_CLOUD_GRAY_ROLLOUT_RUNBOOK.md` | 全部业务容器 `10001:10001`、只读根文件系统、`cap_drop: [ALL]`；凭据与 PEM 私钥文件仅存仓外 `/opt/abi-shopify/shared/.env.v2` |
| `scripts/v2/` · `scripts/` | 统一发布门禁 `run_release_gates.py`、分发中心构建与校验 `build_marketplace.py`、上线前只读预检 `shadow_preflight.py`、结构基线 `kb_baseline.py`、规则锁 `rules_migrate.py`、飞书日报 `lark_daily_report.py`、门户构建 `build_public_portal.py` | 默认离线只读/dry-run；严禁硬编码密钥、服务器 IP 或 SSH PEM 私钥文件路径 |
| `tests/v2/` | Wave 1–9 全量单脑离线单元测试与原生引擎/PG16 RLS/浏览器 E2E 回归套件 | 零网络依赖、零 `flask` 依赖、确定性时钟执行 |
| `graphify-out/` | 代码-文档联合知识图谱（`GRAPH_REPORT.md`、`graph.html`、`graph.json`） | 架构导航与跨模块影响面排查优先入口 |

## 快速验证门禁

```bash
# 1. 运行全量单脑单元测试（Wave 1–9）
python3 -m unittest discover -s tests -v

# 2. 校验知识库、领域图谱、14 节点 + Loop A–M、84 条规则锁与 14 模块分发中心同步基线
python3 scripts/kb_baseline.py --check
python3 scripts/rules_migrate.py --check
python3 scripts/v2/build_marketplace.py --check

# 3. 校验飞书日报桥 15 项离线自检
python3 scripts/v2/lark_daily_report.py --selftest

# 4. 运行统一发布门禁（含单脑洁净度、PG16 9/9 FORCE RLS、100% 跟踪文件密钥扫描）
python3 scripts/v2/run_release_gates.py

# 5. 运行含原生 Playwright 32/32 浏览器 E2E 的全量门禁（需 .venv-v2）
.venv-v2/bin/python scripts/v2/run_release_gates.py --native-browser
```

## CI 与灰度上线

- 轻量治理与语法检查：`.github/workflows/ci.yml`
- 完整 5 门禁（PG16 RLS + Next.js + Playwright）：`.github/workflows/v2-release-gates.yml`
- 腾讯云单店只读影子灰度上线与应急回滚：`deploy/v2/TENCENT_CLOUD_GRAY_ROLLOUT_RUNBOOK.md`
- 外部 Agent 14 模块按需安装与 MCP 接入指南：`marketplace/README.md`
