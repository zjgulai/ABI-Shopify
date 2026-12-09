# AGENTS.md — 架构契约与智能体协作规范

## 1. 架构导航优先规则（Graphify-First）

仓库已在 `graphify-out/` 维护代码与文档联合知识图谱（遵循 `.graphifyignore` 排除归档与原始语料噪声）：
- 涉及跨模块调用链、核心枢纽（God Nodes）或文档-代码映射问题时，优先查阅 `graphify-out/GRAPH_REPORT.md` 或使用 `/graphify query "<question>"`。
- 完成结构性代码或核心文档变更后，运行 `/graphify . --update`（或完整重建）保持图谱同步。

## 2. 模块主次与演进标尺

1. **一等核心（`src/mas/`）**：围绕 Momcozy 单店闭环（存量治理、新品 DRAFT 准入上架、只读巡检、人工审批与 14 天可信返工率计量）持续演进。
2. **只读门户与检索底座（`kb/`）**：`kb/site/` 仅承担 SOP 检索、问答与脱敏快照展示；`kb/10-自动化编排/LoopEngineering*` 与 `kb/tools/render_*` 为历史冻结兼容资产，不继续扩写纸面流程包。
3. **单一事实源约束**：
   - **Skills 单一源**：实体文件唯一保存在 `kb/marketplace/plugins/shopify-ai-kb/skills/<skill>/SKILL.md`，`kb/skills/<skill>` 必须保持相对软链，严禁双份拷贝维护。
   - **状态单一源**：Agent 运行态与返工率唯一由 `runs.jsonl` + `review_decisions.jsonl` 经 `mas.status.compute()` 派生，严禁手填状态或跨 Agent 混摊店铺级存活数。

## 3. 安全与工程红线（Fail-Closed）

- **零凭据入仓**：任何 `.pem`、`.env`、Shopify `shpat_` Token、飞书凭据必须存于仓外（`~/.ssh/`、`~/.config/` 或服务器 `/opt/.../shared/`），严禁落入工作区根目录或脚本硬编码默认值。
- **受控写边界**：`src/mas/core/draft.py` 在首次 GraphQL 写请求前必须执行 `_intake_gate`（阻断项 > 0 时保证 0 次外部写请求），且强制硬编码 `status="DRAFT"` 并做写后读回校验；`mas.core` 与 `mas.review` 严禁反向导入 `mcp`。
- **全量分页覆盖**：针对店铺商品的巡检与队列拉取必须使用 `mas.core.shopify.paginate_products` 游标分页，禁止硬编码单页 `first: 250` 导致超规模店铺静默漏检。
- **RAG 与站点防污染**：`kb/_build/build_rag.py` 仅允许扫描白名单业务节点与核心治理文档，严禁将 `_sources/`、`marketplace/`、`site/` 或任何 `*(1)*` 副本切入 `chunks.jsonl`；`kb/site/server.py` 静态路由必须走安全白名单，禁止暴露 `.py` 源码与部署配置。

## 4. 提交前必跑门禁

每次修改代码、规则或构建脚本后必须跑通：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/kb_baseline.py --check
```
