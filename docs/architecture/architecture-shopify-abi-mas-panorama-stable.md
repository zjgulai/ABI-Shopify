---
title: ABI 智能化独立站全产品架构全景与拓扑关系
doc_type: architecture
module: architecture
topic: shopify-abi-mas-panorama
status: stable
created: 2026-11-03
updated: 2026-11-03
owner: self
source: human+ai
---

# ABI 智能化独立站 · 全产品架构全景与拓扑关系

## 1. 架构目标与边界

本架构图统一梳理当前仓库已落地的全部核心产品资产（知识底座、静态经营作战台、Claude/Codex 领域插件、MAS 多智能体集群、上架审批队列、Loop/T7 门禁工具链）及其与 Shopify 外部平台的读写隔离关系。

生成资产清单（同目录）：

- 架构定义规范：`docs/architecture/architecture-shopify-abi-mas-panorama-stable.spec.json`
- 交互式动态蓝图：`docs/architecture/architecture-shopify-abi-mas-panorama-stable.html`
- 高清静态架构图：`docs/architecture/architecture-shopify-abi-mas-panorama-stable.png`
- Mermaid 源文件：`docs/architecture/architecture-shopify-abi-mas-panorama-stable.mmd`

---

## 2. 三层九模块拓扑说明

### L1 产品交互台面（面向运营 / 开发者 / 审批人）

1. **产品 1 · ABI 经营作战台（`kb/site/`）**
   - **构成**：`index.html` + `shell.js`（左侧栏 + Hash 路由，共 19 个视图：ABI 指挥舱 16 视图 + ABI 作战室 3 视图）+ `server.py`（本地 RAG 检索与 DeepSeek 代理）。
   - **安全不变量**：公网站点零 Shopify Token、不直连内部审批台写接口；所有 MAS 运行态均通过发布时抓取的只读静态快照 `data/mas_snapshot.json` 渲染。
2. **产品 2 · Claude Code / Codex 插件与 Skills（`kb/marketplace/plugins/shopify-ai-kb` & `kb/skills/`）**
   - **构成**：7 个领域 Skill（`shopify-listing-studio`、`shopify-hydrogen-scaffold`、`shopify-cro-functions`、`shopify-fulfillment-ops`、`shopify-ucp-onboarding`、`shopify-admin-execution`、`shopify-kb`）。
   - **职责**：将 14 节点 SOP 转化为研发与运营会话中的可执行工作流，向下调用 `Listing Agent` MCP 工具或触发只读巡检。
3. **产品 3 · MAS 上架审批队列与巡检控制台（`src/mas/review/`）**
   - **构成**：标准库多线程 HTTP 服务 `app.py`（`ThreadingHTTPServer`，零额外 Web 框架依赖）+ 单页控制台 `index.html`，容器内仅绑定 `127.0.0.1:8099`，通过 SSH 隧道供审批人访问。
   - **职责**：展示待审 DRAFT 商品、机器预检阻断项、4 个 T0 只读 Agent 的最新巡检报告，以及各 Agent 今日运行次数与返工率（验收红线 `< 20%`）。

### L2 编排编译与 MAS 智能体内核（`kb/_build/` & `src/mas/`）

4. **静态数据与快照构建桥（`kb/_build/`）**
   - `build_site_data.py`：读取 `kb/` 14 节点 Markdown、`kb/_rag/chunks.jsonl`、`kb/_kg/graph.json` 与 `src/mas/agents.json`，编译生成 `kb/site/kb_data.js`。
   - `build_mas_snapshot.py`：在宿主机读取 `127.0.0.1:8099` 的只读接口与容器内 `/data/audit.json`，生成脱敏静态快照 `kb/site/data/mas_snapshot.json`。
5. **MAS 5 生产 Agent 集群（`src/mas/`）**
   - **1 个 T2 受控写 Agent（`Listing Agent`，`src/mas/listing_mcp/server.py`）**：暴露 `create_draft_product` / `get_product` / `list_products`；通过 `src/mas/core/draft.py` 强制写入 `status=DRAFT` 并做写后读回校验（状态非 DRAFT 立即抛错阻断），无 `publish` / `update` / `delete` 工具。
   - **4 个 T0 只读巡检 Agent（零爆炸半径）**：
     - `inspector`（`src/mas/inspector/run.py`）：8 类商品结构与转化规则打分，输出 `audit.json`。
     - `seo`（`src/mas/seo/run.py`）：9 条可发现性规则审计，输出 `seo.json`。
     - `dedup`（`src/mas/dedup/run.py`）：SKU 集合、handle、归一化标题四级证据查重，输出 `dedup.json`。
     - `site_ready`（`src/mas/site/run.py`）：24 项店铺建站就绪度三级阻塞检查，输出 `site.json`。
   - **6 个规划态 Agent（`status: planned`）**：市场洞察、内容素材、红人/联盟、SEO/GEO、广告诊断、经营复盘（在 `build_site_data.py` 中与已上线 Agent 严格分层标注）。
6. **机器预检与状态账本内核（`src/mas/core/` & `src/mas/review/`）**
   - `precheck.py` + `rules.json`：FDA/FTC 医疗功效违禁词与价格边界确定性预检，存在 `block` 项时前端与后端双重禁用批准动作。
   - `ledger.py` + `store.py` + `status.py`：维护 `runs.jsonl` 与 `decisions.jsonl`，所有 Agent 运行态均由账本实时派生，禁止手填状态。

### L3 知识底座、Shopify 平台边界与门禁工具链

