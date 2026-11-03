---
title: Shopify KB 网站增量设计发现记录
updated: 2026-07-01
---

# 发现记录

## 当前站点结构

- `kb/site/index.html` 已有总架构、全景图、AI 开店 10 步、全流程节点、AI 能力地图、知识库检索、DeepSeek RAG 问答、路线图。
- `kb/_build/build_site_data.py` 当前只输出 `nodes/toolsel/steps/caps/roadmap/nextplan/chunks/stats`。
- 页面上的新增来源主要藏在节点 modal 和搜索结果里,尚未形成独立决策界面。

## 高价值内容

- GitHub P0 官方仓库结构可转成工程仓库地图: Theme、Hydrogen、App Template、UI Extension、MCP/CLI。
- platform-operations-wiki 可转成增长作战室: SEO、Meta、Reddit GEO、YouTube/PR、KOL、Affiliate、Deal。
- AI 工作流可转成 Agent 工作流库: 市场洞察、素材、红人联盟、SEO/GEO、广告诊断、经营复盘。
- 风控资料可转成红线闸: Admin API、店铺写入、Checkout、社区发帖、UGC 授权、广告预算、折扣佣金。

## 当前约束

- 本轮只做本地页面与数据生成,不做外部 provider 调用。
- `inbox/`、`tmp/` 是本地输入/一次性证据目录,保持未跟踪。

## 2026-07-01 Loop Engineering 方案发现

- 本轮未发现当前仓库内有新的 `AGENTS.md` 或 `.codex/context-pack.md`;继续采用用户本轮全局规则、`.kiro/plan/*` 和项目现有 PRD/TODO 作为当前计划上下文。
- 现有计划面显示 P1/P0 站点、SOP、经营作战台、T7 配置中心等本地工作已完成;未完成项集中在 `T5 provider 问答验收`、`T6 真实新材料持续入库`、`T7 Shopify 测试店真实授权/只读/受控写`、`UCP/Catalog 后续接入`。
- 证据等级分层:本地 RAG/KG/site 构建和检索评测属于 local validation;线上 `/api/health`/`/api/deploy-status` 历史记录属于 production read-only smoke;DeepSeek 页面填 Key 后问答才是 provider call;Shopify 读写必须等测试店授权和逐次人审,当前不能升级为 live store capability。
- 本轮 loop engineering 采用用户指定五组件抽象:目标、状态、动作、评价、记忆/反馈。该抽象需要落到每个未完成任务,形成 fail-closed 的工程闭环,而不是只写概念说明。
- 精确检索未发现仓库内已有 `loop engineering` 专名定义;可复用的项目内口径是 `10-自动化编排/全自动运营蓝图.md` 的“编排层/能力层/数据层”和“选品→营销→转化→履约→复购→再选品”闭环。
- `T7授权作战台PRD与执行TODO.md` 已经具备局部 loop 结构:状态卡、授权阶段、命令与审批、前置清单、操作剧本、证据台账;因此 T7 可作为第一个工程 loop 的执行焦点。
- `T6多源深挖执行队列.md` 已经具备输入格式、执行命令、入库重建、优先队列、验收标准和红线;适合落为资料入库 loop,但其下一动作受限于用户提供真实正文/字幕/截图文字或 browser-harness 可读转写。

## 2026-07-01 Loop A Provider 问答验收门禁

- 用户已同意开始下一个 loop;按 `drafts/analysis/shopify-loop-engineering-plan-20260701.md` 的执行顺序,下一个 loop 是 Loop A / T5 provider 问答验收。
- 当前缺少用户页面手动输入的 DeepSeek API Key,因此证据门禁允许执行:标准问题集设计、RAG 检索候选源验证、`/api/chat` no-key fail-closed 验证、验收模板落盘。不允许执行真实 provider call,也不能把本地 RAG 命中升级为真实问答验收。
- Loop A 的状态迁移规则:只有用户在页面或本地请求中提供 Key 并完成 3-5 个问题 smoke 后,状态才能从 `requires_user_input` 迁移为 `provider_smoke_passed` 或 `provider_smoke_failed`。
- Loop A 标准问题集本地 RAG 召回已检查:新店冷启动、Theme/Hydrogen、Listing 关键词资产、站外增长、T7 授权边界均能召回对应 KB 来源。T7 问题 top1 命中 `site/部署SOP.md`,但 top2/top3 命中 T7 前置包;后续真实 provider smoke 应检查答案是否优先表达 T7 授权边界。
- no-key `/api/chat` 负向验证首轮使用系统 Python 导入 `server.py` 时缺少 Flask;这是本地执行环境缺依赖,需改用项目已有 venv 或安装 `kb/site/requirements.txt` 后复测,不能将其归类为产品逻辑失败。

