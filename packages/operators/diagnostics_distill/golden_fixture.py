"""Momcozy 脱敏基准黄金夹具（Golden Fixture，离线零凭据）。"""

from __future__ import annotations

from .models import (
    AdRoiDecisionLedger,
    AttackSurfaceItem,
    AuditConclusion,
    AuditContradiction,
    CausalChainNode,
    CollectionSessionHistory,
    CollectionSessionRecord,
    CompetitorBenchmark,
    CrossAuditMatrix,
    CrossMatrixRow,
    DataReliabilityItem,
    DataReliabilitySummary,
    DecisionSystemLedgers,
    DiagnosticGaps360,
    DiagnosticNarrative,
    DiagnosticProblem,
    ExecutionOrder,
    ExecutionSprintPlan,
    ExistingDimension,
    ExperimentCloseoutFlow,
    ExternalForensics,
    ForensicsSummary,
    GapDimension,
    GeoAiSearchScorecard,
    GeoBaseline,
    GeoCompetitorLandscape,
    GeoQuestionResult,
    GeoScorecardMetric,
    HardConclusion,
    HomepageDiagnosis,
    HomepageHypothesis,
    LcpMethodologyNote,
    LedgerContractItem,
    LossEstimate,
    LossRankingItem,
    MetricCategoryGroup,
    MetricDictionaryEntry,
    MetricDictionaryModel,
    MomcozyDiagnosticBundle,
    OwnerDataLedger,
    PublicPilotRow,
    PublicPilotSummary,
    RoiMatrixItem,
    ScqaSummary,
    SeoTechnicalSummary,
    SkuRegionalGrowthRadar,
    SourceRequirement,
    TrendsSummary,
)

GOLDEN_GENERATED_AT = "2026-06-20T00:00:00Z"


