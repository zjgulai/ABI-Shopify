# Graph Report - shopify  (2026-12-09)

## Corpus Check
- 266 files · ~163,826 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 23 file(s) not represented in the graph (top: (none) 8, .example 4, .conf 4)

## Summary
- 1449 nodes · 2850 edges · 79 communities (53 shown, 26 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 90 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Site App Rendering
- Ops Snapshot Validation
- Knowledge Base Index Docs
- RAG Retriever Core
- Agent Status Attribution
- Handoff Routing Dedup
- KB Site Server API
- T6 Multisource Intake
- Retrieval Eval CLI
- Draft Write Control Gate
- Fulfillment VOC SOPs
- Static Site Compiler
- Resource Roadmap Renderer
- Keyword Asset Export
- UCP T7 Runbooks
- Dual-Plane Kernel Entry
- Lark Daily Report
- KB Baseline Gate
- Draft Write Control Gate
- KB Compose Manifest
- MAS Compose Manifest
- Caddy Standalone Compose
- MAS Env Reporting
- MAS Ledger Kernel Core
- Architecture Diagram Diagnostics
- Dual-Plane Kernel Entry
- Site Build Checks
- Draft Write Control Gate
- CI Governance Workflow
- KB Runtime Env Vars
- KB Deploy Script
- Behind-Proxy Compose
- KB Governance Tests
- Offline Safety Regression Tests
- Sagegogo Production Entry
- MAS Ledger Kernel Core
- Offline Safety Regression Tests
- Asset Table Rendering
- Lapis Design System
- Operational Script Boundaries
- Storefront Infrastructure SOPs
- Offline Safety Regression Tests
- Vector Stack Compose
- Control Plane Hardening Tests
- Stage Node Map
- Growth Marketing SOPs
- Install Boundary View
- KB Convergence Inventory
- Offline Safety Regression Tests
- Listing Agent Pilot Plan
- Approval UI Audit Findings
- Content Production SOPs
- Neo4j Tuning Env
- Neo4j Service Block
- Workbench Shell Views
- MAS Env Reporting
- Listing SOPs
- Vector Service Dependencies
- Vector Install Args
- Credential Hygiene Tests
- Offline Safety Regression Tests
- Container Healthcheck
- Deploy Artifact Tests
- P0 Leak Fix Chain
- Bot Event Listener
- Governance Contract Root
- Sagegogo Cert Script
- Preview Tunnel Script
- Container Entrypoint
- PRD Roadmap Matrix
- Motion System Tokens
- Agent Roster Data
- Asset Snapshot View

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
10. `log_failure()` - 14 edges

## Surprising Connections (you probably didn't know these)
- `UCP Gate: Separate Human Approval for Shop Pay/AP2 Mandate, Identity Linking, Orders & Live Writes` --rationale_for--> `load_env()`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-ucp-onboarding/SKILL.md → src/mas/core/config.py
- `Canonical Skill: shopify-bulk-listing (Node 03 Bulk Listing, Multi-Lang Copy & Metafields)` --references--> `Metafield`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-bulk-listing/SKILL.md → src/mas/core/models.py
- `Canonical Skill: shopify-store-scaffold (Node 02 Liquid Theme & Custom-Data Store Initialization)` --references--> `Metafield`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-store-scaffold/SKILL.md → src/mas/core/models.py
- `Canonical Skill: shopify-bulk-listing (Node 03 Bulk Listing, Multi-Lang Copy & Metafields)` --implements--> `create_draft_product()`  [INFERRED]
  kb/marketplace/plugins/shopify-ai-kb/skills/shopify-bulk-listing/SKILL.md → src/mas/listing_mcp/server.py
- `Fail-Closed Security Redlines (Out-of-Repo Secrets, Pre-Write _intake_gate, Cursor Pagination & RAG/Static Allowlists)` --rationale_for--> `load_env()`  [INFERRED]
  AGENTS.md → src/mas/core/config.py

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
- **生产 P0 泄露修复链（热修→容器化白名单→旧入口下线）** — docs_deployment_kb_site_tencent_prod_plan_20261208_p0_source_code_exposure_defect, docs_deployment_kb_site_tencent_prod_plan_20261208_containerized_static_whitelist_fix, docs_deployment_kb_site_tencent_prod_plan_20261208_shopifykb_container, docs_deployment_kb_site_tencent_prod_plan_20261208_shopify_aibobod_com_legacy_entry [EXTRACTED 1.00]
- **RAG + KG 混合检索与问答服务链路** — kb_build_build_rag_script, kb_rag_readme_chunks_jsonl, kb_kg_readme_graph_schema, kb_rag_kb_index_retriever_module, kb_rag_kb_index_mcp_server_module, kb_t4b生产检索启用todo_prod_vector_stack [EXTRACTED 1.00]
- **Fail-Closed Control Plane & Repository Governance Contract (AGENTS.md -> Code & Test Gates)** — agents_fail_closed_security_redlines, agents_single_source_of_truth_invariants, src_mas_core_draft_intake_gate, src_mas_core_draft_create_draft, src_mas_core_shopify_paginate_products, src_mas_status_compute, kb_build_build_rag_should_index_md, kb_site_server_is_safe_static_path, tests_test_governance_suite, scripts_kb_baseline_check [EXTRACTED 1.00]
- **Shopify 2026 代理式商务技术底座 (UCP + Catalog + Hydrogen + MCP)** — kb_02_建站与基础设施_shopify代理式商务技术栈2026_agentic_commerce_stack_2026, kb_02_建站与基础设施_shopify代理式商务技术栈2026_ucp_and_catalog_api, kb_02_建站与基础设施_shopify代理式商务技术栈2026_shopify_mcp_family_and_sidekick, kb_02_建站与基础设施_hydrogen脚手架sop_hydrogen_scaffold_sop, kb_02_建站与基础设施_hydrogen脚手架sop_storefront_mcp_proxy, drafts_analysis_shopify_loop_engineering_plan_20260701_t7_controlled_write_loop [EXTRACTED 1.00]
- **Shopify AI 能力地图、三层工具选型与开源仓库安全边界体系** — kb_90_ai能力地图_readme_doc, kb_90_ai能力地图_ai开店10步工具链映射_doc, kb_90_ai能力地图_ai工具选型_每节点_doc, kb_90_ai能力地图_ai_toolkit技能sop_每节点_doc, kb_90_ai能力地图_github开源仓库萃取_doc, kb_91_合规与风控_github开源仓库安全与授权边界_doc [EXTRACTED 1.00]
- **T6 多源视频编目、浏览器归属复核与内容级/转写级深度萃取体系** — kb_90_ai能力地图_t6多源深挖执行队列_doc, kb_90_ai能力地图_视频深度萃取_模板与说明_doc, kb_90_ai能力地图_视频深度萃取_精选_doc, kb_90_ai能力地图_视频深度萃取_achampton_ai与履约小批次_doc, kb_90_ai能力地图_视频深度萃取_全流程长课与战略访谈_doc, kb_90_ai能力地图_视频深度萃取_cro诊断与高收入话术识别_doc, kb_90_ai能力地图_视频深度萃取_appstheme与中文建站教程_doc [EXTRACTED 1.00]
- **T7 测试店预检、受控写验收与 UCP/Catalog 分层授权门禁链** — kb_10_自动化编排_t7授权作战台prd与执行todo_doc, kb_10_自动化编排_t7测试店授权前置包_doc, kb_tools_t7_test_store_preflight_main, kb_10_自动化编排_ai_toolkit_ucp测试店受控写验收runbook_doc, kb_10_自动化编排_catalog只读发现执行包_doc, kb_10_自动化编排_ucp接入sop_doc [EXTRACTED 1.00]
- **独立站 CRO 承接、全域数据归因、履约库存同步与会员 VOC 经营闭环** — kb_06_转化优化cro_平台运营wiki_home页seo与落地页承接sop_doc, kb_07_数据与归因_平台运营wiki_全域增长数据归因sop_doc, kb_07_数据与归因_广告诊断sop_doc, kb_08_订单履约与供应链_订单履约与库存同步sop_doc, kb_09_客户与会员运营_客户会员与voc闭环sop_doc, kb_10_自动化编排_readme_stage_10_orchestration [INFERRED 0.85]
- **知识库元数据治理、多源覆盖审计与作战台交付体系** — kb_meta_frontmatter模板_yaml_schema, kb_meta_分类体系_taxonomy_chunking, kb_meta_信息源清单_10_sources_registry, kb_meta_覆盖矩阵_source_stage_matrix, kb_build_build_site_data_script, kb_site_readme_ops_workbench [INFERRED 0.85]
- **ABI KB Site Cloud RAG Deployment & Release Verification Pipeline** — kb_site_部署sop_isolated_docker_topology, kb_site_部署sop_deployment_modes_abc, kb_site_部署sop_release_and_shared_env_workflow, scripts_deploy_shopify_kb, kb_迭代方案与prd_todo_t4_production_rag_architecture [INFERRED 0.85]
- **MAS 只读快照数据链（8099 容器→挂载快照→公网资产视图）** — docs_deployment_kb_site_tencent_prod_plan_20261208_mas_approval_console, docs_deployment_kb_site_tencent_prod_plan_20261208_mas_snapshot_data_chain, docs_deployment_kb_site_tencent_prod_plan_20261208_shopifykb_container [INFERRED 0.85]
- **MAS 只读快照数据链（8099 容器→挂载快照→公网资产视图）** — kb_site_index_资产快照视图, kb_site_index_安全边界声明 [INFERRED 0.85]
- **ABI 全链路写操作人审闸与站外风控治理闭环** — kb_prd_abi智能化独立站_hil_governance, kb_codex交接执行手册_redlines, kb_91_合规与风控_平台运营wiki_社区营销与素材授权风控_human_review_gate, kb_91_合规与风控_站外渠道风控sop_risk_agent_contract, kb_92_组织与sop_readme_agent_engineering_triad [INFERRED 0.95]
- **ABI Public Workbench Zero-Secret Build, Snapshot & Verified Release Pipeline** — docs_architecture_architecture_shopify_abi_mas_panorama_stable_abi_workbench, docs_superpowers_plans_2026_06_30_shopify_config_center_static_auth_boundary, docs_deployment_2026_06_30_shopify_deploy_automation_deploy_status_contract, kb_build_build_site_data, scripts_deploy_shopify_kb [INFERRED 0.95]
- **青金石设计系统从规范到 index.html 的落地链** — kb_site_design_青金石精密设计系统, kb_site_design_lapis矿物蓝阶, kb_site_design_落地映射, kb_site_design_暗色主题, kb_site_index_资源加载顺序, kb_site_index_主题内联脚本, kb_site_index_命令面板dom [INFERRED 0.95]
- **MAS DRAFT-Only Product Creation, T0 Read-Only Inspection & Human Review Loop** — src_mas_listing_mcp_readme_narrow_mcp_boundary, src_mas_listing_mcp_server_create_draft_product, src_mas_review_index_approval_queue_panel, src_mas_review_index_t0_inspection_panels, src_mas_review_index_decide_action [INFERRED 0.95]

## Communities (79 total, 26 thin omitted)

### Community 0 - "Site App Rendering"
Cohesion: 0.07
Nodes (55): authorizationPacket(), bubble(), commandBlock(), computeAuthState(), CONFIG_COPY, coreSnapLabels, coreSnaps, coverClass() (+47 more)

### Community 1 - "Ops Snapshot Validation"
Cohesion: 0.05
Nodes (47): 独立站全自动运营蓝图(端到端), 三层AI编排架构(编排层Claude/Skill + 能力层MCP/Flow/Autopilot + 数据层GA4/VOC), 逐条动作审批包契约(owner/evidence/risk/rollback/post_check, 默认blocked_manual_approval), 运营 Agent 动作审批包执行包, 运营 Agent 只读巡检报告执行包, 只读巡检五类风险任务模型(ad_roi/activity_stock/listing_localization/voc_service/compliance_claim), 脱敏经营快照契约 abi_ops_agent_snapshot_v0.2 与敏感PII/Token禁入边界, 运营 Agent 真实/脱敏数据接入执行包 (+39 more)

### Community 2 - "Knowledge Base Index Docs"
Cohesion: 0.05
Nodes (48): 平台运营 Wiki · 社区营销与素材授权风控, KOL/UGC 素材复用授权 11 必填字段规范, 站外渠道风控 SOP (Facebook/Slickdeals/Reddit/KOL), 站外引流 8 项共通预检闸 (go/no-go), 渠道风控预检 Agent JSON 契约 (仅做预检禁自动外发), GitHub P0 官方仓库工程结构 SOP, Shopify 四类工程结构分型 (Theme/Hydrogen/App Template/UI Extension), Agent 工程三件套 (CLAUDE.md/AGENTS.md + 持久记忆 + 人审) (+40 more)

### Community 3 - "RAG Retriever Core"
Cohesion: 0.07
Nodes (20): build_index(), canonical_embedder(), canonical_store(), ChromaVectorStore, dependency_doctor(), index_text(), JsonGraphStore, load_chunks() (+12 more)

### Community 4 - "Agent Status Attribution"
Cohesion: 0.07
Nodes (29): Hydrogen Agent-First 脚手架与 Oxygen 部署 SOP, Hydrogen /api/mcp 内置 Storefront MCP 代理, Canonical Skill: shopify-hydrogen-scaffold (Node 02 Agent-First Headless Storefront, /api/mcp & Oxygen), Canonical Skill: shopify-store-scaffold (Node 02 Liquid Theme & Custom-Data Store Initialization), agents_payload(), resolve_producing_agent(), compute(), _day() (+21 more)

### Community 5 - "Handoff Routing Dedup"
Cohesion: 0.07
Nodes (33): Loop Engineering Route-specific 交接包模板 (Loop L), Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包 (Loop K), Loop Engineering Stakeholder 回复接收与路由包 (Loop J), Loop Engineering 外部输入等待台账 (Loop M), build_ledger_items(), build_payload(), load_json(), main() (+25 more)

### Community 6 - "KB Site Server API"
Cohesion: 0.05
Nodes (34): ABI Operating Workbench (kb/site 19 Views), Tencent Cloud Config Center Deployment Verification (20260630T1148), Production shopify-kb Runtime Stack (Chroma + Neo4j Behind Proxy), DEPLOY_MANIFEST & /api/deploy-status Hash Parity Contract, Shopify KB One-Click Deploy Automation & Six-Layer Gate, Forest Emerald Light/Dark Token System & Card-in-Card Ban, Hash-Router P0 Interactive Fixes (go() Routing, #modal/#lightbox, #queue Top), Impeccable 24-View UI Refactor & Forest Emerald Design System PRD (+26 more)

### Community 7 - "T6 Multisource Intake"
Cohesion: 0.06
Nodes (41): Shopify ABI Loop Engineering 五组件执行计划, Loop A: T5 DeepSeek Provider RAG 问答验收闭环, Loop C: T7 Shopify 测试店只读与受控写闭环, App Bridge 四层测试金字塔 (mock-bridge -> smoke -> 测试店E2E -> 生产只读), GitHub Checkout UI Extensions 与 Polaris 工程边界, Shopify AI-Toolkit 技能 × 每节点可执行 SOP, Shopify AI-Toolkit 技能组(Admin/Storefront/Dev查询、Liquid/Hydrogen、Functions、Polaris扩展), GitHub 开源仓库萃取(Shopify 工程仓库 · AI · Agent 工具) (+33 more)

### Community 8 - "Retrieval Eval CLI"
Cohesion: 0.07
Nodes (31): main(), print_hit(), build_and_eval(), main(), evaluate(), hit_ok(), jsonable(), main() (+23 more)

### Community 9 - "Draft Write Control Gate"
Cohesion: 0.05
Nodes (27): Nginx Reverse Proxy & ICP Filing Host-Header Gate (social.sagegogo.com), Listing Agent v1.1 Pre-Create Intake Gate Architecture, 14-Day Real-Run Rework Rate Measurement Contract, MAS Production Append-Only JSONL Ledgers (/data/runs.jsonl & review_decisions.jsonl), MAS Control Plane Production Runbook (81.68.192.59), Precheck ALLOWLIST_CONTEXT Swallow & Soft-P0 Misclassification Defects, Four-Agency Regulatory Thread Matrix (FDA / FTC / CPSC / EPA), US Maternal Listing Claims Compliance Precheck Knowledge Base (+19 more)

### Community 10 - "Fulfillment VOC SOPs"
Cohesion: 0.07
Nodes (34): Sidekick Pulse + Shopify Functions CRO 实验闭环, 06-转化优化CRO (Stage Overview), HOME 页 SEO 与落地页承接 SOP, 独立站 HOME 页 7 模块 SEO 与 3 秒视觉 CRO, 渠道流量意图分层承接接口 (traffic_intent + content_asset_id), GA4/GTM + UTM + BigQuery 数据归因底座, 07-数据与归因 (Stage Overview), 全域统一归因字段契约 (UTM / creator_id / coupon_code) (+26 more)

### Community 11 - "Static Site Compiler"
Cohesion: 0.07
Nodes (25): clean_no_emoji(), clip(), load_json(), _load_live_agents(), parse(), table_rows(), apply_neo4j(), build_cypher() (+17 more)

### Community 12 - "Resource Roadmap Renderer"
Cohesion: 0.08
Nodes (29): Loop Engineering Owner Review 会议包 (Loop H), Loop Engineering Stakeholder 请求包 (Loop I), Loop Engineering 总控状态面板 (Loop F), Loop A-E 状态汇总与外部输入门禁路由矩阵, Loop Engineering 资源投入路线图 (Loop G), P0/P1 五类外部真实输入与每周 Owner Review 投入清单, build_payload(), enrich_loop() (+21 more)

### Community 13 - "Keyword Asset Export"
Cohesion: 0.17
Nodes (28): convert(), get(), handle(), load(), main(), best_ppc_bid(), build_keyword_record(), cell() (+20 more)

### Community 14 - "UCP T7 Runbooks"
Cohesion: 0.11
Nodes (25): T7 测试店 7 步受控写验收与审批回滚台账, AI-Toolkit / UCP 测试店受控写验收 Runbook, Catalog 只读发现执行包 (Loop D), Loop D Catalog 只读发现 6 类查询矩阵与 pass_catalog_readonly 门禁, #config T7 授权作战台 6 步状态阶梯与本地证据台账, T7 授权作战台 PRD 与执行 TODO (#config), T7 测试店授权前置包 (Loop C Preflight), 测试店创建 (abi-t7-smoke) 与 A-F 现场授权前置清单 (+17 more)

### Community 15 - "Dual-Plane Kernel Entry"
Cohesion: 0.11
Nodes (13): _access_log(), H, load_queue(), Production Agent Roster & Rework Ledger Panel (#roster -> GET /api/agents), MAS Append-Only Review Decision Handler (decide -> POST /api/decide), Review Console Data Orchestrator (loadAll: /api/queue, /api/agents, /api/audit, /api/seo, /api/dedup, /api/site), T0 Read-Only Inspection Panels (#audit, #seo, #dedup, #site -> GET /api/audit, /api/seo, /api/dedup, /api/site), _load_rules() (+5 more)

### Community 16 - "Lark Daily Report"
Cohesion: 0.15
Nodes (21): Static Site Compiler & Sanitized MAS Snapshot Bridge (kb/_build/), get(), main(), api(), block_text(), build_section(), check_secrets(), delete_range() (+13 more)

### Community 17 - "KB Baseline Gate"
Cohesion: 0.12
Nodes (24): AGENTS.md — 架构契约与智能体协作规范, Mandatory Pre-Commit Verification Gates (unittest Governance Suite + kb_baseline --check), chunks_from(), main(), parse_fm(), should_index_md(), strip_emoji(), _rag/chunks.jsonl 切块数据层 (611 块 / 77 文档, 含 stage/tags/sources 元数据) (+16 more)

### Community 18 - "Draft Write Control Gate"
Cohesion: 0.14
Nodes (14): access_scopes(), _assert_draft(), create_draft(), _default_variant_id(), _discard_orphan(), _finish(), _intake_gate(), precheck_view() (+6 more)

### Community 19 - "KB Compose Manifest"
Cohesion: 0.07
Nodes (29): build, cap_drop, container_name, cpus, environment, image, logging, mem_limit (+21 more)

### Community 20 - "MAS Compose Manifest"
Cohesion: 0.07
Nodes (29): context, dockerfile, MAS_ENV_FILE, build, cap_drop, container_name, name, env_file (+21 more)

### Community 21 - "Caddy Standalone Compose"
Cohesion: 0.07
Nodes (28): build, container_name, env_file, expose, image, networks, restart, context (+20 more)

### Community 22 - "MAS Env Reporting"
Cohesion: 0.14
Nodes (13): main(), agent_id(), log(), log_failure(), read_runs(), report_path(), main(), main() (+5 more)

### Community 24 - "Architecture Diagram Diagnostics"
Cohesion: 0.24
Nodes (9): band(), chip(), arrow(), box(), txt(), band(), chip(), chip() (+1 more)

### Community 26 - "Dual-Plane Kernel Entry"
Cohesion: 0.12
Nodes (9): ABI & MAS Three-Layer Nine-Module Architecture Panorama, Deterministic FDA/FTC Compliance Precheck & Append-Only Status Ledger Kernel, MAS Listing Approval Queue & Inspection Console (:8099 Loopback-Only + SSH Tunnel), Loop A-N & T7 Preflight Gate Toolchain, Dual-Plane Repository Topology (src/mas First-Class Control Plane + kb SOP/RAG/Read-Only Portal), paginate_products(), fetch(), run() (+1 more)

### Community 27 - "Site Build Checks"
Cohesion: 0.15
Nodes (7): build_checks(), _r(), score(), load_settings(), probe_optional(), run(), settings_path()

### Community 28 - "Draft Write Control Gate"
Cohesion: 0.18
Nodes (8): MAS 5-Agent Production Cluster (1 T2 Write + 4 T0 Read-Only), run(), Listing MCP 6 Offline Contract Assertions, Out-of-Repo Env & Post-Write DRAFT Readback, shopify-listing MCP Dependencies (mcp==1.26.0, requests>=2.32.0, pydantic>=2.0), create_draft_product(), get_product(), list_products(), MAS DRAFT Approval Queue Panel (#queue, GET /api/queue, Precheck Blocker Gate)

### Community 29 - "CI Governance Workflow"
Cohesion: 0.13
Nodes (14): runs-on, steps, jobs, governance, name, on, pull_request, push (+6 more)

### Community 30 - "KB Runtime Env Vars"
Cohesion: 0.14
Nodes (14): environment, HF_ENDPOINT, HF_HOME, KB_EMBEDDER, KB_GRAPH_BACKEND, KB_GRAPH_IMPORT_ON_START, KB_RUNTIME_BUILD_ON_START, KB_RUNTIME_BUILD_REQUIRED (+6 more)

### Community 31 - "KB Deploy Script"
Cohesion: 0.27
Nodes (9): ABI Intelligent Store Product Value & Charter Report, Three-Tier DTC AI Operating OS Value Pyramid (Execution / Management / Strategy), check_tracked_clean(), die(), log(), run_local_rebuild(), deploy_shopify_kb.sh script, sha256_file() (+1 more)

### Community 32 - "Behind-Proxy Compose"
Cohesion: 0.15
Nodes (12): networks, ports, deploy, profiles, replicas, networks, shared_proxy, services (+4 more)

### Community 33 - "KB Governance Tests"
Cohesion: 0.18
Nodes (4): _load_module_from_path(), TestKbAndRepoGovernance, TestLegacySuites, TestMasModuleBoundary

### Community 35 - "Sagegogo Production Entry"
Cohesion: 0.18
Nodes (12): 443 default_server 兜底（ssl_reject_handshake）, certbot webroot 证书续期, 图谱增量同步（graphify --update）, is_safe_static_path 静态白名单, Loopback Preview Proxies Production Container, MAS 审批台（shopifymas 容器，127.0.0.1:8099）, MAS 只读快照数据链（8099 容器→挂载快照→公网资产视图）, 回滚演练（ln -sfn + nginx reload） (+4 more)

### Community 36 - "MAS Ledger Kernel Core"
Cohesion: 0.24
Nodes (5): MAS Ledger Misattribution & Silent Failure Omission Pitfalls (P1/P2/P6), append(), history(), latest(), _review_agent_id()

### Community 38 - "Asset Table Rendering"
Cohesion: 0.49
Nodes (10): esc(), money(), passes(), pill(), render(), renderDecisions(), renderFilters(), renderReports() (+2 more)

### Community 39 - "Lapis Design System"
Cohesion: 0.20
Nodes (7): Lapis 矿物蓝阶（基色 600 = #586B9F）, 命令面板规范（⌘K/Ctrl+K 模糊搜索 19 视图 + 动作）, 暗色主题（html data-theme + localStorage abi-theme）, 青金石精密（Mineral Precision）设计系统, 首屏内联主题脚本（localStorage abi-theme → data-theme）, 命令面板 DOM 实现（#cmdkScrim / #cmdkInput / #cmdkList）, 资源加载顺序（tokens→app→shell→assets→ui.css；kb_data→app→assets→install→shell.js）

### Community 41 - "Storefront Infrastructure SOPs"
Cohesion: 0.22
Nodes (9): Momcozy 多区域站群与多渠道 DTC 协同矩阵, 00-战略与定位 (宪法层节点), GitHub Hydrogen 与 Liquid Theme 工程选型实践, 多区域 Shopify 站群架构与自动化发布流水线 (Functions/CMS/K8s), 02-建站与基础设施, Shopify 2026 代理式商务技术栈 (Spring '26), Shopify MCP 家族 (Storefront/Dev/Catalog/AI Toolkit) 与 Sidekick Extensions, UCP (Universal Commerce Protocol) 与 Catalog API 发现层 (+1 more)

### Community 43 - "Vector Stack Compose"
Cohesion: 0.22
Nodes (8): name, name, name, services, volumes, kb_hf_cache, kb_neo4j_data, kb_neo4j_logs

### Community 45 - "Stage Node Map"
Cohesion: 0.29
Nodes (6): Accio Work x Shopify 上下游协作 SOP, Accio 选品实操 SOP 与母婴需求 Brief 模板, 选品数据层三件套 (星图竞品价格带 + Sorftime/Semrush市占 + Reddit VOC声量), 01-选品与市场调研, 独立站 0 到 1 建站 7 阶段检查 SOP, 03-商品上架与Listing

### Community 46 - "Growth Marketing SOPs"
Cohesion: 0.29
Nodes (6): AI 素材生产与授权 SOP (Brief->脚本->分镜->生成->标注->入库), Creator Store Front 联盟红人分销模型, 独立站全域流量增长 SOP (Platform Operations Wiki), Reddit GEO 问答资产与 Meta Andromeda 语义多样性素材策略, 站外增长 Agent 编排契约 (只出草案与追踪计划、禁自动发布), 站外全域增长组合 SOP (冷启动/内容复用/旺季T-90)

### Community 47 - "Install Boundary View"
Cohesion: 0.50
Nodes (7): card(), esc(), installBlock(), isMcp(), render(), scopesText(), tier()

### Community 48 - "KB Convergence Inventory"
Cohesion: 0.25
Nodes (5): Deployment Modes A/B/C (Standalone Caddy, Host Nginx 127.0.0.1:8088, Vector bge+Chroma+Neo4j), Isolated Docker Deployment Topology (shopify-kb on 101.34.52.232 / platform.shopify.lute-tlz-dddd.top), Claude Code 7-Skill Domain Catalog (Nodes 02, 03, 06, 08, 10 & Cross-Cutting RAG), Shopify AI KB Convergence Inventory (128 Docs, 688 Chunks, 260 Entities, 785 Relations), KB Maintenance Pipeline (Source Intake -> Node Docs -> _kg -> _rag + kb_data.js -> Self-Check)

### Community 50 - "Listing Agent Pilot Plan"
Cohesion: 0.33
Nodes (5): 飞书接入交付分级与降级规则 (L1通知链接 vs L2双向回调), Momcozy Shopify 单店试点方案 (PMO Pilot Plan), Listing 两周质量闸门 (<20% Agent返工率 & >=5真实提案/周), Listing 确定性机器预检 8 项清单, MAS 第一岗位 Listing Agent v0 契约

### Community 51 - "Approval UI Audit Findings"
Cohesion: 0.29
Nodes (5): 经营台知识块计数动态对齐修复 (795 vs 1590 修正), Shopify MAS 三块 UI 走查审计 (经营台/审批台/汇报层), kbChunkCount dynamic counter (kb/site/app.js), decide (src/mas/review/index.html), markPanelFailed (src/mas/review/index.html)

### Community 52 - "Content Production SOPs"
Cohesion: 0.29
Nodes (7): DTC 品牌战略与全域内容营销闭环模型, 00节点结构化战略字段 (target_market/core_audience/pain_itch_gain/manual_review_gate), 内部广告素材库与 AIGC 图生视频情绪公式流水线, 04-内容与素材生产, Shopify Campaign Autopilot 与自建广告中台协同, 05-营销与引流, 中文社媒 (小红书/抖音) 独立站案例入库 SOP

### Community 53 - "Neo4j Tuning Env"
Cohesion: 0.29
Nodes (7): NEO4J_AUTH, NEO4J_dbms_security_procedures_unrestricted, NEO4J_PLUGINS, NEO4J_server_memory_heap_initial__size, NEO4J_server_memory_heap_max__size, NEO4J_server_memory_pagecache_size, environment

### Community 54 - "Neo4j Service Block"
Cohesion: 0.29
Nodes (7): container_name, expose, image, networks, restart, volumes, neo4j

### Community 55 - "Workbench Shell Views"
Cohesion: 0.29
Nodes (5): 19 视图 SPA（四大导航组：经营与增长/流程与知识/技术与风控/智能体与资产）, DeepSeek 知识问答助手（API Key 仅存浏览器不写服务器）, T7 测试店授权作战台（本地授权包 + localStorage 证据台账）, 架构图资产（panorama-all-products / architecture / panorama.png）, kb/site index.html 单页外壳

### Community 56 - "MAS Env Reporting"
Cohesion: 0.33
Nodes (5): config(), load_env(), store_domain(), main(), main()

### Community 57 - "Listing SOPs"
Cohesion: 0.33
Nodes (4): Listing 关键词资产库全量导出 (801行 x 42列结构化资产), Listing Agent 结构化输入输出契约 (禁编造事实/显式输出fact_gaps), Listing 内容工厂 SOP, export_listing_keyword_assets.py (3种 row_layout 关键词导出脚本)

### Community 58 - "Vector Service Dependencies"
Cohesion: 0.33
Nodes (6): build, depends_on, volumes, neo4j, condition, app

### Community 59 - "Vector Install Args"
Cohesion: 0.33
Nodes (6): HF_ENDPOINT, INSTALL_VECTOR_EXTRAS, KB_EMBEDDER, KB_ST_MODEL, KB_VECTOR_STORE, args

### Community 62 - "Container Healthcheck"
Cohesion: 0.40
Nodes (5): interval, retries, test, timeout, healthcheck

## Knowledge Gaps
- **77 isolated node(s):** `人+AI 双用 YAML Frontmatter 与来源标注规范`, `平台运营 Wiki · 社区营销与素材授权风控`, `平台运营 Wiki · DTC 增长团队协作 SOP`, `GitHub P0 官方仓库工程结构 SOP`, `kb/_build/build_rag.py (RAG 切块构建脚本)` (+72 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 488 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **26 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Dual-Plane Repository Topology (src/mas First-Class Control Plane + kb SOP/RAG/Read-Only Portal)` connect `Dual-Plane Kernel Entry` to `Agent Status Attribution`, `Dual-Plane Kernel Entry`, `Lark Daily Report`, `KB Baseline Gate`, `Draft Write Control Gate`, `MAS Compose Manifest`, `Draft Write Control Gate`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **What connects `人+AI 双用 YAML Frontmatter 与来源标注规范`, `平台运营 Wiki · 社区营销与素材授权风控`, `平台运营 Wiki · DTC 增长团队协作 SOP` to the rest of the system?**
  _77 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Site App Rendering` be split into smaller, more focused modules?**
  _Cohesion score 0.06821787414066631 - nodes in this community are weakly interconnected._
- **Why does `_rag/chunks.jsonl 切块数据层 (611 块 / 77 文档, 含 stage/tags/sources 元数据)` connect `KB Baseline Gate` to `Knowledge Base Index Docs`, `RAG Retriever Core`, `KB Site Server API`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Should `Ops Snapshot Validation` be split into smaller, more focused modules?**
  _Cohesion score 0.053551912568306013 - nodes in this community are weakly interconnected._
- **Should `Knowledge Base Index Docs` be split into smaller, more focused modules?**
  _Cohesion score 0.05064935064935065 - nodes in this community are weakly interconnected._
- **Should `RAG Retriever Core` be split into smaller, more focused modules?**
  _Cohesion score 0.07337662337662337 - nodes in this community are weakly interconnected._