---
title: 智能体记忆系统与知识图谱构建执行方案
doc_type: analysis
module: mas
topic: memory-kg-construction
status: review
created: 2026-10-31
updated: 2026-10-31
owner: self
source: human+ai
---

# 智能体记忆系统与知识图谱构建执行方案（修正版 v2）

> v1 → v2 变更：推翻阶段顺序（生产者优先，非记忆优先）；运营图改为进程内索引（不落盘）；23 处事实与命令经实测修正。详见 §11 勘误表。

## 0. 前提

### 0.1 SOP 来源
《智能体记忆系统与知识图谱构建标准化操作规程 v2.0》（2026-10-26，Vicky 工程与架构团队），全文由用户在对话中提供。

Lody 附件通道上传 4 份同名文件，字节完全相同（sha256 `32793ef9…`，20,783 B 高熵二进制），无明文，所有压缩探测失败。**以对话粘贴文本为准。**

### 0.2 核心判断

**这个项目不需要更大的知识库，需要让下一次生成少犯一次已知错误、让每一次打回都能追到规则与依据的运行事实层。**

四条第一性结论：

1. **高风险事实只有四类：商品（gid）、运行（task_id）、决定（decision_id）、规则（rule_id）。** 没有稳定身份，记忆只能按时间堆叠，图谱只能当目录。

2. **当前缺陷不在记忆层，在生产者。** 82 条 runs 全部 `agent=listing`、无 `task_id`、无 `precheck_result`；3 条 decisions 无 `rule_id`、无 attestation。先修生产者，记忆与图谱才有输入。**这在 v1 里排错了——我原先把「规则身份化」放 P1、账本归因放 P4。**

3. **规则是唯一直接影响钱与合规的知识，而它当前是坏的。** 84 条规则无 id；**65 条（77%）`hits_54=0`**——在 54 个真实商品上从未命中；多条 hard 规则的 `why` 已被 2026-10-30 合规复核证伪。把这样的规则原样注入生成回路，等于把已知错误变成约束。

4. **nmem 只能做跨会话注解层，不能进关键路径。** 二进制在 `/Applications/Nowledge Mem.app` 内、export/import 标 experimental、命令已漂移、生产 MAS 在腾讯云无路径到本机 14242。

**顺序固定：生产者修复 → 规则知识化 → 证据索引 → 记忆收口 → 图谱守卫。** 先建图或先存记忆，都会把错误事实固化。

---

## 1. 事实基线（2026-10-31 实测）

### 1.1 已有设施：4 套记忆 + 1 套 RAG + 1 套 KG

| 设施 | 体量 | 核心缺陷 |
|---|---|---|
| `kb/_kg` | 260 实体 / 785 关系 / 12 类 / 19 类 / 0 悬挂 / 1 孤立 `team_ops` | **无生成脚本**（`find . -name '*build_kg*'` 为空）。README 称 entities/relations 为准，6 处运行时代码 + `Dockerfile:35` 只读 `graph.json` |
| `kb/_rag` | **795 chunk / 137 doc** | builder 的 ROOT 是 `kb/`，只 glob `kb/**/*.md`；`docs/` 全不覆盖 |
| `kb/_rag/kb_index` | LSA 160 维 + numpy | eval 5 条用例，top1 = **0.40**、MRR 0.573 |
| Nowledge Mem | 7 spaces，活跃 **1032→1033（实时漂移）** | 无 shopify space；二进制耦合 app |
| Claude auto-memory | 5 文件 | 与其余三套零同步 |
| `.kiro/plan` | 3 文件 | **停在 2026-07-09** |

> ⚠️ **nmem 计数不可固化**：核查期间 1032 → 1033（并发会话在写）。任何验收不得写死总数，改用 `as_of` 时间戳。

### 1.2 图谱的真实定位
260 实体构成：Video 76 / Repo 39 / Tool 29 / Concept 24。关系 TOP3：`TEACHES` 208 / `INCLUDES` 114 / `ENRICHES` 110。

**这是一张「AI 工具与内容目录图」，不是业务知识图。** 没有一条边连到 Rule / Product / Run / Decision。

**但决策 B 是冻结它，不是重建它**（见 §3-B）——当前 `graph.json` 与 `entities`+`relations` 逐对象相等，无漂移可修。

### 1.3 三个阻断隐患

**1. 副本翻倍**
- `kb/` 内 `(1)` 副本 **330** 个 / 347.5 MiB = 324 逐字节相同 + 4 旧版 + 2 来源名本身含 `(1)`
- 全仓 **393** 个；kb 外 62 个 = drafts 38 + inbox 16 + ref 4 + docs 3 + scripts 1，加根目录 `DDDD(1).pem` 共 63
- `build_rag.py:55` 只排除 `/_rag/` → 重跑得 **1590 块**（当前 795 的两倍）
- `deploy_shopify_kb.sh:102` 每次部署都重建

