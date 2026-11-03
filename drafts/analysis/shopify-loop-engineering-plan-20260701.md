---
title: Shopify ABI Loop Engineering 方案与执行计划
type: execution_plan
status: active_draft
project: shopify
updated: 2026-07-01
verification_level: local_validation_only
boundary: no-provider-call-no-shopify-login-no-store-read-write
summary: 将 loop engineering 五组件(目标、状态、动作、评价、记忆/反馈)落到当前 Shopify ABI 项目的未完成任务:T5 provider 问答验收、T6 多源入库、T7 测试店真实读写、UCP/Catalog 接入与后续运营 Agent 巡检。
---

# Shopify ABI Loop Engineering 方案与执行计划

## 0. 当前结论

仓库内未发现独立的 `loop engineering` 专名定义。本项目可采用的本地口径来自 `kb/10-自动化编排/全自动运营蓝图.md`:以“编排层 / 能力层 / 数据层”为系统结构,以“选品 → 营销 → 转化 → 履约 → 复购 → 再选品”为经营闭环。

本方案按用户指定抽象落地五组件:

| 五组件 | 本项目定义 | 工程约束 |
|---|---|---|
| 目标 | 每轮要推进的业务/工程结果,必须绑定证据等级和停止边界。 | 目标不能写成“上线/完成/可用”这类无证据状态;必须说明是 local、provider、read-only、test-store 还是 authorized live。 |
| 状态 | 当前能力所处阶段、阻塞项、证据层级和下一可行动作。 | 使用 `local_ready`、`requires_user_input`、`blocked_auth`、`manual_review_required`、`needs_external_verification`、`verified` 等状态。 |
| 动作 | 在当前状态允许执行的最小动作。 | 动作按副作用分级:docs/local、provider call、Shopify auth、test-store read、controlled write、production write。缺授权时 fail-closed。 |
| 评价 | 每轮动作后的验收、测试、smoke、台账或人工审批。 | 本地 eval 不能升级成 provider 验收;生产只读 smoke 不能升级成 Shopify 授权;preflight 不能升级成 store access。 |
| 记忆/反馈 | 把结果写回可恢复位置,并进入下一轮状态。 | 写 `.kiro/plan/*`、项目文档、RAG/KG/site 数据或本地证据台账;长期记忆不自动写。 |

## 1. Loop 0: 基线状态快照

已执行,证据等级为 local validation:

| 检查 | 当前结果 |
|---|---|
| Git 状态 | 当前有本轮 `.kiro/plan/*` 修改和既有 `drafts/analysis/`、`inbox/`、`tmp/` 未跟踪;未改业务代码 |
| 内容规模 | Markdown 128 篇;RAG chunks 688;KG 260 entities / 785 relations |
| 站点数据 | `kb/site/kb_data.js` 1,099,379 bytes |
| JS 检查 | `node --check kb/site/kb_data.js` 通过 |
| 检索评测 | `eval_retrieval.py --min-pass-rate 1.0` 通过,5/5,pass_rate=1.00,top1=0.60,MRR=0.68 |
| T7 preflight | `local_pass_auth_required`;无网络调用、无 Shopify 登录、无店铺读写、无密钥值输出 |

Loop 0 结论:本地工程底座稳定;下一轮不能直接跳到 Shopify 真实读写,必须先进入 provider 问答或测试店授权的受控 loop。

## 2. 当前未完成任务的五组件约束

### Loop A: T5 Provider 问答验收

| 组件 | 约束 |
|---|---|
| 目标 | 证明线上/本地 DeepSeek RAG 问答在用户页面手动 Key 场景下可回答、可引用、可失败回退。 |
| 状态 | `requires_user_input`;服务器默认 `server_key_set=false`;当前仅有本地 RAG 评测和线上只读 smoke。 |
| 动作 | 用户在页面手动输入 DeepSeek API Key;发起 3-5 个标准问题;记录答案、引用、错误返回和边界。 |
| 评价 | provider call evidence;答案必须引用 KB 片段;失败时不能泄露 Key;`server_key_set=false` 保持。 |
| 记忆/反馈 | 写入 `.kiro/plan/progress.md` 和可选 `docs/deployment/*` provider 验收记录;不记录 Key 值。 |

允许下一步:用户现场输入 Key 后执行问答 smoke。  
禁止跳跃:把本地 RAG 5/5 说成真实 provider 已验收。

### Loop B: T6 多源真实材料入库

| 组件 | 约束 |
|---|---|
| 目标 | 将新字幕、帖子正文、截图文字或 browser-harness 可读转写转成可检索、可溯源、可人审的 KB 增量。 |
| 状态 | `in_progress`;工具和 SOP 已落地;下一真实案例依赖用户提供材料或授权浏览证据。 |
| 动作 | `t6_multisource_intake.py` 生成草稿 -> 人审 8 段结构 -> 写入节点/专题 -> 更新 RAG/KG/site。 |
| 评价 | 新源有 source、evidence grade、节点映射、夸大风险;RAG eval 通过;必要时 KG 0 dangling。 |
| 记忆/反馈 | 写 `.kiro/plan/progress.md`、`_meta/信息源清单.md`、相关节点文档、RAG/KG/site 重建记录。 |

