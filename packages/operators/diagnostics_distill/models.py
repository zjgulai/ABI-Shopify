"""站群蒸馏诊断 10 视图与严格多租户隔离 Pydantic v2 数据模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

if __package__ and "." in __package__:
    from ..pack_registry import get_default_pack_registry
else:
    from pack_registry import get_default_pack_registry

MetricCategoryId = Literal["funnel", "sales", "traffic", "tech", "marketing"]
ConfidenceLevel = Literal["high", "medium", "low"]
GapStatus = Literal["not_started", "partial", "collected"]
LayerId = Literal["A", "B", "C", "D"]
DataSourceMode = Literal["live_audit_dir", "golden_fixture"]

EXPECTED_PROBLEM_IDS = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8")
EXPECTED_EXISTING_DIM_IDS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9")
EXPECTED_GAP_KEYS = (
    "G1_behavior",
    "G2_funnel_segmented",
    "G3_ltv_cohort",
    "G4_email_sms",
    "G5_inventory",
    "G6_review_ecosystem",
    "G7_checkout_business",
    "G8_social_commerce",
    "G9_pdp_content_depth",
    "G10_support_quality",
    "G11_seo_architecture",
)
EXPECTED_METRIC_CATEGORIES: tuple[MetricCategoryId, ...] = (
    "funnel",
    "sales",
    "traffic",
    "tech",
    "marketing",
)


def _default_competitor_labels() -> tuple[str, ...]:
    reg = get_default_pack_registry()
    for bp in reg.list_brand_packs():
        if bp.vertical_id == "maternal-baby":
            return tuple(comp.brand for comp in bp.competitors)
    first = reg.list_brand_packs()[0]
    return tuple(comp.brand for comp in first.competitors)


EXPECTED_COMPETITOR_LABELS: tuple[str, ...] = _default_competitor_labels()


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class _ScopedViewModel(_StrictModel):
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)


# --- 1) DiagnosticNarrative ---


class ScqaSummary(_StrictModel):
    s: str = Field(min_length=1)
    c: str = Field(min_length=1)
    q: str = Field(min_length=1)
    a: str = Field(min_length=1)


class LossEstimate(_StrictModel):
    value_usd: float | None = Field(default=None, ge=0.0)
    value_usd_low: float | None = Field(default=None, ge=0.0)
    value_usd_high: float | None = Field(default=None, ge=0.0)
    scenario: str = Field(min_length=1)
    confidence: str = Field(min_length=1)


class DiagnosticProblem(_StrictModel):
    id: str = Field(min_length=1)
    layer: str = Field(min_length=1)
    title: str = Field(min_length=1)
    scqa: ScqaSummary
    evidence: tuple[str, ...] = Field(min_length=1)
    loss_estimate: LossEstimate | None = None
    immediate_actions: tuple[str, ...] = Field(min_length=1)
    page_owner: str = Field(min_length=1)


class LossRankingItem(_StrictModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    loss_usd_estimate: float | None = Field(default=None, ge=0.0)
    loss_monthly_usd: float | None = Field(default=None, ge=0.0)
    note: str | None = None


class CausalChainNode(_StrictModel):
    id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    causes: tuple[str, ...] = ()
    amplifies: tuple[str, ...] = ()


class RoiMatrixItem(_StrictModel):
    problem_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    effort_level: str = Field(min_length=1)
    effort_days: float = Field(ge=0.0)
    expected_monthly_usd: float | None = Field(default=None, ge=0.0)
    roi_score: float = Field(ge=0.0)
    why_now: str = Field(min_length=1)


class DataReliabilityItem(_StrictModel):
    field: str = Field(min_length=1)
    value: str | None = None
    reason: str = Field(min_length=1)


class DataReliabilitySummary(_StrictModel):
    reliable: tuple[DataReliabilityItem, ...] = ()
    unreliable: tuple[DataReliabilityItem, ...] = ()


class DiagnosticNarrative(_ScopedViewModel):
    scqa: ScqaSummary
    problems: tuple[DiagnosticProblem, ...]
    loss_ranking: tuple[LossRankingItem, ...]
    causal_chain: tuple[CausalChainNode, ...]
    roi_matrix: tuple[RoiMatrixItem, ...]
    data_reliability: DataReliabilitySummary

    @model_validator(mode="after")
    def _validate_problems(self) -> DiagnosticNarrative:
        ids = tuple(problem.id for problem in self.problems)
        if len(ids) != len(EXPECTED_PROBLEM_IDS) or set(ids) != set(EXPECTED_PROBLEM_IDS):
            raise ValueError(f"problems must contain exact IDs {EXPECTED_PROBLEM_IDS}, got {ids}")
        return self


# --- 2) CrossAuditMatrix ---


class AuditConclusion(_StrictModel):
    id: str = Field(min_length=1)
    issue: str = Field(min_length=1)
    verdict: str = Field(min_length=1)
    confidence: str = Field(min_length=1)


class CrossMatrixRow(_StrictModel):
    dimension: str = Field(min_length=1)
    internal_signal: str = Field(min_length=1)
    external_signal: str = Field(min_length=1)
    alignment: str = Field(min_length=1)


class AuditContradiction(_StrictModel):
    issue: str = Field(min_length=1)
    diagnosis: str = Field(min_length=1)
    fix: str = Field(min_length=1)
    proof: str = Field(min_length=1)


class GeoQuestionResult(_StrictModel):
    id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    brand_mentioned: bool
    brand_position: str | None = None
    top_recommendation: str = Field(min_length=1)


class GeoBaseline(_StrictModel):
    tested_at: str = Field(min_length=1)
    overall_finding: str = Field(min_length=1)
    best_overall_count: int = Field(ge=0)
    total_questions: int = Field(ge=0)
    positioning: str = Field(min_length=1)
    questions: tuple[GeoQuestionResult, ...] = ()


class CrossAuditMatrix(_ScopedViewModel):
    conclusions: tuple[AuditConclusion, ...]
    cross_matrix: tuple[CrossMatrixRow, ...]
    contradictions: tuple[AuditContradiction, ...]
    geo_baseline: GeoBaseline


# --- 3) ForensicsSummary ---


class ExternalForensics(_StrictModel):
    latest_session: str = Field(min_length=1)
    homepage_ttfb_desktop_ms: float | None = Field(default=None, ge=0.0)
    homepage_ttfb_mobile_ms: float | None = Field(default=None, ge=0.0)
    homepage_js_kb: float = Field(ge=0.0)
    pdp_js_kb: float = Field(ge=0.0)
    max_third_party_failures: int = Field(ge=0)
    max_dom_nodes: int = Field(ge=0)
    lcp_observed_samples: int = Field(ge=0)
    lcp_total_samples: int = Field(ge=0)
    csp_headers_present: int = Field(ge=0)
    csp_headers_total: int = Field(ge=1)
    external_scripts_no_sri: int = Field(ge=0)


class AttackSurfaceItem(_StrictModel):
    rank: str = Field(min_length=1)
    vector: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    recommendation: str = Field(min_length=1)


class SeoTechnicalSummary(_StrictModel):
    collection_copy_words: int = Field(ge=0)
    target_collection_copy_words: int = Field(ge=0)
    faceted_urls_count: int = Field(ge=0)
    breadcrumb_schema_valid: bool
    key_findings: tuple[str, ...] = ()


class HomepageHypothesis(_StrictModel):
    id: str = Field(min_length=1)
    priority: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    fix: str = Field(min_length=1)


class HomepageDiagnosis(_StrictModel):
    bounce_rate: float = Field(ge=0.0, le=1.0)
    bounce_rate_benchmark: str = Field(min_length=1)
    bounce_rate_gap: str = Field(min_length=1)
    avg_pv: float = Field(ge=0.0)
    hypotheses: tuple[HomepageHypothesis, ...] = ()
    missing_diagnosis: tuple[str, ...] = ()


class ForensicsSummary(_ScopedViewModel):
    external: ExternalForensics
    attack_surface_priority: tuple[AttackSurfaceItem, ...]
    seo_technical: SeoTechnicalSummary
    homepage_diagnosis: HomepageDiagnosis


# --- 4) TrendsSummary ---


class LcpMethodologyNote(_StrictModel):
    issue: str = Field(min_length=1)
    root_cause: str = Field(min_length=1)
    fix: str = Field(min_length=1)
    expected_outcome: str = Field(min_length=1)
    caveat: str = Field(min_length=1)


class PublicPilotRow(_StrictModel):
    segment: str = Field(min_length=1)
    route_id: str = Field(min_length=1)
    max_fcp: str = Field(min_length=1)
    max_ttfb: str = Field(min_length=1)
    max_js_kb: str = Field(min_length=1)
    max_third_party_failures: int = Field(ge=0)
    max_runtime_errors: int = Field(ge=0)
    interpretation: str = Field(min_length=1)


class PublicPilotSummary(_StrictModel):
    heading: str = Field(min_length=1)
    confidence: ConfidenceLevel
    observed_at: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    decision_read: tuple[str, ...] = ()
    rows: tuple[PublicPilotRow, ...] = ()


class TrendsSummary(_ScopedViewModel):
    lcp_methodology_note: LcpMethodologyNote
    public_pilot: PublicPilotSummary
    observed_months: tuple[str, ...] = Field(min_length=1)


# --- 5) GeoCompetitorLandscape ---


class CompetitorBenchmark(_StrictModel):
    label: str = Field(min_length=1)
    domain: str = Field(min_length=1)
    category: str = Field(min_length=1)
    price_segment: str = Field(min_length=1)
    geo_frequency: str = Field(min_length=1)
    geo_role: str = Field(min_length=1)
    ai_citation_rate: float = Field(ge=0.0, le=1.0)
    desktop_js_kb: float | None = Field(default=None, ge=0.0)
    mobile_js_kb: float | None = Field(default=None, ge=0.0)
    desktop_third_party_failures: int | None = Field(default=None, ge=0)
    mobile_third_party_failures: int | None = Field(default=None, ge=0)
    sitemap_present: bool
    cart_reachable: bool
    bot_protection_503: bool = False


class GeoCompetitorLandscape(_ScopedViewModel):
    updated_at: str = Field(min_length=1)
    competitors: tuple[CompetitorBenchmark, ...]
    brand_target_scenarios: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _validate_competitors(self) -> GeoCompetitorLandscape:
        labels = [comp.label for comp in self.competitors]
        if len(labels) != len(set(labels)):
            raise ValueError("competitors must have unique labels")
        if len(labels) != len(EXPECTED_COMPETITOR_LABELS):
            raise ValueError(
                f"Expected {len(EXPECTED_COMPETITOR_LABELS)} competitors, got {len(labels)}"
            )
        return self


# --- 6) MetricDictionaryModel ---


class MetricDictionaryEntry(_StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    zh_name: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    formula: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    benchmark: str | None = None
    caveat: str | None = None


class MetricCategoryGroup(_StrictModel):
    id: MetricCategoryId
    label: str = Field(min_length=1)
    description: str = Field(min_length=1)
    metrics: tuple[MetricDictionaryEntry, ...] = Field(min_length=1)


class MetricDictionaryModel(_ScopedViewModel):
    version: str = Field(min_length=1)
    categories: tuple[MetricCategoryGroup, ...]

    @model_validator(mode="after")
    def _validate_categories_and_count(self) -> MetricDictionaryModel:
        cat_ids = tuple(cat.id for cat in self.categories)
        if set(cat_ids) != set(EXPECTED_METRIC_CATEGORIES) or len(cat_ids) != 5:
            raise ValueError(
                f"MetricDictionaryModel must have exact 5 categories {EXPECTED_METRIC_CATEGORIES}, got {cat_ids}"
            )
        metric_ids = [m.id for cat in self.categories for m in cat.metrics]
        if len(metric_ids) != 30 or len(set(metric_ids)) != 30:
            raise ValueError(f"MetricDictionaryModel must contain 30 unique metrics, got {len(metric_ids)}")
        return self


# --- 7) DiagnosticGaps360 ---


class ExistingDimension(_StrictModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    status: Literal["collected", "warn", "pending"]
    note: str = Field(min_length=1)


class GapDimension(_StrictModel):
    key: str = Field(min_length=1)
    layer: LayerId
    label: str = Field(min_length=1)
    status: GapStatus
    impact_estimate: str = Field(min_length=1)
    key_findings: tuple[str, ...] = ()
    action_items: tuple[str, ...] = ()


class DiagnosticGaps360(_ScopedViewModel):
    existing_dimensions: tuple[ExistingDimension, ...]
    gaps: tuple[GapDimension, ...]
    layers: dict[LayerId, tuple[str, ...]]
    total_dimensions: int = Field(ge=1)

    @model_validator(mode="after")
    def _validate_dimensions(self) -> DiagnosticGaps360:
        existing_ids = tuple(item.id for item in self.existing_dimensions)
        if len(existing_ids) != 9 or set(existing_ids) != set(EXPECTED_EXISTING_DIM_IDS):
            raise ValueError(f"existing_dimensions must match {EXPECTED_EXISTING_DIM_IDS}")
        gap_keys = tuple(item.key for item in self.gaps)
        if len(gap_keys) != 11 or set(gap_keys) != set(EXPECTED_GAP_KEYS):
            raise ValueError(f"gaps must match {EXPECTED_GAP_KEYS}")
        if self.total_dimensions != len(self.existing_dimensions) + len(self.gaps):
            raise ValueError("total_dimensions must equal len(existing_dimensions) + len(gaps)")
        layered_keys = [k for layer in ("A", "B", "C", "D") for k in self.layers.get(layer, ())]
        if set(layered_keys) != set(EXPECTED_GAP_KEYS) or len(layered_keys) != 11:
            raise ValueError("layers A/B/C/D must partition G1..G11 exactly once")
        return self


# --- 8) CollectionSessionHistory ---


class CollectionSessionRecord(_StrictModel):
    session_id: str = Field(min_length=1)
    observed_at: str = Field(min_length=1)
    methodology_version: str = Field(min_length=1)
    confidence: ConfidenceLevel = "low"
    homepage_js_kb: float | None = Field(default=None, ge=0.0)
    pdp_js_kb: float | None = Field(default=None, ge=0.0)
    max_third_party_failures: int | None = Field(default=None, ge=0)
    lcp_observed_samples: int = Field(default=0, ge=0)
    lcp_total_samples: int = Field(default=0, ge=0)
    route_count: int = Field(default=0, ge=0)


class CollectionSessionHistory(_ScopedViewModel):
    sessions: tuple[CollectionSessionRecord, ...] = Field(min_length=1)
    total_sessions: int = Field(ge=1)

    @model_validator(mode="after")
    def _validate_count(self) -> CollectionSessionHistory:
        if self.total_sessions != len(self.sessions):
            raise ValueError("total_sessions must equal len(sessions)")
        return self


# --- 9) ExecutionSprintPlan ---


class ExecutionOrder(_StrictModel):
    problem_id: str | None = None
    window: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    action: str = Field(min_length=1)
    status: Literal["pending", "in_progress", "done"] = "pending"
    expected_impact: str | None = None
    steps: tuple[str, ...] = ()
    gate: str = Field(min_length=1)


class HardConclusion(_StrictModel):
    title: str = Field(min_length=1)
    approved: bool
    reason: str = Field(min_length=1)


class ExecutionSprintPlan(_ScopedViewModel):
    sprint_now: tuple[ExecutionOrder, ...]
    sprint_next: tuple[ExecutionOrder, ...]
    sprint_later: tuple[ExecutionOrder, ...]
    hard_conclusions: tuple[HardConclusion, ...]


# --- 10) DecisionSystemLedgers ---


class SourceRequirement(_StrictModel):
    name: str = Field(min_length=1)
    state: str = Field(min_length=1)


class LedgerContractItem(_StrictModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    priority: str = Field(min_length=1)
    state: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    next_action: str = Field(min_length=1)
    required_sources: tuple[SourceRequirement, ...] = ()


class OwnerDataLedger(_StrictModel):
    summary: str = Field(min_length=1)
    lanes: tuple[LedgerContractItem, ...]


class AdRoiDecisionLedger(_StrictModel):
    decisions: tuple[LedgerContractItem, ...]


class ExperimentCloseoutFlow(_StrictModel):
    experiments: tuple[LedgerContractItem, ...]


class SkuRegionalGrowthRadar(_StrictModel):
    opportunities: tuple[LedgerContractItem, ...]


class GeoScorecardMetric(_StrictModel):
    id: str = Field(min_length=1)
    quarter: str = Field(min_length=1)
    label: str = Field(min_length=1)
    state: str = Field(min_length=1)
    current: str = Field(min_length=1)
    target: str = Field(min_length=1)
    business_meaning: str = Field(min_length=1)


class GeoAiSearchScorecard(_StrictModel):
    metrics: tuple[GeoScorecardMetric, ...]


class DecisionSystemLedgers(_ScopedViewModel):
    owner_data_ledger: OwnerDataLedger
    ad_roi_decision_ledger: AdRoiDecisionLedger
    experiment_closeout_flow: ExperimentCloseoutFlow
    sku_regional_growth_radar: SkuRegionalGrowthRadar
    geo_ai_search_scorecard: GeoAiSearchScorecard


# --- Root Bundle ---


class BrandDiagnosticBundle(_ScopedViewModel):
    brand_id: str = Field(default="default", min_length=1)
    data_source_mode: DataSourceMode
    generated_at: str = Field(min_length=1)
    audit_data_dir: str | None = None
    narrative: DiagnosticNarrative
    cross_audit: CrossAuditMatrix
    forensics: ForensicsSummary
    trends: TrendsSummary
    geo_competitors: GeoCompetitorLandscape
    metric_dictionary: MetricDictionaryModel
    gaps_360: DiagnosticGaps360
    collection_history: CollectionSessionHistory
    execution_plan: ExecutionSprintPlan
    decision_ledgers: DecisionSystemLedgers

    @model_validator(mode="after")
    def _validate_view_isolation(self) -> BrandDiagnosticBundle:
        views: tuple[tuple[str, _ScopedViewModel], ...] = (
            ("narrative", self.narrative),
            ("cross_audit", self.cross_audit),
            ("forensics", self.forensics),
            ("trends", self.trends),
            ("geo_competitors", self.geo_competitors),
            ("metric_dictionary", self.metric_dictionary),
            ("gaps_360", self.gaps_360),
            ("collection_history", self.collection_history),
            ("execution_plan", self.execution_plan),
            ("decision_ledgers", self.decision_ledgers),
        )
        for name, view in views:
            if view.tenant_id != self.tenant_id or view.store_id != self.store_id:
                raise ValueError(
                    f"Isolation mismatch in view '{name}': "
                    f"expected ({self.tenant_id}, {self.store_id}), "
                    f"got ({view.tenant_id}, {view.store_id})"
                )
        return self


# Backward-compatible export alias
MomcozyDiagnosticBundle = BrandDiagnosticBundle
