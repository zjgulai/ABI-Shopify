---
title: Shopify KB 经营作战台 2.0 P1 执行计划
updated: 2026-07-01
status: active
---

# Shopify KB 网站增量设计执行计划

## 目标

在 PRD2.0 P0 已落地基础上,继续推进 P1:SOP 与内容补齐、增长归因字段、Agent 任务模板、Evidence 筛选和 P1 检索验收。

## 范围

- 新增 `04/08/09` 三篇最小专题 SOP,让节点从内容债进入可下钻覆盖。
- 改造 `kb/_build/build_site_data.py`,接入 P1 SOP、增长复盘指标、Agent 任务模板和新问答预设。
- 改造 `kb/site/index.html`,展示增长复盘指标、Agent 任务模板、Evidence 状态筛选和空内容债提示。
- 更新 `kb/site/README.md`,同步 P1 能力说明。
- 重建 `kb/site/kb_data.js` 与 RAG 索引。
- 本地静态页面和脚本验收。

## 非目标

- 不调用外部 provider。
- 不连接 Shopify 店铺。
- 不写测试店或生产店铺。
- 不修改 `inbox/`、`tmp/` 中的一次性输入和证据。

## 阶段

1. 内容层: 新增 AI 素材生产与授权、订单履约与库存同步、客户会员与 VOC 闭环三篇 SOP。已完成。
2. 数据层: P1 SOP 接入 `sopPlaybooks`,Growth 增加 metrics/cadence,Agent 增加 taskTemplate/handoff。已完成。
3. 页面层: Evidence 状态筛选、增长指标、Agent 模板和内容债空态。已完成。
4. 验收层: 构建、语法检查、检索评估、本地页面检查。已完成。

## 验收标准

- `python3 kb/_build/build_site_data.py` 可重建 `kb/site/kb_data.js`。
- `node --check kb/site/kb_data.js` 和 `node --check` 等价页面 JS 检查通过。
- 新模块可在本地静态预览渲染,浏览器控制台红项为 0。
- 页面能看到 12 个 SOP、Evidence 筛选器、增长复盘指标、Agent 任务模板和 P1 内容债空态。
- RAG 能召回 `AI 素材生产与授权 SOP`、`订单履约与库存同步 SOP`、`客户会员与 VOC 闭环 SOP`。
- 默认 RAG 构建和检索评估保持稳定。

## T7 前置批次

目标:在用户尚未提供 Shopify 测试店前,先把 T7 授权前置、官方口径、本地环境检查和人审文本补齐。

范围:
- 新增 `10-自动化编排/T7测试店授权前置包.md`。
- 新增 `tools/t7_test_store_preflight.py`,只做本地检查。
- 同步 Runbook、经营作战台数据、README、TODO 和交接手册。

非目标:
- 不登录 Shopify。
- 不创建店铺。
- 不读取或写入任何店铺。
- 不调用 provider。
- 不保存或输出任何密钥值。

验收:
- preflight 脚本可运行并清晰输出 `local_pass_auth_required` 或人工动作项。
- RAG/site 可重建。
- T7 前置关键词能被本地检索召回。

## T7 配置中心批次

目标:把 DeepSeek Key、Shopify 测试店域名、T7 preflight、授权文本和本地证据台账统一进网站配置页。

范围:
- 在 `kb/_build/build_site_data.py` 新增 `configurationCenter` 数据契约。
- 在 `kb/site/index.html` 新增 `#config` 配置与授权中心、导航入口、状态卡、命令/审批文本生成和浏览器本地证据台账。
- 更新站点 README、T7 前置包、Runbook 和 TODO。

非目标:
- 不实现 Shopify OAuth callback。
- 不保存 Shopify token/password/private key。
- 不从网站直接读写店铺。
- 不从线上服务器执行本机 preflight。
- 不把本地配置视为真实授权完成。

