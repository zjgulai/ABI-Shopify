# ABI-Shopify OS v2（Wave 1–11 收官）百倍提效与商业发布验收报告

- **报告日期**：2026-12-30（Wave 11 终验实测执行于 2026-12-31 CST）
- **开发分支**：`feat/v2-4a-refactor`（基于 Wave 10 基线提交 `6e74fdd`；**未触碰 `main`，未执行 `git push`**）
- **核心发布结论（全实测，零虚构）**：
  - **双解释器 5/5 发布门禁全绿**：系统 `python3`（`rc=0`，`74.06s`）与 `.venv-v2` + `--native-browser`（`rc=0`，`117.70s`）均 **5/5 PASS**；全仓 `687` 个跟踪文件 + `19` 个未跟踪新增文件 `100%` 密钥扫描清零（`pem_hits=0`）；
  - **324/324 单脑自动化测试全绿（`308` 既有 + `16` Wave 11，32 个测试文件，0 失败）**；`kb_baseline.py --check` 输出 `OK: 结构基线通过`；`rules_migrate.py --check` 输出 `OK: 84 条 id 与 lock 一致`；`lark_daily_report.py --selftest` 输出 `15/15 绿`；`shadow_preflight.py --offline-dry-run` 输出 `VERDICT: GO`；
  - **PostgreSQL 16.11 11/11 表物理 FORCE RLS + 不可删除轨迹锁**：迁移 `0001`（不可变）+ `0002`（不可变）+ `0003`（`ai_call_traces` + `empirical_knowledge_entries`）双遍幂等 `ON_ERROR_STOP=1` 零错；`11/11` 表全部 `ENABLE + FORCE ROW LEVEL SECURITY`；`DELETE FROM ai_call_traces`（含 0 行与表属主）一律触发 `trg_ai_call_traces_forbid_delete` 抛出 SQLSTATE `55000`；`tnt_momcozy` 与 `tnt_nordic_home` 双品牌物理零串库；
  - **14 模块单脑生态与 46 窄接口 MCP 工具**：1:1 覆盖 14 个 KB 节点与 24 条 Routine，暴露 `46` 个受控工具（`30 READ + 16 PROPOSE`，`0 DIRECT_WRITE`，`0` 黑名单高危工具）；根目录 `marketplace/` 生成 `14` 套品牌中性 Skill（单 Skill 最大 `1,786` tokens `< 4,500`、最大 `2,717` 字符 `< 3,500`，`brand_hits=0`，`secret_hits=0`），`72/72` 黄金用例经独立子进程校验通过；
  - **商业化能力全闭环**：Day-1 零凭据 CSV 冷启动 + 6 大商业盲区确定性算子 + Wave 11 `m90` 受控多模型推理运行时（4 层 Fail-Closed 护栏）与双自演进闭环（`DelayReverifyEngine × ab_stats` 实测蒸馏 + 审批驳回 `HUMAN_OVERRIDE_EVAL` 反回归）；
  - **真实无头 Chromium 验收与 7 容器基线**：`32/32` 4 模式页面渲染 PASS（`overflow=0`, `console_err=0`, `page_err=0`, `sidebar_wrap=0`）、`5/5` 实时交互流 PASS（含双品牌切换零串词 `0/0/0/0`）、`playwright_chromium` 结账 E2E `passed=True` / `total_error=0.0` / `js_error_count=0`（`954.11ms`）；Wave 6 合并树 `5` 镜像 + `7` 容器本地实弹 Burn-In 基线 PASS（`workbench` standalone `305.00 MiB`，`sandbox` 激活真 `ruby_liquid_strict2`）。