## 2026-07-01 Loop B T6 Intake Readiness 门禁

- Loop A 的真实 provider smoke 仍缺页面手动 Key,因此下一个可安全执行的工程 loop 是 Loop B 的本地 readiness/dry-run。
- Loop B 本轮允许动作:读取 T6 队列和 intake 工具、用 synthetic JSONL 样例输出到 `tmp/loop-b-t6-intake-smoke/`,检查生成 Markdown/frontmatter/index。证据等级为 `L2-fixture-or-dry-run`。
- Loop B 本轮禁止动作:不把 synthetic 样例提升到 `kb/` 正式节点,不更新 RAG/KG/site 数据,不调用 provider,不抓取外站,不声称新增真实 Source。

## 2026-07-01 Loop C T7 Readiness 门禁

- Loop C 的真实目标是测试店“只读连接 -> mutation preview -> 人审批准 -> 低风险写入 -> 写后复查/回滚”。但当前缺少真实 development store 和用户现场 `shopify auth login`,因此本轮只能执行本地 readiness。
- 本轮允许动作:运行 `kb/tools/t7_test_store_preflight.py --json`,检查本机 Node/npm/npx/Git/Python、项目 T7 资产、目标域名格式、敏感环境变量名 set/unset 状态,并生成授权前置验收包。
- 本轮禁止动作:不执行 `shopify auth login`,不调用 Dev MCP/Admin API,不访问 Shopify 网络端点,不读取或写入测试店/生产店,不记录 token/password/private key/API key 值。
- 本轮 preflight 结果为 `local_pass_auth_required`;这只能证明本地进入授权前置准备完成,不能证明测试店存在、CLI 已登录、scope 已授权或店铺可读写。
- Loop C 状态迁移规则:只有用户提供真实 development store 并现场授权后,才能从 `local_pass_auth_required` 迁移到 `test_store_readonly_authorized`;只有只读通过、preview 明确、用户逐次批准后,才能进入受控写入。

## 2026-07-01 Loop D UCP/Catalog Readiness 门禁

- Loop D 的真实目标是 agent profile、Catalog Search/Lookup、Cart、Identity、Checkout、Order Management 和支付授权链路;但它依赖 Loop C 的测试店只读授权,当前不能直接执行外部 UCP/Catalog 操作。
- 本轮允许动作:读取 UCP/Catalog 本地 SOP、代理式商务技术栈、marketplace skill;执行本地 RAG 检索;拆出 official docs refresh、Catalog read-only discovery、cart/checkout/payment gate 三段门禁。
- 本轮禁止动作:不注册 agent profile,不调用公共 MCP/Catalog 端点,不执行 Storefront/Catalog Search/Lookup 真实请求,不创建购物车/结账/订单,不触发 payment mandate 或身份链接。
- 本轮 local readiness 只能证明项目已有 UCP/Catalog 知识入口、skill 入口和检索召回;不能证明商品已进入 AI 渠道、agent profile 已注册、Catalog endpoint 可用或 checkout/payment 链路通过。
- Loop D 状态迁移规则:真实接入前必须先完成官方文档刷新和 Loop C 只读授权;涉及 cart/checkout/payment/AP2 时必须单独审批资金、身份、订单管理边界。

## 2026-07-01 Loop E 运营 Agent 巡检 Readiness 门禁