验收:
- 页面能保存测试店域名到当前浏览器并生成 preflight 命令。
- 页面能生成只读连接和低风险写入审批文本。
- 页面能维护本地 evidence log,且不上传服务器。
- RAG/site 可重建,默认检索评测保持 5/5。
- 桌面和移动端配置页无明显溢出。

## 2026-07-01 Loop Engineering 执行计划

目标:将当前项目未完成事项按 loop engineering 五组件落地为可执行闭环。五组件采用用户指定抽象:目标、状态、动作、评价、记忆/反馈;项目内口径采用《全自动运营蓝图》的“编排层/能力层/数据层”和“选品→营销→转化→履约→复购→再选品”闭环。

当前 Loop 0:
- [x] 补读本地上下文、现有计划、项目总览、T6/T7 Runbook。
- [x] 搜索项目内是否存在 `loop engineering` 专名定义;未发现,采用项目已有经营闭环口径。
- [x] 执行本地状态快照:Markdown/RAG/KG/site 规模、JS check、RAG eval、T7 preflight。
- [x] 生成完整方案草稿:`drafts/analysis/shopify-loop-engineering-plan-20260701.md`。

待执行 Loop:
- [ ] Loop A · T5 provider 问答验收:用户页面手动输入 DeepSeek API Key 后,执行 3-5 个标准问题 smoke;证据等级提升为 provider call,但服务器仍不保存 Key。
  - [x] Loop A local preflight:标准问题集 RAG 召回 + no-key `/api/chat` fail-closed 验证 + 验收包落盘。
  - [ ] Loop A provider smoke:等待用户页面手动输入 Key 后执行真实问答并记录证据。
- [ ] Loop B · T6 多源真实材料入库:等待用户提供字幕、帖子正文、截图文字或评论摘要;走离线草稿、人审、RAG/KG/site 重建。
  - [x] Loop B intake readiness dry-run:用 synthetic fixture 验证 `t6_multisource_intake.py` 输出草稿和 index,只写入 `tmp/`。
  - [ ] Loop B real material intake:等待真实材料后生成待人审草稿。
- [ ] Loop C · T7 Shopify 测试店真实只读与受控写:等待 development store 域名和用户现场 `shopify auth login`;先只读,再 mutation preview,再逐次人审低风险写入。
  - [x] Loop C local readiness:运行 T7 JSON preflight,生成授权前置验收包,状态为 `local_pass_auth_required`。
  - [ ] Loop C read-only auth:等待真实 development store 域名、用户现场 `shopify auth login` 和只读 whoami/基础数据检查。
  - [ ] Loop C controlled write:等待只读通过、mutation preview、逐次人审批准和写后复查。
- [ ] Loop D · UCP/Catalog 接入:依赖 Loop C 通过后再注册/验证 agent profile、Catalog/product search/lookup。
  - [x] Loop D local readiness:核验 UCP/Catalog SOP、代理式商务技术栈、marketplace skill、本地 RAG 召回和人审门禁。
  - [x] Loop D official docs refresh:真实接入前重新联网只读核验 Shopify/UCP/Catalog 官方文档,状态为 `official_docs_refreshed_external_execution_blocked`。
  - [x] Loop D canonical KB sync:将官方刷新后的认证、Catalog、Cart/Checkout、Order 分层口径同步到正式 SOP/Runbook,并重建 RAG/site/持久索引。
  - [x] Loop D Catalog discovery packet:准备只读发现查询矩阵、命令模板、证据台账、状态码和站点/RAG 入口,状态为 `blocked_auth_packet_ready`。
  - [ ] Loop D Catalog read-only discovery:等待 Loop C 测试店只读授权、agent profile/credentials 状态确认和当天 tool schema 复核后,再做 Catalog Search/Lookup/Get Product 只读验证。
  - [ ] Loop D cart/checkout/payment gate:等待只读发现通过和用户单独批准后,再讨论 cart/checkout/payment/AP2。
