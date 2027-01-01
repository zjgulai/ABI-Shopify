"""VOC 差评归因与详情页误解改稿确定性算子引擎。"""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import validate_operator_input
else:
    from base import validate_operator_input


def _reject_bool_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer, not bool or float")
    return value


def _reject_bool_nonfinite_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be numeric, not bool")
    if not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field_name} must be finite")
    return result


def _fmt_usd(amount: float) -> str:
    return f"${round(amount):,.0f}"


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class ReviewClusterInput(_StrictModel):
    """近 14 天单个差评主题聚类输入契约。"""

    cluster_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    issue_phrase: str = Field(min_length=1)
    review_count: int = Field(gt=0)
    category: Literal["misunderstanding", "hardware_defect", "logistics", "other"]
    sample_quotes: tuple[str, ...] = Field(min_length=1)
    root_cause_plain: str = Field(min_length=1)
    current_pdp_copy: str = Field(min_length=1)
    suggested_pdp_copy: str = Field(min_length=1)
    estimated_monthly_saving_usd: float = Field(ge=0.0)
    cta_label: str = Field(default="一键生成改稿", min_length=1)

    @field_validator("review_count", mode="before")
    @classmethod
    def _validate_review_count(cls, value: Any) -> int:
        return _reject_bool_int(value, "review_count")

    @field_validator("estimated_monthly_saving_usd", mode="before")
    @classmethod
    def _validate_saving(cls, value: Any) -> float:
        return _reject_bool_nonfinite_float(value, "estimated_monthly_saving_usd")

    @field_validator("sample_quotes")
    @classmethod
    def _validate_quotes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned: list[str] = []
        for quote in value:
            stripped = quote.strip()
            if not stripped:
                raise ValueError("sample_quotes entries must not be blank")
            cleaned.append(stripped)
        return tuple(cleaned)