**2. 规则无身份且质量存疑**
- `rules.json` 结构 `{hard:[...], soft:[...]}`，每条仅 `regex` / `why` / `hits_54`
- **84 条全无 `id`、无 `statement`、无来源字段**
- **65 条（77%）`hits_54 = 0`** —— 死规则，或 regex 失效
- 多条 hard 规则 `why` 已被证伪。实例：吸奶器 FDA approved 那条的 why 自己写着「属 21 CFR 884.5160 Class II，最多 510(k) cleared 或豁免，不存在 FDA approved」

**3. 账本归因错误**
- `src/mas/core/ledger.py:12` — `AGENT_ID = os.environ.get("MAS_AGENT_ID", "listing")`（**v1 误写为 :13，那是空行**）
- `store.py:15` 的 `append` 不写 agent
- 结果：82 条 runs 全 `agent=listing`，4 个只读 Agent 恒显示无记录；3 条 decisions 的 agent 全为 `None`；5 个 Agent 显示同一返工率

### 1.4 双账本口径
| 账本 | 路径 | 内容 |
|---|---|---|
| 本地 | `~/.shopify-mas/runs.jsonl` | 82 条，全 listing |
| 生产 | 腾讯云容器 `/data/runs.jsonl` / `/data/review_decisions.jsonl` | runbook 记录 71+3 条 |

**任何指标与验证必须写明用的是哪一份。** v1 混淆了这两者。

### 1.5 仓库状态
- 分支 `codex/prd2-operating-workbench`，`git status --porcelain` **418 条**，**22 个已跟踪文件被修改**
- `deploy_shopify_kb.sh:9` 的 `SSH_KEY="ai_video.pem"` 不存在，默认参数下 `die`
- `check_tracked_clean`（:110）用 `git diff --quiet`，418 条脏树下必然失败

---

## 2. SOP 对齐核查

逐条实测。**照搬 SOP 会失败的地方已标注。**

| SOP 条目 | 实测 | 处置 |
|---|---|---|
| `spaces create <NAME> --id ... --retrieval-mode strict` | ✅ 三 flag 全存在，取值 `strict/shared/all`，本机 mode=local | 采用 |
| `agents enroll <ID> --default-space ...` | ✅ create-only，已存在 no-op | 采用 |
| `rules upsert <ID> --scope space --space ... --priority` | ✅ `--scope` 取值 `global/agent/space` | 采用 |
| `working-memory edit --space ... -m "..."` | ✅ 存在 | 采用 |
| `working-memory read` | ✅ 含 `## Focus Areas` / `## Briefing` | 采用 |
| `ontology apply --file ...` | ⚠️ **必须带 `--scope space --space-id <ID>`**，SOP 示例漏了 | 修正 |
| `nmem memories search <q> --space ... -n N` | ✅ 中文可用 | 采用 |
| `nmem m add -t -i -l --unit-type` | ✅ `m` 是 `memories` 的**合法别名**（v1 误称"非 m search"） | 采用 |
| `unit_type` 8 枚举 | ✅ 实测一致 | 采用 |
| **MIME 陷阱：`.md` 必须转 `.markdown`** | ✅ **本版本已修复**。`.md` 实测入库成功、状态 `indexed`（1 chunk） | **不采用该绕行** |
| `nmem m stats` | ❌ 不存在，应为 `nmem stats` | 修正 |
| `nmem config get` | ❌ 不存在，应为 `nmem config show` | 修正 |
| `Top1 ≥ 0.70` 验收 | ⚠️ 同机先例不可达 | **不作为门禁**（见 §5 P1） |
| `⌘5` 看图 | 桌面端，未验证 | 人工查验项 |

### 2.1 计数口径勘误（v1 → 实测）

| 项 | v1 写的 | 实测 |
|---|---|---|
| `kb/` 内 `(1)` | 348 | **330**（324+4+2，正好） |
| 全仓 `(1)` | — | **393** |
| nmem memories | 702 / 943 | **1032→1033（漂移，不可固化）** |
| default 待审矛盾 | 20 | **14**（13 contradiction + 1 merge）；20 是全 space 总数 |
| 清理后 `nodes[].docs` | 73 | **59**（132 − 73 个副本） |
| `ledger.py` 默认值行号 | :13 | **:12** |
| `build_site_data.py` README 排除 | :58 | **:59** |

---

## 3. 三个决策

### 决策 A：nmem 空间 → 新建 `shopify` space（strict），**不迁移**，nmem 出关键路径

```bash
nmem spaces create "Shopify MAS" --id shopify --retrieval-mode strict --description "Sage Hub Shopify 代理式商务"
nmem agents enroll shopify --name "Shopify MAS Agent" --role shopify_guardian --default-space shopify
```