> **诚实口径声明**：本报告中全部测试数、门禁耗时、引擎模式、PG16 RLS 校验、Marketplace token/用例数及浏览器 E2E 指标均采自本次 Wave 11 实跑输出；7 容器 Burn-In 实弹指标沿用 Wave 6 基线实测记录（Wave 11 已执行 `docker compose config -q` 校验主栈与 MCP profile 零错，未重新构建 Docker 镜像）；macOS 宿主机系统 Ruby 2.6.10 无真 `:strict2` 拒止，故宿主机如实报告 `python_strict2_fallback`，真 `ruby_liquid_strict2` 运行于生产 `sandbox` 容器（Ruby 3.3.14 + liquid 5.14.1）。不包含任何虚构生产营收或未实测压测数据。

---

## 1. 双解释器五道发布门禁（Gate 1–5）Wave 11 实测结果

| 门禁 | 检验范围 | 系统 `python3` | `.venv-v2 --native-browser` | 核心实测结果 |
| :--- | :--- | :---: | :---: | :--- |
| **Gate 1** | Single-Brain Cleanliness & Static Contracts | **PASS** (`5.90s`) | **PASS** (`4.99s`) | `git diff --check` clean；未跟踪文本 `0` 尾随空格/CRLF；`0001`/`0002` 对 `b27734c` `0 diffs`；`0` 旧路径 + 14 KB 目录（73 md）+ 7 有效软链；`FLASK_IMPORTS=0`；`graphify-out` 3/3 同步（`6,330` 节点 / `17,780` 边 / `0` 悬边 / Loop A/F/M 齐全）；`DS_STORE_LEFT=0`；`next build rc=0`；`packs/` `2` 垂直 + `2` 品牌零泄漏；`marketplace/` `SYNC_OK`（`14` 模块 / `60` 文件 / max `1,786` tokens） |
| **Gate 2** | Single-Brain Unit Suites, PG16 RLS & Baselines | **PASS** (`59.73s`) | **PASS** (`67.66s`) | **324/324** tests PASS（Wave 1–11 共 32 文件双解释器全绿）；`TMP_PG16_EMPTY`；`kb_baseline.py --check` `OK`；`lark_daily_report.py --selftest` `15/15 绿`；30.0% CM3 双品牌动态底线（Momcozy 28% PASS vs NordicAir 32% BREACH）& `m00` 9/19/24 启停计划 PASS |
| **Gate 3** | 100% Tracked-File Secret Scan, Hardening & Anti-Jargon | **PASS** (`1.90s`) | **PASS** (`1.88s`) | `SECRET_SCAN_CLEAN`（`tracked=687`, `untracked=19`, `pem_hits=0`）；`control-plane` / `operators` / `modules` AST `0` `mcp`/`mcp_gateway`/`flask` 导入；`public-portal` `noindex, nofollow` + 离线零外链；5 加固服务 + 5 加固 Dockerfile（`10001:10001`）+ `egress-allowlist.conf` 4 官模型 API 域名；`shadow_preflight --offline-dry-run` `VERDICT: GO`；`apps/` `0` 纯白/渐变/`as any`/工程黑话；22 个前端组件 `brand_hardcode_hits=0`；Nordic 静态门户 `leaks=0` |
| **Gate 4** | Dual-Endpoint 4-Mode & E2E | **PASS** (`3.98s`) | **PASS** (`40.35s`) | `STANDALONE` 与 `LIVE_PROXY` 7/7 路由 HTTP 200；Screen 14 `MAIN` CM3 `29.4%` vs `29.4%`（`0.0pp` 零漂移）；Nordic Screen 14 `floor=32.0%`、`cm3=37.1%`、`leak=0`、跨品牌 `403/403`；`.venv-v2` 实跑 `native_browser_4mode_e2e`：`32/32` 渲染 PASS、`overflow=0`、`console_err=0`、`page_err=0`、`sidebar_wrap=0`、`5/5` 交互流 PASS（双品牌切换 `nordic_leak=0/0/0/0`）、`playwright_chromium` 结账 E2E `passed=True` / `err=0.0` / `js=0`（`954.11ms`） |
| **Gate 5** | Reversible WAL, Migration & CMS Rollback | **PASS** (`2.30s`) | **PASS** (`2.57s`) | PG16 `0001+0002+0003` 双遍幂等迁移 + **`11/11` 表 `FORCE RLS`** + **`DELETE FROM ai_call_traces` SQLSTATE `55000` 实测拒止**；L2 & L3 `ORDER_RISK_TAG` WAL 写入 → 读回 → 补偿回滚哈希 `100%` 匹配、分母守恒 `drift=0`；双品牌 PG16 RLS 隔离（`mc=4`/`na=2` 店铺、混合头 `403/403/403`）；OpenSSL CMS 打包/拒软链 `rc=21`/拒缺标记 `rc=22`/原子回滚 `hash_match=True`；`TMP_CMS_EMPTY=True` & `TMP_PG16_EMPTY=True` |
| **合计** | **5/5 Gates** | **`74.06s` PASS** | **`117.70s` PASS** | **双环境 100% 全绿，零告警、零残留** |

