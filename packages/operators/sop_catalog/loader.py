"""只读 KB SOP 盘点加载器：扫描 14 个数字目录（73 md）并对齐 Loop A–M（13 项）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError, validate_operator_input
    from pack_registry import get_default_pack_registry

from .models import (
    VALID_SOP_GROUPS,
    ComplianceBasisCard,
    ComplianceBasisSummary,
    SopCatalogItem,
    SopGroup,
    SopInventorySnapshot,
)

EXPECTED_NODE_CODES: tuple[str, ...] = (
    "00",
    "01",
    "02",
    "03",
    "04",
    "05",
    "06",
    "07",
    "08",
    "09",
    "10",
    "90",
    "91",
    "92",
)
EXPECTED_NODE_COUNT = 14
EXPECTED_MARKDOWN_FILES = 73
EXPECTED_LOOP_COUNT = 13
EXPECTED_TOTAL_SOP_ITEMS = 27
_NODE_DIR_RE = re.compile(r"^(\d{2})-(.+)$")


@dataclass(frozen=True)
class _NodeMeta:
    plain_title: str
    group: SopGroup
    target_operator_id: str
    target_route: str
    gate_label: str
    runs_30d: int


@dataclass(frozen=True)
class _LoopAssetSpec:
    item_id: str
    code: str
    raw_node_name: str
    plain_title: str
    target_operator_id: str
    target_route: str
    gate_label: str
    source_paths: tuple[str, ...]
    runs_30d: int


_KB_NODE_META: dict[str, _NodeMeta] = {
    "00": _NodeMeta("品牌定位与市场规划", "建站与上架", "op.sop_catalog.inventory", "/launchpad", "毛利底线与目标市场校验", 12),
    "01": _NodeMeta("选品测算与市场调研", "建站与上架", "op.finance_ops.guardrail", "/launchpad", "贡献毛利底线测算", 24),
    "02": _NodeMeta("独立站搭建与主题检查", "建站与上架", "op.launchpad_ops.wizard", "/launchpad", "主题模板与政策页校验", 18),
    "03": _NodeMeta("商品上架与规格核对", "建站与上架", "op.compliance_ops.rule_gate", "/catalog", "市场资质与宣称准入校验", 96),
    "04": _NodeMeta("商品图片与文案审核", "建站与上架", "op.visual_theme_ops.audit", "/catalog", "主图规格与排版检查", 64),
    "05": _NodeMeta("广告投放与站外引流", "转化与广告", "op.growth_inv_ops.profit_guard", "/growth", "广告净利与断货止损", 82),
    "06": _NodeMeta("结账体验与转化优化", "转化与广告", "op.launchpad_ops.wizard", "/launchpad", "模拟下单与折扣校验", 41),
    "07": _NodeMeta("利润核算与账款核对", "转化与广告", "op.finance_ops.guardrail", "/cockpit", "四层利润与双渠道对账", 58),
    "08": _NodeMeta("订单风控与物流履约", "转化与广告", "op.fulfillment_returns_ops.center", "/routines", "异常单拦截与超时预警", 73),
    "09": _NodeMeta("老客复购与退货分析", "复盘与闭环", "op.retention_sub_ops.lifecycle", "/growth", "耗材召回与退货分流", 49),
    "10": _NodeMeta("自动巡检与流程串联", "复盘与闭环", "op.sop_catalog.inventory", "/routines", "全自动巡检与人工审批", 37),
    "90": _NodeMeta("工具清单与操作手册", "应急与安全", "op.sop_catalog.inventory", "/governance", "工具安全边界与只读检查", 19),
    "91": _NodeMeta("合规红线与风险防控", "应急与安全", "op.compliance_ops.rule_gate", "/governance", "资质硬规则拦截与授权时效", 88),
    "92": _NodeMeta("团队分工与操作规范", "应急与安全", "op.sop_catalog.inventory", "/governance", "双人复核与撤回留痕", 27),
}

_LOOP_ASSET_SPECS: tuple[_LoopAssetSpec, ...] = (
    _LoopAssetSpec(
        item_id="LOOP-A",
        code="Loop A",
        raw_node_name="T5 DeepSeek Provider RAG 问答验收闭环",
        plain_title="问答服务验收闭环",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="无密钥默认拒答检查",
        source_paths=(
            "kb/10-自动化编排/LoopEngineering总控状态面板.md",
            "kb/T4b生产检索启用TODO.md",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=14,
    ),
    _LoopAssetSpec(
        item_id="LOOP-B",
        code="Loop B",
        raw_node_name="T6 多源真实材料入库闭环",
        plain_title="多源素材整理闭环",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="人工审核后入正式库",
        source_paths=(
            "kb/10-自动化编排/LoopEngineering总控状态面板.md",
            "kb/tools/t6_multisource_intake.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=11,
    ),
    _LoopAssetSpec(
        item_id="LOOP-C",
        code="Loop C",
        raw_node_name="T7 Shopify 测试店只读与受控写闭环",
        plain_title="测试店只读与试写闭环",
        target_operator_id="op.launchpad_ops.wizard",
        target_route="/launchpad",
        gate_label="仅草稿写入与写后核对",
        source_paths=(
            "kb/10-自动化编排/T7测试店授权前置包.md",
            "kb/10-自动化编排/T7授权作战台PRD与执行TODO.md",
            "kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md",
            "kb/tools/t7_test_store_preflight.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=16,
    ),
    _LoopAssetSpec(
        item_id="LOOP-D",
        code="Loop D",
        raw_node_name="UCP/Catalog 只读发现执行包",
        plain_title="商品目录可发现性核对",
        target_operator_id="op.compliance_ops.rule_gate",
        target_route="/catalog",
        gate_label="只读目录核对无改动",
        source_paths=(
            "kb/10-自动化编排/Catalog只读发现执行包.md",
            "kb/10-自动化编排/UCP接入SOP.md",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=9,
    ),
    _LoopAssetSpec(
        item_id="LOOP-E",
        code="Loop E",
        raw_node_name="运营 Agent 数据接入、只读巡检与动作审批包",
        plain_title="经营巡检与审批闭环",
        target_operator_id="op.fulfillment_returns_ops.center",
        target_route="/routines",
        gate_label="风险巡检与逐条审批",
        source_paths=(
            "kb/10-自动化编排/运营Agent真实数据接入执行包.md",
            "kb/10-自动化编排/运营Agent只读巡检报告执行包.md",
            "kb/10-自动化编排/运营Agent动作审批包执行包.md",
            "kb/tools/render_ops_patrol_report.py",
            "kb/tools/render_ops_action_approval_packet.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=31,
    ),
    _LoopAssetSpec(
        item_id="LOOP-F",
        code="Loop F",
        raw_node_name="LoopEngineering总控状态面板",
        plain_title="流程总控状态面板",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="状态汇总与证据完整性校验",
        source_paths=(
            "kb/10-自动化编排/LoopEngineering总控状态面板.md",
            "kb/tools/render_loop_status_dashboard.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=22,
    ),
    _LoopAssetSpec(
        item_id="LOOP-G",
        code="Loop G",
        raw_node_name="LoopEngineering资源投入路线图",
        plain_title="资源投入与优先级规划",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="投入边界与责任人核对",
        source_paths=(
            "kb/10-自动化编排/LoopEngineering资源投入路线图.md",
            "kb/tools/render_loop_resource_roadmap.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=8,
    ),
    _LoopAssetSpec(
        item_id="LOOP-H",
        code="Loop H",
        raw_node_name="LoopEngineeringOwnerReview会议包",
        plain_title="负责人评审会议包",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="决策议程与风险留痕",
        source_paths=(
            "kb/10-自动化编排/LoopEngineeringOwnerReview会议包.md",
            "kb/tools/render_owner_review_briefing.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=4,
    ),
    _LoopAssetSpec(
        item_id="LOOP-I",
        code="Loop I",
        raw_node_name="LoopEngineeringStakeholder请求包",
        plain_title="协作方请求清单",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="请求范围与脱敏边界校验",
        source_paths=(
            "kb/10-自动化编排/LoopEngineeringStakeholder请求包.md",
            "kb/tools/render_stakeholder_request_pack.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=6,
    ),
    _LoopAssetSpec(
        item_id="LOOP-J",
        code="Loop J",
        raw_node_name="LoopEngineeringStakeholder回复接收与路由包",
        plain_title="协作方回复接收与分派",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="字段完整与敏感信息拦截",
        source_paths=(
            "kb/10-自动化编排/LoopEngineeringStakeholder回复接收与路由包.md",
            "kb/tools/render_stakeholder_response_intake.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=7,
    ),
    _LoopAssetSpec(
        item_id="LOOP-K",
        code="Loop K",
        raw_node_name="LoopEngineeringStakeholder回复Fixture路由Smoke包",
        plain_title="回复分派演练校验",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="离线样例分派与拦截验证",
        source_paths=(
            "kb/10-自动化编排/LoopEngineeringStakeholder回复Fixture路由Smoke包.md",
            "kb/tools/smoke_stakeholder_response_routing.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=10,
    ),
    _LoopAssetSpec(
        item_id="LOOP-L",
        code="Loop L",
        raw_node_name="LoopEngineeringRouteSpecific交接包模板",
        plain_title="分场景交接单模板",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="交接证据与禁区校验",
        source_paths=(
            "kb/10-自动化编排/LoopEngineeringRouteSpecific交接包模板.md",
            "kb/tools/render_route_specific_handoff_templates.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=5,
    ),
    _LoopAssetSpec(
        item_id="LOOP-M",
        code="Loop M",
        raw_node_name="LoopEngineering外部输入等待台账",
        plain_title="外部材料等待台账",
        target_operator_id="op.sop_catalog.inventory",
        target_route="/governance",
        gate_label="等待项追踪与隐私核查",
        source_paths=(
            "kb/10-自动化编排/LoopEngineering外部输入等待台账.md",
            "kb/tools/render_external_input_tracker.py",
            "graphify-out/GRAPH_REPORT.md",
        ),
        runs_30d=9,
    ),
)

def _resolve_vertical_pack_for_sop(
    *,
    vertical_pack: Any | None = None,
    brand_pack: Any | None = None,
) -> Any:
    reg = get_default_pack_registry()
    if vertical_pack is not None:
        if isinstance(vertical_pack, str):
            try:
                return reg.get_vertical_pack(vertical_pack)
            except KeyError as exc:
                raise ContractViolationError(f"Unknown vertical_pack: {vertical_pack!r}") from exc
        return vertical_pack
    if brand_pack is not None:
        resolved_brand = brand_pack
        if isinstance(resolved_brand, str):
            try:
                resolved_brand = reg.get_brand_pack(resolved_brand)
            except KeyError as exc:
                raise ContractViolationError(f"Unknown brand_pack: {brand_pack!r}") from exc
        return reg.get_vertical_pack(resolved_brand.vertical_id)
    return reg.get_vertical_pack("maternal-baby")


def _basis_cards_from_vertical(vertical_pack: Any) -> tuple[ComplianceBasisCard, ...]:
    return tuple(
        ComplianceBasisCard(
            card_id=card.card_id,
            category=card.category,
            category_label=card.category_label,
            title=card.title,
            summary=card.summary,
            rule_count_note=card.rule_count_note,
            markets=tuple(card.markets),
            keywords=tuple(card.keywords),
            version=card.version,
            target_operator_id=card.target_operator_id,
        )
        for card in vertical_pack.evidence_basis_cards
    )


def _node_gate_label(code: str, base_label: str, vertical_pack: Any) -> str:
    profile = vertical_pack.compliance_profile
    if code == "03":
        return str(profile.compliance_gate_label)
    if code == "91":
        certs: list[str] = []
        for market in ("US", "EU"):
            for c in profile.market_required_certs.get(market, ()):
                if c not in certs:
                    certs.append(c)
        cert_prefix = "/".join(certs) if certs else "合规"
        return f"{cert_prefix} 硬规则拦截与授权时效"
    return base_label


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _resolve_repo_root(repo_root: str | Path | None) -> Path:
    root = Path(repo_root).resolve() if repo_root is not None else _default_repo_root()
    if not (root / "kb").is_dir():
        raise ContractViolationError(f"KB directory not found under repo_root: {root / 'kb'}")
    return root


def _scan_kb_nodes(root: Path, *, vertical_pack: Any) -> tuple[list[SopCatalogItem], int]:
    kb_dir = root / "kb"
    found: dict[str, Path] = {}
    for entry in sorted(kb_dir.iterdir()):
        if not entry.is_dir():
            continue
        match = _NODE_DIR_RE.match(entry.name)
        if not match:
            continue
        code = match.group(1)
        if code in found:
            raise ContractViolationError(f"Duplicate numeric KB directory prefix: {code}")
        found[code] = entry

    found_codes = tuple(sorted(found.keys()))
    if found_codes != EXPECTED_NODE_CODES:
        raise ContractViolationError(
            f"Expected exact 14 KB numeric directories {EXPECTED_NODE_CODES}, got {found_codes}"
        )

    items: list[SopCatalogItem] = []
    total_md = 0
    for code in EXPECTED_NODE_CODES:
        node_dir = found[code]
        meta = _KB_NODE_META[code]
        md_paths = tuple(
            path.relative_to(root).as_posix()
            for path in sorted(node_dir.rglob("*.md"))
            if path.is_file()
        )
        total_md += len(md_paths)
        items.append(
            SopCatalogItem(
                item_id=f"KB-{code}",
                code=code,
                kind="KB_NODE",
                raw_node_name=node_dir.name,
                plain_title=meta.plain_title,
                group=meta.group,
                target_operator_id=meta.target_operator_id,
                target_route=meta.target_route,
                automated_gate_bound=True,
                gate_label=_node_gate_label(code, meta.gate_label, vertical_pack),
                markdown_files=md_paths,
                markdown_count=len(md_paths),
                runs_30d=meta.runs_30d,
            )
        )

    if len(items) != EXPECTED_NODE_COUNT:
        raise ContractViolationError(f"Expected {EXPECTED_NODE_COUNT} KB nodes, got {len(items)}")
    if total_md != EXPECTED_MARKDOWN_FILES:
        raise ContractViolationError(
            f"Expected {EXPECTED_MARKDOWN_FILES} KB markdown files across 14 nodes, got {total_md}"
        )
    return items, total_md


def _load_loop_assets(root: Path) -> tuple[list[SopCatalogItem], bool]:
    graph_report_path = root / "graphify-out" / "GRAPH_REPORT.md"
    if not graph_report_path.is_file():
        raise ContractViolationError(f"Missing graph report: {graph_report_path}")
    graph_text = graph_report_path.read_text(encoding="utf-8")
    graph_verified = "Loop F" in graph_text and "Loop M" in graph_text and "Loop A" in graph_text

    items: list[SopCatalogItem] = []
    for spec in _LOOP_ASSET_SPECS:
        verified_paths: list[str] = []
        for rel in spec.source_paths:
            candidate = root / rel
            if not candidate.is_file():
                raise ContractViolationError(f"Missing source file for {spec.code}: {candidate}")
            verified_paths.append(rel)
        md_count = sum(1 for rel in verified_paths if rel.endswith(".md"))
        items.append(
            SopCatalogItem(
                item_id=spec.item_id,
                code=spec.code,
                kind="LOOP_ASSET",
                raw_node_name=spec.raw_node_name,
                plain_title=spec.plain_title,
                group="复盘与闭环",
                target_operator_id=spec.target_operator_id,
                target_route=spec.target_route,
                automated_gate_bound=True,
                gate_label=spec.gate_label,
                markdown_files=tuple(verified_paths),
                markdown_count=md_count,
                runs_30d=spec.runs_30d,
            )
        )

    if len(items) != EXPECTED_LOOP_COUNT:
        raise ContractViolationError(f"Expected {EXPECTED_LOOP_COUNT} Loop assets, got {len(items)}")
    return items, graph_verified


def load_kb_sop_inventory(
    repo_root: str | Path | None = None,
    *,
    vertical_pack: Any | None = None,
    brand_pack: Any | None = None,
) -> SopInventorySnapshot:
    """只读扫描 kb/ 的 14 个数字目录（73 md）并核验 Loop A–M 13 项流程资产。"""
    root = _resolve_repo_root(repo_root)
    resolved_vp = _resolve_vertical_pack_for_sop(
        vertical_pack=vertical_pack,
        brand_pack=brand_pack,
    )
    kb_items, total_md = _scan_kb_nodes(root, vertical_pack=resolved_vp)
    loop_items, graph_verified = _load_loop_assets(root)

    all_items = tuple(kb_items + loop_items)
    total_sop_items = len(all_items)
    if total_sop_items != EXPECTED_TOTAL_SOP_ITEMS:
        raise ContractViolationError(
            f"Expected {EXPECTED_TOTAL_SOP_ITEMS} total SOP items, got {total_sop_items}"
        )

    bound_count = sum(1 for item in all_items if item.automated_gate_bound)
    coverage_pct = (
        Decimal(bound_count) * Decimal("100") / Decimal(total_sop_items)
    ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    return SopInventorySnapshot(
        repo_root=str(root),
        kb_root=str(root / "kb"),
        items=all_items,
        node_count=len(kb_items),
        loop_count=len(loop_items),
        total_sop_items=total_sop_items,
        total_markdown_files=total_md,
        coverage_pct=coverage_pct,
        basis_summary=ComplianceBasisSummary(),
        featured_basis_cards=_basis_cards_from_vertical(resolved_vp),
        graph_report_verified=graph_verified,
        read_only=True,
    )


def search_sop_and_compliance_basis(
    inventory: SopInventorySnapshot | dict[str, Any],
    query: str = "",
    group: str | None = None,
) -> dict[str, Any]:
    """按关键词与分组筛选 27 项 SOP 资产与 Screen 17 的 265 条合规依据卡片。"""
    snapshot = validate_operator_input(SopInventorySnapshot, inventory)
    if not isinstance(query, str):
        raise ContractViolationError("query must be a string")
    needle = query.strip().casefold()
    short_ascii_pattern = (
        re.compile(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])")
        if needle and re.fullmatch(r"[a-z]{1,3}", needle)
        else None
    )

    def _matches(haystack: str) -> bool:
        if not needle:
            return True
        if short_ascii_pattern is not None:
            return short_ascii_pattern.search(haystack) is not None
        return needle in haystack

    normalized_group: str | None = None
    if group is not None:
        if not isinstance(group, str):
            raise ContractViolationError("group must be a string or None")
        stripped_group = group.strip()
        if not stripped_group:
            normalized_group = None
        elif stripped_group not in VALID_SOP_GROUPS:
            raise ContractViolationError(
                f"Invalid SOP group {group!r}; expected one of {VALID_SOP_GROUPS}"
            )
        else:
            normalized_group = stripped_group

    filtered_items: list[dict[str, Any]] = []
    for item in snapshot.items:
        if normalized_group is not None and item.group != normalized_group:
            continue
        if needle:
            haystack = " ".join(
                (
                    item.item_id,
                    item.code,
                    item.raw_node_name,
                    item.plain_title,
                    item.group,
                    item.gate_label,
                    item.target_operator_id,
                    item.target_route,
                    " ".join(item.markdown_files),
                )
            ).casefold()
            if not _matches(haystack):
                continue
        filtered_items.append(item.model_dump(mode="json"))

    filtered_cards: list[dict[str, Any]] = []
    for card in snapshot.featured_basis_cards:
        if needle:
            card_haystack = " ".join(
                (
                    card.card_id,
                    card.category_label,
                    card.title,
                    card.summary,
                    card.rule_count_note,
                    card.version,
                    " ".join(card.markets),
                    " ".join(card.keywords),
                )
            ).casefold()
            if not _matches(card_haystack):
                continue
        filtered_cards.append(card.model_dump(mode="json"))

    basis_summary = snapshot.basis_summary
    return {
        "query": query.strip(),
        "group": normalized_group,
        "items": filtered_items,
        "item_count": len(filtered_items),
        "featured_basis_cards": filtered_cards,
        "basis_card_count": len(filtered_cards),
        "basis_summary": basis_summary.model_dump(mode="json"),
        "platform_regulation_count": basis_summary.platform_regulation_count,
        "store_empirical_count": basis_summary.store_empirical_count,
        "operational_guardrail_count": basis_summary.operational_guardrail_count,
        "total_basis_count": basis_summary.total_basis_count,
        "node_count": snapshot.node_count,
        "loop_count": snapshot.loop_count,
        "total_sop_items": snapshot.total_sop_items,
        "total_markdown_files": snapshot.total_markdown_files,
        "coverage_pct": f"{snapshot.coverage_pct:.1f}",
        "read_only": True,
    }