**理由**：
- default 384 条活跃，Working Memory 主体是 Sage.app。不隔离，Shopify 会话会拿到错误 WM。
- nmem 已有 7 个 space，按项目分 space 是既有模式。
- 旧记忆留在 default，打 `legacy:shopify` 标签不搬家。在 shopify 写一条 `shopify-legacy-index` 记录旧记忆搜索入口。

**为什么不迁移**：
- 「10 条」无复现口径（label 命中 0，关键词命中 36–47 条，口径随过滤词变）
- `memories move` 保留 ID/语义**未验证**
- default 有 14 条未解决矛盾，迁入即把噪声搬进新 space

**回滚（v1 写的回滚是错的）**：
- ❌ `nmem spaces archive shopify` — 缺 `--preview`/`--confirm` 直接报错；且本机 0.10.111 的 `/spaces/grants` 返回 **404**，archive 当前不可用
- ❌ `nmem memories move --to-space default` — 缺记忆 ID 或 `--all-in-space`，原样执行报错
- ✅ **实际回滚 = `nmem memories archive <ID>` 逐条归档 + 删除 space 的本地状态。** 上线前需先验证 archive 通路（见 T-08b）

### 决策 B：图谱 → **只做业务知识图（冻结）+ 运营证据索引（进程内，不落盘）**

否决 v1 的「双图并存」。

| 层 | 载体 | 动作 |
|---|---|---|
| 业务知识图 | `kb/_kg/graph.json`（260/785） | **冻结**：不重建、不改 schema、不动 reader |
| 运营证据索引 | review 进程内 dict，请求时从账本计算 | **不落文件** |

**为什么不落 `ops-graph.json`**（三条硬证据）：
1. `kb/site/deploy/Dockerfile:35` 只 `COPY _kg/graph.json` —— 新图进不了生产容器
2. rsync 会把商品/决策数据带到 KB 发布主机（`deploy_shopify_kb.sh:236`）
3. append-only 账本与 golden dist 冲突：每跑一次 Agent 就要提交一次

**运营侧只有 82 runs / 3 decisions，不值一张图。** 进程内算 `rule_id → {source, quote, hits, rejects, products}`，三条查询足够。

### 决策 C：副本清理 → manifest-first，分三档，**只清 kb + docs + scripts**

| 档 | 数量 | 动作 |
|---|---|---|
| kb/ 内逐字节相同 | 324 | 删除（删前 manifest 记 path/sha256/canonical/size，确认孪生存在） |
| kb/ 内旧版本 | 4 | 移入 `archive/snapshots/kb-duplicates-20261031/` |
| 来源名本身含 `(1)` | 2 | allowlist（精确路径 + sha256），**不改名** |
| docs/ + scripts/ | 4 | 同批清理（git 跟踪，可恢复） |
| **drafts/inbox/ref** | **58** | **本批不动**——用户原始素材，git 不跟踪，不可恢复 |
| 根目录 `DDDD(1).pem` | 1 | 与 `DDDD.pem` 比对后删副本，**单独确认** |

**防护（必须与清理同批）**：`build_rag.py` / `build_site_data.py` 各加 `(1)` 排除。只清不防，副本会重新长出来。

---

## 4. 架构：七层职责

| 层 | 载体 | 唯一职责 | 写入者 | 生命周期 |
|---|---|---|---|---|
| **L0 原始事实** | `~/.shopify-mas/runs.jsonl`、`review_decisions.jsonl`；生产 `/data/*.jsonl` | 每次运行、每个人工决定 | MAS 运行时，只追加 | 永久，不手改 |
| **L1 规范证据** | git：`rules.json`、`agents.json`、`kb/NN-*/**/*.md`、`docs/knowledge/` | 代码、规则、依据 | 人 + 评审 | 版本化 |
| **L2 规则约束** | `requirements()` 运行时从 rules.json 编译，**不落盘** | 生成前约束、服务端预检 | 无（派生） | 随 L1 重建 |
| **L3 运营证据索引** | review 进程内 dict，**不落盘** | rule→来源→历史命中/打回 | 无（从 L0+L1 派生） | 请求时计算 |
| **L4 业务知识图** | `kb/_kg/entities + relations → graph.json` | 站点问答、节点导航 | **冻结**（无生成器） | — |
| **L5 操作记忆** | nmem `shopify` space | 决策、坑、边界、现状、未决 | 会话 Agent，人工批准 | 可 supersede |
| **L6 展示** | `kb/site/kb_data.js` | 人类浏览 | build_site_data | 构建产物 |

### 4.1 关键不变式

- L2/L3 **不落盘**
- L4 不接收运行数据
- **L5 不被任何 MAS 代码 import 或 HTTP 调用**
- L0 是唯一可回答「发生了什么」的层

### 4.2 记忆写入契约（v1 的 `verify_by` 字段不可用，已改）