---

## 2. 自动化测试全量分解（324 Tests = 308 既有 + 16 Wave 11）

| 批次 | 测试文件数 | 用例数 | 核心验证范围 |
| :--- | :---: | :---: | :--- |
| Wave 1 (`test_wave1_*`) | 1 | **10** | 4A Monorepo 骨架、Pydantic v2 强类型契约与基础隔离 |
| Wave 2 (`test_wave2_*`) | 3 | **42** | 离线 GraphQL 门禁、黄金算子基线、PG16 9/9 RLS & WAL 账本 |
| Wave 3 (`test_wave3_*`) | 5 | **44** | 目录增长闭环、30 指标诊断、前端规范、飞书审批卡、Liquid & Checkout 沙箱 |
| Wave 4 (`test_wave4_*`) | 5 | **32** | 全生命周期算子、24 例行巡检、多站点控制面、KB SOP 清单、前端合规 |
| Wave 5 (`test_wave5_*`) | 4 | **37** | Lakehouse/Connectors/MCP、Screen 07 CMS 门户、发布门禁与容器、Screen 14 & L3 |
| Wave 6 (`test_wave6_*`) | 4 | **19** | 5 加固 Dockerfile、原生引擎激活、Shadow Preflight、双端零漂移对拍 |
| Wave 7 (`test_wave7_*`) | 1 | **68** | v1 内核完整吸收、单脑化零双脑回归、全量游标分页与合规基线对拍 |
| Wave 8 (`test_wave8_*`) | 2 | **14** | 3-Tier `packs/` 解耦、`momcozy-demo` vs `nordic-home-demo` 零串库、`m00` 智能开站 |
| Wave 9 (`test_wave9_*`) | 2 | **15** | 14 模块契约与 24 Routine 映射、窄接口 MCP 按需挂载、`marketplace/` 14 Skills & 安全安装器 |
| Wave 10 (`test_wave10_*`) | 3 | **27** | Day-1 零凭据 CSV 冷启动、6 大商业盲区算子、8 控制面 API、双模 BFF 与 UI 卫生 |
| **Wave 11 (`test_wave11_*`)** | **2** | **16** | **`test_wave11_ai_runtime_and_evolution.py`（11）：多模型适配器、4 护栏、双自演进闭环；`test_wave11_pg16_0003_and_api.py`（5）：PG16 `0003` 11/11 RLS、`DELETE 55000`、PG16+InMemory 4 路由 & 驳回钩子、46 MCP 工具 & 前端零黑话卫生** |
| **合计** | **32** | **324** | **系统 `python3` 与 `.venv-v2` 双解释器 324/324 PASS，0 失败** |

---

## 3. Wave 1–11 商业化核心能力交付总览

### 3.1 3-Tier 品牌/行业解耦与 `m00` 智能开站（Wave 7–8）