def build_golden_narrative(tenant_id: str, store_id: str) -> DiagnosticNarrative:
    problems = (
        DiagnosticProblem(
            id="P1",
            layer="经营层 · 漏斗前端",
            title="首页高跳出与首屏价值表达断裂",
            scqa=ScqaSummary(
                s="自然与付费流量大量落地首页与品类页。",
                c="首页跳出率 57.9%，高于行业均值 45%–55%，平均浏览页数仅 2.4 页。",
                q="如何在首屏 3 秒内承接母婴购买意图并降低无意义流失？",
                a="重构首屏核心卖点、信任背书与分人群导流入口，并接入行为录屏验证。",
            ),
            evidence=(
                "首页跳出率 57.9%，高于母婴 DTC 基准 45%–55%。",
                "平均 PV 偏低，访客在抵达核心 PDP 前即流失。",
            ),
            loss_estimate=LossEstimate(
                value_usd_low=25000.0,
                value_usd_high=48000.0,
                scenario="假设将首页跳出率向行业均值收敛 5pp–8pp（待 A/B 实验验证）。",
                confidence="low_hypothesis",
            ),
            immediate_actions=(
                "精简首屏干扰弹窗并突出主推吸奶器卖点。",
                "接入热图与录屏基线观察 14 天首屏滚动深度。",
            ),
            page_owner="forensics",
        ),
        DiagnosticProblem(
            id="P2",
            layer="经营层 · 漏斗后端",
            title="PDP sticky-atc 视口溢出与快捷支付缺口",
            scqa=ScqaSummary(
                s="高意图流量进入核心商品详情页并浏览规格。",
                c="sticky-atc CTA 按钮落于首屏视口外 5px（top=742px, viewport=737px），且匿名态快捷支付未检测到。",
                q="如何在不重做主题的前提下立刻释放移动端加购与结账转化？",
                a="优先修复 1 行 CSS 定位，并由 owner 态复核 Shop Pay / Apple Pay / Google Pay 可用性。",
            ),
            evidence=(
                "核心 PDP 实测 Add to Cart 按钮低于 viewport 5px。",
                "匿名空购物车态未检测到 Shop Pay / Apple Pay / Google Pay（0/3）。",
            ),
            loss_estimate=LossEstimate(
                value_usd=86000.0,
                scenario="月化机会估算约 $86,000（假设情景，需经 A/B 实验确认）。",
                confidence="medium_hypothesis",
            ),
            immediate_actions=(
                "修复 sticky-atc CSS 定位并做双视口读回验证。",
                "使用 owner 状态复核快捷支付按钮展示条件。",
            ),
            page_owner="forensics",
        ),
        DiagnosticProblem(
            id="P3",
            layer="经营层 · 营销追回",
            title="弃单自动化追回链路缺失",
            scqa=ScqaSummary(
                s="加购与结账意图客户中多数未在首次会话成交。",
                c="基准审计显示弃单追回触达率接近 0%，未形成分级召回。",
                q="如何以最小投放成本追回已验证购买意愿的流失订单？",
                a="补齐 1h/24h/72h 邮件与短信弃单流，并与退款/毛利护栏联动。",
            ),
            evidence=(
                "弃单追回链路未在经营台账闭环校验。",
                "对比母婴行业 Klaviyo 基准仍有明显追回空间。",
            ),
            loss_estimate=LossEstimate(
                value_usd_low=14000.0,
                value_usd_high=27000.0,
                scenario="单周期假设可追回区间 $14,000–$27,000（需导出 Klaviyo/Shopify 核验）。",
                confidence="low_hypothesis",
            ),
            immediate_actions=(
                "导出近 30 天弃单量与现有邮件/短信触发记录。",
                "上线不含过度折扣的三段式弃单召回模板。",
            ),
            page_owner="metrics",
        ),
        DiagnosticProblem(
            id="P4",
            layer="执行层 · PDP 内容",
            title="PDP 首屏信任信号与认证信息后置",
            scqa=ScqaSummary(
                s="母婴电器与穿戴品属高决策成本、强安全敏感品类。",
                c="5 个核心 PDP 中首屏信任信号覆盖 0/5，安全认证展示 1/5，CTA 首屏 2/5。",
                q="如何让首次访客在滚动前即完成安全合规与口碑确认？",
                a="前置 FDA/CPC/CE 标识、实拍评价摘要与 HSA/FSA 资格说明。",
            ),
            evidence=(
                "核心 PDP 信任信号首屏覆盖率 0/5。",
                "安全认证首屏可见率 1/5，CTA 首屏可见率 2/5。",
            ),
            loss_estimate=None,
            immediate_actions=(
                "标准化核心 PDP 首屏认证徽章与质保条。",
                "将高评分带图评价摘要上移至购买决策区。",
            ),
            page_owner="forensics",
        ),
        DiagnosticProblem(
            id="P5",
            layer="执行层 · 数据基础",
            title="双 Pixel 重复触发与归因口径混淆",
            scqa=ScqaSummary(
                s="经营决策依赖 CVR、复购率、ROAS 与新客增长率等指标。",
                c="检测到 2 个不同 Pixel ID 同时触发，且 CVR 混淆付费与自然流量。",
                q="如何先恢复可信度量衡，再决定预算扩张或收缩？",
                a="去重 FB Pixel 并导出分渠道/分设备 CVR，隔离不可信历史窗口。",
            ),
            evidence=(
                "首页同时触发 2 个不同 Pixel ID，存在 ROAS 虚高风险。",
                "5 项关键指标被标为不可信（CVR / 复购率 / 广告 ROAS / 新客增长率 / 历史趋势）。",
            ),
            loss_estimate=None,
            immediate_actions=(
                "核查后台 Preferences 与 theme.liquid 移除重复 Pixel。",
                "导出按流量来源与设备拆分的转化率报告。",
            ),
            page_owner="metrics",
        ),
        DiagnosticProblem(
            id="P6",
            layer="执行层 · 技术性能",
            title="第三方脚本过载、高失败率与 DOM 膨胀",
            scqa=ScqaSummary(
                s="全站承载多套营销、弹窗与跟踪脚本。",
                c="首页 JS 1903KB、PDP JS 2212KB、3P 失败最高 92 次、DOM 最大 11742 节点。",
                q="如何在不破坏必要转化工具的情况下将脚本负担压回竞品区间？",
                a="建立第三方脚本 kill-list 与 owner 制，将 3P 失败压向 23 次竞品基准上限。",
            ),
            evidence=(
                "3P 失败 92 次，约为新竞品基准上限（23 次）的 4.0×。",
                "JS 体积最高 2212KB，约为 Medela（176KB）的 12.6×。",
                "DOM 节点最高 11742，约为轻量竞品的 10×。",
            ),
            loss_estimate=None,
            immediate_actions=(
                "按路由审计失败请求域名并清理失效像素与旧 App 残留。",
                "对非首屏脚本实施延迟加载与失败预算门禁。",
            ),
            page_owner="forensics",
        ),
        DiagnosticProblem(
            id="P7",
            layer="战略层 · 可见度",
            title="SEO 架构冗余与 GEO AI 推荐首推缺位",
            scqa=ScqaSummary(
                s="AI 购物助手正成为母婴电器筛选的重要入口。",
                c="Perplexity 5 题基线中虽 5/5 提及但 0/5 获得 best overall，且品类页分面 URL 冗余严重。",
                q="如何突破预算低价心智并提升权威场景首推率？",
                a="扩充品类页正文、治理 nursing-bra 130 个分面 URL，并升级 20 题×3 引擎 GEO 测试。",
            ),
            evidence=(
                "Perplexity 实测 0/5 获得 best overall，定位固化为 Budget。",
                "electric-breast-pump 品类页正文仅 4 字（目标 400+ 字）。",
                "nursing-bra 存在 130 个分面导航 URL，稀释抓取预算。",
            ),
            loss_estimate=None,
            immediate_actions=(
                "补齐核心品类页结构化导购内容与 Canonical 规则。",
                "建立保险渠道与职场场景的 GEO 权威内容矩阵。",
            ),
            page_owner="cross-audit",
        ),
        DiagnosticProblem(
            id="P8",
            layer="战略层 · 系统安全",
            title="CSP 安全头不完整与外部脚本缺乏 SRI",
            scqa=ScqaSummary(
                s="站点依赖大量外部 CDN 与第三方脚本执行。",
                c="CSP 安全头仅 3/7 就绪且缺少 script-src，359+ 外部脚本未配置 SRI。",
                q="如何在不影响线上业务的情况下收紧供应链注入风险？",
                a="先启用 CSP Report-Only 盘点脚本来源，再逐步收紧白名单与 SRI。",
            ),
            evidence=(
                "CSP 安全头覆盖 3/7，缺失关键 script-src 策略。",
                "359+ 外部脚本缺乏 Subresource Integrity 校验。",
            ),
            loss_estimate=None,
            immediate_actions=(
                "部署 CSP Report-Only 并收敛未知第三方脚本域。",
                "对可控静态资源补齐 SRI 哈希校验。",
            ),
            page_owner="forensics",
        ),
    )

    return DiagnosticNarrative(
        tenant_id=tenant_id,
        store_id=store_id,
        scqa=ScqaSummary(
            s="Momcozy 美国站已具备成熟品类心智、HSA/FSA 与 BNPL 结账支撑及稳定自然搜索基数。",
            c="8 个 MECE 问题正在同步侵蚀转化、归因可信度与技术性能，其中双 Pixel 与 92 次 3P 失败直接扭曲经营判断。",
            q="在资源受限下，应该先修哪个根因才能同时解开转化与归因阻塞？",
            a="先修 P2 sticky-atc（30 分钟）与 P5 Pixel 去重（5 分钟），再推进 P6 脚本治理与 P7 SEO/GEO 结构升级。",
        ),
        problems=problems,
        loss_ranking=(
            LossRankingItem(id="P2", title="PDP sticky-atc 与快捷支付缺口", loss_usd_estimate=86000.0, loss_monthly_usd=86000.0),
            LossRankingItem(id="P1", title="首页高跳出率", loss_usd_estimate=36500.0, loss_monthly_usd=36500.0, note="区间中值假设"),
            LossRankingItem(id="P3", title="弃单追回缺失", loss_usd_estimate=20500.0, loss_monthly_usd=20500.0, note="区间中值假设"),
            LossRankingItem(id="P5", title="归因系统失灵", note="元问题：污染其他全部决策"),
            LossRankingItem(id="P6", title="技术负担超载", note="P1+P2 损失技术放大器"),
            LossRankingItem(id="P4", title="PDP 内容阻塞", note="P1+P2 直接根因"),
            LossRankingItem(id="P7", title="SEO/GEO 双重盲区", note="长期增长天花板"),
            LossRankingItem(id="P8", title="供应链安全", note="尾部风险，触发即高危"),
        ),
        causal_chain=(
            CausalChainNode(
                id="P5",
                role="度量衡根因",
                explanation="重复 Pixel 与混杂 CVR 使扩量决策失真，必须先行纠偏。",
                causes=("P1", "P2", "P3"),
            ),
            CausalChainNode(
                id="P4",
                role="转化阻塞根因",
                explanation="首屏缺乏信任与认证信息导致高意图访客犹豫退出。",
                causes=("P1", "P2"),
            ),
            CausalChainNode(
                id="P6",
                role="技术放大器",
                explanation="重脚本、高 3P 失败与大 DOM 持续拖慢移动端首屏和交互响应。",
                amplifies=("P1", "P2", "P5"),
            ),
        ),
        roi_matrix=(
            RoiMatrixItem(
                problem_id="P2",
                title="修复 sticky-atc CSS 定位",
                effort_level="极低",
                effort_days=0.1,
                expected_monthly_usd=86000.0,
                roi_score=98.0,
                why_now="1 行样式改动且可直接读回验证。",
            ),
            RoiMatrixItem(
                problem_id="P5",
                title="移除重复 FB Pixel 并拆解渠道 CVR",
                effort_level="极低",
                effort_days=0.5,
                expected_monthly_usd=None,
                roi_score=95.0,
                why_now="解锁所有后续预算决策的真实 ROAS 基线。",
            ),
            RoiMatrixItem(
                problem_id="P3",
                title="上线三段式弃单邮件/短信追回",
                effort_level="低",
                effort_days=3.0,
                expected_monthly_usd=20500.0,
                roi_score=88.0,
                why_now="面向已表达加购意图用户的低边际成本增量。",
            ),
            RoiMatrixItem(
                problem_id="P6",
                title="第三方脚本治理与 3P 失败压降",
                effort_level="中",
                effort_days=14.0,
                expected_monthly_usd=None,
                roi_score=76.0,
                why_now="同步改善首屏体验与广告归因信号丢失。",
            ),
        ),
        data_reliability=DataReliabilitySummary(
            reliable=(
                DataReliabilityItem(field="homepage_js_kb", value="1903 KB", reason="Playwright 多轮实测复现"),
                DataReliabilityItem(field="max_third_party_failures", value="92", reason="全站关键路由稳定复现"),
                DataReliabilityItem(field="max_dom_nodes", value="11742", reason="PDP 路由实测读取"),
            ),
            unreliable=(
                DataReliabilityItem(field="CVR", reason="付费与自然流量口径混杂（C7）"),
                DataReliabilityItem(field="复购率", reason="现值为老客贡献率而非新客队列复购率"),
                DataReliabilityItem(field="广告 ROAS", reason="首页双 Pixel ID 重复触发风险"),
                DataReliabilityItem(field="新客增长率", reason="缺少独立新老客拆分订单窗口"),
                DataReliabilityItem(field="历史对比趋势", reason="流量与销售观察窗口长度及币种未对齐"),
            ),
        ),
    )