- Loop E 的真实目标是让经营复盘 Agent 基于订单、库存、渠道、客服、广告、内容和 VOC 生成异常预警与行动项;但当前没有真实或脱敏经营数据,因此本轮只能执行 synthetic contract readiness。
- 本轮允许动作:读取自动运营蓝图、AI 工作流、广告诊断、履约库存、客户 VOC SOP;定义 `abi_ops_agent_snapshot_v0.1` 样本数据契约;用合成 SKU 验证任务候选生成路径。
- 本轮禁止动作:不读取真实客户/订单/广告/库存/VOC 数据,不连接 Shopify、广告平台、GA4/GSC、WMS/3PL、客服系统,不调用 provider,不执行预算/库存/页面/客服/履约/站外发布写操作。
- 本轮证据等级为 `LO-S-synthetic`;它只能证明数据契约和规则路径可运行,不能证明真实 SKU 存在经营异常,也不能作为预算调整、库存同步、页面改版或客服动作依据。
- Loop E 状态迁移规则:只有用户提供真实或脱敏经营快照后,才能进入 `sanitized_data_ready`;只有只读巡检报告和逐条人审包完成后,才允许讨论外部动作。

## 2026-07-01 Loop D Official Docs Refresh 门禁

- Loop D 官方文档刷新本轮只允许公开网页只读核验,证据等级为 `L1-public-readonly`;它不能升级为 agent profile 已注册、Catalog endpoint 可用、AI 渠道已发现商品或 checkout/payment/order 链路通过。
- Shopify 官方文档当前将 UCP/Catalog、Cart、Checkout、Order 和 AI Toolkit 组织为完整 agentic commerce 路径;但完整路径必须拆成 Catalog discovery、Cart、Checkout、Order monitoring 和 payment/AP2 等独立门禁。
- 认证口径需要强化:Catalog 文档存在 agent profile/no API key 口径,但完整教程也涉及 Dev Dashboard、API credentials、client credentials、runtime bearer token;不能泛化为所有 UCP 操作都无需凭据。
- 本轮禁止动作:不进入 Dev Dashboard,不创建/读取/输出 API credentials、client secret 或 bearer token,不调用 Global/Storefront Catalog MCP、Cart MCP、Checkout MCP、Order MCP,不创建 cart/checkout/payment/order lookup。
- 下一步可安全执行 docs-only/KB 同步,把认证、Catalog、Cart/Checkout、Order 分层口径写回正式 SOP/Runbook;真实 discovery 仍需 Loop C 测试店只读授权或用户明确给出只读 Catalog 验证范围。

## 2026-07-01 Loop D Canonical KB Sync 门禁

- 正式 KB/Runbook/skill 已将 UCP/Catalog 从单条全流程接入口径改为五段门禁:Catalog discovery、Cart、Checkout、Order、Payment/AP2。
- 本轮证据等级为 `local_validation`;公开文档刷新和本地重建可以证明知识资产已同步,但仍不能证明外部 endpoint、agent profile、cart、checkout、payment 或 order 能力已运行。
- `build_rag.py` 与 `build_site_data.py` 会更新 chunks/site data,但持久检索索引需要单独执行 `python3 kb/_rag/kb_index/cli.py build`;否则 search 可能仍命中旧文本。后续正式 KB 同步都要把 persistent index build/status 纳入验收。
- 下一步进入真实 Catalog read-only discovery 前,仍需 Loop C 测试店只读授权或用户明确给出只读 Catalog 验证范围;credentials/token 不进入仓库、报告、截图或聊天正文。

## 2026-07-01 Loop D Catalog Discovery Packet 门禁

- `Catalog只读发现执行包.md` 已把真实 discovery 前置为 packet readiness:查询矩阵、命令模板、证据台账、评价标准、状态码和后续 gate 条件先固化。
- 本轮证据等级为 `local_validation`;它只能证明执行包、站点入口、RAG chunks 和持久索引已经同步,不能证明 agent profile、Catalog endpoint、Search/Lookup/Get Product 或 AI channel discoverability 已运行。
- 本轮修正 `10-自动化编排/README.md` 中旧的 UCP 强表达,统一为 `Catalog discovery -> Cart -> Checkout -> Order -> Payment/AP2` 分层 gate。
- 真实 Catalog discovery 的最小前置:Loop C 测试店只读授权、agent profile/credentials 状态摘要、当天 official docs/tool schema 复核、脱敏证据目录和只读范围确认。
- 后续执行时,原始响应写入前必须先检查并移除 token、cookie、header、authorization、完整认证响应和客户/订单敏感字段。

