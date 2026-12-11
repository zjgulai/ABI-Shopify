# Graph Report - shopify  (2026-12-10)

## Corpus Check
- 14 files · ~153,668 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1490 nodes · 2901 edges · 102 communities (74 shown, 28 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 97 edges (avg confidence: 0.87)
- Token cost: 339,722 input · 0 output

## Community Hubs (Navigation)
- Loop工程执行包
- 检索后端AB评测
- KB站点前端应用
- 全自动运营蓝图
- Loop五组件执行计划
- CRO与SEO知识
- 生产部署与MAS加固
- 经营工作台19视图
- 预览证书与鉴权运维
- 合规预检与账本归因
- DRAFT上架门禁
- 静态站点编译与快照
- KB容器编排
- MAS容器编排
- 部署容器编排
- 关键词资产导出
- Stakeholder路由冒烟
- Pydantic数据模型
- 账本归因契约测试
- 诊断图渲染
- 返工率状态计算
- KB站点HTTP服务
- Hydrogen门禁检查
- MAS五Agent集群
- Neo4j导出
- Fail-Closed安全红线
- KB-RAG查询服务
- CI工作流
- 站点鉴权方案
- RAG环境配置
- Stakeholder响应渲染
- 合规预检规则
- SEO元数据审计
- 站外渠道风控SOP
- 代理后端编排
- 站点交互脚本
- 审批HTTP测试
- 产品价值与发布
- KB-RAG查询MCP
- Loop状态面板渲染
- 分页安全测试
- KB查询CLI
- 站点资产工具函数
- 站点设计令牌体系
- 规则迁移工具
- 运维脚本边界测试
- 架构契约AGENTS
- MAS控制平面服务
- 知识图谱Schema
- Inspector检查
- DRAFT清理安全测试
- 第二Agent扩展闸
- Accio选品SOP
- CLI风险分级与构建
- 站点数据构建
- 向量编排
- MAS控制面加固测试
- Accio转换工具
- 站群战略宪法
- DTC品牌战略
- 素材生产授权SOP
- 插件市场与命令
- 安装视图脚本
- 部署模式拓扑
- KB治理测试套件
- 飞书接入与质量闸
- 经营台UI审计
- Neo4j环境变量
- 容器服务定义
- SPA视图与问答
- 巡检报告路径
- Hydrogen脚手架
- 关键词资产契约
- 社区营销风控
- 组织SOP横切层
- Neo4j编排依赖
- 向量环境配置
- 凭据卫生测试
- RAG范围测试
- 健康检查配置
- MAS模块边界测试
- 生产部署产物测试
- KB HTTP测试
- RAG切块层
- 向量栈降级决策
- 旧决策排除测试
- Bot事件监听脚本
- 治理文档完整性测试
- 基线RAG范围测试
- 证书签发脚本
- 预览隧道脚本
- 容器入口脚本
- PRD核心与路线图
- 动效体系
- Agent名册数据源
- 数据资产视图

## God Nodes (most connected - your core abstractions)
1. `esc()` - 22 edges
2. `compute()` - 22 edges
3. `create_draft()` - 20 edges
4. `log()` - 18 edges
5. `graphql()` - 17 edges
6. `main()` - 16 edges
7. `mas` - 16 edges
8. `app` - 15 edges
9. `_setup()` - 15 edges
10. `clean_text()` - 14 edges

## Surprising Connections (you probably didn't know these)
- `UCP Gate: Separate Human Approval for Shop Pay/AP2 Mandate, Identity Linking, Orders & Live Writes` --rationale_for--> `load_env()`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-ucp-onboarding/SKILL.md → src/mas/core/config.py
- `Canonical Skill: shopify-bulk-listing (Node 03 Bulk Listing, Multi-Lang Copy & Metafields)` --references--> `Metafield`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-bulk-listing/SKILL.md → src/mas/core/models.py
- `Canonical Skill: shopify-store-scaffold (Node 02 Liquid Theme & Custom-Data Store Initialization)` --references--> `Metafield`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-store-scaffold/SKILL.md → src/mas/core/models.py
- `MAS Listing Approval Queue & Inspection Console (:8099 Loopback-Only + SSH Tunnel)` --references--> `load_queue()`  [INFERRED]
  docs/architecture/architecture-shopify-abi-mas-panorama-stable.md → src/mas/review/app.py
- `Bulk Listing Gate: GraphQL Mutation Dry-Run & Maternal/Infant Claim Compliance Review` --rationale_for--> `run()`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-bulk-listing/SKILL.md → src/mas/review/precheck.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Shopify ABI 独立站 00-06 全链路经营知识骨架** — kb_00_战略与定位_readme_stage_00_strategy_positioning, kb_01_选品与市场调研_readme_stage_01_product_research, kb_02_建站与基础设施_readme_stage_02_store_infrastructure, kb_03_商品上架与listing_readme_stage_03_product_listing, kb_04_内容与素材生产_readme_stage_04_creative_production, kb_05_营销与引流_readme_stage_05_marketing_acquisition, kb_06_转化优化cro_github_checkout与appbridge工程实践_checkout_ui_extensions_cro [EXTRACTED 1.00]
- **ABI & MAS Three-Layer Nine-Module Architecture Panorama (L1 Surfaces, L2 MAS Kernel, L3 KB & Shopify Boundary)** — docs_architecture_architecture_shopify_abi_mas_panorama_stable_panorama, docs_architecture_architecture_shopify_abi_mas_panorama_stable_abi_workbench, docs_architecture_architecture_shopify_abi_mas_panorama_stable_review_console_loopback, docs_architecture_architecture_shopify_abi_mas_panorama_stable_static_snapshot_bridge, docs_architecture_architecture_shopify_abi_mas_panorama_stable_mas_cluster, docs_architecture_architecture_shopify_abi_mas_panorama_stable_precheck_and_ledger_kernel, docs_architecture_architecture_shopify_abi_mas_panorama_stable_shopify_draft_boundary, docs_architecture_architecture_shopify_abi_mas_panorama_stable_t7_loop_toolchain [EXTRACTED 1.00]
- **Canonical Single-Source Marketplace 7-Skill Suite (shopify-ai-kb)** — agents_single_source_of_truth_invariants, kb_marketplace_plugins_shopify_ai_kb_skills_shopify_store_scaffold_skill_workflow, kb_marketplace_plugins_shopify_ai_kb_skills_shopify_hydrogen_scaffold_skill_workflow, kb_marketplace_plugins_shopify_ai_kb_skills_shopify_bulk_listing_skill_workflow, kb_marketplace_plugins_shopify_ai_kb_skills_shopify_cro_function_skill_workflow, kb_marketplace_plugins_shopify_ai_kb_skills_shopify_fulfillment_ops_skill_workflow, kb_marketplace_plugins_shopify_ai_kb_skills_shopify_ucp_onboarding_skill_workflow, kb_marketplace_plugins_shopify_ai_kb_skills_kb_rag_query_skill_workflow [EXTRACTED 1.00]
- **7 Runnable Claude Code Domain Skills Suite (Nodes 02, 03, 06, 08, 10 & Cross-Cutting RAG)** — kb_skills_readme_skill_catalog [EXTRACTED 1.00]
- **Loop Engineering F-M 总控面板、Owner 决策、Stakeholder 路由与外部输入等待台账流水线** — kb_10_自动化编排_loopengineering总控状态面板_doc, kb_10_自动化编排_loopengineering资源投入路线图_doc, kb_10_自动化编排_loopengineeringownerreview会议包_doc, kb_10_自动化编排_loopengineeringstakeholder请求包_doc, kb_10_自动化编排_loopengineeringstakeholder回复接收与路由包_doc, kb_10_自动化编排_loopengineeringstakeholder回复fixture路由smoke包_doc, kb_10_自动化编排_loopengineeringroutespecific交接包模板_doc, kb_10_自动化编排_loopengineering外部输入等待台账_doc [EXTRACTED 1.00]
- **MAS Listing DRAFT Creation, Fail-Closed Intake Precheck & Human Review Control Loop** — docs_architecture_next_agent_listing_v11_intake_gate_stable_intake_gate, src_mas_core_draft_create_draft, src_mas_review_precheck_run, docs_knowledge_compliance_maternal_listing_claims_review_20261030_recall_plus_attestation, docs_architecture_architecture_shopify_abi_mas_panorama_stable_shopify_draft_boundary [EXTRACTED 1.00]
- **MAS Append-Only Ledger Attribution, Rework Rate Contract & Expansion Gate** — docs_deployment_mas_production_runbook_20261031_append_only_ledger, docs_knowledge_weekly_retro_20261102_ledger_attribution_and_failure_pitfalls, docs_architecture_next_agent_listing_v11_intake_gate_stable_rework_formula, docs_architecture_next_agent_listing_v11_intake_gate_stable_expansion_gate, src_mas_status_compute [EXTRACTED 1.00]
- **MAS Listing 受控草稿上架与人审审批闭环** — drafts_analysis_analysis_shopify_pmo_pilot_plan_draft_20261106_momcozy_pilot_plan, drafts_analysis_analysis_shopify_pmo_pilot_plan_draft_20261106_four_state_task_ledger, drafts_analysis_mas_listing_agent_contract_draft_20261029_listing_agent_v0_contract, drafts_analysis_analysis_ux_audit_pages_draft_20261110_zero_finding_vs_panel_failure, src_mas_core_draft_create_draft, src_mas_review_index_decide [EXTRACTED 1.00]
- **运营 Agent 数据接入→只读巡检→动作审批三阶受控闭环 (Loop-E)** — kb_10_自动化编排_全自动运营蓝图_doc, kb_10_自动化编排_运营agent真实数据接入执行包_doc, kb_10_自动化编排_运营agent只读巡检报告执行包_doc, kb_10_自动化编排_运营agent动作审批包执行包_doc, kb_91_合规与风控_readme_human_approval_gate [EXTRACTED 1.00]
- **RAG + KG 混合检索与问答服务链路** — kb_build_build_rag_script, kb__rag_readme_chunks_jsonl, kb_kg_readme_graph_schema, kb_rag_kb_index_retriever_module, kb_rag_kb_index_mcp_server_module, kb_t4b生产检索启用todo_prod_vector_stack [EXTRACTED 1.00]
- **Fail-Closed Control Plane & Repository Governance Contract (AGENTS.md -> Code & Test Gates)** — agents_fail_closed_security_redlines, agents_single_source_of_truth_invariants, src_mas_core_draft_intake_gate, src_mas_core_draft_create_draft, src_mas_core_shopify_paginate_products, src_mas_status_compute, kb_build_build_rag_should_index_md, kb_site_server_is_safe_static_path, tests_test_governance_suite, scripts_kb_baseline_check [EXTRACTED 1.00]
- **Shopify 2026 代理式商务技术底座 (UCP + Catalog + Hydrogen + MCP)** — kb_02_建站与基础设施_shopify代理式商务技术栈2026_agentic_commerce_stack_2026, kb_02_建站与基础设施_shopify代理式商务技术栈2026_ucp_and_catalog_api, kb_02_建站与基础设施_shopify代理式商务技术栈2026_shopify_mcp_family_and_sidekick, kb_02_建站与基础设施_hydrogen脚手架sop_hydrogen_scaffold_sop, kb_02_建站与基础设施_hydrogen脚手架sop_storefront_mcp_proxy, drafts_analysis_shopify_loop_engineering_plan_20260701_t7_controlled_write_loop [EXTRACTED 1.00]
- **Shopify AI 能力地图、三层工具选型与开源仓库安全边界体系** — kb_90_ai能力地图_readme_doc, kb_90_ai能力地图_ai开店10步工具链映射_doc, kb_90_ai能力地图_ai工具选型_每节点_doc, kb_90_ai能力地图_ai_toolkit技能sop_每节点_doc, kb_90_ai能力地图_github开源仓库萃取_doc, kb_91_合规与风控_github开源仓库安全与授权边界_doc [EXTRACTED 1.00]
- **T6 多源视频编目、浏览器归属复核与内容级/转写级深度萃取体系** — kb_90_ai能力地图_t6多源深挖执行队列_doc, kb_90_ai能力地图_视频深度萃取_模板与说明_doc, kb_90_ai能力地图_视频深度萃取_精选_doc, kb_90_ai能力地图_视频深度萃取_achampton_ai与履约小批次_doc, kb_90_ai能力地图_视频深度萃取_全流程长课与战略访谈_doc, kb_90_ai能力地图_视频深度萃取_cro诊断与高收入话术识别_doc, kb_90_ai能力地图_视频深度萃取_appstheme与中文建站教程_doc [EXTRACTED 1.00]
- **T7 测试店预检、受控写验收与 UCP/Catalog 分层授权门禁链** — kb_10_自动化编排_t7授权作战台prd与执行todo_doc, kb_10_自动化编排_t7测试店授权前置包_doc, kb_tools_t7_test_store_preflight_main, kb_10_自动化编排_ai_toolkit_ucp测试店受控写验收runbook_doc, kb_10_自动化编排_catalog只读发现执行包_doc, kb_10_自动化编排_ucp接入sop_doc [EXTRACTED 1.00]
- **独立站 CRO 承接、全域数据归因、履约库存同步与会员 VOC 经营闭环** — kb_06_转化优化cro_平台运营wiki_home页seo与落地页承接sop_doc, kb_07_数据与归因_平台运营wiki_全域增长数据归因sop_doc, kb_07_数据与归因_广告诊断sop_doc, kb_08_订单履约与供应链_订单履约与库存同步sop_doc, kb_09_客户与会员运营_客户会员与voc闭环sop_doc, kb_10_自动化编排_readme_stage_10_orchestration [INFERRED 0.85]
- **知识库元数据治理、多源覆盖审计与作战台交付体系** — kb_meta_frontmatter模板_yaml_schema, kb_meta_分类体系_taxonomy_chunking, kb_meta_信息源清单_10_sources_registry, kb_meta_覆盖矩阵_source_stage_matrix, kb_build_build_site_data_script, kb_site_readme_ops_workbench [INFERRED 0.85]
- **ABI KB Site Cloud RAG Deployment & Release Verification Pipeline** — kb_site_部署sop_isolated_docker_topology, kb_site_部署sop_deployment_modes_abc, kb_site_部署sop_release_and_shared_env_workflow, scripts_deploy_shopify_kb, kb_迭代方案与prd_todo_t4_production_rag_architecture [INFERRED 0.85]
- **MAS 只读快照数据链（8099 容器→挂载快照→公网资产视图）** — kb_site_index_资产快照视图, kb_site_index_安全边界声明 [INFERRED 0.85]
- **ABI 全链路写操作人审闸与站外风控治理闭环** — kb_prd_abi智能化独立站_hil_governance, kb_codex交接执行手册_redlines, kb_91_合规与风控_平台运营wiki_社区营销与素材授权风控_human_review_gate, kb_91_合规与风控_站外渠道风控sop_risk_agent_contract, kb_92_组织与sop_readme_agent_engineering_triad [INFERRED 0.95]
- **ABI Public Workbench Zero-Secret Build, Snapshot & Verified Release Pipeline** — docs_architecture_architecture_shopify_abi_mas_panorama_stable_abi_workbench, docs_superpowers_plans_2026_06_30_shopify_config_center_static_auth_boundary, docs_deployment_2026_06_30_shopify_deploy_automation_deploy_status_contract, kb_build_build_site_data, scripts_deploy_shopify_kb [INFERRED 0.95]
- **青金石设计系统从规范到 index.html 的落地链** — kb_site_design_青金石精密设计系统, kb_site_design_lapis矿物蓝阶, kb_site_design_落地映射, kb_site_design_暗色主题, kb_site_index_资源加载顺序, kb_site_index_主题内联脚本, kb_site_index_命令面板dom [INFERRED 0.95]
- **MAS DRAFT-Only Product Creation, T0 Read-Only Inspection & Human Review Loop** — src_mas_listing_mcp_readme_narrow_mcp_boundary, src_mas_listing_mcp_server_create_draft_product, src_mas_review_index_approval_queue_panel, src_mas_review_index_t0_inspection_panels, src_mas_review_index_decide_action [INFERRED 0.95]
- **Production P0 leak fix chain: hot patch -> containerized whitelist -> old entry retirement** — docs_deployment_kb_site_tencent_prod_plan_20261208_p0_source_code_exposure, docs_deployment_kb_site_tencent_prod_plan_20261208_containerize_for_p0_fix, docs_deployment_kb_site_tencent_prod_plan_20261208_is_safe_static_path, docs_deployment_kb_site_tencent_prod_plan_20261208_aibobod_domain_retirement, docs_deployment_kb_site_tencent_prod_plan_20261208_test_production_deploy_artifacts [EXTRACTED 1.00]
- **MAS read-only snapshot data chain: 8099 container -> mounted snapshot -> public asset view** — docs_deployment_kb_site_tencent_prod_plan_20261208_shopify_mas_container, docs_deployment_kb_site_tencent_prod_plan_20261208_build_mas_snapshot_py, docs_deployment_kb_site_tencent_prod_plan_20261208_mas_snapshot_json, docs_deployment_kb_site_tencent_prod_plan_20261208_basic_auth_access_control [INFERRED 0.85]
- **Tencent host nginx loopback serving flow: public TLS -> nginx proxy_pass -> 127.0.0.1:8095 shopifykb container** — docs_deployment_kb_site_tencent_prod_plan_20261208_nginx_reverse_proxy_entry, docs_deployment_kb_site_tencent_prod_plan_20261208_shopify_sagegogo_com_conf, docs_deployment_kb_site_tencent_prod_plan_20261208_shopify_kb_container, docs_deployment_kb_site_tencent_prod_plan_20261208_certbot_webroot, docs_deployment_kb_site_tencent_prod_plan_20261208_default_deny_conf_443 [EXTRACTED 1.00]
- **Basic Auth 部署流程（方案决策 → vhost 改造 → htpasswd → ACME/health 豁免 → 验收）** — docs_deployment_kb_site_access_control_plan_20261209_access_control_plan, docs_deployment_kb_site_access_control_plan_20261209_basicauth, docs_deployment_kb_site_access_control_plan_20261209_nginx_vhost_conf, docs_deployment_kb_site_access_control_plan_20261209_htpasswd, docs_deployment_kb_site_access_control_plan_20261209_acme_webroot_exemption, docs_deployment_kb_site_access_control_plan_20261209_api_health_exemption [EXTRACTED 0.95]
- **RAG 切块流水线（build_rag.py 解析 frontmatter + 按 ## 小节切块 → chunks.jsonl 供向量化与路由）** — kb__rag_readme_rag_chunking_layer, kb__rag_readme_chunks_jsonl, kb__rag_readme_build_rag_py, kb__rag_readme_chunking_granularity [EXTRACTED 0.95]

## Communities (102 total, 28 thin omitted)

### Community 0 - "Loop工程执行包"
Cohesion: 0.05
Nodes (48): Loop Engineering Owner Review 会议包 (Loop H), Loop Engineering Route-specific 交接包模板 (Loop L), Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包 (Loop K), Loop Engineering Stakeholder 回复接收与路由包 (Loop J), Loop Engineering Stakeholder 请求包 (Loop I), Loop Engineering 外部输入等待台账 (Loop M), Loop Engineering 总控状态面板 (Loop F), Loop A-E 状态汇总与外部输入门禁路由矩阵 (+40 more)

### Community 1 - "检索后端AB评测"
Cohesion: 0.06
Nodes (27): build_and_eval(), main(), evaluate(), hit_ok(), jsonable(), main(), print_report(), build_index() (+19 more)

### Community 2 - "KB站点前端应用"
Cohesion: 0.07
Nodes (55): authorizationPacket(), bubble(), commandBlock(), computeAuthState(), CONFIG_COPY, coreSnapLabels, coreSnaps, coverClass() (+47 more)

### Community 3 - "全自动运营蓝图"
Cohesion: 0.06
Nodes (46): 独立站全自动运营蓝图(端到端), 三层AI编排架构(编排层Claude/Skill + 能力层MCP/Flow/Autopilot + 数据层GA4/VOC), 逐条动作审批包契约(owner/evidence/risk/rollback/post_check, 默认blocked_manual_approval), 运营 Agent 动作审批包执行包, 运营 Agent 只读巡检报告执行包, 只读巡检五类风险任务模型(ad_roi/activity_stock/listing_localization/voc_service/compliance_claim), 脱敏经营快照契约 abi_ops_agent_snapshot_v0.2 与敏感PII/Token禁入边界, 运营 Agent 真实/脱敏数据接入执行包 (+38 more)

### Community 4 - "Loop五组件执行计划"
Cohesion: 0.06
Nodes (41): Shopify ABI Loop Engineering 五组件执行计划, Loop A: T5 DeepSeek Provider RAG 问答验收闭环, Loop C: T7 Shopify 测试店只读与受控写闭环, App Bridge 四层测试金字塔 (mock-bridge -> smoke -> 测试店E2E -> 生产只读), GitHub Checkout UI Extensions 与 Polaris 工程边界, Shopify AI-Toolkit 技能 × 每节点可执行 SOP, Shopify AI-Toolkit 技能组(Admin/Storefront/Dev查询、Liquid/Hydrogen、Functions、Polaris扩展), GitHub 开源仓库萃取(Shopify 工程仓库 · AI · Agent 工具) (+33 more)

### Community 5 - "CRO与SEO知识"
Cohesion: 0.07
Nodes (34): Sidekick Pulse + Shopify Functions CRO 实验闭环, 06-转化优化CRO (Stage Overview), HOME 页 SEO 与落地页承接 SOP, 独立站 HOME 页 7 模块 SEO 与 3 秒视觉 CRO, 渠道流量意图分层承接接口 (traffic_intent + content_asset_id), GA4/GTM + UTM + BigQuery 数据归因底座, 07-数据与归因 (Stage Overview), 全域统一归因字段契约 (UTM / creator_id / coupon_code) (+26 more)

### Community 6 - "生产部署与MAS加固"
Cohesion: 0.07
Nodes (33): Nginx Reverse Proxy & ICP Filing Host-Header Gate (social.sagegogo.com), DEPLOY_MANIFEST & /api/deploy-status Hash Parity Contract, Shopify KB One-Click Deploy Automation & Six-Layer Gate, MAS Production Append-Only JSONL Ledgers (/data/runs.jsonl & review_decisions.jsonl), MAS Control Plane Production Runbook (81.68.192.59), Four-Agency Regulatory Thread Matrix (FDA / FTC / CPSC / EPA), US Maternal Listing Claims Compliance Precheck Knowledge Base, Nginx Location add_header Security Header Drop Trap (P3) (+25 more)

### Community 7 - "经营工作台19视图"
Cohesion: 0.08
Nodes (31): ABI Operating Workbench (kb/site 19 Views), Tencent Cloud Config Center Deployment Verification (20260630T1148), Production shopify-kb Runtime Stack (Chroma + Neo4j Behind Proxy), Hash-Router P0 Interactive Fixes (go() Routing, #modal/#lightbox, #queue Top), configurationCenter Data Contract (abi.shopify.config.v1), Website Configuration & T7 Authorization Center Implementation Plan, T7 测试店 7 步受控写验收与审批回滚台账, AI-Toolkit / UCP 测试店受控写验收 Runbook (+23 more)

### Community 8 - "预览证书与鉴权运维"
Cohesion: 0.06
Nodes (31): 99-kb-local-preview.conf (127.0.0.1:8090, switched from static root to reverse proxy 8095), shopify.aibobod.com retirement (vhost retired, cert deleted, 11 -> 10 certs), /api/health health endpoint (compose healthcheck and nginx gating target), auth.staging.sagegogo.com ACME renewal fix (added listen 80 ACME + 301 block only), Basic Auth access control plan (team shared password, /api/health exempt, 3-month rotation), build_mas_snapshot.py snapshot builder (produced 307 B empty snapshot due to Shopify 401), Let's Encrypt certbot webroot renewal (/var/www/html, certbot-renew.timer), clean_no_emoji() in kb/_build/build_site_data.py (true recursion) (+23 more)

### Community 9 - "合规预检与账本归因"
Cohesion: 0.13
Nodes (10): Deterministic FDA/FTC Compliance Precheck & Append-Only Status Ledger Kernel, MAS Ledger Misattribution & Silent Failure Omission Pitfalls (P1/P2/P6), agent_id(), log(), log_failure(), fetch(), main(), run() (+2 more)

### Community 10 - "DRAFT上架门禁"
Cohesion: 0.13
Nodes (15): Canonical Skill: shopify-bulk-listing (Node 03 Bulk Listing, Multi-Lang Copy & Metafields), _assert_draft(), create_draft(), _default_variant_id(), _discard_orphan(), _finish(), _intake_gate(), precheck_view() (+7 more)

### Community 11 - "静态站点编译与快照"
Cohesion: 0.15
Nodes (21): Static Site Compiler & Sanitized MAS Snapshot Bridge (kb/_build/), get(), main(), api(), block_text(), build_section(), check_secrets(), delete_range() (+13 more)

### Community 12 - "KB容器编排"
Cohesion: 0.07
Nodes (29): build, cap_drop, container_name, cpus, environment, image, logging, mem_limit (+21 more)

### Community 13 - "MAS容器编排"
Cohesion: 0.07
Nodes (29): context, dockerfile, MAS_ENV_FILE, build, cap_drop, container_name, name, env_file (+21 more)

### Community 14 - "部署容器编排"
Cohesion: 0.07
Nodes (28): build, container_name, env_file, expose, image, networks, restart, context (+20 more)

### Community 15 - "关键词资产导出"
Cohesion: 0.25
Nodes (23): best_ppc_bid(), build_keyword_record(), cell(), classify_keyword_layout(), clean_text(), csv_value(), derive_keyword_tier(), export_keywords() (+15 more)

### Community 16 - "Stakeholder路由冒烟"
Cohesion: 0.14
Nodes (15): build_fixture(), build_summary(), load_json(), main(), md_bool(), parse_args(), render_markdown(), synthetic_reply() (+7 more)

### Community 17 - "Pydantic数据模型"
Cohesion: 0.11
Nodes (11): DraftProductInput, Media, Metafield, ProductOption, Variant, test_core_does_not_import_listing_mcp(), test_core_does_not_import_mcp(), test_input_model_has_no_status_field() (+3 more)

### Community 18 - "账本归因契约测试"
Cohesion: 0.13
Nodes (12): resolve_producing_agent(), _setup(), test_append_writes_producing_agent(), test_decision_is_attributed_to_producing_agent(), test_failed_or_read_only_runs_are_not_product_producers(), test_failure_is_recorded_not_swallowed(), test_rework_rate_is_per_agent_not_global(), test_rework_rate_none_when_data_insufficient() (+4 more)

### Community 19 - "诊断图渲染"
Cohesion: 0.24
Nodes (9): band(), chip(), arrow(), box(), txt(), band(), chip(), chip() (+1 more)

### Community 20 - "返工率状态计算"
Cohesion: 0.21
Nodes (10): compute(), _day(), _in_window(), load_manifest(), parse_ts(), _read_jsonl(), snapshot(), _week_counts() (+2 more)

### Community 21 - "KB站点HTTP服务"
Cohesion: 0.21
Nodes (7): _access_log(), H, Production Agent Roster & Rework Ledger Panel (#roster -> GET /api/agents), MAS Append-Only Review Decision Handler (decide -> POST /api/decide), Review Console Data Orchestrator (loadAll: /api/queue, /api/agents, /api/audit, /api/seo, /api/dedup, /api/site), T0 Read-Only Inspection Panels (#audit, #seo, #dedup, #site -> GET /api/audit, /api/seo, /api/dedup, /api/site), rules_sha256()

### Community 22 - "Hydrogen门禁检查"
Cohesion: 0.15
Nodes (7): build_checks(), _r(), score(), load_settings(), probe_optional(), run(), settings_path()

### Community 24 - "MAS五Agent集群"
Cohesion: 0.20
Nodes (7): MAS 5-Agent Production Cluster (1 T2 Write + 4 T0 Read-Only), Listing MCP 6 Offline Contract Assertions, Out-of-Repo Env & Post-Write DRAFT Readback, shopify-listing MCP Dependencies (mcp==1.26.0, requests>=2.32.0, pydantic>=2.0), create_draft_product(), get_product(), list_products(), MAS DRAFT Approval Queue Panel (#queue, GET /api/queue, Precheck Blocker Gate)

### Community 25 - "Neo4j导出"
Cohesion: 0.22
Nodes (10): apply_neo4j(), build_cypher(), cypher_literal(), load_graph(), main(), qident(), main(), read_runs() (+2 more)

### Community 26 - "Fail-Closed安全红线"
Cohesion: 0.18
Nodes (7): access_scopes(), config(), load_env(), store_domain(), token(), main(), main()

### Community 27 - "KB-RAG查询服务"
Cohesion: 0.19
Nodes (9): KB Site Flask Key-Forwarding & Shared kb_index Runtime Dependencies, chat(), deploy_status(), _deploy_status_file(), health(), idx(), is_safe_static_path(), st() (+1 more)

### Community 28 - "CI工作流"
Cohesion: 0.13
Nodes (14): runs-on, steps, jobs, governance, name, on, pull_request, push (+6 more)

### Community 29 - "站点鉴权方案"
Cohesion: 0.18
Nodes (9): 经营知识库站点应用层鉴权方案（2026-12-09，已实施 Basic Auth）, /api/health 鉴权豁免（供外部监测，其余 /api/ 与静态资源全部受保护）, Basic Auth（方案 B，nginx auth_basic "ABI Ops"，单共享口令账号 team）, 仓外 htpasswd 文件（/opt/shopify-kb-app/shared/htpasswd，权限 640，root 属主，不入仓）, 99-kb-local-preview.conf（8090 隧道预览，走本机回环，不含 auth，不受影响）, mas_snapshot.json（54 DRAFT 商品 / 5 Agent / 3 已决 / 2 阻断级别经营数据快照）, deploy/nginx/shopify.sagegogo.com.conf（与服务器逐字节一致的 vhost，80 跳转 + 443 反代 + limit_req + 安全头 + ACME webroot 双块）, shopifykb 容器（只读经营快照门户，绑 127.0.0.1:8095，nginx 反代） (+1 more)

### Community 30 - "RAG环境配置"
Cohesion: 0.14
Nodes (14): environment, HF_ENDPOINT, HF_HOME, KB_EMBEDDER, KB_GRAPH_BACKEND, KB_GRAPH_IMPORT_ON_START, KB_RUNTIME_BUILD_ON_START, KB_RUNTIME_BUILD_REQUIRED (+6 more)

### Community 31 - "Stakeholder响应渲染"
Cohesion: 0.29
Nodes (9): build_intake_slots(), build_payload(), load_json(), main(), md_bool(), parse_args(), render_markdown(), render_template() (+1 more)

### Community 32 - "合规预检规则"
Cohesion: 0.21
Nodes (6): load_queue(), _load_rules(), RuleLoadError, run(), _scan(), _strip_html()

### Community 33 - "SEO元数据审计"
Cohesion: 0.25
Nodes (7): audit(), score(), _strip_html(), _tokens(), fetch(), main(), run()

### Community 34 - "站外渠道风控SOP"
Cohesion: 0.19
Nodes (12): 站外渠道风控 SOP (Facebook/Slickdeals/Reddit/KOL), 站外引流 8 项共通预检闸 (go/no-go), 渠道风控预检 Agent JSON 契约 (仅做预检禁自动外发), Frontmatter 元数据规范, 人+AI 双用 YAML Frontmatter 与来源标注规范, 10 大信息源融合与离线草稿入库体系, 信息源清单 (10 源登记与取证边界), 分类体系与命名规范 (+4 more)

### Community 35 - "代理后端编排"
Cohesion: 0.15
Nodes (12): networks, ports, deploy, profiles, replicas, networks, shared_proxy, services (+4 more)

### Community 36 - "站点交互脚本"
Cohesion: 0.24
Nodes (9): addCopyButtons(), animateNumbers(), buildItems(), copyText(), currentView(), exec(), render(), schedule() (+1 more)

### Community 38 - "产品价值与发布"
Cohesion: 0.30
Nodes (8): ABI Intelligent Store Product Value & Charter Report, check_tracked_clean(), die(), log(), run_local_rebuild(), deploy_shopify_kb.sh script, sha256_file(), usage()

### Community 39 - "KB-RAG查询MCP"
Cohesion: 0.26
Nodes (5): Canonical Skill: kb-rag-query (Cross-Cutting RAG + KG CLI Retrieval), kb_ask(), kb_search(), kb_status(), r()

### Community 40 - "Loop状态面板渲染"
Cohesion: 0.30
Nodes (7): build_payload(), enrich_loop(), main(), md_bool(), parse_args(), read_text(), render_markdown()

### Community 42 - "KB查询CLI"
Cohesion: 0.35
Nodes (7): g_index(), load_chunks(), load_graph(), main(), relate(), TFIDF, toks()

### Community 43 - "站点资产工具函数"
Cohesion: 0.49
Nodes (10): esc(), money(), passes(), pill(), render(), renderDecisions(), renderFilters(), renderReports() (+2 more)

### Community 44 - "站点设计令牌体系"
Cohesion: 0.20
Nodes (7): Lapis 矿物蓝阶（基色 600 = #586B9F）, 命令面板规范（⌘K/Ctrl+K 模糊搜索 19 视图 + 动作）, 暗色主题（html data-theme + localStorage abi-theme）, 青金石精密（Mineral Precision）设计系统, 首屏内联主题脚本（localStorage abi-theme → data-theme）, 命令面板 DOM 实现（#cmdkScrim / #cmdkInput / #cmdkList）, 资源加载顺序（tokens→app→shell→assets→ui.css；kb_data→app→assets→install→shell.js）

### Community 45 - "规则迁移工具"
Cohesion: 0.27
Nodes (6): build(), _find_line(), fingerprint(), load_statements(), main(), _pick_cell()

### Community 47 - "架构契约AGENTS"
Cohesion: 0.20
Nodes (9): AGENTS.md — 架构契约与智能体协作规范, Mandatory Pre-Commit Verification Gates (unittest Governance Suite + kb_baseline --check), ABI & MAS Three-Layer Nine-Module Architecture Panorama, MAS Listing Approval Queue & Inspection Console (:8099 Loopback-Only + SSH Tunnel), Loop A-N & T7 Preflight Gate Toolchain, Three-Tier DTC AI Operating OS Value Pyramid (Execution / Management / Strategy), Shopify ABI & MAS 控制面仓库总览 (README.md), Dual-Plane Repository Topology (src/mas First-Class Control Plane + kb SOP/RAG/Read-Only Portal) (+1 more)

### Community 49 - "知识图谱Schema"
Cohesion: 0.27
Nodes (10): _kg 知识图谱说明, Shopify KB 知识图谱 Schema (12 实体类型 × 19 关系类型, graph.json), kb/_rag/kb_index/neo4j_export.py (Neo4j 图谱导入与 Cypher 导出), kb_index 生产检索包说明 (RAG + 知识图谱), kb_index/requirements.txt (默认仅 numpy 离线 LSA + 可选生产检索依赖), kb/_rag/kb_index/retriever.py (LSA/ST/OpenAI + numpy/Chroma + JSON/Neo4j 检索核心), 检索方案 — RAG + 知识图谱可问答运营 Agent, 向量召回 + 主导 Stage 1-跳 GraphRAG 混合检索架构 (+2 more)

### Community 50 - "Inspector检查"
Cohesion: 0.27
Nodes (4): audit(), _is_placeholder(), score(), _strip_html()

### Community 52 - "第二Agent扩展闸"
Cohesion: 0.25
Nodes (6): Listing Agent v1.1 Pre-Create Intake Gate Architecture, 14-Day Real-Run Rework Rate Measurement Contract, Precheck ALLOWLIST_CONTEXT Swallow & Soft-P0 Misclassification Defects, Momcozy 411-Product Feishu Base Master Data & Audit, Feishu Select 50-Option Silent Truncation Trap, Catalog Offline Preview and Reconciliation

### Community 53 - "Accio选品SOP"
Cohesion: 0.25
Nodes (7): Accio Work x Shopify 上下游协作 SOP, Accio 选品实操 SOP 与母婴需求 Brief 模板, 选品数据层三件套 (星图竞品价格带 + Sorftime/Semrush市占 + Reddit VOC声量), 01-选品与市场调研, 独立站 0 到 1 建站 7 阶段检查 SOP, Shopify Magic + Catalog AI 批量上架与优化组合, 03-商品上架与Listing

### Community 54 - "CLI风险分级与构建"
Cohesion: 0.28
Nodes (8): GitHub P0 官方仓库工程结构 SOP, Shopify 四类工程结构分型 (Theme/Hydrogen/App Template/UI Extension), kb/_build/build_rag.py (RAG 切块构建脚本), kb/_build/build_site_data.py (站点 kb_data.js 构建脚本), Codex 交接执行手册 · ABI 智能化独立站 (T1-T7), Shopify AI 经营知识库网站与作战台说明, 经营作战台前端 (index.html + kb_data.js + #config 配置与授权中心), kb/tools/t7_test_store_preflight.py (T7 测试店本地只读前置检查脚本)

### Community 55 - "站点数据构建"
Cohesion: 0.31
Nodes (6): clean_no_emoji(), clip(), load_json(), _load_live_agents(), parse(), table_rows()

### Community 56 - "向量编排"
Cohesion: 0.22
Nodes (8): name, name, name, services, volumes, kb_hf_cache, kb_neo4j_data, kb_neo4j_logs

### Community 58 - "Accio转换工具"
Cohesion: 0.46
Nodes (5): convert(), get(), handle(), load(), main()

### Community 59 - "站群战略宪法"
Cohesion: 0.29
Nodes (7): Momcozy 多区域站群与多渠道 DTC 协同矩阵, 00-战略与定位 (宪法层节点), GitHub Hydrogen 与 Liquid Theme 工程选型实践, 多区域 Shopify 站群架构与自动化发布流水线 (Functions/CMS/K8s), 02-建站与基础设施, Shopify 2026 代理式商务技术栈 (Spring '26), UCP (Universal Commerce Protocol) 与 Catalog API 发现层

### Community 60 - "DTC品牌战略"
Cohesion: 0.25
Nodes (8): DTC 品牌战略与全域内容营销闭环模型, 00节点结构化战略字段 (target_market/core_audience/pain_itch_gain/manual_review_gate), Shopify MCP 家族 (Storefront/Dev/Catalog/AI Toolkit) 与 Sidekick Extensions, 内部广告素材库与 AIGC 图生视频情绪公式流水线, 04-内容与素材生产, Shopify Campaign Autopilot 与自建广告中台协同, 05-营销与引流, 中文社媒 (小红书/抖音) 独立站案例入库 SOP

### Community 61 - "素材生产授权SOP"
Cohesion: 0.29
Nodes (6): AI 素材生产与授权 SOP (Brief->脚本->分镜->生成->标注->入库), Creator Store Front 联盟红人分销模型, 独立站全域流量增长 SOP (Platform Operations Wiki), Reddit GEO 问答资产与 Meta Andromeda 语义多样性素材策略, 站外增长 Agent 编排契约 (只出草案与追踪计划、禁自动发布), 站外全域增长组合 SOP (冷启动/内容复用/旺季T-90)

### Community 62 - "插件市场与命令"
Cohesion: 0.29
Nodes (6): /kb-ask Slash Command (调用 cli.py ask 带来源问答), /shopify-plan Slash Command (经营目标路由节点 SOP、Skill 与人审闸), shopify-ai-kb · Claude Code 插件市场说明, shopify-ai-kb 插件包 (7 Skills + 2 Slash Commands + 可选检索 MCP), kb/_rag/kb_index/cli.py (检索构建、诊断与混合问答 CLI), kb/_rag/kb_index/mcp_server.py (kb_status/kb_search/kb_ask MCP 服务)

### Community 63 - "安装视图脚本"
Cohesion: 0.50
Nodes (7): card(), esc(), installBlock(), isMcp(), render(), scopesText(), tier()

### Community 64 - "部署模式拓扑"
Cohesion: 0.25
Nodes (5): Deployment Modes A/B/C (Standalone Caddy, Host Nginx 127.0.0.1:8088, Vector bge+Chroma+Neo4j), Isolated Docker Deployment Topology (shopify-kb on 101.34.52.232 / platform.shopify.lute-tlz-dddd.top), Claude Code 7-Skill Domain Catalog (Nodes 02, 03, 06, 08, 10 & Cross-Cutting RAG), Shopify AI KB Convergence Inventory (128 Docs, 688 Chunks, 260 Entities, 785 Relations), KB Maintenance Pipeline (Source Intake -> Node Docs -> _kg -> _rag + kb_data.js -> Self-Check)

### Community 65 - "KB治理测试套件"
Cohesion: 0.29
Nodes (3): _load_module_from_path(), TestKbAndRepoGovernance, TestLegacySuites

### Community 66 - "飞书接入与质量闸"
Cohesion: 0.33
Nodes (5): 飞书接入交付分级与降级规则 (L1通知链接 vs L2双向回调), Momcozy Shopify 单店试点方案 (PMO Pilot Plan), Listing 两周质量闸门 (<20% Agent返工率 & >=5真实提案/周), Listing 确定性机器预检 8 项清单, MAS 第一岗位 Listing Agent v0 契约

### Community 67 - "经营台UI审计"
Cohesion: 0.29
Nodes (5): 经营台知识块计数动态对齐修复 (795 vs 1590 修正), Shopify MAS 三块 UI 走查审计 (经营台/审批台/汇报层), kbChunkCount dynamic counter (kb/site/app.js), decide (src/mas/review/index.html), markPanelFailed (src/mas/review/index.html)

### Community 68 - "Neo4j环境变量"
Cohesion: 0.29
Nodes (7): NEO4J_AUTH, NEO4J_dbms_security_procedures_unrestricted, NEO4J_PLUGINS, NEO4J_server_memory_heap_initial__size, NEO4J_server_memory_heap_max__size, NEO4J_server_memory_pagecache_size, environment

### Community 69 - "容器服务定义"
Cohesion: 0.29
Nodes (7): container_name, expose, image, networks, restart, volumes, neo4j

### Community 70 - "SPA视图与问答"
Cohesion: 0.29
Nodes (5): 19 视图 SPA（四大导航组：经营与增长/流程与知识/技术与风控/智能体与资产）, DeepSeek 知识问答助手（API Key 仅存浏览器不写服务器）, T7 测试店授权作战台（本地授权包 + localStorage 证据台账）, 架构图资产（panorama-all-products / architecture / panorama.png）, kb/site index.html 单页外壳

### Community 71 - "巡检报告路径"
Cohesion: 0.29
Nodes (4): report_path(), main(), run(), main()

### Community 72 - "Hydrogen脚手架"
Cohesion: 0.47
Nodes (4): Hydrogen Agent-First 脚手架与 Oxygen 部署 SOP, Hydrogen /api/mcp 内置 Storefront MCP 代理, Canonical Skill: shopify-hydrogen-scaffold (Node 02 Agent-First Headless Storefront, /api/mcp & Oxygen), Canonical Skill: shopify-store-scaffold (Node 02 Liquid Theme & Custom-Data Store Initialization)

### Community 73 - "关键词资产契约"
Cohesion: 0.33
Nodes (4): Listing 关键词资产库全量导出 (801行 x 42列结构化资产), Listing Agent 结构化输入输出契约 (禁编造事实/显式输出fact_gaps), Listing 内容工厂 SOP, export_listing_keyword_assets.py (3种 row_layout 关键词导出脚本)

### Community 74 - "社区营销风控"
Cohesion: 0.33
Nodes (4): 平台运营 Wiki · 社区营销与素材授权风控, KOL/UGC 素材复用授权 11 必填字段规范, DTC 7 角色增长协作链路与日周月季复盘机制, 平台运营 Wiki · DTC 增长团队协作 SOP

### Community 75 - "组织SOP横切层"
Cohesion: 0.33
Nodes (5): Agent 工程三件套 (CLAUDE.md/AGENTS.md + 持久记忆 + 人审), 92 组织与 SOP 横切层总览, ABI 智能化独立站总体架构 (源→KB→RAG+KG→Agent→MCP→人审闸), PRD · ABI 智能化独立站, 00-10 全流程节点与 90-92 横切层 PRD 功能规格矩阵

### Community 76 - "Neo4j编排依赖"
Cohesion: 0.33
Nodes (6): build, depends_on, volumes, neo4j, condition, app

### Community 77 - "向量环境配置"
Cohesion: 0.33
Nodes (6): HF_ENDPOINT, INSTALL_VECTOR_EXTRAS, KB_EMBEDDER, KB_ST_MODEL, KB_VECTOR_STORE, args

### Community 80 - "健康检查配置"
Cohesion: 0.40
Nodes (5): interval, retries, test, timeout, healthcheck

### Community 84 - "RAG切块层"
Cohesion: 0.67
Nodes (3): kb/_build/build_rag.py（重建脚本：解析 frontmatter + 按小节切块）, chunks.jsonl（611 块，来自 77 个文档；字段 id/doc_title/section/stage/layer/tags/sources/summary/source_file/text/char_len）, _rag RAG 切块层（知识库的 RAG 就绪切块，可直接向量化与按节点路由）

### Community 85 - "向量栈降级决策"
Cohesion: 0.67
Nodes (3): requirements.vector.txt (sentence-transformers + ChromaDB + Neo4j 生产向量依赖), T4b 生产检索启用 TODO 与线上验收记录, T4b 生产向量与图谱栈 (BAAI/bge-small-zh-v1.5 + Chroma + Neo4j)

## Ambiguous Edges - Review These
- `mas_snapshot.json（54 DRAFT 商品 / 5 Agent / 3 已决 / 2 阻断级别经营数据快照）` → `chunks.jsonl（611 块，来自 77 个文档；字段 id/doc_title/section/stage/layer/tags/sources/summary/source_file/text/char_len）`  [AMBIGUOUS]
  kb/_rag/README.md · relation: conceptually_related_to

## Knowledge Gaps
- **77 isolated node(s):** `人+AI 双用 YAML Frontmatter 与来源标注规范`, `平台运营 Wiki · 社区营销与素材授权风控`, `平台运营 Wiki · DTC 增长团队协作 SOP`, `GitHub P0 官方仓库工程结构 SOP`, `kb/_build/build_rag.py (RAG 切块构建脚本)` (+72 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 493 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **28 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Canonical Skill: kb-rag-query (Cross-Cutting RAG + KG CLI Retrieval)` connect `KB-RAG查询MCP` to `Loop工程执行包`, `Hydrogen脚手架`, `知识图谱Schema`, `RAG切块层`, `KB-RAG查询服务`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._
- **What connects `人+AI 双用 YAML Frontmatter 与来源标注规范`, `平台运营 Wiki · 社区营销与素材授权风控`, `平台运营 Wiki · DTC 增长团队协作 SOP` to the rest of the system?**
  _77 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Loop工程执行包` be split into smaller, more focused modules?**
  _Cohesion score 0.05045045045045045 - nodes in this community are weakly interconnected._
- **Why does `chunks.jsonl（611 块，来自 77 个文档；字段 id/doc_title/section/stage/layer/tags/sources/summary/source_file/text/char_len）` connect `RAG切块层` to `知识图谱Schema`, `站外渠道风控SOP`, `站点鉴权方案`, `KB-RAG查询MCP`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Should `检索后端AB评测` be split into smaller, more focused modules?**
  _Cohesion score 0.05926251097453907 - nodes in this community are weakly interconnected._
- **Why does `main()` connect `Loop工程执行包` to `Neo4j导出`, `检索后端AB评测`, `KB-RAG查询MCP`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._

### Low-confidence Hints
_AMBIGUOUS edges — the extractor was unsure. Verify before acting on these._

- **What is the exact relationship between `mas_snapshot.json（54 DRAFT 商品 / 5 Agent / 3 已决 / 2 阻断级别经营数据快照）` and `chunks.jsonl（611 块，来自 77 个文档；字段 id/doc_title/section/stage/layer/tags/sources/summary/source_file/text/char_len）`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._