- **单脑单一事实源**：彻底退役历史双脑旧目录（封存于只读标签 `archive/v1-mas-baseline`），`kb/` 14 个数字目录（73 篇 `.md`）、84 条合规规则（39 hard + 45 soft，ID 锁 100% 对齐）与 `graphify-out/` 图谱同步治理。
- **3-Tier Pack 隔离**：平台默认规则 + `packs/verticals/`（`maternal-baby` / `home-appliances`）+ `packs/brands/`（`momcozy-demo` 4 站点 / 28.0% CM3 底线 vs `nordic-home-demo` 2 站点 / 32.0% CM3 底线），所有 22 个工作台组件零品牌硬编码、跨品牌头混合一律返回 `403`。
- **`m00` 智能开站激活**：3 维问卷按阶段动态启停 `9 / 19 / 24` 条 Routine，严格限制 `L3` 白名单仅含 `ORDER_RISK_TAG` 与 `LINK_HYGIENE`。

### 3.2 14 模块生态、46 窄接口 MCP 网关与外部 Agent 分发中心（Wave 9–11）

- **14 模块标准契约（`packages/modules/`）**：`m00`–`m10` 与 `m90`–`m92` 1:1 对应 14 个 KB 节点，完整覆盖 24 条 Routine。
- **46 窄接口 MCP 工具（`packages/mcp-gateway/`）**：`30 READ + 16 PROPOSE`（Wave 11 新增 `m90_run_controlled_copy_draft`、`m90_get_intelligence_trace_summary`、`m92_query_empirical_knowledge`、`m92_export_override_eval_pack`），严禁 `DIRECT_WRITE` 与 8 项高危黑名单工具；支持 `--modules m90,m92` 精选挂载，未启用模块返回 `MODULE_NOT_ENABLED`，FastMCP 注册与调用 100% 对齐。
- **根目录 `marketplace/` 分发中心**：`scripts/v2/build_marketplace.py --check` 输出 `SYNC_OK`（`60` 文件、`14` 套品牌中性 Skill，tokens 区间 `1,484–1,786` 均 `< 4,500`，字符最大 `2,717 < 3,500`，`brand_hits=0`，`secret_hits=0`）；`72/72` 黄金用例经独立 `validate_input.py` 子进程全部通过；`install.sh` 默认 `--dry-run` 零写入且拒绝符号链接逃逸；与 `kb/marketplace/` 及 7 条 `kb/skills/` 软链零冲突共存。

### 3.3 Day-1 零凭据冷启动与 6 大商业盲区确定性算子（Wave 10）

- **Day-1 零凭据 CSV 冷启动**：`connectors/csv_cold_start.py` 支持上传 Shopify 导出脏表格（自动多行订单头金额去重防重复计收），无需 Admin Token 即可串联多算子输出首日利润、泄露与合规诊断，并提供 Day-2 升级接入清单。
- **6 大商业盲区算子**：泄露折扣码检测与停用提案（`m05`）、A/B 实验 1-df 卡方 SRM 分流偏差守护与双比例 Z 检验（`m06`）、防编造 Schema.org AEO 结构化商品实体（`m06`）、达人全口径单元经济与退款佣金回扣（`m07`）、到岸成本暴涨/MOQ 向上取整补货与多箱套装 BOM + 发货前地址纠错（`m01`/`m08`）、防编造拒付抗辩证据包（`m09`）。

### 3.4 `m90` 受控多模型推理运行时与双自演进闭环（Wave 11）

