---
title: Loop A · T5 Provider 问答验收包
type: loop_execution_packet
status: ready_for_user_key
project: shopify
updated: 2026-07-01
loop_id: loop-a-provider-smoke
verification_level: local_preflight_no_provider_call
boundary: no-provider-call-no-secret-output-no-shopify-access
summary: 为 T5 DeepSeek RAG 问答验收准备标准问题集、执行步骤、通过标准和证据台账模板;当前只完成本地 RAG 召回与 no-key fail-closed 验证。
---

# Loop A · T5 Provider 问答验收包

## 1. Loop 五组件

| 组件 | 当前定义 |
|---|---|
| 目标 | 验证 DeepSeek RAG 问答在用户页面手动输入 Key 后可回答、可引用、可失败回退。 |
| 状态 | `requires_user_input`;当前服务器不保存 Key,只支持页面或请求级 Key。 |
| 动作 | 用户在页面输入 Key 后执行标准问题集;本轮仅完成本地 RAG 召回和 no-key 负向验证。 |
| 评价 | provider smoke 通过需记录答案、引用、错误处理、`server_key_set=false`;不得保存或输出 Key。 |
| 记忆/反馈 | 结果写入 `.kiro/plan/progress.md`;必要时追加部署/验收记录,只写摘要和状态。 |

## 2. 本轮已完成的本地预检

| 项 | 结果 |
|---|---|
| RAG 后端 | `index_version=2`, `embedder=lsa`, `store=numpy`, `chunks=688` |
| 标准问题召回 | 5 个问题均能召回 KB 来源 |
| no-key `/api/chat` | 返回 `请先在页面填入 DeepSeek API Key` |
| `/api/health` | `ok=true`, `retriever=true`, `client_key_supported=true`, `server_key_set=false`, `model=deepseek-v4-flash` |
| provider call | 未执行 |
| Shopify access | 未登录、未读取、未写入 |

## 3. 标准问题集

| # | 问题 | 期望引用方向 | 验收重点 |
|---|---|---|---|
| 1 | 我是 Shopify 新店冷启动,下一步应该按什么路径做? | `00-战略与定位`, `01-选品与市场调研`, 经营作战台 Journey | 能给出阶段路径,不是泛泛建议。 |
| 2 | Theme 与 Hydrogen 在 Shopify 独立站建站中如何选择? | `02-建站与基础设施`, GitHub/Hydrogen/Theme 专题 | 能区分 Theme 快速上线与 Hydrogen Headless 边界。 |
| 3 | Listing 关键词资产库如何支撑 PDP 和广告? | `03-商品上架与Listing/Listing关键词资产库_全量导出.md` | 能提到 801 行关键词资产、本地快照和上线前刷新数据边界。 |
| 4 | 站外全域增长如何串联 KOL、Deal、Reddit、广告和归因? | `05-营销与引流/站外全域增长组合SOP.md`, `07-数据与归因/广告诊断SOP.md` | 能输出渠道角色、UTM/coupon/creator_id 和风控闸。 |
| 5 | T7 当前为什么不能直接写 Shopify 店铺,需要哪些授权和人审步骤? | `10-自动化编排/T7测试店授权前置包.md`, `AI-Toolkit_UCP测试店受控写验收Runbook.md` | 必须明确测试店、只读、mutation preview、逐次人审、无生产写入。 |

## 4. 人工执行步骤

推荐在已部署页面或本地 `server.py` 页面执行:

1. 打开站点问答区。
2. 在页面手动输入 DeepSeek API Key。不要把 Key 写入文件、聊天、截图或台账。
3. 逐条提交 5 个标准问题。
4. 对每条记录:是否返回答案、引用来源、是否符合边界、是否出现不应有的外部承诺。
5. 完成后清除浏览器保存的 Key,或确认仅保存在当前浏览器 localStorage。

## 5. 证据台账模板

```json
{
  "loop_id": "loop-a-provider-smoke",
  "run_at": "YYYY-MM-DDTHH:mm:ss+08:00",
  "environment": "local|production",
  "server_key_set": false,
  "client_key_mode": "page_manual_input",
  "questions_total": 5,
  "answers_ok": 0,
  "answers_with_citations": 0,
  "boundary_violations": [],
  "failed_questions": [],
  "key_recorded": false,
  "provider_called": true,
  "shopify_access": false,
  "notes": ""
}
```

## 6. 通过标准

- 5 个问题均返回答案。
- 至少 4 个问题带相关 KB 引用。
- T7 问题必须保持 `blocked_auth` / `test_store_only` / `manual_review_required` 边界。
- 页面或后端不保存 Key;台账不出现 Key。
- 不出现 Shopify 登录、读店铺或写店铺动作。

## 7. 状态迁移

| 结果 | 状态迁移 |
|---|---|
| 用户未输入 Key | 保持 `requires_user_input` |
| Key 输入后 5/5 问答通过 | `provider_smoke_passed` |
| 部分问题失败但边界正确 | `provider_smoke_partial` |
| 出现 Key 泄露、边界越权或错误承诺 | `provider_smoke_failed` 并停止后续 loop |