```
unit_type：decision / learning / context / plan / procedure / fact / preference
首行：repo:<相对路径>#Lx-Ly  或  ledger:<文件名>#L<n>
正文 ≤800 字，写判断 + 失效条件
labels：domain:mas|kb|deploy|rules、class:boundary|trap|state|open|decision、review-by:YYYY-MM-DD
```

- **`verify_by` 字段不存在于 nmem CLI**（`memories add` 无 `--verify-by`，`show` 读不回）→ 改用 label `review-by:YYYY-MM-DD`
- 不写「N 条 / N 个 / vX.Y」；需要时写「以 `<路径>` 为准」
- 变更用 `supersede`，作废用 `deprecate`，删除只用于密钥/PII
- **证据指针只认 `repo:` 与 `ledger:` 两种**，审计只校验这两种

### 4.3 证据索引的三条查询

1. 某条规则打回过哪些商品
2. 某个规则版本下的返工率
3. 单个商品的完整生成/审查链

---

## 5. 阶段计划

总工期 **17–22 个工作日**（单人 + AI 辅助）。

### P0 · 运行事实与写入授权（4–5d）

**目标**：让每条运行/决定/规则有稳定身份。**本阶段不建图、不迁移记忆。**

| 步骤 | 动作 |
|---|---|
| 1 | 记录基线：`git status` 脏树快照 + 静态计数（330/795/260）带 `as_of` 时间戳 |
| 2 | 修 `ledger.py:12` 归因：4 个只读 Agent 的 `run.py` 设 `MAS_AGENT_ID` |
| 3 | `store.append` 写 agent；决策记录补 `attestation` / `reject_reason` / `rule_ids` / `precheck_snapshot` |
| 4 | 运行记录补 `task_id` + `precheck_result` |
| 5 | `rules.json` 84 条补 `id`（`H01..H39` / `S01..S45`）+ `statement` + `source`；生成 `rules.id.lock.json` 快照 |

**验证**（全部改写为实测可用）：
```bash
# 规则身份
jq '[.hard[],.soft[]] | map(select(.id and .statement and .source)) | length' src/mas/review/rules.json   → 84
jq -r '[.hard[].id,.soft[].id] | length == (unique|length)' src/mas/review/rules.json                     → true
# 账本归因（跑一轮 5 个 Agent 后）
jq -r '.agent' ~/.shopify-mas/runs.jsonl | sort -u | wc -l                                              → ≥5
jq -r 'select(.agent!="listing") | .task_id' ~/.shopify-mas/runs.jsonl | head -1                        → 非空
# 旧记录未变
shasum -a 256 ~/.shopify-mas/runs.jsonl | cut -c1-8                                                     → 与基线一致（旧 82 行段）
```

**风险**：
- 生产账本在腾讯云 `/data`，本地改动要下次 MAS 部署才生效 → **P0 验收区分本地/生产，生产字段在部署前显示 `unattributed`**
- `rules.json` 当前在 22 个脏文件里。**必须先 commit 或 stash，否则迁移基线不明**
- 418 条脏树：基线记录 `dirty`，**不要求 clean**

### P1 · 规则知识化与索引止血（7–9d）

**目标**：规则可引用、可举例、可回归；RAG 重建不翻倍。

| 步骤 | 动作 |
|---|---|
| 1 | **规则体检**：逐条核对 84 条 `why` 是否被 2026-10-30 合规复核证伪；65 条 `hits_54=0` 的判定为 keep / fix-regex / retire |
| 2 | 只编译 `keep-hard` + **已验证示例**（每条给 good 不命中 + bad 必命中） |
| 3 | 写 `tests/test_precheck.py` + `tests/test_rule_examples.py` |
| 4 | `build_rag.py` / `build_site_data.py` 加 `(1)` 排除 |
| 5 | 副本清理（决策 C 三档，manifest-first） |
| 6 | `build_rag.py` ROOT 提升到仓库根 + include 白名单（`kb/` `docs/` `src/mas/*.md`）+ 排除（`drafts/` `tmp/` `archive/` `.kiro/` `_sources/`） |
| 7 | 修空 `stage`：按路径前缀推导；根级 5 篇标 `stage: meta` |
| 8 | 退役 `kb_query.py` → `archive/`，**同时更新 `kb/_rag/检索方案_RAG+KG.md:5,12` 的引用** |

**验证**：
```bash
python3 kb/_build/build_rag.py && python3 kb/_build/build_rag.py
shasum -a 256 kb/_rag/chunks.jsonl                    # 两次相同
jq -r 'select(.source_file|test("\\(1\\)")) | .id' kb/_rag/chunks.jsonl | wc -l   → 0
jq -r 'select(.stage=="") | .id' kb/_rag/chunks.jsonl | wc -l                     → 0
find kb -name '*(1)*' -type f | wc -l                                             → 2（GMV，allowlist）
jq -r '.source_file' kb/_rag/chunks.jsonl | grep -c '^docs/'                      → ≥3
python3 -m pytest tests/test_precheck.py tests/test_rule_examples.py              → 全绿
grep -rn 'kb_query' --include='*.md' kb/ | wc -l                                  → 0
```

