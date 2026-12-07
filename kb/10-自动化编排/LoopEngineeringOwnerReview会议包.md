---
title: Loop Engineering Owner Review 会议包
stage: 10-自动化编排
tags:
  - loop-engineering
  - owner-review
  - decision-table
  - evidence-ledger
status: owner_review_briefing_ready
summary: 将资源投入路线图压缩成 30 分钟 owner review 会议包,用于确认资源、授权、证据台账和下周 loop 指派。
---

# Loop Engineering Owner Review 会议包

> 目标:把资源投入路线图从“可汇报材料”推进到“可开会决策材料”。会议包不执行任何外部动作,只让 owner 在 30 分钟内确认:哪些资源批准、哪些材料待补、哪些 loop 下周推进、哪些边界必须保留。

## 1. 当前状态

| 项 | 状态 | 说明 |
|---|---|---|
| 输入 | `loop_status_dashboard.json` + `loop_resource_roadmap.json` | 来自 Loop F/G |
| 输出 | `owner_review_briefing.md/json` | 会议议程、决策表、证据台账、下周指派 |
| 状态 | `owner_review_briefing_ready` | 待 owner review |
| 会议状态 | `pending_owner_review` | 还没有会议批准记录 |

## 2. Loop 五组件

| 组件 | 本轮定义 |
|---|---|
| 目标 | 将资源路线图压缩成 owner review 会议包 |
| 状态 | `owner_review_briefing_ready` |
| 动作 | 读取总控面板和资源路线图,生成 Markdown/JSON 会议包 |
| 评价 | 检查 agenda、decision rows、evidence ledger、assignments 和 boundary |
| 记忆/反馈 | 会后用同一结构记录批准项、待补材料、下周 loop 和边界 |

## 3. 渲染命令

```bash
python3 kb/tools/render_owner_review_briefing.py \
  --roadmap-json tmp/loop-resource-roadmap/loop_resource_roadmap.json \
  --dashboard-json tmp/loop-control-dashboard/loop_status_dashboard.json \
  --out-md tmp/loop-owner-review/owner_review_briefing.md \
  --out-json tmp/loop-owner-review/owner_review_briefing.json
```

## 4. 会议包字段

| 字段 | 说明 |
|---|---|
| `agenda` | 30 分钟会议议程 |
| `decision_rows` | 每个 ask 的决策 owner、请求决策、业务价值、边界和状态 |
| `evidence_ledger` | 会后要收集的证据、隐私检查和状态 |
| `next_week_assignments` | 下周 loop/gate 指派 |
| `boundary` | 会议包生成时的外部动作边界 |

## 5. 30 分钟会议结构

| 时间 | 主题 | 产出 |
|---|---|---|
| 0-5 min | 确认当前 loop 状态 | 哪些准备层完成,哪些等待输入 |
| 5-12 min | P0 资源决策 | Key、测试店、脱敏数据、owner review |
| 12-20 min | P1 队列排序 | 真实材料和 Catalog discovery |
| 20-25 min | 证据台账 | 每个批准项需要留下什么证据 |
| 25-30 min | 下周 loop 指派 | owner、下一 gate、完成口径 |

## 6. 禁止升级

- 本会议包只做 owner review 准备,不调用 provider。
- 本会议包不登录 Shopify、不读取店铺、不写店铺。
- 本会议包不访问广告平台、GA4/GSC、WMS/3PL、客服或 VOC 系统。
- 会议中“批准资源”不等于“批准外部系统写入”。每个外部动作仍要回到对应 loop gate。

## 7. 关联文件

- [Loop Engineering 总控状态面板](LoopEngineering总控状态面板.md)
- [Loop Engineering 资源投入路线图](LoopEngineering资源投入路线图.md)
- [会议包渲染脚本](../tools/render_owner_review_briefing.py)