## 2026-07-01 Loop E Data Intake Packet 门禁

- `business_insight` 可作为方法参考,尤其是 `decision_contract`、`evidence_graph`、反例审计和管理层报告叙事;但当前未发现 Shopify/Amazon/TikTok/Ads/ERP/WMS/VOC 生产数据接入,不能作为 ABI 店铺经营事实。
- `运营Agent真实数据接入执行包.md` 已把 Loop E 从 synthetic contract 推进到 `sanitized_data_packet_ready`:字段契约、CSV 映射、隐私边界、校验命令和只读巡检候选均已固化。
- `validate_ops_snapshot.py` 本地校验范围包括必填字段、数值类型、敏感字段名、PII 边界、外部写入边界和五类任务候选。
- 真实或脱敏数据包通过前,不得生成 read-only patrol report;通过后也只能生成异常、证据和待人审动作清单。
- 后续若用户提供 CSV,先合并为 `ops_snapshot.json`;若提供系统导出,必须先去除邮箱、手机号、地址、订单号、客户 ID、支付/退款流水、token、cookie 和完整客服原文。

## 2026-07-01 Loop E Read-only Patrol Report Packet 门禁

- `运营Agent只读巡检报告执行包.md` 已把 Loop E 从 intake summary 推进到 `readonly_patrol_packet_ready`:报告结构、owner 映射、管理层价值表达和下一段 approval gate 已固化。
- `render_ops_patrol_report.py` 只读取本地 snapshot 和 validation summary,输出 Markdown 草稿;它不访问 Shopify、广告平台、GA4/GSC、WMS/3PL、客服或 VOC 系统。
- 巡检报告允许输出异常、证据摘要、owner、预期价值和待人审包;不得直接执行预算、否词、库存、页面、客服、履约、EDM、短信、社媒或退款动作。
- 报告草稿通过 owner 人审后,下一步必须进入 `action approval packet`,逐条绑定目标、证据、预期收益、风险、回滚和审批文本。

## 2026-07-01 Loop E Action Approval Packet 门禁

- `运营Agent动作审批包执行包.md` 已把 Loop E 从只读巡检推进到 `action_approval_packet_ready`:每条候选动作都必须拆成 owner、目标、证据、建议动作、预期价值、风险、回滚、审批文本和执行后复查字段。
- `render_ops_action_approval_packet.py` 只读取本地 snapshot 和 validation summary,输出 Markdown/JSON 草稿;默认所有 packet 为 `approved=false`、`execution_status=blocked_manual_approval`。
- 本轮脱敏样例生成 5 个 packet,覆盖投放、供应链/履约、Listing、客服/VOC、合规/品牌五类 owner;顶层 boundary 与逐条 packet boundary 一致。
- 审批包草稿只解决“谁审、审什么、凭什么审、后续如何复查”的工程闭环;不得直接升级为广告预算调整、库存同步、页面改版、客服触达、履约动作、站外发布或任何外部写入。
- 真实执行前必须补充真实 owner、审批时间、执行窗口、执行 runbook、回滚记录和执行后证据;每条 packet 需要单独授权,不能用一次总括同意覆盖全部动作。

## 2026-07-02 Loop F Control Dashboard 门禁