def build_golden_cross_audit(tenant_id: str, store_id: str) -> CrossAuditMatrix:
    return CrossAuditMatrix(
        tenant_id=tenant_id,
        store_id=store_id,
        conclusions=(
            AuditConclusion(id="C1", issue="技术负担超载", verdict="JS/DOM/3P 失败显著高于竞品上限，非行业宿命。", confidence="High"),
            AuditConclusion(id="C2", issue="LCP 不可观测", verdict="全路由 hero CSS background 导致 lab LCP 0/13 样本触发。", confidence="High"),
            AuditConclusion(id="C3", issue="CTA 可见性缺陷", verdict="sticky-atc 在基准视口溢出 5px，需立即修复。", confidence="High"),
            AuditConclusion(id="C4", issue="GEO 首推缺口", verdict="5/5 提及但 0/5 best overall，需突破低价心智。", confidence="Medium"),
            AuditConclusion(id="C5", issue="SEO 分面冗余", verdict="nursing-bra 130 个分面 URL 浪费爬虫预算。", confidence="High"),
            AuditConclusion(id="C6", issue="安全头缺口", verdict="CSP 仅 3/7 且缺少 script-src，需 Report-Only 收敛。", confidence="High"),
            AuditConclusion(id="C7", issue="CVR 口径混杂", verdict="当前 CVR 未区分付费/自然与桌面/移动流量。", confidence="High"),
        ),
        cross_matrix=(
            CrossMatrixRow(
                dimension="移动端转化",
                internal_signal="跳出率 57.9%，结账率待拆分",
                external_signal="PDP JS 2212KB，sticky-atc 溢出 5px",
                alignment="CONFIRMED",
            ),
            CrossMatrixRow(
                dimension="广告效率",
                internal_signal="ROAS 异常偏高风险",
                external_signal="首页双 FB Pixel 与 92 次 3P 失败",
                alignment="CONTRADICTION",
            ),
            CrossMatrixRow(
                dimension="品牌可见度",
                internal_signal="核心品类页内容极短",
                external_signal="AI 搜索 0/5 best overall",
                alignment="CONFIRMED",
            ),
        ),
        contradictions=(
            AuditContradiction(
                issue="广告 ROAS 表面健康 vs 双 Pixel 重复触发",
                diagnosis="单笔转化存在重复上报风险，扩量依据不成立。",
                fix="清理重复 Pixel 并引入全站 MER 与新客 ROAS 核算。",
                proof="Tag Assistant 单次 purchase 仅触发 1 次。",
            ),
            AuditContradiction(
                issue="总 CVR 对比历史趋势",
                diagnosis="窗口长度、币种与流量结构未对齐（C7）。",
                fix="导出分渠道/分设备 CVR 后重新建立基线。",
                proof="Shopify Reports 分渠道截图与日期窗口收据。",
            ),
        ),
        geo_baseline=GeoBaseline(
            tested_at="2026-06-18",
            overall_finding="Perplexity 5 题均提及 Momcozy，但 0/5 获得 best overall，定位固化为 Budget。",
            best_overall_count=0,
            total_questions=5,
            positioning="Budget",
            questions=(
                GeoQuestionResult(id="GEO-Q1", question="Best wearable breast pump overall", momcozy_mentioned=True, momcozy_position="Budget pick", top_recommendation="Elvie / Willow"),
                GeoQuestionResult(id="GEO-Q2", question="Best hands-free pump for working moms", momcozy_mentioned=True, momcozy_position="Value alternative", top_recommendation="Spectra / Elvie"),
                GeoQuestionResult(id="GEO-Q3", question="Best insurance-covered wearable pump", momcozy_mentioned=True, momcozy_position="Secondary mention", top_recommendation="Medela / Spectra"),
                GeoQuestionResult(id="GEO-Q4", question="Best budget wearable breast pump", momcozy_mentioned=True, momcozy_position="Strong contender", top_recommendation="Freemie / Momcozy"),
                GeoQuestionResult(id="GEO-Q5", question="Best quiet wearable breast pump", momcozy_mentioned=True, momcozy_position="Mentioned", top_recommendation="Elvie"),
            ),
        ),
    )


def build_golden_forensics(tenant_id: str, store_id: str) -> ForensicsSummary:
    return ForensicsSummary(
        tenant_id=tenant_id,
        store_id=store_id,
        external=ExternalForensics(
            latest_session="session-2026-06",
            homepage_ttfb_desktop_ms=279.0,
            homepage_ttfb_mobile_ms=304.0,
            homepage_js_kb=1903.0,
            pdp_js_kb=2212.0,
            max_third_party_failures=92,
            max_dom_nodes=11742,
            lcp_observed_samples=0,
            lcp_total_samples=13,
            csp_headers_present=3,
            csp_headers_total=7,
            external_scripts_no_sri=359,
        ),
        attack_surface_priority=(
            AttackSurfaceItem(rank="P0", vector="第三方脚本无 SRI 校验", evidence="359+ 外部脚本缺少完整性哈希", recommendation="盘点核心域名并分阶段补齐 SRI"),
            AttackSurfaceItem(rank="P1", vector="CSP 策略缺失 script-src", evidence="安全响应头仅 3/7 就绪", recommendation="启用 CSP Report-Only 后收敛白名单"),
            AttackSurfaceItem(rank="P2", vector="缺少机器人防护基线", evidence="对照竞品 Spectra/BEABA/BabyBreeza 已启用 503 防护", recommendation="评估价格与库存接口限流策略"),
        ),
        seo_technical=SeoTechnicalSummary(
            collection_copy_words=4,
            target_collection_copy_words=400,
            faceted_urls_count=130,
            breadcrumb_schema_valid=True,
            key_findings=(
                "CRITICAL: electric-breast-pump 品类页正文仅 4 字（目标 400+ 字）。",
                "CRITICAL: nursing-bra 存在 130 个分面导航 URL，稀释抓取预算。",
                "PASS: 全站核心 PDP 面包屑 Schema 声明有效。",
            ),
        ),
        homepage_diagnosis=HomepageDiagnosis(
            bounce_rate=0.579,
            bounce_rate_benchmark="45%–55%",
            bounce_rate_gap="高于母婴 DTC 基准上限 2.9pp",
            avg_pv=2.4,
            hypotheses=(
                HomepageHypothesis(id="H1", priority="高", title="首屏重脚本阻塞交互", description="1903KB JS 拖慢首屏可点击时机。", fix="延迟加载非核心弹窗与营销像素。"),
                HomepageHypothesis(id="H2", priority="中", title="弹窗干扰过早触发", description="新客落地即出现折扣弹窗打断选品。", fix="改为滚动深度或退出意图触发。"),
                HomepageHypothesis(id="H3", priority="低", title="人群分流入口不清晰", description="职场/保险/新手妈妈路径缺少显性卡片。", fix="增加场景化首屏导流模块。"),
            ),
            missing_diagnosis=(
                "首屏折叠线热图点击分布",
                "移动端滚动流失节点分布",
                "分来源跳出率拆分",
            ),
        ),
    )