- **多模型受控适配层（`packages/operators/ai_runtime/providers.py`）**：统一 `ModelProviderAdapter` 协议，提供离线确定性 `OfflineDeterministicProvider` 及 `OpenAICompatibleProvider`、`AnthropicProvider`、`GeminiProvider`；默认 `transport=None` 直接抛出 `OfflineNetworkDisabledError`（零外网），出口强制 HTTPS/443、阻断裸 IP 与非白名单域名（`EgressBlockedError`，0 次 transport 调用），`deploy/v2/egress-allowlist.conf` 仅放行 4 个官方推理域名。
- **4 层 Fail-Closed 推理护栏（`ControlledInferenceRuntime`）**：
  1. **预算与 Token 熔断**：单次 `max_tokens` 超限或单店日预算 `$25.00` 超限 → `BLOCKED_BUDGET_CAP`（HTTP `429`），0 次模型调用、`cost_usd=0.000000` 入账；
  2. **证据充分性与纯 M 降级**：缺核验事实 → `HOLD_MISSING_EVIDENCE`（HTTP `422`）；纯 `M` 级推演申请 `L3` → `DOWNGRADED_PURE_M`（自动降级 `L1`、`draft_copy=None`）；
  3. **多语种母语与行业禁词后置质检**：覆盖 `en-US` / `de-DE` / `fr-FR` / `zh-CN` 翻译腔、事实回绑（`MISSING_FACT_BINDING`）与 `VerticalPack` 行业禁词（`maternal-baby` vs `home-appliances`）→ `BLOCKED_NATIVE_QUALITY`（HTTP `422`）并附中文可读修改建议；
  4. **品牌/店铺隔离先例注入**：仅检索同 `tenant_id + store_id + brand_id` 经验与规矩，返回 `cited_empirical_ids`，严防跨品牌记忆串味。
- **PG16 迁移 `0003` 与双自演进闭环**：
  - `migrations/pg16/0003_wave11_ai_traces_and_empirical_kb.sql` 新增 `ai_call_traces`（Table 10）与 `empirical_knowledge_entries`（Table 11），`11/11` 表物理 `FORCE RLS`，`trg_ai_call_traces_forbid_delete` 阻断任意 `DELETE`（SQLSTATE `55000`）同时允许受控 `UPDATE` 人工覆盖状态；
  - **Loop 1（复核 × A/B 实测蒸馏）**：`DelayReverifyEngine` 联动 `ab_stats`——`SIGNIFICANT_WINNER` 结案守恒记功并蒸馏 `E_EMPIRICAL_SOP`（含 `lift_pct` / `p_value` / 溯源提案与变更 ID）；`SRM_DETECTED_INVALID` 触发 `HOLD_SRM_INVALID`（0 记功、0 写入）；`SIGNIFICANT_LOSER_STOP` 或指标变差生成 4 门禁补偿撤回提案并写入 `AVOID_PATTERN`；
  - **Loop 2（人工打回反回归）**：`POST /api/v2/proposals/{proposal_id}/reject` 自动回写 `ai_call_traces` 人工状态并沉淀 `HUMAN_OVERRIDE_EVAL`，支持 `GET /api/v2/intelligence/eval-export` 按品牌导出回归集，下一次起草自动引用新沉淀经验并拦截被打回措辞（实现可验证的“越用越准”闭环）；工作台「安全与规则 → 合规词库与 SOP 流程」挂载零黑话 `EmpiricalLearningPanel`（`AppShell.tsx` 6 项主导航零改动）。

---

## 4. 五大核心引擎原生 vs 降级矩阵与容器基线

| 能力域 | 系统 `python3`（离线默认） | `.venv-v2`（本机原生环境） | 生产容器基线（Wave 6 Burn-In） |
| :--- | :--- | :--- | :--- |
| **订单湖仓（`OrderLakehouse`）** | `stdlib_jsonl_archive` | **`duckdb_parquet`** | **`duckdb_parquet`**（`orchestrator`，`335.19 MiB`） |
| **图像审计（`visual_theme_ops`）** | `stdlib_png` | **`pillow`** | **`pillow`**（`orchestrator`） |
| **PG16 驱动与 RLS** | `psycopg2-binary`（`11/11 FORCE RLS`） | **`psycopg`**（`11/11 FORCE RLS`） | **`psycopg`**（`control-plane`，`366.04 MiB`） |
| **结账 E2E（`checkout_e2e`）** | `local_http_verifier` | **`playwright_chromium`**（`954.11ms`, `err=0.0`, `js=0`） | **`playwright_chromium`**（`sandbox`） |
| **4 模式 UI 验收** | `static_ssr_contract_verifier` | **`playwright_headless`**（`32/32` 渲染 + `5/5` 交互流） | `workbench` standalone **`305.00 MiB`**（`-68.7%`） |
| **Liquid 模板沙箱** | `python_strict2_fallback` | `python_strict2_fallback`（macOS Ruby 2.6.10 限制） | **`ruby_liquid_strict2`**（`sandbox` Ruby 3.3.14 + liquid 5.14.1） |

