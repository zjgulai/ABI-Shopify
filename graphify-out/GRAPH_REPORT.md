# Graph Report - shopify  (2026-12-08)

## Corpus Check
- 1 files · ~149,932 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1367 nodes · 2736 edges · 92 communities (72 shown, 20 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 96 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Site App Rendering
- Ops Snapshot Validation
- T6 Multisource Intake
- Knowledge Base Index Docs
- RAG Retriever Core
- Dual-Plane Kernel Entry
- Agent Status Attribution
- Handoff Routing Dedup
- Keyword Asset Export
- MAS Ledger Kernel Core
- Owner Stakeholder Rendering
- Draft Write Control Gate
- KB Compose Manifest
- MAS Compose Manifest
- Caddy Standalone Compose
- Lark Daily Report
- Architecture Diagram Diagnostics
- Shopify API Client
- MAS Agent Cluster
- Architecture Panorama Docs
- Neo4j Feishu Export
- UCP T7 Runbooks
- Site Build Checks
- CI Governance Workflow
- KB Baseline Gate
- MAS Env Reporting
- MCP Contract Tests
- KB Site Server API
- Fulfillment VOC SOPs
- KB Runtime Env Vars
- Action Approval Packet
- KB Deploy Script
- Resource Roadmap Renderer
- KB RAG MCP Server
- Behind-Proxy Compose
- Command Palette Shell
- Snapshot Attribution Scripts
- RAG Chunk Builder
- Retrieval Eval CLI
- Lightweight KB Query
- External Input Tracker
- Loop Status Dashboard
- Stakeholder Request Pack
- Stage Overview Nodes
- Asset Table Rendering
- Lapis Design System
- T7 Preflight Script
- Rules Migration Script
- Compliance Gate Knowledge
- Sagegogo Production Entry
- Storefront Infrastructure SOPs
- SEO Audit Checks
- Static Site Compiler
- Vector Stack Compose
- Control Plane Hardening Tests
- Stage Node Map
- Growth Marketing SOPs
- Install Boundary View
- KB Convergence Inventory
- SEO Audit Checks
- Listing Agent Pilot Plan
- Approval UI Audit Findings
- Content Production SOPs
- Attribution Ad Diagnostics
- Neo4j Tuning Env
- Neo4j Service Block
- Workbench Shell Views
- KB Governance Tests
- Listing SOPs
- Vector Service Dependencies
- Vector Install Args
- Credential Hygiene Tests
- Governance Contract Root
- Container Healthcheck
- MAS Module Boundary Tests
- Deploy Artifact Tests
- P0 Leak Fix Chain
- Bot Event Listener
- Doc Integrity Tests
- Sagegogo Cert Script
- Preview Tunnel Script
- Container Entrypoint
- PRD Roadmap Matrix
- Motion System Tokens
- Agent Roster Data
- Asset Snapshot View

## God Nodes (most connected - your core abstractions)
1. `log()` - 23 edges
2. `esc()` - 22 edges
3. `create_draft()` - 21 edges
4. `compute()` - 20 edges
5. `graphql()` - 18 edges
6. `log_failure()` - 17 edges
7. `main()` - 16 edges
8. `mas` - 16 edges
9. `app` - 15 edges
10. `clean_text()` - 14 edges

## Surprising Connections (you probably didn't know these)
- `UCP Gate: Separate Human Approval for Shop Pay/AP2 Mandate, Identity Linking, Orders & Live Writes` --rationale_for--> `load_env()`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-ucp-onboarding/SKILL.md → src/mas/core/config.py
- `Canonical Skill: shopify-store-scaffold (Node 02 Liquid Theme & Custom-Data Store Initialization)` --references--> `Metafield`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-store-scaffold/SKILL.md → src/mas/core/models.py
- `Single Source of Truth Invariants (Marketplace Skills Canonical Path & Ledger-Derived Agent Status)` --rationale_for--> `append()`  [INFERRED]
  AGENTS.md → src/mas/review/store.py
- `Machine Recall + Mandatory Three-Item Human Attestation Invariant` --rationale_for--> `append()`  [EXTRACTED]
  docs/knowledge/compliance-maternal-listing-claims-review-20261030.md → src/mas/review/store.py
- `Bulk Listing Gate: GraphQL Mutation Dry-Run & Maternal/Infant Claim Compliance Review` --rationale_for--> `append()`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-bulk-listing/SKILL.md → src/mas/review/store.py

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
- **RAG + KG 混合检索与问答服务链路** — kb_build_build_rag_script, kb_rag_readme_chunks_jsonl, kb_kg_readme_graph_schema, kb_rag_kb_index_retriever_module, kb_rag_kb_index_mcp_server_module, kb_t4b生产检索启用todo_prod_vector_stack [EXTRACTED 1.00]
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
- **生产 P0 泄露修复链（热修→容器化白名单→旧入口下线）** — docs_deployment_kb_site_tencent_prod_plan_20261208_p0_source_code_exposure_defect, docs_deployment_kb_site_tencent_prod_plan_20261208_containerized_static_whitelist_fix, docs_deployment_kb_site_tencent_prod_plan_20261208_shopifykb_container, docs_deployment_kb_site_tencent_prod_plan_20261208_shopify_aibobod_com_legacy_entry [EXTRACTED 1.00]
- **MAS 只读快照数据链（8099 容器→挂载快照→公网资产视图）** — docs_deployment_kb_site_tencent_prod_plan_20261208_mas_approval_console, docs_deployment_kb_site_tencent_prod_plan_20261208_mas_snapshot_data_chain, docs_deployment_kb_site_tencent_prod_plan_20261208_shopifykb_container [INFERRED 0.85]

## Communities (92 total, 20 thin omitted)

### Community 0 - "Site App Rendering"
Cohesion: 0.07
Nodes (55): authorizationPacket(), bubble(), commandBlock(), computeAuthState(), CONFIG_COPY, coreSnapLabels, coreSnaps, coverClass() (+47 more)

### Community 1 - "Ops Snapshot Validation"
Cohesion: 0.06
Nodes (46): 独立站全自动运营蓝图(端到端), 三层AI编排架构(编排层Claude/Skill + 能力层MCP/Flow/Autopilot + 数据层GA4/VOC), 逐条动作审批包契约(owner/evidence/risk/rollback/post_check, 默认blocked_manual_approval), 运营 Agent 动作审批包执行包, 运营 Agent 只读巡检报告执行包, 只读巡检五类风险任务模型(ad_roi/activity_stock/listing_localization/voc_service/compliance_claim), 脱敏经营快照契约 abi_ops_agent_snapshot_v0.2 与敏感PII/Token禁入边界, 运营 Agent 真实/脱敏数据接入执行包 (+38 more)

### Community 2 - "T6 Multisource Intake"
Cohesion: 0.05
Nodes (45): Shopify ABI Loop Engineering 五组件执行计划, Loop A: T5 DeepSeek Provider RAG 问答验收闭环, Loop C: T7 Shopify 测试店只读与受控写闭环, Hydrogen Agent-First 脚手架与 Oxygen 部署 SOP, Hydrogen /api/mcp 内置 Storefront MCP 代理, App Bridge 四层测试金字塔 (mock-bridge -> smoke -> 测试店E2E -> 生产只读), GitHub Checkout UI Extensions 与 Polaris 工程边界, Shopify AI-Toolkit 技能 × 每节点可执行 SOP (+37 more)

### Community 3 - "Knowledge Base Index Docs"
Cohesion: 0.05
Nodes (48): 平台运营 Wiki · 社区营销与素材授权风控, KOL/UGC 素材复用授权 11 必填字段规范, 站外渠道风控 SOP (Facebook/Slickdeals/Reddit/KOL), 站外引流 8 项共通预检闸 (go/no-go), 渠道风控预检 Agent JSON 契约 (仅做预检禁自动外发), GitHub P0 官方仓库工程结构 SOP, Shopify 四类工程结构分型 (Theme/Hydrogen/App Template/UI Extension), Agent 工程三件套 (CLAUDE.md/AGENTS.md + 持久记忆 + 人审) (+40 more)

### Community 4 - "RAG Retriever Core"
Cohesion: 0.08
Nodes (20): build_index(), canonical_embedder(), canonical_store(), ChromaVectorStore, dependency_doctor(), index_text(), JsonGraphStore, load_chunks() (+12 more)

### Community 5 - "Dual-Plane Kernel Entry"
Cohesion: 0.06
Nodes (20): Nginx Reverse Proxy & ICP Filing Host-Header Gate (social.sagegogo.com), MAS Listing Approval Queue & Inspection Console (:8099 Loopback-Only + SSH Tunnel), MAS Control Plane Production Runbook (81.68.192.59), Nginx Location add_header Security Header Drop Trap (P3), Dual-Plane Repository Topology (src/mas First-Class Control Plane + kb SOP/RAG/Read-Only Portal), _access_log(), H, load_queue() (+12 more)

### Community 6 - "Agent Status Attribution"
Cohesion: 0.07
Nodes (24): 14-Day Real-Run Rework Rate Measurement Contract, Momcozy 411-Product Feishu Base Master Data & Audit, Feishu Select 50-Option Silent Truncation Trap, agents_payload(), live_stats(), compute(), _day(), _in_window() (+16 more)

### Community 7 - "Handoff Routing Dedup"
Cohesion: 0.10
Nodes (22): build_handoffs(), build_payload(), load_json(), main(), md_bool(), parse_args(), render_markdown(), build_fixture() (+14 more)

### Community 8 - "Keyword Asset Export"
Cohesion: 0.17
Nodes (28): convert(), get(), handle(), load(), main(), best_ppc_bid(), build_keyword_record(), cell() (+20 more)

### Community 9 - "MAS Ledger Kernel Core"
Cohesion: 0.14
Nodes (9): Deterministic FDA/FTC Compliance Precheck & Append-Only Status Ledger Kernel, agent_id(), log(), log_failure(), read_runs(), append(), resolve_producing_agent(), _review_agent_id() (+1 more)

### Community 10 - "Owner Stakeholder Rendering"
Cohesion: 0.11
Nodes (24): Loop Engineering Owner Review 会议包 (Loop H), Loop Engineering Route-specific 交接包模板 (Loop L), Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包 (Loop K), Loop Engineering Stakeholder 回复接收与路由包 (Loop J), Loop Engineering Stakeholder 请求包 (Loop I), Loop Engineering 外部输入等待台账 (Loop M), assignments(), build_payload() (+16 more)

### Community 11 - "Draft Write Control Gate"
Cohesion: 0.12
Nodes (16): Canonical Skill: shopify-bulk-listing (Node 03 Bulk Listing, Multi-Lang Copy & Metafields), store_domain(), _assert_draft(), create_draft(), _default_variant_id(), _finish(), _intake_gate(), precheck_view() (+8 more)

### Community 12 - "KB Compose Manifest"
Cohesion: 0.07
Nodes (29): build, cap_drop, container_name, cpus, environment, image, logging, mem_limit (+21 more)

### Community 13 - "MAS Compose Manifest"
Cohesion: 0.07
Nodes (29): context, dockerfile, MAS_ENV_FILE, build, cap_drop, container_name, name, env_file (+21 more)

### Community 14 - "Caddy Standalone Compose"
Cohesion: 0.07
Nodes (28): build, container_name, env_file, expose, image, networks, restart, context (+20 more)

### Community 15 - "Lark Daily Report"
Cohesion: 0.20
Nodes (18): api(), block_text(), build_section(), check_secrets(), delete_range(), fetch_blocks(), get_token(), insert_blocks() (+10 more)

### Community 16 - "Architecture Diagram Diagnostics"
Cohesion: 0.22
Nodes (9): band(), chip(), arrow(), box(), txt(), band(), chip(), chip() (+1 more)

### Community 17 - "Shopify API Client"
Cohesion: 0.18
Nodes (10): access_scopes(), config(), token(), _discard_orphan(), get_product(), graphql(), list_products(), paginate_products() (+2 more)

### Community 18 - "MAS Agent Cluster"
Cohesion: 0.17
Nodes (8): MAS 5-Agent Production Cluster (1 T2 Write + 4 T0 Read-Only), run(), Listing MCP 6 Offline Contract Assertions, Out-of-Repo Env & Post-Write DRAFT Readback, shopify-listing MCP Dependencies (mcp==1.26.0, requests>=2.32.0, pydantic>=2.0), create_draft_product(), get_product(), list_products(), MAS DRAFT Approval Queue Panel (#queue, GET /api/queue, Precheck Blocker Gate)

### Community 19 - "Architecture Panorama Docs"
Cohesion: 0.13
Nodes (14): ABI Operating Workbench (kb/site 19 Views), ABI & MAS Three-Layer Nine-Module Architecture Panorama, Static Site Compiler & Sanitized MAS Snapshot Bridge (kb/_build/), Loop A-N & T7 Preflight Gate Toolchain, Tencent Cloud Config Center Deployment Verification (20260630T1148), Production shopify-kb Runtime Stack (Chroma + Neo4j Behind Proxy), DEPLOY_MANIFEST & /api/deploy-status Hash Parity Contract, Shopify KB One-Click Deploy Automation & Six-Layer Gate (+6 more)

### Community 20 - "Neo4j Feishu Export"
Cohesion: 0.25
Nodes (11): apply_neo4j(), build_cypher(), cypher_literal(), load_graph(), main(), qident(), call(), load_products() (+3 more)

### Community 21 - "UCP T7 Runbooks"
Cohesion: 0.18
Nodes (15): T7 测试店 7 步受控写验收与审批回滚台账, AI-Toolkit / UCP 测试店受控写验收 Runbook, Catalog 只读发现执行包 (Loop D), Loop D Catalog 只读发现 6 类查询矩阵与 pass_catalog_readonly 门禁, Loop Engineering 总控状态面板 (Loop F), Loop A-E 状态汇总与外部输入门禁路由矩阵, #config T7 授权作战台 6 步状态阶梯与本地证据台账, T7 授权作战台 PRD 与执行 TODO (#config) (+7 more)

### Community 22 - "Site Build Checks"
Cohesion: 0.15
Nodes (7): build_checks(), _r(), score(), load_settings(), probe_optional(), run(), settings_path()

### Community 23 - "CI Governance Workflow"
Cohesion: 0.13
Nodes (14): runs-on, steps, jobs, governance, name, on, pull_request, push (+6 more)

### Community 24 - "KB Baseline Gate"
Cohesion: 0.27
Nodes (12): build(), check(), chunk_stats(), count_copies(), count_md(), fail(), git_state(), kg_counts() (+4 more)

### Community 25 - "MAS Env Reporting"
Cohesion: 0.18
Nodes (10): load_env(), report_path(), main(), fetch(), main(), run(), fetch(), main() (+2 more)

### Community 26 - "MCP Contract Tests"
Cohesion: 0.16
Nodes (6): test_core_does_not_import_listing_mcp(), test_core_does_not_import_mcp(), test_input_model_has_no_status_field(), test_no_dangerous_tool_names(), test_tool_surface_is_exactly_three(), _tool_names()

### Community 27 - "KB Site Server API"
Cohesion: 0.21
Nodes (9): KB Site Flask Key-Forwarding & Shared kb_index Runtime Dependencies, chat(), deploy_status(), _deploy_status_file(), health(), idx(), is_safe_static_path(), st() (+1 more)

### Community 28 - "Fulfillment VOC SOPs"
Cohesion: 0.18
Nodes (10): 全域增长数据归因 SOP, OMS/CIS/WMS + 海外仓 (菜鸟/FBA/WFS) + Shopify Flow 履约底座, 08-订单履约与供应链 (Stage Overview), 订单履约与库存同步 SOP, 四层库存同步模型与 activity_stock_guard 活动水位闸, 09-客户与会员运营 (Stage Overview), Store AI + Storefront MCP + 全球会员中心与 AI 舆情体系, 客户会员与 VOC 闭环 SOP (+2 more)

### Community 29 - "KB Runtime Env Vars"
Cohesion: 0.14
Nodes (14): environment, HF_ENDPOINT, HF_HOME, KB_EMBEDDER, KB_GRAPH_BACKEND, KB_GRAPH_IMPORT_ON_START, KB_RUNTIME_BUILD_ON_START, KB_RUNTIME_BUILD_REQUIRED (+6 more)

### Community 30 - "Action Approval Packet"
Cohesion: 0.27
Nodes (9): build_packet(), build_packets(), expected_value(), load_json(), main(), md_escape(), parse_args(), render_markdown() (+1 more)

### Community 31 - "KB Deploy Script"
Cohesion: 0.27
Nodes (9): ABI Intelligent Store Product Value & Charter Report, Three-Tier DTC AI Operating OS Value Pyramid (Execution / Management / Strategy), check_tracked_clean(), die(), log(), run_local_rebuild(), deploy_shopify_kb.sh script, sha256_file() (+1 more)

### Community 32 - "Resource Roadmap Renderer"
Cohesion: 0.26
Nodes (8): Loop Engineering 资源投入路线图 (Loop G), P0/P1 五类外部真实输入与每周 Owner Review 投入清单, build_payload(), load_json(), main(), md_bool(), parse_args(), render_markdown()

### Community 33 - "KB RAG MCP Server"
Cohesion: 0.23
Nodes (5): Canonical Skill: kb-rag-query (Cross-Cutting RAG + KG CLI Retrieval), kb_ask(), kb_search(), kb_status(), r()

### Community 34 - "Behind-Proxy Compose"
Cohesion: 0.15
Nodes (12): networks, ports, deploy, profiles, replicas, networks, shared_proxy, services (+4 more)

### Community 35 - "Command Palette Shell"
Cohesion: 0.24
Nodes (9): addCopyButtons(), animateNumbers(), buildItems(), copyText(), currentView(), exec(), render(), schedule() (+1 more)

### Community 36 - "Snapshot Attribution Scripts"
Cohesion: 0.24
Nodes (5): get(), main(), main(), print_hit(), main()

### Community 37 - "RAG Chunk Builder"
Cohesion: 0.24
Nodes (9): Manifest-First (1) Duplicate Cleanup & RAG Doubling Guard (Decision C), Nowledge Mem Strict 'shopify' Space Isolation (Decision A), Agent Memory & Knowledge Graph Construction Plan v2 (Producer-First), chunks_from(), parse_fm(), should_index_md(), strip_emoji(), _rag/chunks.jsonl 切块数据层 (676 块 / 96 文档, 含 stage/tags/sources 元数据) (+1 more)

### Community 38 - "Retrieval Eval CLI"
Cohesion: 0.27
Nodes (7): build_and_eval(), main(), evaluate(), hit_ok(), jsonable(), main(), print_report()

### Community 39 - "Lightweight KB Query"
Cohesion: 0.30
Nodes (7): g_index(), load_chunks(), load_graph(), main(), relate(), TFIDF, toks()

### Community 40 - "External Input Tracker"
Cohesion: 0.32
Nodes (7): build_ledger_items(), build_payload(), load_json(), main(), md_bool(), parse_args(), render_markdown()

### Community 41 - "Loop Status Dashboard"
Cohesion: 0.30
Nodes (7): build_payload(), enrich_loop(), main(), md_bool(), parse_args(), read_text(), render_markdown()

### Community 42 - "Stakeholder Request Pack"
Cohesion: 0.32
Nodes (7): build_messages(), build_payload(), load_json(), main(), md_bool(), parse_args(), render_markdown()

### Community 43 - "Stage Overview Nodes"
Cohesion: 0.25
Nodes (9): Sidekick Pulse + Shopify Functions CRO 实验闭环, 06-转化优化CRO (Stage Overview), GA4/GTM + UTM + BigQuery 数据归因底座, 07-数据与归因 (Stage Overview), GitHub Shopify App 与 MCP 工程实践, Shopify App 四层自动化架构 (Shell / API Adapter / Domain Service / Agent Facade), 00-09 节点 Skill 化与运营 Agent 编排流水线 (draft->review->approve->execute->audit), 10-自动化编排 (Stage Overview) (+1 more)

### Community 44 - "Asset Table Rendering"
Cohesion: 0.49
Nodes (10): esc(), money(), passes(), pill(), render(), renderDecisions(), renderFilters(), renderReports() (+2 more)

### Community 45 - "Lapis Design System"
Cohesion: 0.20
Nodes (7): Lapis 矿物蓝阶（基色 600 = #586B9F）, 命令面板规范（⌘K/Ctrl+K 模糊搜索 19 视图 + 动作）, 暗色主题（html data-theme + localStorage abi-theme）, 青金石精密（Mineral Precision）设计系统, 首屏内联主题脚本（localStorage abi-theme → data-theme）, 命令面板 DOM 实现（#cmdkScrim / #cmdkInput / #cmdkList）, 资源加载顺序（tokens→app→shell→assets→ui.css；kb_data→app→assets→install→shell.js）

### Community 46 - "T7 Preflight Script"
Cohesion: 0.38
Nodes (7): build_report(), command_check(), parse_semver(), path_check(), run_version(), validate_store_domain(), version_ok()

### Community 47 - "Rules Migration Script"
Cohesion: 0.27
Nodes (6): build(), _find_line(), fingerprint(), load_statements(), main(), _pick_cell()

### Community 49 - "Compliance Gate Knowledge"
Cohesion: 0.22
Nodes (7): Listing Agent v1.1 Pre-Create Intake Gate Architecture, MAS Production Append-Only JSONL Ledgers (/data/runs.jsonl & review_decisions.jsonl), Precheck ALLOWLIST_CONTEXT Swallow & Soft-P0 Misclassification Defects, Four-Agency Regulatory Thread Matrix (FDA / FTC / CPSC / EPA), US Maternal Listing Claims Compliance Precheck Knowledge Base, MAS Ledger Misattribution & Silent Failure Omission Pitfalls (P1/P2/P6), Shopify Weekly Retrospective & 82-Item Backlog (2026-11-02)

### Community 50 - "Sagegogo Production Entry"
Cohesion: 0.22
Nodes (10): 443 default_server 兜底（ssl_reject_handshake）, certbot webroot 证书续期, 图谱增量同步（graphify --update）, is_safe_static_path 静态白名单, MAS 审批台（shopifymas 容器，127.0.0.1:8099）, MAS 只读快照数据链（8099 容器→挂载快照→公网资产视图）, 回滚演练（ln -sfn + nginx reload）, shopify.sagegogo.com 生产入口 (+2 more)

### Community 51 - "Storefront Infrastructure SOPs"
Cohesion: 0.22
Nodes (9): Momcozy 多区域站群与多渠道 DTC 协同矩阵, 00-战略与定位 (宪法层节点), GitHub Hydrogen 与 Liquid Theme 工程选型实践, 多区域 Shopify 站群架构与自动化发布流水线 (Functions/CMS/K8s), 02-建站与基础设施, Shopify 2026 代理式商务技术栈 (Spring '26), Shopify MCP 家族 (Storefront/Dev/Catalog/AI Toolkit) 与 Sidekick Extensions, UCP (Universal Commerce Protocol) 与 Catalog API 发现层 (+1 more)

### Community 52 - "SEO Audit Checks"
Cohesion: 0.27
Nodes (4): audit(), _is_placeholder(), score(), _strip_html()

### Community 53 - "Static Site Compiler"
Cohesion: 0.31
Nodes (6): clean_no_emoji(), clip(), load_json(), _load_live_agents(), parse(), table_rows()

### Community 54 - "Vector Stack Compose"
Cohesion: 0.22
Nodes (8): name, name, name, services, volumes, kb_hf_cache, kb_neo4j_data, kb_neo4j_logs

### Community 56 - "Stage Node Map"
Cohesion: 0.29
Nodes (6): Accio Work x Shopify 上下游协作 SOP, Accio 选品实操 SOP 与母婴需求 Brief 模板, 选品数据层三件套 (星图竞品价格带 + Sorftime/Semrush市占 + Reddit VOC声量), 01-选品与市场调研, 独立站 0 到 1 建站 7 阶段检查 SOP, 03-商品上架与Listing

### Community 57 - "Growth Marketing SOPs"
Cohesion: 0.29
Nodes (6): AI 素材生产与授权 SOP (Brief->脚本->分镜->生成->标注->入库), Creator Store Front 联盟红人分销模型, 独立站全域流量增长 SOP (Platform Operations Wiki), Reddit GEO 问答资产与 Meta Andromeda 语义多样性素材策略, 站外增长 Agent 编排契约 (只出草案与追踪计划、禁自动发布), 站外全域增长组合 SOP (冷启动/内容复用/旺季T-90)

### Community 58 - "Install Boundary View"
Cohesion: 0.50
Nodes (7): card(), esc(), installBlock(), isMcp(), render(), scopesText(), tier()

### Community 59 - "KB Convergence Inventory"
Cohesion: 0.25
Nodes (5): Deployment Modes A/B/C (Standalone Caddy, Host Nginx 127.0.0.1:8088, Vector bge+Chroma+Neo4j), Isolated Docker Deployment Topology (shopify-kb on 101.34.52.232 / platform.shopify.lute-tlz-dddd.top), Claude Code 7-Skill Domain Catalog (Nodes 02, 03, 06, 08, 10 & Cross-Cutting RAG), Shopify AI KB Convergence Inventory (128 Docs, 688 Chunks, 260 Entities, 785 Relations), KB Maintenance Pipeline (Source Intake -> Node Docs -> _kg -> _rag + kb_data.js -> Self-Check)

### Community 60 - "SEO Audit Checks"
Cohesion: 0.36
Nodes (4): audit(), score(), _strip_html(), _tokens()

### Community 61 - "Listing Agent Pilot Plan"
Cohesion: 0.33
Nodes (5): 飞书接入交付分级与降级规则 (L1通知链接 vs L2双向回调), Momcozy Shopify 单店试点方案 (PMO Pilot Plan), Listing 两周质量闸门 (<20% Agent返工率 & >=5真实提案/周), Listing 确定性机器预检 8 项清单, MAS 第一岗位 Listing Agent v0 契约

### Community 62 - "Approval UI Audit Findings"
Cohesion: 0.29
Nodes (5): 经营台知识块计数动态对齐修复 (795 vs 1590 修正), Shopify MAS 三块 UI 走查审计 (经营台/审批台/汇报层), kbChunkCount dynamic counter (kb/site/app.js), decide (src/mas/review/index.html), markPanelFailed (src/mas/review/index.html)

### Community 63 - "Content Production SOPs"
Cohesion: 0.29
Nodes (7): DTC 品牌战略与全域内容营销闭环模型, 00节点结构化战略字段 (target_market/core_audience/pain_itch_gain/manual_review_gate), 内部广告素材库与 AIGC 图生视频情绪公式流水线, 04-内容与素材生产, Shopify Campaign Autopilot 与自建广告中台协同, 05-营销与引流, 中文社媒 (小红书/抖音) 独立站案例入库 SOP

### Community 64 - "Attribution Ad Diagnostics"
Cohesion: 0.33
Nodes (6): HOME 页 SEO 与落地页承接 SOP, 独立站 HOME 页 7 模块 SEO 与 3 秒视觉 CRO, 渠道流量意图分层承接接口 (traffic_intent + content_asset_id), 全域统一归因字段契约 (UTM / creator_id / coupon_code), 广告诊断 SOP, Placement / Search Term / Impression Share 三维广告诊断规则

### Community 65 - "Neo4j Tuning Env"
Cohesion: 0.29
Nodes (7): NEO4J_AUTH, NEO4J_dbms_security_procedures_unrestricted, NEO4J_PLUGINS, NEO4J_server_memory_heap_initial__size, NEO4J_server_memory_heap_max__size, NEO4J_server_memory_pagecache_size, environment

### Community 66 - "Neo4j Service Block"
Cohesion: 0.29
Nodes (7): container_name, expose, image, networks, restart, volumes, neo4j

### Community 67 - "Workbench Shell Views"
Cohesion: 0.29
Nodes (5): 19 视图 SPA（四大导航组：经营与增长/流程与知识/技术与风控/智能体与资产）, DeepSeek 知识问答助手（API Key 仅存浏览器不写服务器）, T7 测试店授权作战台（本地授权包 + localStorage 证据台账）, 架构图资产（panorama-all-products / architecture / panorama.png）, kb/site index.html 单页外壳

### Community 68 - "KB Governance Tests"
Cohesion: 0.33
Nodes (3): _load_module_from_path(), TestKbAndRepoGovernance, TestLegacySuites

### Community 69 - "Listing SOPs"
Cohesion: 0.33
Nodes (4): Listing 关键词资产库全量导出 (801行 x 42列结构化资产), Listing Agent 结构化输入输出契约 (禁编造事实/显式输出fact_gaps), Listing 内容工厂 SOP, export_listing_keyword_assets.py (3种 row_layout 关键词导出脚本)

### Community 70 - "Vector Service Dependencies"
Cohesion: 0.33
Nodes (6): build, depends_on, volumes, neo4j, condition, app

### Community 71 - "Vector Install Args"
Cohesion: 0.33
Nodes (6): HF_ENDPOINT, INSTALL_VECTOR_EXTRAS, KB_EMBEDDER, KB_ST_MODEL, KB_VECTOR_STORE, args

### Community 73 - "Governance Contract Root"
Cohesion: 0.40
Nodes (4): AGENTS.md — 架构契约与智能体协作规范, Mandatory Pre-Commit Verification Gates (unittest Governance Suite + kb_baseline --check), Shopify ABI & MAS 控制面仓库总览 (README.md), Three-Command Offline Verification Gates (unittest, kb_baseline --check, lark_daily_report --selftest)

### Community 74 - "Container Healthcheck"
Cohesion: 0.40
Nodes (5): interval, retries, test, timeout, healthcheck

## Knowledge Gaps
- **73 isolated node(s):** `人+AI 双用 YAML Frontmatter 与来源标注规范`, `平台运营 Wiki · 社区营销与素材授权风控`, `平台运营 Wiki · DTC 增长团队协作 SOP`, `GitHub P0 官方仓库工程结构 SOP`, `kb/_build/build_rag.py (RAG 切块构建脚本)` (+68 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 445 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `main()` connect `UCP T7 Runbooks` to `T6 Multisource Intake`, `Snapshot Attribution Scripts`, `Stage Overview Nodes`, `T7 Preflight Script`, `Architecture Panorama Docs`, `Neo4j Feishu Export`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._
- **What connects `人+AI 双用 YAML Frontmatter 与来源标注规范`, `平台运营 Wiki · 社区营销与素材授权风控`, `平台运营 Wiki · DTC 增长团队协作 SOP` to the rest of the system?**
  _73 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Site App Rendering` be split into smaller, more focused modules?**
  _Cohesion score 0.06821787414066631 - nodes in this community are weakly interconnected._
- **Why does `main()` connect `T6 Multisource Intake` to `Content Production SOPs`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._
- **Should `Ops Snapshot Validation` be split into smaller, more focused modules?**
  _Cohesion score 0.056107539450613676 - nodes in this community are weakly interconnected._
- **Why does `_rag/chunks.jsonl 切块数据层 (676 块 / 96 文档, 含 stage/tags/sources 元数据)` connect `RAG Chunk Builder` to `KB Baseline Gate`, `KB RAG MCP Server`, `Knowledge Base Index Docs`, `RAG Retriever Core`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._
- **Should `T6 Multisource Intake` be split into smaller, more focused modules?**
  _Cohesion score 0.05384150030248034 - nodes in this community are weakly interconnected._