def build_golden_trends(tenant_id: str, store_id: str) -> TrendsSummary:
    return TrendsSummary(
        tenant_id=tenant_id,
        store_id=store_id,
        lcp_methodology_note=LcpMethodologyNote(
            issue="lcp_unobserved_in_timeout",
            root_cause="首页 hero 图片使用 CSS background 或懒加载，Playwright lab 内 LCP Entry 未触发。",
            fix="延长 LCP 等待至 40s 并前置 networkidle（12s）。",
            expected_outcome="后续月度采集验证部分路由可获有效 LCP 并提升置信度。",
            caveat="若 hero 图维持 CSS background，需调整主题标签为原生 <img>。",
        ),
        public_pilot=PublicPilotSummary(
            heading="公开分段复采（R1–R3）",
            confidence="low",
            observed_at="2026-06-17",
            session_id="segmented-public-momcozy-golden",
            scope="公开匿名黄金基准样本，不代表登录态 checkout 或真实成交。",
            decision_read=(
                "首页与核心 PDP 路由均复现高 JS 与高 3P 失败，非单页偶然波动。",
                "TTFB 保持 279–304ms 区间，服务端首字节并非当前核心瓶颈。",
            ),
            rows=(
                PublicPilotRow(
                    segment="R1 首页匿名",
                    route_id="homepage",
                    max_fcp="0.52s",
                    max_ttfb="279ms",
                    max_js_kb="1903KB",
                    max_third_party_failures=78,
                    max_runtime_errors=6,
                    interpretation="脚本负担与 3P 请求失败显著偏高。",
                ),
                PublicPilotRow(
                    segment="R2 核心 PDP",
                    route_id="pdp-watchlist",
                    max_fcp="0.61s",
                    max_ttfb="304ms",
                    max_js_kb="2212KB",
                    max_third_party_failures=92,
                    max_runtime_errors=9,
                    interpretation="全站最高 3P 失败与 JS 负载聚集区。",
                ),
                PublicPilotRow(
                    segment="R3 购物车匿名",
                    route_id="cart",
                    max_fcp="0.48s",
                    max_ttfb="295ms",
                    max_js_kb="1840KB",
                    max_third_party_failures=51,
                    max_runtime_errors=5,
                    interpretation="匿名空车可达但仍残留第三方脚本失败。",
                ),
            ),
        ),
        observed_months=("2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"),
    )


def build_golden_geo_competitors(tenant_id: str, store_id: str) -> GeoCompetitorLandscape:
    """返回 10 家母婴 DTC 标杆竞品（黄金基准脱敏值，非实时爬取）。"""
    return GeoCompetitorLandscape(
        tenant_id=tenant_id,
        store_id=store_id,
        updated_at="2026-06-19",
        momcozy_target_scenarios=("保险渠道覆盖", "职场背奶静音", "高端套装价值"),
        competitors=(
            CompetitorBenchmark(
                label="Elvie", domain="elvie.com", category="穿戴吸奶器", price_segment="premium",
                geo_frequency="very_high", geo_role="高端静音与设计标杆首推", ai_citation_rate=0.82,
                desktop_js_kb=640.0, mobile_js_kb=610.0, desktop_third_party_failures=12, mobile_third_party_failures=14,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="Momcozy", domain="momcozy.com", category="穿戴吸奶器与母婴全品类", price_segment="budget_to_mid",
                geo_frequency="high", geo_role="自站：5/5 提及但 0/5 best overall（Budget）", ai_citation_rate=0.60,
                desktop_js_kb=1903.0, mobile_js_kb=2212.0, desktop_third_party_failures=92, mobile_third_party_failures=92,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="Willow", domain="onewillow.com", category="穿戴吸奶器", price_segment="premium",
                geo_frequency="very_high", geo_role="防漏与高端穿戴场景高频首推", ai_citation_rate=0.78,
                desktop_js_kb=780.0, mobile_js_kb=745.0, desktop_third_party_failures=16, mobile_third_party_failures=18,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="Spectra", domain="spectrababyusa.com", category="医用级吸奶器", price_segment="mid_to_premium",
                geo_frequency="very_high", geo_role="保险渠道与医用吸力权威首推", ai_citation_rate=0.86,
                desktop_js_kb=None, mobile_js_kb=None, desktop_third_party_failures=None, mobile_third_party_failures=None,
                sitemap_present=True, cart_reachable=False, bot_protection_503=True,
            ),
            CompetitorBenchmark(
                label="Medela", domain="medela.com", category="全球母婴综合", price_segment="mid_to_premium",
                geo_frequency="very_high", geo_role="技术轻量化标杆（176KB JS）与医院渠道代表", ai_citation_rate=0.88,
                desktop_js_kb=176.0, mobile_js_kb=192.0, desktop_third_party_failures=6, mobile_third_party_failures=8,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="Haakaa", domain="haakaausa.com", category="硅胶集乳与喂养", price_segment="budget",
                geo_frequency="high", geo_role="入门低价集乳器常驻推荐", ai_citation_rate=0.58,
                desktop_js_kb=520.0, mobile_js_kb=495.0, desktop_third_party_failures=9, mobile_third_party_failures=10,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="BabyBuddha", domain="babybuddhaproducts.com", category="便携电动吸奶器", price_segment="mid",
                geo_frequency="high", geo_role="强吸力便携口碑替代选项", ai_citation_rate=0.54,
                desktop_js_kb=690.0, mobile_js_kb=670.0, desktop_third_party_failures=15, mobile_third_party_failures=17,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="Lansinoh", domain="lansinoh.com", category="哺乳护理与耗材", price_segment="budget_to_mid",
                geo_frequency="high", geo_role="护理耗材与储奶袋权威品牌", ai_citation_rate=0.64,
                desktop_js_kb=580.0, mobile_js_kb=560.0, desktop_third_party_failures=11, mobile_third_party_failures=13,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="Frida Mom", domain="frida.com", category="产后护理", price_segment="mid",
                geo_frequency="high", geo_role="产后待产包场景高覆盖品牌", ai_citation_rate=0.66,
                desktop_js_kb=730.0, mobile_js_kb=715.0, desktop_third_party_failures=19, mobile_third_party_failures=21,
                sitemap_present=True, cart_reachable=True,
            ),
            CompetitorBenchmark(
                label="Hatch", domain="hatch.co", category="智能睡眠与育儿硬件", price_segment="premium",
                geo_frequency="medium", geo_role="母婴智能硬件体验与内容叙事标杆", ai_citation_rate=0.62,
                desktop_js_kb=610.0, mobile_js_kb=590.0, desktop_third_party_failures=14, mobile_third_party_failures=15,
                sitemap_present=True, cart_reachable=True,
            ),
        ),
    )


