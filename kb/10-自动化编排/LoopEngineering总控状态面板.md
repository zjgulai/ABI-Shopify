---
title: Loop Engineering 总控状态面板
stage: 10-自动化编排
tags:
  - loop-engineering
  - control-dashboard
  - evidence-gate
  - operating-system
status: loop_control_dashboard_ready
summary: 汇总 Loop A-E 的状态、证据等级、等待输入和下一 gate,把连续执行从“逐轮补丁”升级为可审计的工程调度面板。
---

# Loop Engineering 总控状态面板

> 目标:把当前项目所有 loop 的状态、证据、等待项和下一动作集中成一张可重复生成的本地 dashboard。它解决“多个 loop 都在推进,但哪些能继续、哪些要等输入、哪些只能停在本地验证层”难以快速判断的问题。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| Loop 0 | `local_baseline_complete` | 已完成项目状态快照和总方案 |
| Loop A | `local_preflight_ready_provider_pending` | 待页面手动 DeepSeek Key |
| Loop B | `fixture_intake_ready_real_material_pending` | 待真实素材/帖子/评论/截图文字 |
| Loop C | `local_pass_auth_required` | 待测试店域名和用户现场授权 |
| Loop D | `blocked_auth_packet_ready` | 待测试店只读授权和 agent profile 状态 |
| Loop E | `action_approval_packet_ready` | 待真实/脱敏经营数据和逐条 owner 审批 |
| Loop F | `loop_control_dashboard_ready` | 本面板用于后续路由 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 将 A-E 的准备层、真实 gate、证据等级和下一动作集中为总控面板 |
| 状态 | `loop_control_dashboard_ready` |
| 动作 | 读取 `.kiro/plan/task_plan.md`、`.kiro/plan/progress.md` 和证据文件,输出 Markdown/JSON |
| 评价 | 检查证据文件存在、计划 marker、进度 marker 和外部输入队列 |
| 记忆/反馈 | 后续继续 loop 前先读计划和进度,再用本面板判断下一动作 |

## 3. 渲染命令

```bash
python3 kb/tools/render_loop_status_dashboard.py \
  --plan .kiro/plan/task_plan.md \
  --progress .kiro/plan/progress.md \
  --out-md tmp/loop-control-dashboard/loop_status_dashboard.md \
  --out-json tmp/loop-control-dashboard/loop_status_dashboard.json
```

## 4. 输出字段

| 字段 | 说明 |
|---|---|
| `status` | 总控状态,默认 `loop_control_dashboard_ready` |
| `loop_count` | 纳入面板的 loop 数 |
| `ready_count` | 证据、计划 marker、进度 marker 均齐备的 loop 数 |
| `waiting_external_input_count` | 等待用户或外部系统输入的 loop 数 |
| `loops[].status` | 单个 loop 当前状态 |
| `loops[].evidence_level` | 证据等级 |
| `loops[].waiting_for` | 当前阻塞输入 |
| `loops[].next_gate` | 收到输入后的下一 gate |
| `loops[].evidence_complete` | 证据文件是否存在 |
| `boundary` | 本地面板生成时的外部动作边界 |

## 5. 路由规则

| 输入到位 | 路由到 |
|---|---|
| 页面手动 DeepSeek Key | Loop A provider smoke |
| 字幕、帖子正文、截图文字、评论摘要 | Loop B real material intake |
| development store 域名 + 用户现场 `shopify auth login` | Loop C read-only auth |
| Loop C 只读通过 + agent profile 状态 | Loop D Catalog read-only discovery |
| 真实或脱敏经营数据 | Loop E real/sanitized data intake |
| 无新增外部输入 | Loop G owner-facing roadmap and resource ask |

## 6. 禁止升级

- 本面板只做本地状态汇总,不调用 provider。
- 本面板不登录 Shopify、不读取店铺、不写店铺。
- 本面板不访问广告平台、GA4/GSC、WMS/3PL、客服或 VOC 系统。
- 本面板不得把 local validation、fixture、read-only smoke 写成真实外部系统能力。

## 7. 关联文件

- [Loop Engineering 执行计划草稿](../../drafts/analysis/shopify-loop-engineering-plan-20260701.md)
- [Loop E 动作审批包验收报告](../../drafts/analysis/loop-e-action-approval-packet-20260701.md)
- [渲染脚本](../tools/render_loop_status_dashboard.py)