7. **ABI 知识库 + RAG + 知识图谱（`kb/`）**
   - 汇聚 10 大信息源（`_meta/信息源清单.md`），映射至 `00-10` 业务主流程节点与 `90-92` 横切治理节点，沉淀 25 篇可执行 SOP、RAG 切块索引与零悬挂边知识图谱。
8. **Shopify Admin & AI Channel 外部边界**
   - `Admin GraphQL API (2026-10)`：仅接受 DRAFT 创建与只读查询；商品从 `DRAFT` 变为 `Active` 必须由商户在 Shopify 后台手动点击完成。
   - `Storefront MCP / Catalog API / UCP`：遵循只读发现先行（Loop C/D），Cart/Checkout/Payment 设独立审批门禁。
9. **Loop A-N 与 T7 门禁工具链（`kb/tools/`）**
   - 包含 `t7_test_store_preflight.py`、`validate_ops_snapshot.py`、`render_loop_status_dashboard.py`、`render_ops_action_approval_packet.py` 等本地零外发校验脚本，支撑从准备态到受控执行的门禁流转。

---

## 3. Mermaid 拓扑图

```mermaid
flowchart TB
  subgraph g_row1["L1 产品交互台面 · 运营作战台 / 开发者插件 / 内部审批台"]
    site["<b>产品 1 · ABI 经营作战台</b><br/>kb/site · 左侧栏 19 视图 · server.py<br/>指挥舱 (16视图) · 总览/路径/选型/SOP<br/>T7 授权作战台 · preflight + 证据台账<br/>检索与问答 · RAG + DeepSeek 问答<br/>作战室 (3视图) · Agent/数据资产/接入"]
    plugin["<b>产品 2 · Claude/Codex 插件</b><br/>shopify-ai-kb · 7 个领域 Skill<br/>listing-studio · 节点03 · 转 DRAFT<br/>hydrogen-scaffold · 节点02 · Headless<br/>cro / fulfillment · 节点06/08 · 转化履约<br/>ucp / admin / kb · 节点10/90 · UCP检索"]
    review_ui["<b>产品 3 · MAS 上架审批队列</b><br/>src/mas/review · 仅绑 127.0.0.1:8099<br/>DRAFT 审批队列 · 预检阻断禁批 · 写账本<br/>4 大只读巡检面板 · 商品/SEO/查重/就绪度<br/>Agent 实时运行态 · 今日运行 · 返工率<20%<br/>安全访问边界 · 无公网 · SSH 隧道访问"]
  end
  subgraph g_row2["L2 编排编译与 MAS 内核"]
    builder["<b>静态数据与快照构建桥</b><br/>kb/_build/ · 隔离公网站点与内部容器<br/>build_site_data · 编译 KB → kb_data.js<br/>build_mas_snap · 抓 :8099 → 快照 JSON<br/>build_rag.py · 切块 → chunks.jsonl<br/>安全脱敏防线 · 公网站点零 Token"]
    mas_agents["<b>MAS 5 生产 Agent (1写+4读)</b><br/>src/mas/ · 另有 6 个规划态 Agent<br/>Listing (T2写) · 强制 DRAFT + 读回校验<br/>inspector (T0) · 8 类打分 → audit.json<br/>seo + dedup (T0) · SEO 9规 + 四级查重<br/>site_ready (T0) · 24 项建站三级阻塞检查"]
    ledger["<b>机器预检与状态账本内核</b><br/>src/mas/core + review · 状态实时派生<br/>precheck + rules · FDA/FTC 功效词预检<br/>runs.jsonl · Agent 调用与产出账本<br/>decisions.jsonl · 人工批准/打回账本<br/>容器 /data/*.json · 4 份 T0 巡检报告存储"]
  end
  subgraph g_row3["L3 知识底座与平台边界"]
    kb_core["<b>ABI 知识库 + RAG + 知识图谱</b><br/>kb/00..10, 90..92 · _rag · _kg<br/>10 源 × 14 节点 · 25 篇可执行 SOP<br/>chunks.jsonl · 本地 LSA / 线上 bge<br/>graph.json · 实体关系图谱 (0悬挂)<br/>_meta 治理矩阵 · 信息源与节点覆盖矩阵"]
    shopify["<b>Shopify Admin & AI Channel</b><br/>aibobo.myshopify.com · API 2026-10<br/>Admin GraphQL · 只接 DRAFT 创建与查询<br/>Shopify 后台 · 商户手动切为 Active<br/>Storefront MCP · Catalog 只读发现先行<br/>UCP 协议接入 · Cart/Checkout 门禁"]
    t7_loop["<b>Loop A-N 与 T7 门禁工具链</b><br/>kb/tools/ · 预检脚本与交接台账<br/>t7_store_preflight · 本地只读授权前置检查<br/>validate_ops_snap · 脱敏快照校验与巡检包<br/>loop_dashboard · Loop A-E 总控与路由<br/>action_approval · 逐条审批包与回滚预案"]
  end
  kb_core -.->|"MD + RAG + KG"| builder
  builder -->|"kb_data + 快照"| site
  plugin -->|"MCP 调用 / 巡检"| mas_agents
  mas_agents -->|"建 DRAFT"| shopify
  shopify -->|"只读拉取"| mas_agents
  mas_agents -->|"写账本"| ledger
  mas_agents -->|"名册与快照"| builder
  ledger -.->|"待审队列"| review_ui
  review_ui -.->|"批准 / 打回"| ledger
  review_ui -->|"返工反馈"| plugin
  t7_loop -.->|"门禁契约"| ledger
  t7_loop -.->|"T7 门禁"| shopify
```