---

## 5. 推送前检查清单与影子试运行（Shadow Canary）上线步骤

### 5.1 推送前提交历史核对（`feat/v2-4a-refactor` 相对 `main`）

以下为 Wave 1–10 已有提交（Wave 11 原子提交落盘后位于 `HEAD`，**未触碰 `main`，未执行 `git push`**）：

```text
6e74fdd feat(v2-wave10): add 6 commercial blindspot operators, Day-1 CSV cold-start, MCP/marketplace sync & workbench cards
a948546 feat(v2-wave9): add 14-node standard modules, modular narrow MCP gateway, marketplace skills & graphify sync
e789c98 feat(v2-wave8): decouple 3-tier brand/vertical packs, add m00 smart onboarding & dual-brand gates
faabb86 feat(v2-wave7): absorb v1 kernel, purge legacy dual-brain & key refs, refresh graphify & CI gates
b27734c feat(v2-wave6): activate native engines, 4-mode browser E2E, 5 hardened Dockerfiles, and shadow preflight
9eb9fa1 feat(v2-wave5): ship Screen 14 strategy/media, L3 WAL guardrail, lakehouse/WebMCP/MCP gateway, Screen 07 CMS portal, hardened deploy/v2, and 5 release gates
a290909 feat(v2-wave4): deliver full-lifecycle operators, 24 routines, 4-store control plane, and workbench screens 05-17
829dcc4 feat(v2-wave3): distill momcozy 30-metric diagnostics, add liquid/checkout sandboxes and lark waitpoints, and ship Stitch v2 screens 01-04
7b92413 feat(v2-wave2): implement PG16 RLS control-plane WAL, L3 deterministic operators, offline GraphQL gate, and Stitch workbench screens 1-2
48030d2 feat(v2-wave1): initialize 4A monorepo skeleton, PG16 RLS control-plane DDL, and Pydantic v2 contracts
```

### 5.2 人工拍板后推送与影子试运行 Runbook

1. **推送前本地终验**：确认 `git status --short` 为空、`kander check delivery --base 6e74fdd --json` 返回 `pass`、双解释器 `run_release_gates.py` 5/5 PASS、`/tmp/abi_pg16_*` 与 `/tmp/abi_cms_*` 为空。
2. **仓外配置只读影子环境（零密钥入仓）**：将 `deploy/v2/.env.v2.example` 复制到仓外路径 `/opt/abi-shopify/shared/.env.v2`（`chmod 0600`），保持 `SHADOW_READONLY_MODE=true` 与 `ALLOWED_L3_ACTIONS=""`，运行 `python3 scripts/v2/shadow_preflight.py --env-file /opt/abi-shopify/shared/.env.v2` 确认 `VERDICT: GO`。
3. **PG16 备份与迁移**：执行 `pg_dump` 备份（`chmod 0600`）并依次幂等执行 `0001` → `0002` → `0003`，核验 `11/11` 表 `FORCE RLS` 与 `ai_call_traces` `DELETE` 触发器生效；启动主栈与可选 MCP profile：
   ```bash
   docker compose --env-file /opt/abi-shopify/shared/.env.v2 -f deploy/v2/docker-compose.v2.yml up -d
   docker compose --env-file /opt/abi-shopify/shared/.env.v2 -f deploy/v2/docker-compose.v2.yml -f deploy/v2/docker-compose.mcp.yml --profile mcp up -d
   ```
4. **应急回滚**：公共静态简报运行 `bash deploy/v2/publish_public_portal_cms.sh --rollback --target-root <PORTAL_ROOT>`；控制面业务变更调用 `POST /api/v2/ledger/{mutation_id}/rollback` 或工作台「一键撤回」，核验 `hash_verified == true`。