class AnalyzeVocMisunderstandingsRequest(_StrictModel):
    """14 日差评中“可改详情页误解”与“硬件/物流缺陷”隔离分析请求。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    window_days: int = Field(default=14, ge=1, le=90)
    total_negative_reviews: int = Field(gt=0)
    clusters: list[ReviewClusterInput] = Field(min_length=1)

    @field_validator("window_days", "total_negative_reviews", mode="before")
    @classmethod
    def _validate_ints(cls, value: Any, info: Any) -> int:
        return _reject_bool_int(value, str(info.field_name))

    @model_validator(mode="after")
    def _validate_cluster_totals(self) -> AnalyzeVocMisunderstandingsRequest:
        seen_ids: set[str] = set()
        cluster_sum = 0
        for item in self.clusters:
            if item.cluster_id in seen_ids:
                raise ValueError(f"Duplicate cluster_id: {item.cluster_id}")
            seen_ids.add(item.cluster_id)
            cluster_sum += item.review_count
        if cluster_sum > self.total_negative_reviews:
            raise ValueError(
                f"Sum of cluster review_count ({cluster_sum}) exceeds total_negative_reviews ({self.total_negative_reviews})"
            )
        return self


class VocRewriteProposalPayload(_StrictModel):
    """可直接提交人工审批的详情页误解改稿草案载荷。"""

    cluster_id: str
    sku: str
    product_name: str
    card_title: str
    issue_phrase: str
    review_count: int
    share_of_negative_pct: float
    category: Literal["misunderstanding"]
    root_cause_plain: str
    before_copy: str
    after_copy: str
    plain_before_items: list[str]
    plain_after_items: list[str]
    estimated_monthly_saving_usd: float
    estimated_monthly_saving_label: str
    sample_quotes: list[str]
    cta_label: str


class IsolatedDefectCluster(_StrictModel):
    """已从详情页改稿队列隔离出的非文案类差评（硬件/物流等）。"""

    cluster_id: str
    sku: str
    product_name: str
    issue_phrase: str
    review_count: int
    category: Literal["hardware_defect", "logistics", "other"]
    routing_note_plain: str


class AnalyzeVocMisunderstandingsOutput(_StrictModel):
    """14 日差评误解识别与改稿建议汇总输出。"""

    tenant_id: str
    store_id: str
    window_days: int
    total_negative_reviews: int
    fixable_count: int
    fixable_ratio: float
    fixable_ratio_pct: float
    fixable_count_label: str
    fixable_ratio_label: str
    isolated_defect_count: int
    misunderstanding_clusters: list[VocRewriteProposalPayload]
    isolated_defect_clusters: list[IsolatedDefectCluster]


_ROUTING_NOTES: dict[str, str] = {
    "hardware_defect": "硬件问题已分流至品控排查，不混入详情页改稿",
    "logistics": "物流履约问题已分流至仓储排查，不混入详情页改稿",
    "other": "非文案类反馈已单独归档，不混入详情页改稿",
}


def analyze_voc_misunderstandings(
    raw_request: AnalyzeVocMisunderstandingsRequest | dict[str, Any],
) -> AnalyzeVocMisunderstandingsOutput:
    """聚合近 14 日差评，隔离硬件缺陷并生成误解类详情页前后对比改稿载荷。"""
    req = validate_operator_input(AnalyzeVocMisunderstandingsRequest, raw_request)
    misunderstandings: list[VocRewriteProposalPayload] = []
    isolated: list[IsolatedDefectCluster] = []

    for cluster in req.clusters:
        if cluster.category == "misunderstanding":
            share_pct = round(cluster.review_count * 100.0 / req.total_negative_reviews, 1)
            misunderstandings.append(
                VocRewriteProposalPayload(
                    cluster_id=cluster.cluster_id,
                    sku=cluster.sku,
                    product_name=cluster.product_name,
                    card_title=f"{cluster.product_name} · {cluster.review_count} 条买家反馈“{cluster.issue_phrase}”",
                    issue_phrase=cluster.issue_phrase,
                    review_count=cluster.review_count,
                    share_of_negative_pct=share_pct,
                    category="misunderstanding",
                    root_cause_plain=cluster.root_cause_plain,
                    before_copy=cluster.current_pdp_copy,
                    after_copy=cluster.suggested_pdp_copy,
                    plain_before_items=[
                        f"现有文案：{cluster.current_pdp_copy}",
                        f"买家典型原话：“{cluster.sample_quotes[0]}”",
                    ],
                    plain_after_items=[
                        f"建议改成：{cluster.suggested_pdp_copy}",
                        f"预计可缓解 {cluster.review_count} 条误解差评，{('预估每月省下 ' + _fmt_usd(cluster.estimated_monthly_saving_usd))}",
                    ],
                    estimated_monthly_saving_usd=round(cluster.estimated_monthly_saving_usd, 2),
                    estimated_monthly_saving_label=f"预估每月省下 {_fmt_usd(cluster.estimated_monthly_saving_usd)}",
                    sample_quotes=list(cluster.sample_quotes),
                    cta_label=cluster.cta_label,
                )
            )
        else:
            isolated.append(
                IsolatedDefectCluster(
                    cluster_id=cluster.cluster_id,
                    sku=cluster.sku,
                    product_name=cluster.product_name,
                    issue_phrase=cluster.issue_phrase,
                    review_count=cluster.review_count,
                    category=cluster.category,
                    routing_note_plain=_ROUTING_NOTES[cluster.category],
                )
            )

    misunderstandings.sort(key=lambda item: (-item.review_count, item.cluster_id))
    isolated.sort(key=lambda item: (-item.review_count, item.cluster_id))

    fixable_count = sum(item.review_count for item in misunderstandings)
    isolated_count = sum(item.review_count for item in isolated)
    fixable_ratio = round(fixable_count / req.total_negative_reviews, 4)
    fixable_ratio_pct = round(fixable_count * 100.0 / req.total_negative_reviews, 1)

    return AnalyzeVocMisunderstandingsOutput(
        tenant_id=req.tenant_id,
        store_id=req.store_id,
        window_days=req.window_days,
        total_negative_reviews=req.total_negative_reviews,
        fixable_count=fixable_count,
        fixable_ratio=fixable_ratio,
        fixable_ratio_pct=fixable_ratio_pct,
        fixable_count_label=f"{fixable_count} 条",
        fixable_ratio_label=f"{fixable_ratio_pct:.1f}%",
        isolated_defect_count=isolated_count,
        misunderstanding_clusters=misunderstandings,
        isolated_defect_clusters=isolated,
    )


class AnalyzeVocMisunderstandingsAction(AnalyzeVocMisunderstandingsRequest):
    action: Literal["analyze_voc_misunderstandings"]


VocAuditAction = Annotated[
    AnalyzeVocMisunderstandingsAction,
    Field(discriminator="action"),
]


class VocAuditActionEnvelope(_StrictModel):
    request: VocAuditAction


__all__ = [
    "AnalyzeVocMisunderstandingsAction",
    "AnalyzeVocMisunderstandingsOutput",
    "AnalyzeVocMisunderstandingsRequest",
    "IsolatedDefectCluster",
    "ReviewClusterInput",
    "VocAuditActionEnvelope",
    "VocRewriteProposalPayload",
    "analyze_voc_misunderstandings",
]