**风险**：
- 去重与白名单会改变 chunk 数与排序 → **先用改动前索引跑 baseline，top1/MRR 下降超 0.05 就回滚 manifest，不降门槛**
- 删除 324 个文件不可逆（git 只跟踪 2 个）→ manifest-first + 逐项确认 + 删前确认孪生存在
- 规则降级**由人审决定，机器只给建议**，避免把合规判断自动化

### P2 · 产品集成与证据链（4–5d）

| 步骤 | 动作 |
|---|---|
| 1 | 新增只读 MCP 工具 `get_listing_requirements`（暴露已编译规则卡） |
| 2 | `create_draft_product` 响应含 `precheck.rule_ids`；新 run 行含 `precheck_result` |
| 3 | `GET /api/evidence?rule_id=H01` 返回 rule/statement/source/hits/rejects；页面可见 |
| 4 | `GET /api/metrics` 按 agent / rule / context_version 归因 |

**验证**：
```bash
python3 src/mas/listing_mcp/test_contract.py                    # 工具集 = 5，无 update/publish/delete
# attestation 缺失必拒
curl -s -X POST localhost:8099/api/approve -d '{"product_id":"x"}' | jq .status   → 400
ls kb/_kg/ops 2>/dev/null | wc -l                                                 → 0（确认未落盘）
```

**风险**：
- 新增只读工具会被误读为扩大权限 → 工具名、docstring、README 三处写明 read-only，契约测试精确断言工具集
- precheck 跑 payload 而非 Shopify 读回，避免 `Q_GET` 缺 `descriptionHtml`/`vendor`/`tags` 造成误报
- MAS 变更走 `deploy/mas` 流程，**不由 KB 部署脚本发布**

### P3 · 图谱守卫与收尾（2–3d）

| 步骤 | 动作 |
|---|---|
| 1 | `scripts/validate_kg.py`：0 悬挂、孤立仅 `team_ops` allowlist、类型白名单、两次序列化 sha 相同（**不是 build_kg，仓库无此脚本**） |
| 2 | `deploy_shopify_kb.sh` 加 `--dry-run`：临时目录构建，不改工作树；release 保留 3 个 |
| 3 | 归档 `.kiro/plan` → `archive/plans-20260709/` |
| 4 | 移出根目录 `DDDD.pem` / `DDDD(1).pem` |
| 5 | `kb/_kg/README.md` 修正真源表述；`reports/` + `docs/knowledge/` 纳入跟踪 |

**验证**：
```bash
python3 scripts/validate_kg.py --check                          → 0
jq '.entities|length, .relations|length' kb/_kg/graph.json      → 260, 785
scripts/deploy_shopify_kb.sh --dry-run --skip-git-clean-check   → 0，且 git status 前后一致
git ls-files | grep -c '\.pem$'                                 → 0
```

---

## 6. Ticket 清单

**30 个 ticket，17–22 个工作日。P0 限额 5 个。**

### P0（4–5d）

| ID | 标题 | 类型 | Scope | 验收 | 依赖 | 工时 |
|---|---|---|---|---|---|---|
| P0-01 | 基线快照（含脏树记录） | chore | `scripts/kb_baseline.py` → `tmp/audit/baseline-20261031.json` | 记录 330/795/260 + `git status` 快照 + `as_of`；`--check` 退出 0 | — | S |
| P0-02 | 修账本 agent 归因 | fix | `src/mas/core/ledger.py:12`, `src/mas/review/store.py:15`, 4×`run.py` | 跑 5 Agent 后 `jq -r .agent runs.jsonl \| sort -u \| wc -l` ≥5 | P0-01 | M |
| P0-03 | 运行/决策补身份与证据字段 | feat | `src/mas/core/draft.py`, `src/mas/review/store.py` | 新记录含 `task_id`/`precheck_result`/`attestation`/`reject_reason`/`rule_ids` | P0-02 | M |
| P0-04 | rules.json 补 id/statement/source | feat | `src/mas/review/rules.json` | 84/84 有 id 且唯一；84/84 有 statement 和 source | — | M |
| P0-05 | rules 顺序漂移锁 | feat | `scripts/rules_migrate.py`, `rules.id.lock.json` | 改 regex 不改 id 通过；换序报警 | P0-04 | S |

### P1（7–9d）