- `LoopEngineering总控状态面板.md` 已把 Loop 0/A/B/C/D/E 的状态、证据等级、等待输入和下一 gate 汇总为总控视图,状态为 `loop_control_dashboard_ready`。
- `render_loop_status_dashboard.py` 只读取 `.kiro/plan/task_plan.md`、`.kiro/plan/progress.md` 和本地证据文件存在性,输出 Markdown/JSON;它不触发 provider、Shopify、广告、GA4/GSC、WMS/3PL、客服或 VOC 系统动作。
- 当前状态面板显示:Loop 0 和 Loop F 为本地完成;Loop A 等 DeepSeek Key;Loop B 等真实材料;Loop C 等测试店授权;Loop D 等 Loop C 只读和 agent profile 状态;Loop E 等真实/脱敏经营数据与 owner 审批。
- 总控面板的价值是路由下一步和防止证据等级混淆;不得把 `local_validation`、`fixture_dry_run`、`docs_and_local_validation` 或历史 read-only smoke 写成外部系统已运行能力。
- 无新增外部输入时,下一本地 loop 应进入 `Loop G owner-facing roadmap and resource ask`,把 readiness、授权门禁、资源需求和业务价值路径转成管理层可决策材料。

## 2026-07-02 Loop G Resource Roadmap 门禁

- `LoopEngineering资源投入路线图.md` 已把 Loop readiness 转为 6 项 owner-facing ask:DeepSeek Key、测试店只读授权、脱敏经营数据、真实材料、Catalog discovery 前置和每周 owner review。
- `render_loop_resource_roadmap.py` 只读取 `tmp/loop-control-dashboard/loop_status_dashboard.json`,输出 Markdown/JSON;它不触发 provider、Shopify、广告、GA4/GSC、WMS/3PL、客服或 VOC 系统动作。
- 当前 P0 资源项为:页面手动 Key provider smoke、development store 只读授权、脱敏经营数据快照、每周 owner review。P1 资源项为:真实材料队列、Catalog discovery 前置确认。
- 资源路线图的价值是把本地准备层转成管理层决策清单;不得把“资源待批准”写成“外部系统能力已运行”。
- 无新增外部输入时,下一本地 loop 可进入 `Loop H owner review briefing package`,把路线图压缩成 30 分钟会议议程、决策表、会后证据台账和下周 loop 指派。

## 2026-07-02 Loop H Owner Review Briefing 门禁

- `LoopEngineeringOwnerReview会议包.md` 已把资源路线图压缩成 30 分钟 owner review 会议包,状态为 `owner_review_briefing_ready`。
- `render_owner_review_briefing.py` 只读取 `loop_resource_roadmap.json` 和 `loop_status_dashboard.json`,输出 Markdown/JSON;它不触发 provider、Shopify、广告、GA4/GSC、WMS/3PL、客服或 VOC 系统动作。
- 会议包包含 5 段 agenda、6 条 decision row、6 条 evidence ledger、6 条 next-week assignment;默认状态均停留在 `pending_owner_review` 或 `pending_owner_confirmation`。
- 会议中批准资源不等于批准外部系统写入。每项批准后仍必须回到对应 loop gate,例如 provider smoke、测试店只读、数据 intake、Catalog discovery 或真实材料入库。
- 无新增外部输入时,下一本地 loop 可进入 `Loop I stakeholder request message pack`,把会议包拆成发送给各 owner 的请求文本和材料清单。

## 2026-07-02 Loop I Stakeholder Request Pack 门禁

- `LoopEngineeringStakeholder请求包.md` 已把 owner review 决策表拆成 6 条手动请求文本,状态为 `stakeholder_request_pack_ready`。
- `render_stakeholder_request_pack.py` 只读取 `owner_review_briefing.json`,输出 Markdown/JSON;默认 `send_status=draft_not_sent`,`send_channel=manual`。
- 请求包覆盖业务负责人/页面操作者、Shopify 店铺管理员/工程负责人、运营负责人/数据负责人、内容/增长负责人、Shopify/UCP 技术 owner、项目 owner 等六类对象。
- 本请求包只生成草稿文本,不自动发送消息,也不触发 provider、Shopify、广告、GA4/GSC、WMS/3PL、客服或 VOC 系统动作。
- owner 回复后,下一本地 loop 应进入 `Loop J stakeholder response intake and routing`,把 Key、测试店、数据、材料、UCP 前置状态路由回 Loop A/B/C/D/E。

## 2026-07-02 Loop J Stakeholder Response Intake 门禁

