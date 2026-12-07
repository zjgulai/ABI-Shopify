---
title: Loop B · T6 多源入库 Readiness Dry-run
type: loop_execution_packet
status: dry_run_passed_waiting_real_material
project: shopify
updated: 2026-07-01
loop_id: loop-b-t6-intake-readiness
verification_level: L2-fixture-or-dry-run
boundary: synthetic-fixture-no-provider-call-no-formal-kb-promotion
summary: 使用 synthetic JSONL 样例验证 t6_multisource_intake.py 的离线草稿生成链路;本轮没有新增真实 Source,没有写入正式 KB/RAG/KG/site。
---

# Loop B · T6 多源入库 Readiness Dry-run

## 1. Loop 五组件

| 组件 | 当前定义 |
|---|---|
| 目标 | 验证 T6 多源材料从 JSONL 输入到 Markdown 草稿/index 的本地入库准备链路。 |
| 状态 | `dry_run_passed_waiting_real_material`;真实入库仍等待用户提供字幕、帖子正文、截图文字或评论摘要。 |
| 动作 | 使用 synthetic fixture 运行 `t6_multisource_intake.py`;输出到 `tmp/loop-b-t6-intake-smoke/out`。 |
| 评价 | 生成 1 个草稿 Markdown + 1 个 `_index.md`;frontmatter、边界声明、原始材料、synthetic 标记、章节结构存在。 |
| 记忆/反馈 | 本结果写入 `.kiro/plan/progress.md`;不进入正式 KB、RAG、KG 或站点数据。 |

## 2. 本轮执行

输入:

```text
tmp/loop-b-t6-intake-smoke/sample_sources.jsonl
```

命令:

```bash
python3 kb/tools/t6_multisource_intake.py tmp/loop-b-t6-intake-smoke/sample_sources.jsonl --out tmp/loop-b-t6-intake-smoke/out --index
```

输出:

| 文件 | 用途 |
|---|---|
| `tmp/loop-b-t6-intake-smoke/out/synthetic-shopify-t6-intake-smoke-case-b994b8d7.md` | synthetic 草稿 |
| `tmp/loop-b-t6-intake-smoke/out/_index.md` | synthetic 草稿索引 |

## 3. 验收结果

| 检查项 | 结果 |
|---|---|
| frontmatter | 通过 |
| 边界声明 | 通过,包含未联网抓取、未调用模型、待人审草稿 |
| 原始材料区 | 通过 |
| synthetic 标记 | 通过 |
| 小节结构 | 10 个 `##` 小节 |
| 正式 KB 写入 | 未执行 |
| RAG/KG/site 重建 | 未执行 |
| provider call | 未执行 |
| 外站抓取 | 未执行 |

## 4. 状态迁移

| 结果 | 状态 |
|---|---|
| 本轮 synthetic dry-run | `dry_run_passed_waiting_real_material` |
| 用户提供真实材料后 | 进入 `real_material_intake_pending_review` |
| 人审通过并写入正式节点 | 进入 `formal_kb_update_pending_rebuild` |
| RAG/KG/site 重建和检索验收通过 | 进入 `formal_kb_update_verified_local` |

## 5. 下一轮真实材料入库模板

```json
{
  "title": "",
  "url": "",
  "platform": "youtube|douyin|xiaohongshu|reddit|other",
  "channel": "",
  "published": "",
  "source_type": "transcript|post_list|note|source_note",
  "nodes": ["05-营销与引流", "07-数据与归因", "91-合规与风控"],
  "tools": [],
  "claims": [],
  "transcript": "",
  "content": "",
  "notes": ""
}
```

## 6. Fail-closed 边界

- synthetic fixture 不能进入正式知识库。
- 没有真实正文、字幕、截图文字或评论摘要时,不能新增真实 Source。
- 仅标题或链接只能编目,不能写成内容级事实。
- 外站限制不绕过;provider 不调用;正式入库前必须人审。