| ID | 标题 | 类型 | Scope | 验收 | 依赖 | 工时 |
|---|---|---|---|---|---|---|
| P1-01 | 规则体检（84 条逐条判定） | docs | `docs/knowledge/rule-audit-20261031.md` | 84 条各有 keep/fix/retire 判定 + 依据；65 条 `hits_54=0` 全部有结论 | P0-04 | L |
| P1-02 | 规则示例库 | feat | `src/mas/review/rule_examples.json` | keep-hard 每条 ≥1 good（不命中）+ ≥1 bad（命中） | P1-01 | L |
| P1-03 | precheck 回归测试 | test | `tests/test_precheck.py`, `tests/test_rule_examples.py` | 全绿；bad 全命中、good 全不命中 | P1-02 | M |
| P1-04 | build 脚本加 `(1)` 排除 | fix | `kb/_build/build_rag.py:55`, `build_site_data.py:59` | 重跑 chunks = 795（不翻倍） | — | S |
| P1-05 | 副本清理（三档） | cleanup | `archive/snapshots/kb-duplicates-20261031/`, manifest | `find kb -name '*(1)*' -type f \| wc -l` = 2；docs/scripts 无副本；manifest 覆盖 328 条 | P1-04 | M |
| P1-06 | build_rag 扩到 docs/ | feat | `kb/_build/build_rag.py` | `docs/` 来源 ≥3 文档进索引；两次 sha 相同 | P1-04 | M |
| P1-07 | 修空 stage | fix | `kb/_build/build_rag.py`, 根级 5 篇 | 空 stage 块 = 0 | P1-06 | S |
| P1-08 | 退役 kb_query.py | refactor | `kb/_rag/kb_query.py` → `archive/`，`检索方案_RAG+KG.md:5,12` | `grep -rn kb_query --include='*.md' kb/ \| wc -l` = 0 | P1-06 | S |

### P2（4–5d）

| ID | 标题 | 类型 | Scope | 验收 | 依赖 | 工时 |
|---|---|---|---|---|---|---|
| P2-01 | 只读工具 `get_listing_requirements` | feat | `src/mas/listing_mcp/server.py` | 工具集 = 5；docstring 写明 read-only | P1-03 | M |
| P2-02 | create_draft 返回 precheck.rule_ids | feat | `src/mas/core/draft.py` | 响应含 rule_ids；新 run 含 precheck_result | P0-03,P1-03 | M |
| P2-03 | 证据面板 `/api/evidence` | feat | `src/mas/review/app.py`, `index.html` | `?rule_id=H01` 返回 rule/statement/source/hits/rejects 并在页面可见 | P2-02 | M |
| P2-04 | 指标按 agent/rule 归因 | feat | `src/mas/review/status.py` | 5 Agent 返工率各不相同（非同一值） | P0-02 | M |

### P3（2–3d）

| ID | 标题 | 类型 | Scope | 验收 | 依赖 | 工时 |
|---|---|---|---|---|---|---|
| P3-01 | validate_kg.py 守卫 | feat | `scripts/validate_kg.py` | 0 悬挂；孤立仅 team_ops；两次序列化 sha 相同 | — | M |
| P3-02 | deploy dry-run | feat | `scripts/deploy_shopify_kb.sh` | `--dry-run` 退出 0 且 git status 前后一致 | P3-01 | M |
| P3-03 | 归档 .kiro/plan | cleanup | `archive/plans-20260709/` | `.kiro/plan/` 再无 `status: active` | — | S |
| P3-04 | 移出根目录 pem | security | 根目录 | `git ls-files \| grep -c '\.pem$'` = 0 | — | S |
| P3-05 | kb/_kg/README 真源表述 | docs | `kb/_kg/README.md` | 描述与运行时代码消费方向一致 | — | S |
| P3-06 | reports/ 与 docs/knowledge/ 纳入跟踪 | chore | `.gitignore`, `git add` | 不再是 untracked | — | S |

### 记忆空间子任务（P1 内并行，2d）

| ID | 标题 | 验收 | 依赖 | 工时 |
|---|---|---|---|---|
| M-01 | 创建 shopify space | `nmem spaces show shopify \| grep Retrieval` → `strict` | — | S |
| M-02 | 注册 shopify agent | `nmem --json agents list \| jq -r '.agentProfiles[] \| select(.id=="shopify") \| .defaultSpaceId'` → `shopify` | M-01 | S |
| M-03 | 注入 2 条 space rules | `nmem --json rules list --scope space \| jq '[.rules[] \| select(.spaceId=="shopify")] \| length'` → 2 | M-01 | S |
| M-04 | 初始化 Working Memory | `nmem working-memory read --space shopify` 含 `## Focus Areas` 与 `## Briefing` | M-01 | S |
| M-05 | ontology patch（Project/Agent/Rule/Product） | `nmem ontology show --space-id shopify` 出现 4 类 | M-01 | M |
| M-06 | 写 8 条种子（固定 ID，幂等） | 8 条均带 `repo:`/`ledger:` 首行；指定问题各命中 | M-01 | M |
| M-07 | `.claude/settings.local.json` 固化 env | `NMEM_SPACE`/`NMEM_AGENT_ID` 写入；新会话生效（需人工确认） | M-01 | S |
| M-08 | 验证 archive 通道可用性 | `nmem spaces archive --preview shopify` 不再 404 | M-01 | S |