def build_golden_metric_dictionary(tenant_id: str, store_id: str) -> MetricDictionaryModel:
    """5 大类、共 30 项与 metrics_registry/metrics_v1.yaml 对齐的标准化指标字典。"""
    return MetricDictionaryModel(
        tenant_id=tenant_id,
        store_id=store_id,
        version="1.0",
        categories=(
            MetricCategoryGroup(
                id="funnel",
                label="漏斗转化",
                description="从会话到支付的全链路转化与弃单流失口径。",
                metrics=(
                    MetricDictionaryEntry(id="CVR", name="CVR", zh_name="全站转化率", definition="支付订单数 / 总会话数。", formula="completed_orders / total_sessions", unit="ratio", benchmark=">= 2.0%", caveat="⚠️ 须拆分付费与自然口径（C7）。"),
                    MetricDictionaryEntry(id="ATC_RATE", name="ATC_RATE", zh_name="加购率", definition="触发加购会话占比。", formula="sessions_with_atc / total_sessions", unit="ratio", benchmark=">= 6.0%"),
                    MetricDictionaryEntry(id="CHECKOUT_RATE", name="CHECKOUT_RATE", zh_name="发起结账率", definition="到达结账页会话占比。", formula="sessions_reached_checkout / total_sessions", unit="ratio", benchmark=">= 3.0%"),
                    MetricDictionaryEntry(id="CART_ABANDON_RATE", name="CART_ABANDON_RATE", zh_name="弃单率", definition="加购未支付会话占比。", formula="1 - (completed_orders / sessions_with_atc)", unit="ratio", benchmark="<= 75%"),
                ),
            ),
            MetricCategoryGroup(
                id="sales",
                label="经营毛利与商品",
                description="贡献毛利 CM1–CM3、客单价、复购、连带与库存周转。",
                metrics=(
                    MetricDictionaryEntry(id="CM1", name="CM1", zh_name="商品毛利率", definition="净销售收入扣除 COGS。", formula="(net_revenue - cogs) / net_revenue", unit="ratio", benchmark=">= 45%"),
                    MetricDictionaryEntry(id="CM2", name="CM2", zh_name="履约后毛利率", definition="CM1 扣履约、运费、手续费与退货损耗。", formula="CM2 / net_revenue", unit="ratio", benchmark=">= 32%"),
                    MetricDictionaryEntry(id="CM3", name="CM3", zh_name="营销后贡献毛利率", definition="CM2 扣广告、红人佣金与促销折扣。", formula="CM3 / net_revenue", unit="ratio", benchmark=">= 28%（Momcozy 底线）", caveat="✅ P0 护栏：低于 0.28 触发 L2 阻断。"),
                    MetricDictionaryEntry(id="AOV", name="AOV", zh_name="客单价", definition="净销售额 / 订单数。", formula="net_revenue / total_orders", unit="usd", benchmark=">= $60"),
                    MetricDictionaryEntry(id="REPURCHASE_RATE", name="REPURCHASE_RATE", zh_name="复购率", definition="二单及以上客户占比。", formula="repeat_customers / total_customers", unit="ratio", benchmark=">= 15%", caveat="⚠️ 严禁与老客营收占比混用。"),
                    MetricDictionaryEntry(id="REFUND_RATE", name="REFUND_RATE", zh_name="退款率", definition="退款金额占总成交额比例。", formula="refund_amount / gross_sales", unit="ratio", benchmark="<= 8%"),
                    MetricDictionaryEntry(id="ATTACH_RATE", name="ATTACH_RATE", zh_name="连带加购率", definition="主品订单携带配件或耗材的比例。", formula="orders_with_addon / orders_with_core_sku", unit="ratio", benchmark=">= 12%"),
                    MetricDictionaryEntry(id="INVENTORY_DAYS", name="INVENTORY_DAYS", zh_name="库存可售天数", definition="可售库存 / 近 30 日日均销量。", formula="available_units / avg_daily_units_30d", unit="days", benchmark="14–90 天"),
                ),
            ),
            MetricCategoryGroup(
                id="traffic",
                label="流量质量",
                description="承接效率与首屏停留深度指标。",
                metrics=(
                    MetricDictionaryEntry(id="BOUNCE_RATE", name="BOUNCE_RATE", zh_name="跳出率", definition="单页即走会话占比。", formula="bounced_sessions / total_sessions", unit="ratio", benchmark="<= 55%", caveat="⚠️ 基准均值 45%–55%。"),
                    MetricDictionaryEntry(id="AVG_SESSION_SEC", name="AVG_SESSION_SEC", zh_name="平均停留时长", definition="单次会话平均停留秒数。", formula="total_session_duration_sec / total_sessions", unit="seconds", benchmark=">= 90s"),
                ),
            ),
            MetricCategoryGroup(
                id="tech",
                label="技术性能与治理",
                description="Core Web Vitals、脚本体积、失败预算、Metafield 限制与返工率。",
                metrics=(
                    MetricDictionaryEntry(id="REWORK_RATE", name="REWORK_RATE", zh_name="14天返工率", definition="变更后 14 天内回退或返修比例。", formula="reworked_items_14d / total_shipped_items_14d", unit="ratio", benchmark="<= 5%"),
                    MetricDictionaryEntry(id="LCP_MS", name="LCP_MS", zh_name="最大内容绘制", definition="主视觉绘制耗时（ms）。", formula="p75_lcp_entry_start_ms", unit="ms", benchmark="<= 2500ms", caveat="⚠️ CSS background hero 可导致不可观测。"),
                    MetricDictionaryEntry(id="FCP_MS", name="FCP_MS", zh_name="首次内容绘制", definition="首次文本/图像绘制耗时（ms）。", formula="p75_fcp_entry_start_ms", unit="ms", benchmark="<= 1800ms"),
                    MetricDictionaryEntry(id="TTFB_MS", name="TTFB_MS", zh_name="首字节响应时间", definition="服务端首字节延迟（ms）。", formula="response_start_ms - request_start_ms", unit="ms", benchmark="<= 800ms", caveat="✅ 当前 279–304ms，非主因。"),
                    MetricDictionaryEntry(id="HOMEPAGE_JS_KB", name="HOMEPAGE_JS_KB", zh_name="首页脚本体积", definition="首页桌面 JS 传输总量（KB）。", formula="sum(homepage_js_transfer_bytes) / 1024", unit="kb", benchmark="<= 800KB"),
                    MetricDictionaryEntry(id="PDP_JS_KB", name="PDP_JS_KB", zh_name="商详页脚本体积", definition="核心 PDP 加载 JS 传输总量（KB）。", formula="max(pdp_js_transfer_bytes) / 1024", unit="kb", benchmark="<= 1000KB"),
                    MetricDictionaryEntry(id="THIRD_PARTY_FAILURES", name="THIRD_PARTY_FAILURES", zh_name="第三方请求失败数", definition="单路由第三方请求失败最大次数。", formula="max(third_party_failed_requests_per_route)", unit="count", benchmark="<= 23（竞品上限）"),
                    MetricDictionaryEntry(id="DOM_NODES", name="DOM_NODES", zh_name="页面节点数", definition="渲染完成最大 DOM 节点总量。", formula="max(document_dom_node_count)", unit="count", benchmark="<= 4000"),
                    MetricDictionaryEntry(id="METAFIELD_MAX_BYTES", name="METAFIELD_MAX_BYTES", zh_name="元字段字节上限", definition="单个 Metafield UTF-8 字节数。", formula="max(len(metafield_value.encode('utf-8')))", unit="bytes", benchmark="<= 131072 bytes", caveat="✅ Shopify 硬上限 128 KiB。"),
                    MetricDictionaryEntry(id="TECH_CRO_SCORE", name="TECH_CRO_SCORE", zh_name="技术转化健康分", definition="确定性主题与规范得分（0–100）。", formula="max(0, 100 - sum(tech_cro_penalties))", unit="score", benchmark=">= 80"),
                ),
            ),
            MetricCategoryGroup(
                id="marketing",
                label="营销归因与可见度",
                description="去重投放效率、私域贡献与 SEO/AEO/GEO 可见度。",
                metrics=(
                    MetricDictionaryEntry(id="MER", name="MER", zh_name="全站营销效率比", definition="全站净销售 / 全渠道广告花费。", formula="total_net_revenue / total_ad_spend", unit="multiple", benchmark=">= 2.0"),
                    MetricDictionaryEntry(id="NEW_CUSTOMER_ROAS", name="NEW_CUSTOMER_ROAS", zh_name="新客广告回报率", definition="新客收入 / 总广告花费。", formula="new_customer_revenue / total_ad_spend", unit="multiple", benchmark=">= 1.5", caveat="⚠️ 须先完成双 Pixel 去重。"),
                    MetricDictionaryEntry(id="GEO_CITATION_RATE", name="GEO_CITATION_RATE", zh_name="AI搜索引用率", definition="AI 推荐问题集中被引用的比例。", formula="cited_questions / total_benchmark_questions", unit="ratio", benchmark=">= 20%"),
                    MetricDictionaryEntry(id="SCHEMA_COVERAGE", name="SCHEMA_COVERAGE", zh_name="结构化数据覆盖率", definition="核心页面合法 JSON-LD 覆盖率。", formula="pages_with_valid_schema / total_key_pages", unit="ratio", benchmark=">= 90%"),
                    MetricDictionaryEntry(id="SEO_AEO_GEO_SCORE", name="SEO_AEO_GEO_SCORE", zh_name="搜索与AI可见度综合分", definition="SEO/AEO/GEO 结构化综合分（0–100）。", formula="max(0, 100 - sum(seo_aeo_geo_penalties))", unit="score", benchmark=">= 80"),
                    MetricDictionaryEntry(id="EMAIL_REVENUE_SHARE", name="EMAIL_REVENUE_SHARE", zh_name="邮件短信营收占比", definition="自有邮件/短信渠道营收占比。", formula="owned_channel_revenue / total_net_revenue", unit="ratio", benchmark=">= 15%"),
                ),
            ),
        ),
    )


