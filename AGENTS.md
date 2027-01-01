# AGENTS.md — ABI-Shopify OS v2 单脑架构契约与智能体协作规范

## 1. 架构导航优先规则（Graphify-First）

仓库在 `graphify-out/` 维护单脑代码与文档联合知识图谱（遵循 `.graphifyignore` 排除噪声）：
- 涉及跨模块调用链、核心枢纽（God Nodes）或文档-代码映射问题时，优先查阅 `graphify-out/GRAPH_REPORT.md` 或使用 `/graphify query "<question>"`。
- 完成结构性代码或核心文档变更后，运行 `/graphify . --update`（或完整重建）保持图谱同步，确保图谱不含任何已退役路径引用。

## 2. 模块主次与单一事实源（Wave 9 Single-Brain & 14-Module Ecosystem）

1. **生产与执行唯一真源（`packages/` + `apps/` + `marketplace/`）**：
   - 控制面与隔离边界：`packages/control-plane/`（FastAPI + 多租户/店铺上下文中间件 + `/api/v2/modules/catalog` + 追加写 WAL 回滚）。
   - 14 节点标准闭环模块层：`packages/modules/`（`m00`–`m10` 与 `m90`–`m92`，1:1 映射 `kb/` 14 节点并完整覆盖 24 条 Routine，定义于 `packages/modules/modules/contracts.py` 与 `packages/modules/modules/registry.py`；仅开放 `READ` / `PROPOSE` 契约，禁止 `DIRECT_WRITE` 与高危黑名单工具）。
   - 确定性算子域：`packages/operators/`（含 `packages/operators/compliance_ops/precheck_rules.py`、`packages/operators/visual_theme_ops/catalog_inspectors.py`、`packages/operators/refine_ops/catalog_dedup.py`、`packages/operators/voc_audit_ops/rework_attribution.py` 等 12 域）。
   - 受控连接器、沙箱与按需网关：`packages/connectors/`（`shopify_admin.py`、`shopify_draft.py`、`lark_ops.py`）、`packages/sandbox/`、`packages/orchestrator/`、`packages/mcp-gateway/`（14 域按需挂载窄接口 MCP 网关，支持 `--modules m03,m05` 精选启动）。
   - v2 官方外部 Agent 分发中心：根目录 `marketplace/`（由 `scripts/v2/build_marketplace.py` 从 `packages/modules/` 确定性生成的 14 套品牌中性 `< 4,500` tokens 标准 Skills、`marketplace/catalog.json`、`marketplace/mcp-manifest.json`、POSIX 安全安装器 `marketplace/install.sh` 与 `marketplace/README.md`）。根目录 `marketplace/` 与历史知识库插件 `kb/marketplace/` 及 `kb/skills/` 7 条软链并行共存、职责分离，严禁删改 `kb/marketplace/` 或 `kb/skills/`。
   - 双端门户：`apps/workbench/`（内部运营工作台）与 `apps/public-portal/`（Screen 07 唯一零凭据公共只读静态门户）。
2. **知识与规则单一事实源（`kb/`）**：
   - **业务 SOP 与 Loop 资产**：14 个数字目录（73 篇 `.md`）、Loop A–M 冻结资产（`kb/10-自动化编排/` 与 `kb/tools/`）、`kb/_rag/chunks.jsonl`、`kb/_kg/graph.json`。
   - **合规规则单一源**：`kb/rules/rules.json`（39 hard + 45 soft = 84 条）与 `kb/rules/rules.id.lock.json`（84 ID 锁）；严禁在 `kb/rules/` 内添加 `.md` 文件。
   - **KB Skills 单一源**：知识库层 7 项插件实体文件唯一保存在 `kb/marketplace/plugins/shopify-ai-kb/skills/`，对应的 7 个 `kb/skills/` 目录项必须保持有效相对软链，严禁双份拷贝维护；v2 14 模块外部 Agent 技能包统一由根目录 `marketplace/` 分发并经 `scripts/v2/build_marketplace.py --check` 守护同步。
   - **状态与返工率单一源**：Agent 运行态与 14 天可信返工率唯一由运行账本与审批账本经 `packages/operators/voc_audit_ops/rework_attribution.py` 派生，严禁手填状态或向只读 T0 Agent 混摊店铺存活数。