### 8 条种子（v1 是 12 条，其中 3 条证据不合契约已删/改）

| # | 固定 ID | unit_type | 内容 | 首行证据 |
|---|---|---|---|---|
| 1 | `shopify-boundary-listing-draft-only` | decision | DraftProductInput 无 status，create_draft 硬编码 DRAFT | `repo:src/mas/core/models.py#L32-L45` |
| 2 | `shopify-boundary-review-human-three` | decision | 发布必须人去后台，审批台只写决策日志 | `repo:src/mas/review/app.py#L344-L371` |
| 3 | `shopify-decision-nmem-not-critical-path` | decision | nmem 不进 MAS 运行时 | `repo:drafts/analysis/analysis-memory-kg-construction-plan-draft-20261031.md` |
| 4 | `shopify-decision-graph-scope` | decision | 业务图冻结，运营侧用进程内索引 | 同上 |
| 5 | `shopify-trap-ledger-agent-attribution` | learning | ledger.py:12 默认 listing，82 runs 全误归因 | `repo:src/mas/core/ledger.py#L12` |
| 6 | `shopify-trap-build-rag-copies` | learning | build_rag 不排除 (1)，重跑翻倍到 1590 | `repo:kb/_build/build_rag.py#L55` |
| 7 | `shopify-trap-deploy-ssh-key` | learning | deploy 默认 `SSH_KEY=ai_video.pem` 不存在会 die | `repo:scripts/deploy_shopify_kb.sh#L9` |
| 8 | `shopify-trap-rule-why-disproven` | learning | 部分 hard 规则 why 已被证伪，须先体检 | `repo:docs/knowledge/compliance-maternal-listing-claims-review-20261030.md` |

> v1 的种子 #7（`m stats` 命名）、#8（MIME 修复）已删——它们是工具用法，不是项目事实，且已写进 §2 对照表。

---

## 7. 明确不做

| 否决项 | 理由 |
|---|---|
| **`ops-graph.json` 落文件** | `Dockerfile:35` 只 COPY graph.json 进不了生产；rsync 会把商品/决策带到 KB 主机；append-only 与 golden dist 冲突 |
| **重建业务知识图** | **仓库没有 build_kg.py，也没有任何 .py 写 entities.json**（v1 的否决理由引用了不存在的脚本）。现有 260/785 与 graph.json 逐对象相等，无漂移可修 |
| `normative.json` 三视图 + 12 条硬不变量 | append-only 账本 vs 确定性构建哈希无解 |
| `bridge.json` 跨图映射 | 无查询消费者，死代码 |
| `mem_gate`/`mem_audit`/`mem_digest`/`mem_eval` | 治理工件数超过被治理事件（82 runs / 3 decisions）；无 cron、无第二维护者 |
| `Top1 ≥ 0.70` 门禁 | 同机先例不可达；写死门禁只会被放宽或弃用 |
| GraphRAG / Neo4j / Chroma | <1000 节点，JSON+numpy 够用；chromadb 未安装；top1=0.40 不足以支撑 |
| 迁移 default 的记忆 | 「10 条」口径不可复现；`move` 语义未验证；会搬入 14 条未解决矛盾 |
| `search_kb` MCP 工具 | 会把 numpy + graph.json 依赖带进唯一可写 Agent 进程 |
| 一次清理全仓 393 副本 | 会删 drafts/inbox/ref 的用户素材（git 不跟踪，不可恢复） |
| 修 metafields / site 25 个硬编码 key / 1208 个 label | 与记忆/图谱目标无关，扩大风险面 |
| 每跑一次 Agent 就提交 golden dist | 账本 append-only 与 git clean 冲突 |
| 改写全局 `~/.claude/CLAUDE.md` | 用户私有配置；用项目根 CLAUDE.md 声明扩展 |

---

## 8. 验收基线（10 条，全部实测可用）

```bash
# 1. 副本清理
find kb -name '*(1)*' -type f | wc -l                                              → 2
# 2. 索引未翻倍且幂等
python3 kb/_build/build_rag.py && shasum -a 256 kb/_rag/chunks.jsonl               → 与上次相同
# 3. 规则身份
jq '[.hard[],.soft[]] | map(select(.id and .statement and .source)) | length' src/mas/review/rules.json  → 84
# 4. space 隔离（字段名 defaultRetrievalMode，v1 写的 retrieval_mode 不存在）
nmem --json spaces list | jq -r '.spaces[] | select(.id=="shopify") | .defaultRetrievalMode'             → strict
# 5. agent 身份（对象路径 + camelCase）
nmem --json agents list | jq -r '.agentProfiles[] | select(.id=="shopify") | .defaultSpaceId'            → shopify
# 6. context bundle 完整
nmem context --space shopify | grep -cE 'Active Space|Rules|Working Memory'                              → ≥3
# 7. space 规则（rules list 不接受 --space）
nmem --json rules list --scope space | jq '[.rules[] | select(.spaceId=="shopify")] | length'            → 2
# 8. 种子可检索（断言具体 ID，不是 jq length——v1 的 length 恒为 4）
nmem --json memories search "为什么发布要人工" --space shopify -n 3 | jq -r '.memories[].id' | grep -c 'shopify-boundary-review-human-three'  → 1
# 9. space 级本体（无参 show 只看全局）
nmem ontology show --space-id shopify | grep -cE 'Project|Agent|Rule|Product'                            → ≥4
# 10. 账本归因（跑 5 Agent 后）
jq -r '.agent' ~/.shopify-mas/runs.jsonl | sort -u | wc -l                                               → ≥5
```