def build_golden_gaps_360(tenant_id: str, store_id: str) -> DiagnosticGaps360:
    return DiagnosticGaps360(
        tenant_id=tenant_id,
        store_id=store_id,
        total_dimensions=20,
        existing_dimensions=(
            ExistingDimension(id="D1", label="前端性能指标", status="collected", note="FCP/TTFB/LCP/DOM/JS/3P失败"),
            ExistingDimension(id="D2", label="第三方脚本治理", status="collected", note="kill-list + owner制 + 失败预算"),
            ExistingDimension(id="D3", label="内部经营漏斗", status="warn", note="有口径风险（C7）"),
            ExistingDimension(id="D4", label="竞品技术对标", status="collected", note="10站×性能×双视口"),
            ExistingDimension(id="D5", label="SEO 技术底座", status="collected", note="Schema/canonical/meta"),
            ExistingDimension(id="D6", label="GEO/AI 可见度", status="collected", note="Perplexity 5问实测"),
            ExistingDimension(id="D7", label="安全被动扫描", status="collected", note="CSP/SRI/双Pixel"),
            ExistingDimension(id="D8", label="Bot 流量治理", status="warn", note="框架就绪，日志数据待补"),
            ExistingDimension(id="D9", label="渠道归因质量", status="warn", note="C7 已识别，分渠道报告待补"),
        ),
        layers={
            "A": ("G1_behavior", "G2_funnel_segmented"),
            "B": ("G3_ltv_cohort", "G4_email_sms", "G10_support_quality"),
            "C": ("G5_inventory", "G6_review_ecosystem", "G7_checkout_business", "G9_pdp_content_depth", "G11_seo_architecture"),
            "D": ("G8_social_commerce",),
        },
        gaps=(
            GapDimension(key="G1_behavior", layer="A", label="用户行为录屏与热图", status="not_started", impact_estimate="定位首页 57.9% 跳出与 PDP 滚动断点", action_items=("接入热图录屏并连续采样 14 天",)),
            GapDimension(key="G2_funnel_segmented", layer="A", label="分渠道/分设备漏斗拆分", status="not_started", impact_estimate="修复 C7 混杂口径并还原真实自然 CVR", action_items=("从 Shopify Analytics 导出 Traffic Source 与 Device 报告",)),
            GapDimension(key="G3_ltv_cohort", layer="B", label="LTV 与留存队列分析", status="not_started", impact_estimate="区分老客营收占比与真实新客复购能力", action_items=("导出 12 个月首单队列订单明细",)),
            GapDimension(key="G4_email_sms", layer="B", label="邮件与短信自动化", status="not_started", impact_estimate="测算并修复弃单追回缺失（P3）", action_items=("核查 Klaviyo 弃单与复购触达流",)),
            GapDimension(key="G5_inventory", layer="C", label="库存健康与断货预警", status="partial", impact_estimate="识别断货/滞销对高利润 SKU 的拖累", key_findings=("需接入在途与安全库存天数监控",)),
            GapDimension(key="G6_review_ecosystem", layer="C", label="评论生态与晒单密度", status="collected", impact_estimate="提升核心 SKU 社会证明与 GEO 可引用度", key_findings=("已覆盖核心 SKU 评分与图片评论信号",)),
            GapDimension(key="G7_checkout_business", layer="C", label="结账链路与快捷支付", status="collected", impact_estimate="直接影响高意图客群支付完成率", key_findings=("Klarna/Afterpay 与 HSA/FSA 已集成", "匿名态快捷支付 0/3 待 owner 复核")),
            GapDimension(key="G8_social_commerce", layer="D", label="社交电商与达人归因", status="not_started", impact_estimate="识别 TikTok/IG/YouTube 带货增量与佣金回报", action_items=("拉通联盟平台佣金与落地页追踪参数",)),
            GapDimension(key="G9_pdp_content_depth", layer="C", label="PDP 内容深度与信任前置", status="collected", impact_estimate="解决 P4 内容阻塞与首屏犹豫", key_findings=("CRITICAL: 首屏信任信号 0/5", "CTA 首屏 2/5", "FAQ 覆盖 8–22 条")),
            GapDimension(key="G10_support_quality", layer="B", label="客服与售后退换归因", status="not_started", impact_estimate="定位高频故障与退货率抬升根因", action_items=("导出近 90 天工单分类与退换原因",)),
            GapDimension(key="G11_seo_architecture", layer="C", label="SEO 架构与分面治理", status="collected", impact_estimate="修复爬虫预算浪费并支撑自然增长", key_findings=("CRITICAL: electric-breast-pump 品类页仅 4 字", "CRITICAL: nursing-bra 130 个分面 URL")),
        ),
    )