- [ ] Loop E · 运营 Agent 巡检:依赖真实或脱敏经营数据输入,先定义样本数据契约和巡检任务模板。
  - [x] Loop E synthetic contract readiness:生成 `abi_ops_agent_snapshot_v0.1` 合成经营快照,校验 3 个 SKU 和 11 条任务候选。
  - [x] Loop E real/sanitized data intake packet:定义 `abi_ops_agent_snapshot_v0.2`、CSV 字段映射、本地校验脚本和只读巡检候选输出,状态为 `sanitized_data_packet_ready`。
  - [ ] Loop E real/sanitized data intake:等待真实或脱敏经营数据,字段至少覆盖 SKU、Listing、广告、库存履约、VOC、合规/授权。
  - [x] Loop E read-only patrol report packet:定义巡检报告结构、owner 映射、管理层价值表达和本地渲染脚本,状态为 `readonly_patrol_packet_ready`。
  - [ ] Loop E read-only patrol report:等待真实或脱敏数据通过 intake 后,生成异常、证据和待人审动作清单。
  - [x] Loop E action approval packet:定义逐条审批包 schema、审批文本、风险、回滚、执行后复查字段和本地渲染脚本,状态为 `action_approval_packet_ready`。
  - [ ] Loop E authorized action execution:等待真实数据、owner 人审和逐条授权后,再进入对应系统执行 runbook。
- [x] Loop F · control dashboard:汇总 Loop 0/A/B/C/D/E 的状态、证据等级、等待输入和下一 gate,生成 Markdown/JSON 总控面板,状态为 `loop_control_dashboard_ready`。
- [x] Loop G · owner-facing roadmap and resource ask:在无新增外部输入时,把 loop readiness 转成面向管理层的资源投入路线图、价值路径和授权清单,状态为 `resource_roadmap_ready`。
- [x] Loop H · owner review briefing package:将资源投入路线图压缩成 owner review 会议包,包含 30 分钟议程、决策表、会后证据台账和下周 loop 指派,状态为 `owner_review_briefing_ready`。
- [x] Loop I · stakeholder request message pack:将 owner review 决策表拆成发给业务、Shopify 管理员、运营数据、内容增长、UCP owner 的请求文本和材料清单,状态为 `stakeholder_request_pack_ready`。
- [x] Loop J · stakeholder response intake and routing:为 owner 回复建立本地 intake 模板,将 Key/测试店/数据/材料/UCP 前置状态路由回 Loop A/B/C/D/E,状态为 `response_intake_template_ready`。
- [x] Loop K · stakeholder response fixture routing smoke:在无真实 owner 回复时,用 synthetic reply fixture 验证字段检查、脱敏边界和路由输出,状态为 `fixture_routing_smoke_passed`。
- [x] Loop L · route-specific handoff packet templates:为 Loop A/B/C/D/E 生成收到材料后的本地交接包模板,保持真实执行仍等待 owner 回复和对应 gate,状态为 `route_handoff_templates_ready`。
- [x] Loop M · external input tracker and owner reply ledger:把 A/B/C/D/E 交接模板汇总成 owner 回复等待台账,跟踪材料、证据路径、隐私检查和下一 gate,状态为 `external_input_tracker_ready`。
- [ ] Loop N · external input ledger update smoke:在无真实 owner 回复时,用 synthetic 状态变更验证等待台账的状态迁移、隐私检查和下一 gate 提示。

非目标:
- 不自动调用 provider。
- 不登录 Shopify。
- 不读取或写入任何店铺。
- 不保存或输出任何密钥值。
- 不把 local preflight、RAG eval、production read-only smoke 升级表述为真实授权、真实问答或真实店铺能力。

通用验收:
- 每轮必须记录 `loop_id / 目标 / 当前状态 / 允许动作 / 禁止动作 / 执行证据 / 评价结果 / 状态迁移 / 记忆反馈 / 下一轮动作`。
- 结果写回 `.kiro/plan/progress.md`;需要沉淀为正式项目知识时,再按项目规则更新对应 KB/Runbook/RAG/KG/site。