3. **历史归档边界**：
   - v1 MAS、旧只读门户与退役脚本已完整封存于只读本地标签 `archive/v1-mas-baseline`（commit `b27734c`），可通过 `git show archive/v1-mas-baseline` 查阅，严禁回灌旧目录。

## 3. 安全与工程红线（Fail-Closed）

- **零凭据与零私钥入仓**：任何 SSH PEM 私钥文件、`.env` 实值、原始 Shopify Admin Token（`shp*` 前缀）、飞书真实密钥、真实服务器 IP 必须存于仓外（`~/.ssh/`、`~/.config/` 或服务器 `/opt/abi-shopify/shared/.env.v2`），严禁落入仓库、代码注释、文档或脚本默认值；上线前必须通过 `scripts/v2/shadow_preflight.py` 输出 `VERDICT: GO`。
- **零 Flask 与隔离导入边界**：全仓严禁导入 `flask`；`packages/control-plane/`、`packages/operators/`、`packages/modules/` 与 `packages/connectors/connectors/shopify_draft.py` 严禁反向导入 `mcp` 或 `mcp_gateway`。
- **受控写与 DRAFT 边界**：`packages/connectors/connectors/shopify_draft.py` 的 `DraftProductInput` 严禁包含 `status` 字段；首次 GraphQL 写请求前必须执行 `_intake_gate`（阻断项 > 0 时保证 0 次外部写请求），硬编码 `status="DRAFT"` 并执行写后读回校验与安全孤儿清理。
- **全量游标分页覆盖**：店铺商品巡检与拉取必须使用 `packages/connectors/connectors/shopify_admin.py` 中的 `paginate_products`（完整守护 9 项分页安全不变量），禁止硬编码单页 `first: 250` 导致静默漏检。
- **数据库迁移不可变基线**：`migrations/pg16/0001_core_control_plane.sql` 与 `migrations/pg16/0002_wave2_control_plane_proposals_and_wal.sql` 保持 0 diff 与 9/9 表 `FORCE ROW LEVEL SECURITY`；演进只能新增后续编号迁移。
- **RAG 与公共门户防污染**：`kb/_build/build_rag.py` 仅允许扫描白名单 14 个数字业务节点与 4 篇核心治理文档，严禁将 `_sources/`、`marketplace/`、`skills/` 或任何 `*(1)*` 副本切入 `chunks.jsonl`；公共门户仅允许经 `scripts/v2/build_public_portal.py` 与 `deploy/v2/publish_public_portal_cms.sh` 构建和发布。
- **外部 Agent 分发中心品牌中性与同步守护**：根目录 `marketplace/` 所有生成产物严禁包含任何具体品牌或 SKU 硬编码，每个 `SKILL.md` 估算 tokens 严格 `< 4,500`，修改模块契约后必须重新运行 `python3 scripts/v2/build_marketplace.py` 并通过 `--check` 字节级校验。

## 4. 提交前必跑门禁

每次修改代码、规则、模块契约、部署模板或治理文档后必须跑通：

```bash
python3 -m unittest discover -s tests -v
python3 scripts/kb_baseline.py --check
python3 scripts/rules_migrate.py --check
python3 scripts/v2/build_marketplace.py --check
python3 scripts/v2/lark_daily_report.py --selftest
python3 scripts/v2/run_release_gates.py
# 若环境具备 .venv-v2（含 Playwright Chromium），同时运行：
.venv-v2/bin/python scripts/v2/run_release_gates.py --native-browser
```