def build_golden_collection_history(tenant_id: str, store_id: str) -> CollectionSessionHistory:
    records = (
        CollectionSessionRecord(session_id="session-2025-12", observed_at="2025-12-15", methodology_version="v1.0-manual", confidence="low", homepage_js_kb=1720.0, pdp_js_kb=1980.0, max_third_party_failures=64, lcp_observed_samples=0, lcp_total_samples=8, route_count=8),
        CollectionSessionRecord(session_id="session-2026-01", observed_at="2026-01-16", methodology_version="v1.0-manual", confidence="low", homepage_js_kb=1765.0, pdp_js_kb=2010.0, max_third_party_failures=69, lcp_observed_samples=0, lcp_total_samples=8, route_count=8),
        CollectionSessionRecord(session_id="session-2026-02", observed_at="2026-02-18", methodology_version="v1.1-manual", confidence="low", homepage_js_kb=1810.0, pdp_js_kb=2065.0, max_third_party_failures=74, lcp_observed_samples=0, lcp_total_samples=10, route_count=10),
        CollectionSessionRecord(session_id="session-2026-03", observed_at="2026-03-17", methodology_version="v2.0-playwright", confidence="low", homepage_js_kb=1842.0, pdp_js_kb=2115.0, max_third_party_failures=81, lcp_observed_samples=0, lcp_total_samples=12, route_count=12),
        CollectionSessionRecord(session_id="session-2026-04", observed_at="2026-04-17", methodology_version="v2.0-playwright", confidence="low", homepage_js_kb=1868.0, pdp_js_kb=2150.0, max_third_party_failures=85, lcp_observed_samples=0, lcp_total_samples=13, route_count=13),
        CollectionSessionRecord(session_id="session-2026-05", observed_at="2026-05-17", methodology_version="v2.1-playwright", confidence="low", homepage_js_kb=1889.0, pdp_js_kb=2188.0, max_third_party_failures=89, lcp_observed_samples=0, lcp_total_samples=13, route_count=13),
        CollectionSessionRecord(session_id="session-2026-06", observed_at="2026-06-17", methodology_version="v2.2-playwright-lcp40s", confidence="low", homepage_js_kb=1903.0, pdp_js_kb=2212.0, max_third_party_failures=92, lcp_observed_samples=0, lcp_total_samples=13, route_count=13),
    )
    return CollectionSessionHistory(
        tenant_id=tenant_id,
        store_id=store_id,
        sessions=records,
        total_sessions=len(records),
    )


def build_golden_execution_plan(tenant_id: str, store_id: str) -> ExecutionSprintPlan:
    return ExecutionSprintPlan(
        tenant_id=tenant_id,
        store_id=store_id,
        sprint_now=(
            ExecutionOrder(
                problem_id="P2",
                window="48 小时",
                owner="前端主题工程师",
                action="修复 PDP sticky-atc CTA 定位（视口溢出 5px）",
                status="pending",
                expected_impact="月化机会估算约 $86,000（待 A/B 实验核验）",
                steps=("定位 sticky-atc 样式规则并修正底边距", "桌面与移动双视口读回校验按钮在首屏可见"),
                gate="375x737 与 1440x900 双视口均完整显示 Add to Cart",
            ),
            ExecutionOrder(
                problem_id="P5",
                window="48 小时",
                owner="营销技术负责人",
                action="FB Pixel 去重并导出分渠道/分设备 CVR",
                status="pending",
                expected_impact="消除双 Pixel 虚高并修复 C7 决策基线",
                steps=("盘点后台 Preferences 与 theme.liquid Pixel ID", "仅保留主广告账户有效 Pixel 并读回验证单次触发"),
                gate="单笔模拟转化事件仅上报 1 次 purchase",
            ),
            ExecutionOrder(
                problem_id="P3",
                window="7 天",
                owner="CRM 运营",
                action="核查并上线三段式弃单邮件/短信追回流",
                status="pending",
                expected_impact="覆盖假设 $14,000–$27,000/周期机会窗口",
                steps=("导出近 30 天弃单明细", "配置 1h/24h/72h 分层召回与折扣上限保护"),
                gate="CM3 护栏 >= 0.28 且测试邮件实发读回通过",
            ),
        ),
        sprint_next=(
            ExecutionOrder(
                problem_id="P6",
                window="14 天",
                owner="性能工程负责人",
                action="第三方脚本 kill-list 审计与 3P 失败压降",
                status="pending",
                expected_impact="降低首屏 JS 阻塞与归因事件丢失",
                steps=("列出前 20 个失败第三方域并确认 owner", "清理废弃插件脚本并延迟加载非首屏脚本"),
                gate="3P 失败最高值 <= 23 且核心转化链路无报错",
            ),
            ExecutionOrder(
                problem_id="P4",
                window="14 天",
                owner="内容与视觉负责人",
                action="核心 PDP 首屏信任徽章、认证与评价摘要前置",
                status="pending",
                expected_impact="缩短高决策成本母婴产品信任确认路径",
                steps=("补齐 FDA/CPC/CE 认证徽章与质保条", "将带图高分评价摘要移至首屏下方紧邻区域"),
                gate="5/5 核心 PDP 首屏包含信任信号与合规认证",
            ),
        ),
        sprint_later=(
            ExecutionOrder(
                problem_id="P7",
                window="30 天",
                owner="SEO / GEO 负责人",
                action="扩写核心品类页正文并收敛 nursing-bra 分面 URL",
                status="pending",
                expected_impact="提升自然搜索抓取效率与 AI 推荐首推率",
                steps=("将 electric-breast-pump 品类正文扩充至 400+ 字", "为 130 个分面 URL 配置规范 canonical 与 robots 策略"),
                gate="升级 20 题×3 引擎 GEO 基线复测并留档",
            ),
            ExecutionOrder(
                problem_id="P8",
                window="30 天",
                owner="安全负责人",
                action="上线 CSP Report-Only 与核心外部脚本 SRI 盘点",
                status="pending",
                expected_impact="收敛供应链注入面与未知第三方请求",
                steps=("部署 Report-Only 收集 14 天违规报告", "固化静态资源 SRI 清单并复核响应头"),
                gate="CSP 7/7 关键指令完成评审并建立回归巡检",
            ),
        ),
        hard_conclusions=(
            HardConclusion(title="批准立即修复 sticky-atc 视口溢出与 Pixel 去重", approved=True, reason="改动极小、风险可控且直接解锁可信归因。"),
            HardConclusion(title="批准建立第三方脚本 owner 制与 23 次失败预算", approved=True, reason="10 竞品数据证伪母婴品类必须重脚本的假设。"),
            HardConclusion(title="不批准在 C7/双 Pixel 修复前扩量广告预算", approved=False, reason="当前 ROAS 与总 CVR 不可信，扩量将放大亏损风险。"),
            HardConclusion(title="不批准盲目重构全站主题", approved=False, reason="应先执行高 ROI 局部修复与脚本减重再评估重构。"),
        ),
    )