允许下一步:等真实材料后走离线草稿和人审入库。  
禁止跳跃:仅凭标题生成内容级事实;绕过平台限制抓取。

### Loop C: T7 Shopify 测试店真实只读与受控写

| 组件 | 约束 |
|---|---|
| 目标 | 在 development store/test store 中完成一次“只读连接 -> mutation preview -> 明确人审 -> 低风险写入 -> 写后复查/回滚”的闭环。 |
| 状态 | `blocked_auth_preflight_ready`;本地 preflight 通过;真实授权、读店铺、写测试商品仍未发生。 |
| 动作 | 用户创建/提供测试店 -> 本地 preflight -> 用户现场 `shopify auth login` -> `whoami` -> 只读读 products/themes -> 生成 mutation preview -> 用户批准 -> 执行低风险写入。 |
| 评价 | 目标店为测试店;无生产店写入;有审批台账、pre/post read、mutation result、rollback/保留决定。 |
| 记忆/反馈 | 证据放 `tmp/t7_controlled_write/` 或浏览器本地台账;摘要写 `.kiro/plan/progress.md` 和 T7 Runbook;不保存 token 或完整认证响应。 |

允许下一步:用户明确提供测试店域名并现场授权后,执行只读 loop。  
禁止跳跃:从配置中心本地状态直接声明 Shopify 已授权;无 preview/审批就写入。

### Loop D: UCP/Catalog 接入

| 组件 | 约束 |
|---|---|
| 目标 | 在 T7 测试店链路通过后,验证 agent profile、Catalog/product search/lookup 和 AI 渠道发现路径。 |
| 状态 | `blocked_by_t7`;当前只有 SOP 和规划,没有真实 agent profile 验收。 |
| 动作 | 注册或配置 agent profile -> 公共 MCP/Catalog 端点只读验证 -> cart/checkout 测试链路 -> 人审支付/mandate 边界。 |
| 评价 | 只读发现和测试链路有证据;资金、支付、订单管理必须单独审批。 |
| 记忆/反馈 | 回写 `UCP接入SOP.md`、Runbook 和 `.kiro/plan/progress.md`;可更新能力地图。 |

允许下一步:仅在 T7 只读/受控写通过后排期。  
禁止跳跃:把 UCP SOP 当成商品已进入 AI 渠道。

### Loop E: 运营 Agent 巡检与编排化

| 组件 | 约束 |
|---|---|
| 目标 | 将 Listing、广告诊断、站外增长、履约库存、VOC 等 SOP 变成可重复巡检任务。 |
| 状态 | `planned`;已有 SOP/Agent workflow,但缺真实 Shopify/广告/库存/客服数据源。 |
| 动作 | 先用脱敏样本或测试数据定义巡检输入 -> 输出行动项 -> 人审预算/库存/客服/生产动作 -> 复盘。 |
| 评价 | 每个 Agent 输出证据、时间窗、风险、人审项;禁止自动投放、退款、改库存或生产写入。 |
| 记忆/反馈 | 任务结果进入周/月复盘、SOP 修订、RAG/KG 增量和经营作战台状态。 |

允许下一步:设计样本数据契约和巡检任务模板。  
禁止跳跃:无真实/样本数据时宣称经营 Agent 已闭环。

## 3. 执行顺序

1. **Loop A provider 问答验收**:成本最低,能把当前“站点可访问 + RAG 本地评测”提升到真实 provider call 证据。
2. **Loop C T7 只读授权**:需要用户测试店和现场授权;先只读,再低风险写入。
3. **Loop B T6 新材料入库**:等待真实材料,可与 Loop A/C 并行。
4. **Loop D UCP/Catalog**:依赖 Loop C。
5. **Loop E 运营 Agent 巡检**:依赖真实或脱敏经营数据输入。

## 4. 每轮通用执行模板

每一轮 loop 都按以下模板记录:

```text
loop_id:
目标:
当前状态:
允许动作:
禁止动作:
执行证据:
评价结果:
状态迁移:
记忆/反馈写入:
下一轮最小动作:
```

## 5. 当前可立即执行的下一步

在不触发外部副作用的前提下,当前已完成 Loop 0。下一步需要用户选择:

1. **T5 provider 问答验收**:用户在页面手动输入 DeepSeek API Key,执行 3-5 个问题 smoke。
2. **T7 测试店只读授权**:用户提供 development store 域名并现场执行 `shopify auth login`。
3. **T6 新材料入库**:用户提供字幕、帖子正文、截图文字或评论摘要。

若没有上述用户输入,工程上只能继续完善 docs/local plan,不能推进到 provider/store/live side-effect 层。