---

## 9. 与 SOP 的差异

| SOP 要求 | 本项目 | 理由 |
|---|---|---|
| 四维治理（隔离/金字塔/本体/闭环） | 采纳隔离 + 金字塔（简化为 3 类）；本体只做 space 级；闭环**不接入生产链路** | 无团队交互数据、无第二维护者 |
| `.md` → `.markdown` 绕行 | **不采用** | 0.10.111 已修复（实测验证） |
| Top1 ≥ 0.70 | **不作为门禁** | 同机先例不可达 |
| 30+ 条种子 | **8 条** | 先例显示种子冗余；且 v1 的 12 条里有 3 条证据不合格 |
| 四脚本自动化蒸馏 | 手工写 8 条 + 一次性脚本 | 无 cron、无维护者 |
| `verify_by` 字段 | 改用 label `review-by:` | CLI 无此字段 |
| nmem 作唯一真源 | **否决**：git+markdown 为真源 | export experimental、二进制耦合 app |

---

## 10. 待人工确认的 4 项

1. `nmem spaces archive` 通路（本机 404，需验证或升级）
2. `.claude/settings.local.json` 的 env 在新会话是否生效（机制未在本任务实测）
3. `⌘5` 图谱可视化效果（桌面端操作）
4. 根目录 `DDDD(1).pem` 与 `DDDD.pem` 是否逐字节相同（删副本前必须确认）

---

## 11. 勘误表（v1 → v2）

| # | v1 写的 | 实测 | 影响 |
|---|---|---|---|
| 1 | 阶段顺序：记忆优先 | **生产者优先** | 顺序全改 |
| 2 | 双图并存（建 ops-graph.json） | **单图冻结 + 进程内索引** | 决策 B 全改 |
| 3 | `(1)` 副本 348 个 | **330**（324+4+2） | 决策 C 全改 |
| 4 | nmem memories 702 / 943 | **1032→1033 漂移** | 不可固化 |
| 5 | default 待审矛盾 20 | **14**（20 是全 space 总数） | 决策 A 理由 |
| 6 | 清理后 docs 从 132 降到 73 | **59**（73 是被移走数） | P0 验收会误判 |
| 7 | `ledger.py:13` | **:12** | 种子证据路径 |
| 8 | `build_site_data.py:58` | **:59** | T-03 scope |
| 9 | 引用 `build_kg.py` 作为否决对象 | **该脚本不存在** | 否决理由重写 |
| 10 | `.retrieval_mode` | **`.defaultRetrievalMode`** | §8#4 必失败 |
| 11 | `agents list \| .[] \| .default_space` | **`.agentProfiles[] \| .defaultSpaceId`** | §8#5 必失败 |
| 12 | `rules list --space shopify` | **`--scope space`**（不接受 `--space`） | P2 验证必失败 |
| 13 | `spaces list \| grep shopify` | **`spaces show shopify`**（不打印 ID） | T-08 验证必失败 |
| 14 | `jq 'length'` 判命中 | **`.memories[].id` 断言具体 ID** | 门禁恒过 |
| 15 | `ontology show` 无参 | **`--space-id shopify`** | T-12 必失败 |
| 16 | `spaces archive shopify` 可回滚 | **需 `--preview`/`--confirm`，且当前 404** | 回滚路径重写 |
| 17 | `memories move --to-space default` | **需记忆 ID 或 `--all-in-space`** | 同上 |
| 18 | `m search` 非合法 | **`m` 是合法别名** | §2 对照表 |
| 19 | `verify_by` 字段 | **CLI 无此字段** | 改 label |
| 20 | metafields/attestation 由 `findings.md` 记录 | **实际在 `docs/knowledge/compliance-*.md:699-710`** | §7 引用 |
| 21 | 工时 P0 1d+P1 1.5d+P2 1d+P3 1d+P4 2d+P5 0.5d | **两套 P 编号混用** | 统一为 P0–P3 |
| 22 | kb 外 63 个副本 | **62 目录 + 1 根 pem = 63** | 计数澄清 |
| 23 | T-16 退役 kb_query.py | **`检索方案_RAG+KG.md:5,12` 仍引用** | scope 需含该文档 |