def build_golden_decision_ledgers(tenant_id: str, store_id: str) -> DecisionSystemLedgers:
    return DecisionSystemLedgers(
        tenant_id=tenant_id,
        store_id=store_id,
        owner_data_ledger=OwnerDataLedger(
            summary="9 条 Owner 证据闸门中，仅公开证据与部分技术盘点就绪，核心经营归因仍待 owner 导出。",
            lanes=(
                LedgerContractItem(id="OL-1", label="分渠道/分设备 CVR", priority="P0", state="blocked_until_owner_export", summary="解锁自然 vs 付费真实转化率", next_action="导出 Shopify Reports 拆分表", required_sources=(SourceRequirement(name="shopify_analytics_export", state="missing"),)),
                LedgerContractItem(id="OL-2", label="Pixel 去重收据", priority="P0", state="blocked_until_owner_export", summary="确认单笔订单单次上报", next_action="核查 Preferences 与 theme.liquid", required_sources=(SourceRequirement(name="pixel_audit_receipt", state="missing"),)),
                LedgerContractItem(id="OL-3", label="快捷支付登录态核验", priority="P0", state="blocked_until_owner_export", summary="复核 Shop Pay / Apple Pay 展示", next_action="owner 态走查结账页", required_sources=(SourceRequirement(name="checkout_owner_trace", state="missing"),)),
                LedgerContractItem(id="OL-4", label="Klaviyo 弃单与复购流", priority="P1", state="blocked_until_owner_export", summary="量化私域召回率与收入占比", next_action="导出 90 天自动化收益", required_sources=(SourceRequirement(name="klaviyo_flow_export", state="missing"),)),
                LedgerContractItem(id="OL-5", label="12 个月留存队列", priority="P1", state="blocked_until_owner_export", summary="校准新客复购率与 LTV", next_action="导出脱敏首单队列汇总", required_sources=(SourceRequirement(name="cohort_summary", state="missing"),)),
                LedgerContractItem(id="OL-6", label="SKU 级库存与在途天数", priority="P1", state="partial", summary="支撑断货与滞销预警", next_action="补齐安全库存阈值", required_sources=(SourceRequirement(name="inventory_snapshot", state="collected"),)),
                LedgerContractItem(id="OL-7", label="GSC 抓取与收录明细", priority="P1", state="blocked_until_owner_export", summary="验证 130 个分面 URL 抓取浪费", next_action="导出近 90 天覆盖报告", required_sources=(SourceRequirement(name="gsc_export", state="missing"),)),
                LedgerContractItem(id="OL-8", label="客服售后与退货原因", priority="P2", state="blocked_until_owner_export", summary="关联高退款 SKU 与质量风险", next_action="导出近 90 天退换分类", required_sources=(SourceRequirement(name="support_ticket_summary", state="missing"),)),
                LedgerContractItem(id="OL-9", label="公开站点与竞品技术快照", priority="P2", state="ready", summary="支撑脚本减重与安全头整改", next_action="按月持续复采", required_sources=(SourceRequirement(name="playwright_sessions", state="collected"),)),
            ),
        ),
        ad_roi_decision_ledger=AdRoiDecisionLedger(
            decisions=(
                LedgerContractItem(id="AD-1", label="US 付费广告扩量闸门", priority="P0", state="blocked", summary="Pixel 未去重前禁止扩量", next_action="完成 OL-2 后重算新客 ROAS"),
                LedgerContractItem(id="AD-2", label="EU vs US 投放效率迁移", priority="P1", state="open", summary="对齐币种与贡献毛利后评估配额", next_action="按 CM3 >= 0.28 重算边际回报"),
                LedgerContractItem(id="AD-3", label="高折扣活动止损门槛", priority="P1", state="open", summary="评估 >30% 折扣订单对 CM3 侵蚀", next_action="上线折扣前置利润校验"),
            ),
        ),
        experiment_closeout_flow=ExperimentCloseoutFlow(
            experiments=(
                LedgerContractItem(id="EXP-1", label="sticky-atc 首屏修复实验", priority="P0", state="planned", summary="验证 1 行 CSS 修复对 ATC 与 CVR 提升", next_action="完成双视口校验后启动 14 天观察"),
                LedgerContractItem(id="EXP-2", label="PDP 信任徽章前置实验", priority="P1", state="planned", summary="验证认证徽章与评价摘要对转化提升", next_action="先在 Top 5 SKU 上线对照"),
                LedgerContractItem(id="EXP-3", label="第三方脚本延后加载实验", priority="P1", state="planned", summary="验证 3P 失败压降对跳出率影响", next_action="完成域名清单审批后灰度"),
            ),
        ),
        sku_regional_growth_radar=SkuRegionalGrowthRadar(
            opportunities=(
                LedgerContractItem(id="OPP-1", label="US 核心穿戴吸奶器", priority="P0", state="partial", summary="主营收支柱，受 P2/P4/P6 约束", next_action="优先修复加购与信任区"),
                LedgerContractItem(id="OPP-2", label="耗材连带（洗涤块与配件）", priority="P1", state="partial", summary="高频高毛利复购杠杆", next_action="评估订阅购与结账加购位"),
                LedgerContractItem(id="OPP-3", label="EU 市场高效投放窗口", priority="P1", state="open", summary="需补充本地化履约与税费后的 CM3", next_action="对齐欧站财务明细"),
                LedgerContractItem(id="OPP-4", label="亏损/零动销异常 SKU 清理", priority="P1", state="blocked", summary="排查异常归零销量与负毛利款式", next_action="确认库存状态与停售策略"),
            ),
        ),
        geo_ai_search_scorecard=GeoAiSearchScorecard(
            metrics=(
                GeoScorecardMetric(id="GS-1", quarter="Q3-2026", label="Perplexity 提及率", state="validated", current="5/5 (100%)", target=">= 90%", business_meaning="基础品牌认知覆盖"),
                GeoScorecardMetric(id="GS-2", quarter="Q3-2026", label="Best Overall 首推率", state="open", current="0/5 (0%)", target=">= 20%", business_meaning="突破 Budget 低价标签"),
                GeoScorecardMetric(id="GS-3", quarter="Q3-2026", label="多引擎测试覆盖", state="planned", current="5题×1引擎", target="20题×3引擎", business_meaning="降低单引擎采样偏差"),
                GeoScorecardMetric(id="GS-4", quarter="Q3-2026", label="核心品类结构化正文", state="open", current="4 字", target=">= 400 字", business_meaning="支撑 AEO/GEO 内容抽取"),
                GeoScorecardMetric(id="GS-5", quarter="Q3-2026", label="保险渠道权威内容页", state="planned", current="缺失", target="上线并收录", business_meaning="承接高客单保险人群问答"),
            ),
        ),
    )


def build_golden_bundle(
    tenant_id: str,
    store_id: str,
    *,
    brand_id: str = "brd_momcozy",
) -> MomcozyDiagnosticBundle:
    """构建完整 10 视图的 Momcozy 脱敏黄金基准包。"""
    return MomcozyDiagnosticBundle(
        tenant_id=tenant_id,
        store_id=store_id,
        brand_id=brand_id,
        data_source_mode="golden_fixture",
        generated_at=GOLDEN_GENERATED_AT,
        audit_data_dir=None,
        narrative=build_golden_narrative(tenant_id, store_id),
        cross_audit=build_golden_cross_audit(tenant_id, store_id),
        forensics=build_golden_forensics(tenant_id, store_id),
        trends=build_golden_trends(tenant_id, store_id),
        geo_competitors=build_golden_geo_competitors(tenant_id, store_id),
        metric_dictionary=build_golden_metric_dictionary(tenant_id, store_id),
        gaps_360=build_golden_gaps_360(tenant_id, store_id),
        collection_history=build_golden_collection_history(tenant_id, store_id),
        execution_plan=build_golden_execution_plan(tenant_id, store_id),
        decision_ledgers=build_golden_decision_ledgers(tenant_id, store_id),
    )
