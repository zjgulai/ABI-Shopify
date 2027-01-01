"""SOP 目录与合规依据检索严格数据模型（只读、不可变、零多余字段）。"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SopGroup = Literal["建站与上架", "转化与广告", "复盘与闭环", "应急与安全"]
SopItemKind = Literal["KB_NODE", "LOOP_ASSET"]
ComplianceBasisCategory = Literal[
    "PLATFORM_REGULATION",
    "STORE_EMPIRICAL",
    "OPERATIONAL_GUARDRAIL",
]

VALID_SOP_GROUPS: tuple[SopGroup, ...] = (
    "建站与上架",
    "转化与广告",
    "复盘与闭环",
    "应急与安全",
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class SopCatalogItem(_StrictModel):
    """单条可执行 SOP 条目（对应 14 个 KB 节点或 Loop A–M 资产）。"""

    item_id: str = Field(min_length=1)
    code: str = Field(min_length=1)
    kind: SopItemKind
    raw_node_name: str = Field(min_length=1)
    plain_title: str = Field(min_length=1)
    group: SopGroup
    target_operator_id: str = Field(min_length=1)
    target_route: str = Field(min_length=1)
    automated_gate_bound: bool
    gate_label: str = Field(min_length=1)
    markdown_files: tuple[str, ...] = Field(min_length=1)
    markdown_count: int = Field(ge=0)
    runs_30d: int = Field(ge=0)

    @model_validator(mode="after")
    def _verify_markdown_count(self) -> SopCatalogItem:
        if self.kind == "KB_NODE" and self.markdown_count != len(self.markdown_files):
            raise ValueError(
                f"{self.item_id}: markdown_count ({self.markdown_count}) != len(markdown_files) ({len(self.markdown_files)})"
            )
        return self


class ComplianceBasisCard(_StrictModel):
    """Screen 17 可检索合规依据与经验卡片。"""

    card_id: str = Field(min_length=1)
    category: ComplianceBasisCategory
    category_label: str = Field(min_length=1)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    rule_count_note: str = Field(min_length=1)
    markets: tuple[str, ...] = Field(min_length=1)
    keywords: tuple[str, ...] = Field(min_length=1)
    version: str = Field(min_length=1)
    target_operator_id: str = Field(min_length=1)


class ComplianceBasisSummary(_StrictModel):
    """Screen 17 三类合规与规则依据总量汇总（固定守恒 142 + 89 + 34 = 265）。"""

    platform_regulation_count: int = Field(default=142, ge=0)
    store_empirical_count: int = Field(default=89, ge=0)
    operational_guardrail_count: int = Field(default=34, ge=0)
    total_basis_count: int = Field(default=265, ge=0)

    @model_validator(mode="after")
    def _verify_sum(self) -> ComplianceBasisSummary:
        expected = (
            self.platform_regulation_count
            + self.store_empirical_count
            + self.operational_guardrail_count
        )
        if expected != self.total_basis_count:
            raise ValueError(
                f"Basis summary mismatch: {expected} != total_basis_count ({self.total_basis_count})"
            )
        return self


class SopInventorySnapshot(_StrictModel):
    """KB 14 节点 + Loop A–M 13 资产只读盘点快照。"""

    repo_root: str = Field(min_length=1)
    kb_root: str = Field(min_length=1)
    items: tuple[SopCatalogItem, ...] = Field(min_length=1)
    node_count: int = Field(ge=0)
    loop_count: int = Field(ge=0)
    total_sop_items: int = Field(ge=0)
    total_markdown_files: int = Field(ge=0)
    coverage_pct: Decimal
    basis_summary: ComplianceBasisSummary
    featured_basis_cards: tuple[ComplianceBasisCard, ...] = Field(min_length=1)
    graph_report_verified: bool
    read_only: bool = True

    @model_validator(mode="after")
    def _verify_counts(self) -> SopInventorySnapshot:
        if self.node_count + self.loop_count != self.total_sop_items:
            raise ValueError("node_count + loop_count must equal total_sop_items")
        if len(self.items) != self.total_sop_items:
            raise ValueError("len(items) must equal total_sop_items")
        return self


class SopCatalogQueryInput(_StrictModel):
    """SopCatalogOperator 执行入参契约。"""

    action: Literal["inventory", "search"] = "inventory"
    query: str = ""
    group: SopGroup | None = None
    repo_root: str | None = None