- `LoopEngineeringStakeholder回复接收与路由包.md` 已把 owner 回复接收拆成 6 个本地 intake 槽位,状态为 `response_intake_template_ready`。
- `render_stakeholder_response_intake.py` 只读取 `stakeholder_request_pack.json`,输出 Markdown/JSON;默认 `response_status=awaiting_owner_reply`,`route_status=blocked_waiting_reply`。
- 数据型回复路由分别指向 Loop A provider smoke、Loop C read-only auth、Loop E real/sanitized data intake、Loop B real material intake、Loop D Catalog read-only discovery。
- governance 回复只用于 owner review cadence,不能替代 provider、Shopify、Catalog、经营数据或材料入库的具体 gate。
- 本轮未收到真实 owner 回复,不接收 secret/token/password/private key,不接收客户 PII、完整订单、支付流水或完整客服原文。
- 无真实 owner 回复时,下一本地 loop 可进入 `Loop K stakeholder response fixture routing smoke`,用 synthetic reply fixture 验证字段检查和脱敏边界。

## 2026-07-02 Loop K Stakeholder Response Fixture Routing Smoke 门禁

- `LoopEngineeringStakeholder回复Fixture路由Smoke包.md` 已用 synthetic reply fixture 验证 Loop J 的字段检查、脱敏边界和路由输出,状态为 `fixture_routing_smoke_passed`。
- `smoke_stakeholder_response_routing.py` 只读取 `stakeholder_response_intake.json`,生成 synthetic fixture 和 smoke summary;它不接收真实 owner 材料。
- 本轮 6 个 synthetic 回复槽位均达到 `route_ready_fixture_only`,目标路由覆盖 Loop A/B/C/D/E 和 owner review cadence。
- 21/21 个禁止字段探针均被标记为 `blocked_by_redaction_policy`;探针只使用字段名,不写入真实敏感值。
- fixture smoke 不能升级表述为真实 provider smoke、测试店授权、Catalog discovery、经营数据 intake 或真实材料入库。
- 无真实 owner 回复时,下一本地 loop 可进入 `Loop L route-specific handoff packet templates`,为 A/B/C/D/E 收到材料后的交接包做模板化。

## 2026-07-02 Loop L Route-specific Handoff Templates 门禁

- `LoopEngineeringRouteSpecific交接包模板.md` 已把 Loop J/K 路由结果转成 6 个本地交接模板,状态为 `route_handoff_templates_ready`。
- `render_route_specific_handoff_templates.py` 只读取 `stakeholder_response_intake.json` 和 `routing_smoke_summary.json`,输出 Markdown/JSON;默认 `real_input_count=0`。
- 交接模板覆盖 Loop A provider smoke、Loop B real material intake、Loop C read-only auth、Loop D Catalog read-only discovery、Loop E real/sanitized data intake 和 owner review cadence。
- 每个模板只定义入口条件、本地预检查、证据要求、建议命令和禁止升级;建议命令不是执行授权。
- 无真实 owner 回复时,下一本地 loop 可进入 `Loop M external input tracker and owner reply ledger`,把所有交接模板汇总成等待台账。

## 2026-07-09 Loop M External Input Tracker 门禁

- `LoopEngineering外部输入等待台账.md` 已把 Loop L 的 6 个交接模板转成 owner 回复等待台账,状态为 `external_input_tracker_ready`。
- `render_external_input_tracker.py` 只读取 `route_handoff_templates.json`,输出 Markdown/JSON;默认 `real_input_count=0`。
- 台账覆盖 Loop A provider smoke、Loop B real material intake、Loop C read-only auth、Loop D Catalog read-only discovery、Loop E real/sanitized data intake 和 owner review cadence。
- 当前 6 条台账全部为 `current_status=awaiting_owner_reply`,`privacy_check_status=pending_no_real_input`,`real_input_received=false`。
- 台账只定义 owner、优先级、预期输入、证据路径建议、隐私检查、下一 gate 和禁止动作;证据路径建议不是外部执行授权。
- 无真实 owner 回复时,下一本地 loop 可进入 `Loop N external input ledger update smoke`,用 synthetic 状态变更验证台账迁移和下一 gate 提示。
