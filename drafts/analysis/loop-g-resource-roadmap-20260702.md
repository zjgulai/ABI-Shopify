---
title: Loop G 资源投入路线图验收报告
date: 2026-07-02
loop_id: loop-g-resource-roadmap
status: resource_roadmap_ready
evidence_level: local_planning
production_side_effect: none
---

# Loop G 资源投入路线图验收报告

## 1. 目标

将 Loop 总控状态面板中的 readiness、等待输入和下一 gate 转换为面向 owner/领导的资源投入路线图,明确需要谁投入什么资源、打开什么业务价值、如何验收以及哪些边界不能越过。

## 2. 状态

| 项 | 状态 |
|---|---|
| 来源 dashboard | `loop_control_dashboard_ready` |
| 资源投入项 | `6` |
| P0 投入项 | `4` |
| P1 投入项 | `2` |
| 当前迁移 | `loop_control_dashboard_ready` -> `resource_roadmap_ready` |

## 3. 动作

- 新增正式执行包:`kb/10-自动化编排/LoopEngineering资源投入路线图.md`。
- 新增本地渲染脚本:`kb/tools/render_loop_resource_roadmap.py`。
- 生成资源路线图样例:
  - `tmp/loop-resource-roadmap/loop_resource_roadmap.md`
  - `tmp/loop-resource-roadmap/loop_resource_roadmap.json`
- 同步站点数据入口:
  - `sopPlaybooks`: `loop-resource-roadmap`
  - `executionReadiness`: `loop-resource-roadmap`
  - `queryPresets`: `下一步要投什么资源?`
  - `commandCenter.snapshots`: `资源投入路线图`
- 更新计划记录:
  - `.kiro/plan/task_plan.md`
  - `.kiro/plan/progress.md`
  - `.kiro/plan/findings.md`

## 4. 评价

| 验收项 | 结果 | 证据 |
|---|---|---|
| 脚本语法 | 通过 | `python3 -m py_compile kb/tools/render_loop_resource_roadmap.py ...` |
| 样例生成 | 通过 | 输出 Markdown 与 JSON 两份路线图 |
| 资源投入项 | 通过 | 6 项 ask,覆盖 P0/P1 |
| P0 重点 | 通过 | DeepSeek Key、测试店只读授权、脱敏经营数据、owner review |
| Owner 覆盖 | 通过 | 业务、页面操作者、Shopify 管理员、工程、运营、数据、内容、增长、UCP owner |
| RAG 重建 | 通过 | `chunks=751`,`docs=131` |
| 站点数据重建 | 通过 | `kb_data.js=1180KB`,`nodes=14`,`chunks=751` |
| JS 语法 | 通过 | `node --check kb/site/kb_data.js` |
| 持久索引 | 通过 | `chunks_loaded=751`,`embedder=lsa`,`store=numpy` |
| 默认检索评测 | 通过 | `pass_rate=1.00`,`top1=0.40`,`MRR=0.55` |
| 定向检索 | 通过 | top results 命中 `LoopEngineering资源投入路线图.md` |
| 站点契约 | 通过 | SOP、readiness、query preset、snapshot 均已挂载资源路线图 |

## 5. 边界

| 字段 | 值 |
|---|---|
| `provider_call` | `false` |
| `shopify_access` | `false` |
| `ad_platform_access` | `false` |
| `ga4_gsc_access` | `false` |
| `wms_3pl_access` | `false` |
| `customer_system_access` | `false` |
| `external_write` | `false` |
| `production_side_effect` | `none` |

## 6. 记忆/反馈

- 当前准备层已经足够支撑一次 owner review;继续本地堆叠的边际价值开始下降。
- 后续价值释放依赖具体资源:Key、测试店授权、脱敏经营数据、真实材料和 owner review。
- 无新增外部输入时,下一步应将路线图压缩成会议包:30 分钟议程、决策表、会后证据台账和下周 loop 指派。

## 7. 下一轮动作

1. 有外部输入:按总控面板路由到 Loop A/B/C/D/E 对应真实 gate。
2. 无外部输入:执行 Loop H,输出 owner review briefing package。
